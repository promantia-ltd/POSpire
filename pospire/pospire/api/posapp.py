# Copyright (c) 2020, Youssef Restom and contributors
# For license information, please see license.txt


import hashlib
import json
from collections import Counter
from typing import Any

import frappe


def _load(value: Any) -> Any:
	"""Accept either a JSON-encoded string or a native dict/list.

	The old frappe.call() auto-serialised complex args as JSON strings in form
	data; frappe-ui's call() sends them as native JSON objects.  This helper
	lets every API handle both without modification.
	"""
	if isinstance(value, dict | list):
		return value
	if value is None or value == "":
		return value
	return json.loads(value)


from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
	get_accounting_dimensions,
	get_checks_for_pl_and_bs_accounts,
)
from erpnext.accounts.doctype.bank_account.bank_account import get_party_bank_account
from erpnext.accounts.doctype.loyalty_program.loyalty_program import (
	get_loyalty_program_details_with_points,
)
from erpnext.accounts.doctype.payment_request.payment_request import (
	get_dummy_message,
	get_existing_payment_request_amount,
)
from erpnext.accounts.doctype.pos_profile.pos_profile import get_item_groups
from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account
from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
from erpnext.stock.doctype.batch.batch import (
	get_batch_no,
	get_batch_qty,
)
from erpnext.stock.get_item_details import (
	get_item_details,
	get_item_tax_template,
)
from erpnext.stock.stock_ledger import NegativeStockError
from frappe import _
from frappe.query_builder import Field
from frappe.query_builder.functions import IfNull
from frappe.utils import cint, cstr, flt, getdate, nowdate
from frappe.utils.background_jobs import enqueue
from frappe.utils.nestedset import get_descendants_of

from pospire.pospire.api.customer import get_default_customer_group, get_identifier
from pospire.pospire.api.stock_reconcile import (
	ensure_stock_for_invoice,
	ensure_typed_batches_exist_for_invoice,
)
from pospire.pospire.api.terminal_number import (
	_has_payment_request,
	assert_can_use_profile,
	parse_number,
	release_stale_draft,
)
from pospire.pospire.doctype.delivery_charges.delivery_charges import (
	get_applicable_delivery_charges as _get_applicable_delivery_charges,
)
from pospire.pospire.doctype.pos_coupon.pos_coupon import check_coupon_code
from pospire.pospire.utils.pos_server_cache import CUSTOMERS_KEY_PREFIX, ITEMS_KEY_PREFIX


def submit_sales_invoice(invoice_doc) -> bool:
	"""Run pre-submit stock hooks and submit a draft Sales Invoice."""
	if cint(invoice_doc.docstatus) != 0:
		return False

	ensure_stock_for_invoice(invoice_doc)
	invoice_doc.submit()
	return True


def _make_pos_cache_key(prefix: str, *args) -> str:
	"""Build a stable Redis key for POS server caches.

	The prefix contains the literal profile namespace. Remaining args are JSON
	serialised canonically, then hashed to keep the final key compact.
	"""
	payload = json.dumps(args, separators=(",", ":"), sort_keys=True, default=str)
	args_hash = hashlib.sha256(payload.encode()).hexdigest()[:24]
	return f"{prefix}::{args_hash}"


@frappe.whitelist()
def get_opening_dialog_data() -> dict:
	data = {}
	data["companies"] = frappe.get_list(
		"Company",
		fields=["name", "company_logo"],
		limit_page_length=0,
		order_by="name",
	)
	data["pos_profiles_data"] = frappe.get_list(
		"POS Profile",
		filters={"disabled": 0},
		fields=["name", "company", "currency"],
		limit_page_length=0,
		order_by="name",
	)

	pos_profiles_list = []
	for i in data["pos_profiles_data"]:
		pos_profiles_list.append(i.name)

	payment_method_table = "POS Payment Method"
	# Explicit field list, not fields=["*"]. This response is durable-cached
	# client-side (unencrypted Dexie `metadata` table, see DURABLE_KEYS in
	# frontend/src/offline/read-cache.ts) on the premise that it carries no
	# PII. "*" on a child table also returns `owner`/`modified_by` (staff
	# email addresses) and would silently re-introduce PII the moment this
	# doctype gains a new field. Only "parent" (used below AND by both
	# OpeningDialog consumers to match a profile) and "mode_of_payment"
	# (the only other field either consumer reads) are needed.
	data["payments_method"] = frappe.get_list(
		payment_method_table,
		filters={"parent": ["in", pos_profiles_list]},
		fields=["parent", "mode_of_payment"],
		limit_page_length=0,
		order_by="parent",
		ignore_permissions=True,
	)
	# set currency from pos profile
	for mode in data["payments_method"]:
		mode["currency"] = frappe.get_cached_value("POS Profile", mode["parent"], "currency")

	data["denomination_config"] = {}
	for profile in data["pos_profiles_data"]:
		profile_doc = frappe.get_cached_doc("POS Profile", profile.name)

		if not profile_doc.get("custom_enable_cash_denominations"):
			continue

		denominations = []
		for d in profile_doc.get("custom_denominations", []):
			denominations.append(
				{
					"denomination": d.denomination,
					"denomination_name": frappe.get_cached_value(
						"POS Denomination",
						d.denomination,
						"denomination_name",
					),
					"denomination_value": d.denomination_value,
					"currency": d.currency,
					"display_order": d.display_order,
				}
			)
		denominations.sort(key=lambda x: x.get("display_order") or 0)

		# Emit the policy even when `denominations` is empty. "Enabled but
		# unconfigured" is a misconfiguration the cashier should see, not a
		# reason to silently render the dialog as if denominations were off.
		# Collapsing the two states is what forced the client to guess.
		data["denomination_config"][profile.name] = {
			"enabled": True,
			"cash_mode": profile_doc.get("posa_cash_mode_of_payment") or "Cash",
			"denominations": denominations,
			"config_version": str(profile_doc.modified),
		}

	return data


@frappe.whitelist()
def create_opening_voucher(
	pos_profile: str,
	company: str,
	balance_details: str | list,
	denomination_details: str | list | None = None,
) -> dict:
	balance_details = _load(balance_details)

	# for_update serializes concurrent opens on this profile
	if frappe.db.get_value("POS Profile", pos_profile, "pospire_invoice_prefix", for_update=True):
		# The one open shift of a numbered till: a user who may not use it must not hold it.
		assert_can_use_profile(pos_profile)
		# for_update reads the latest committed row, so a shift opened while we waited is seen
		open_shift = frappe.db.get_value(
			"POS Opening Shift",
			{"pos_profile": pos_profile, "docstatus": 1, "status": "Open"},
			"name",
			for_update=True,
		)
		if open_shift:
			frappe.throw(
				_("POS Profile {0} already has an open shift ({1}).").format(pos_profile, open_shift)
			)

	new_pos_opening = frappe.get_doc(
		{
			"doctype": "POS Opening Shift",
			"period_start_date": frappe.utils.get_datetime(),
			"posting_date": frappe.utils.getdate(),
			"user": frappe.session.user,
			"pos_profile": pos_profile,
			"company": company,
			"docstatus": 1,
		}
	)
	new_pos_opening.set("balance_details", balance_details)
	if denomination_details:
		denomination_details = _load(denomination_details)
		new_pos_opening.set("denomination_details", denomination_details)
		_validate_denomination_total(new_pos_opening)

	# P-12 / Q-2: snapshot the POS Profile offline flags onto the opening
	# shift so submit-time handlers read them from the shift, never from the
	# live profile. See docs/offline/12-server-side-changes.md §3 and the
	# `snapshot_profile_flags_onto_opening_shift` helper.
	from pospire.pospire.api.offline import snapshot_profile_flags_onto_opening_shift

	snapshot_profile_flags_onto_opening_shift(new_pos_opening)

	new_pos_opening.insert(ignore_permissions=True)

	data = {}
	data["pos_opening_shift"] = new_pos_opening.as_dict()
	update_opening_shift_data(data, new_pos_opening.pos_profile)
	return data


def _validate_denomination_total(doc) -> None:
	"""Ensure denomination sum matches the configured cash row in balance_details."""
	cash_mode = frappe.get_cached_value("POS Profile", doc.pos_profile, "posa_cash_mode_of_payment") or "Cash"
	denom_total = sum(flt(d.amount) for d in doc.denomination_details)
	for row in doc.balance_details:
		if row.mode_of_payment == cash_mode:
			if flt(row.amount) != flt(denom_total):
				frappe.throw(
					_("Cash opening amount ({0}) does not match denomination total ({1})").format(
						row.amount, denom_total
					)
				)
			break


@frappe.whitelist()
def check_opening_shift(user: str):
	open_vouchers = frappe.db.get_all(
		"POS Opening Shift",
		filters={
			"user": user,
			"pos_closing_shift": ["is", "not set"],
			"docstatus": 1,
			"status": "Open",
		},
		fields=["name", "pos_profile"],
		order_by="period_start_date desc",
	)
	data = ""
	if len(open_vouchers) > 0:
		data = {}
		data["pos_opening_shift"] = frappe.get_doc("POS Opening Shift", open_vouchers[0]["name"])
		update_opening_shift_data(data, open_vouchers[0]["pos_profile"])
	return data


def update_opening_shift_data(data, pos_profile):
	data["pos_profile"] = frappe.get_doc("POS Profile", pos_profile)
	data["company"] = frappe.get_doc("Company", data["pos_profile"].company)
	allow_negative_stock = frappe.get_value("Stock Settings", None, "allow_negative_stock")
	data["stock_settings"] = {}
	data["stock_settings"].update({"allow_negative_stock": allow_negative_stock})


@frappe.whitelist()
def get_items(
	pos_profile: str | dict,
	price_list: str | None = None,
	item_group: str = "",
	search_value: str = "",
	customer: str | None = None,
) -> list:
	_pos_profile = _load(pos_profile)
	ttl = _pos_profile.get("posa_server_cache_duration")
	if ttl:
		# Shorter window than get_customer_names (n * 60): get_items embeds stock-dependent
		# quantities; see docs/api-caching-and-stale-data.md.
		ttl = int(ttl) * 30

	def _get_items(pos_profile, price_list, item_group, search_value, customer=None):
		pos_profile = _load(pos_profile)
		today = nowdate()
		data = dict()
		posa_display_items_in_stock = pos_profile.get("posa_display_items_in_stock")
		search_serial_no = pos_profile.get("posa_search_serial_no")
		search_batch_no = pos_profile.get("posa_search_batch_no")
		posa_show_template_items = pos_profile.get("posa_show_template_items")
		warehouse = pos_profile.get("warehouse")
		use_limit_search = pos_profile.get("pose_use_limit_search")
		search_limit = 0

		if not price_list:
			price_list = pos_profile.get("selling_price_list")

		limit = ""

		condition = ""
		condition += get_item_group_condition(pos_profile.get("name"))

		assortment = pos_profile.get("custom_assortment")

		if assortment:
			assortment_doc = frappe.get_doc("Assortment", assortment)
			if not assortment_doc.disabled:
				assortment_items = [d.item for d in assortment_doc.assortment_items]
				if not assortment_items:
					return []
				items_str = ", ".join([frappe.db.escape(i) for i in assortment_items])
				condition += f" AND name IN ({items_str})"  # nosemgrep: frappe-sql-format-injection -- items_str is built entirely from frappe.db.escape() values

		if use_limit_search:
			search_limit = pos_profile.get("posa_search_limit") or 500
			if search_value:
				data = search_serial_or_batch_or_barcode_number(search_value, search_serial_no)

			item_code = data.get("item_code") if data.get("item_code") else search_value
			serial_no = data.get("serial_no") if data.get("serial_no") else ""
			batch_no = data.get("batch_no") if data.get("batch_no") else ""
			barcode = data.get("barcode") if data.get("barcode") else ""

			condition += get_seearch_items_conditions(item_code, serial_no, batch_no, barcode)
			if item_group:
				condition += " AND item_group like {}".format(frappe.db.escape("%" + item_group + "%"))
			limit = f" LIMIT {search_limit}"

		if not posa_show_template_items:
			condition += " AND has_variants = 0"

		result = []

		items_data = frappe.db.sql(  # nosemgrep: frappe-sql-format-injection
			# conditions are built from frappe.db.escape() values, not raw user input
			"""
            SELECT
                name AS item_code,
                item_name,
                description,
                stock_uom,
                image,
                is_stock_item,
                has_variants,
                variant_of,
                item_group,
                idx as idx,
                has_batch_no,
                has_serial_no,
                max_discount,
                brand
            FROM
                `tabItem`
            WHERE
                disabled = 0
                    AND is_sales_item = 1
                    AND is_fixed_asset = 0
                    """
			+ condition
			+ """
            ORDER BY
                item_name asc
            """
			+ limit,
			as_dict=1,
		)

		if items_data:
			items = [d.item_code for d in items_data]
			bundle_map = get_bundle_items(items)
			item_prices_data = frappe.get_all(
				"Item Price",
				fields=["item_code", "price_list_rate", "currency", "uom"],
				filters=[
					["price_list", "=", price_list],
					["item_code", "in", items],
					["currency", "=", pos_profile.get("currency")],
					["selling", "=", 1],
					["valid_from", "<=", today],
					[IfNull(Field("customer"), ""), "in", ["", customer or ""]],
				],
				or_filters=[
					["valid_upto", ">=", today],
					["valid_upto", "is", "not set"],
				],
				order_by="valid_from ASC, valid_upto DESC",
			)

			item_prices = {}
			for d in item_prices_data:
				item_prices.setdefault(d.item_code, {})
				item_prices[d.item_code][d.get("uom") or "None"] = d

			# Per-item default tax template, forwarded for offline tax estimation
			# and item-level re-derivation on sync.
			# Item Tax rows span companies; only this profile's company's templates apply.
			company_templates = set(
				frappe.get_all(
					"Item Tax Template",
					filters={"company": pos_profile.get("company"), "disabled": 0},
					pluck="name",
				)
			)
			item_tax_map = {}
			for tax_row in frappe.get_all(
				"Item Tax",
				fields=["parent", "item_tax_template"],
				filters=[
					["parenttype", "=", "Item"],
					["parent", "in", items],
					[IfNull(Field("tax_category"), ""), "=", ""],
					[IfNull(Field("valid_from"), "1900-01-01"), "<=", today],
				],
				order_by="valid_from asc",
			):
				# ascending order -> latest valid row wins
				if tax_row.item_tax_template in company_templates:
					item_tax_map[tax_row.parent] = tax_row.item_tax_template

			# No item-level template for this company: fall back to the item group tree, as
			# ERPNext does on save, so the offline estimate charges what the synced invoice will.
			group_tax_map = {}

			def group_tax_template(item_group):
				if item_group not in group_tax_map:
					# An item with no tax rows makes ERPNext walk the group tree. Public on all of v16,
					# unlike _get_item_tax_template_from_item_group (16.18+).
					group_tax_map[item_group] = get_item_tax_template(
						{"company": pos_profile.get("company"), "posting_date": today},
						frappe._dict(taxes=[], item_group=item_group),
					)
				return group_tax_map[item_group]

			for item in items_data:
				item_code = item.item_code
				item_price = {}
				if item_prices.get(item_code):
					item_price = (
						item_prices.get(item_code).get(item.stock_uom)
						or item_prices.get(item_code).get("None")
						or {}
					)
				item_barcode = frappe.get_all(
					"Item Barcode",
					filters={"parent": item_code},
					fields=["barcode", "posa_uom"],
				)
				batch_no_data = []
				if search_batch_no:
					batch_list = get_batch_qty(warehouse=warehouse, item_code=item_code)
					if batch_list:
						for batch in batch_list:
							if batch.qty > 0 and batch.batch_no:
								batch_doc = frappe.get_cached_doc("Batch", batch.batch_no)
								if (
									str(batch_doc.expiry_date) > str(today)
									or batch_doc.expiry_date in ["", None]
								) and batch_doc.disabled == 0:
									batch_no_data.append(
										{
											"batch_no": batch.batch_no,
											"batch_qty": batch.qty,
											"expiry_date": batch_doc.expiry_date,
											"batch_price": batch_doc.posa_batch_price,
											"manufacturing_date": batch_doc.manufacturing_date,
										}
									)
				serial_no_data = []
				if item.has_serial_no and (search_serial_no or pos_profile.get("posa_auto_stock_reconcile")):
					serial_no_data = frappe.get_all(
						"Serial No",
						filters={
							"item_code": item_code,
							"status": "Active",
							"warehouse": warehouse,
						},
						fields=["name as serial_no"],
					)
				item_stock_qty = 0
				bundle_items = [dict(child) for child in bundle_map.get(item_code, [])]
				if pos_profile.get("posa_display_items_in_stock") or use_limit_search:
					if bundle_items:
						item_stock_qty = add_bundle_stock(bundle_items, pos_profile.get("warehouse"))
					else:
						item_stock_qty = get_stock_availability(item_code, pos_profile.get("warehouse"))
				attributes = ""
				if pos_profile.get("posa_show_template_items") and item.has_variants:
					attributes = get_item_attributes(item.item_code)
				item_attributes = ""
				if pos_profile.get("posa_show_template_items") and item.variant_of:
					item_attributes = frappe.get_all(
						"Item Variant Attribute",
						fields=["attribute", "attribute_value"],
						filters={"parent": item.item_code, "parentfield": "attributes"},
					)
				if posa_display_items_in_stock and (not item_stock_qty or item_stock_qty < 0):
					pass
				else:
					row = {}
					row.update(item)
					row.update(
						{
							"rate": item_price.get("price_list_rate") or 0,
							"currency": item_price.get("currency") or pos_profile.get("currency"),
							"item_barcode": item_barcode or [],
							"actual_qty": item_stock_qty or 0,
							"serial_no_data": serial_no_data or [],
							"batch_no_data": batch_no_data or [],
							"attributes": attributes or "",
							"item_attributes": item_attributes or "",
							"item_tax_template": item_tax_map.get(item_code)
							or group_tax_template(item.item_group),
							"is_bundle": 1 if bundle_items else 0,
							"bundle_items": bundle_items,
						}
					)
					result.append(row)
		return result

	# When "display items in stock" is on, row membership depends on live qty — never Redis-cache.
	stock_drives_list = bool(_pos_profile.get("posa_display_items_in_stock"))
	profile_name = _pos_profile.get("name") if isinstance(_pos_profile, dict) else None

	if _pos_profile.get("posa_use_server_cache") and not stock_drives_list:
		if not profile_name:
			return _get_items(pos_profile, price_list, item_group, search_value, customer)

		# Fetched here, not at the top of get_items, so the DB round-trip is skipped
		# entirely when caching is disabled or the stock-display bypass is active.
		profile_modified = frappe.db.get_value("POS Profile", profile_name, "modified")
		cache_key = _make_pos_cache_key(
			f"{ITEMS_KEY_PREFIX}{profile_name}",
			price_list,
			item_group,
			search_value,
			customer,
			profile_modified,
		)
		cached_items = frappe.cache.get_value(cache_key, expires=True)
		if cached_items is not None:
			return cached_items

		full_profile = frappe.get_cached_doc("POS Profile", profile_name).as_dict()
		items = _get_items(full_profile, price_list, item_group, search_value, customer)
		frappe.cache.set_value(cache_key, items, expires_in_sec=ttl or 1800)
		return items

	return _get_items(pos_profile, price_list, item_group, search_value, customer)


@frappe.whitelist()
def get_offline_tax_config(pos_profile: str | dict) -> dict:
	"""Tax config snapshot the client caches for offline tax estimation.

	Returns the POS Profile's invoice-level tax rows plus a map of Item Tax
	Templates for per-item overrides.
	"""
	# Unlike the other pos_profile APIs, this one takes a bare POS Profile *name*,
	# which is not JSON -- feeding it to _load() unconditionally raises and 500s.
	# Only decode when the string actually looks like JSON.
	if isinstance(pos_profile, str) and pos_profile.startswith(("{", '"')):
		pos_profile = _load(pos_profile)
	profile_name = pos_profile.get("name") if isinstance(pos_profile, dict) else pos_profile

	sales_taxes = []
	template_name = (
		frappe.get_cached_value("POS Profile", profile_name, "taxes_and_charges") if profile_name else None
	)
	if template_name:
		template = frappe.get_cached_doc("Sales Taxes and Charges Template", template_name)
		for row in template.taxes:
			sales_taxes.append(
				{
					"account_head": row.account_head,
					"charge_type": row.charge_type,
					"rate": flt(row.rate),
					"description": row.description or row.account_head,
				}
			)

	item_tax_templates: dict[str, list] = {}
	for detail in frappe.get_all(
		"Item Tax Template Detail",
		fields=["parent", "tax_type", "tax_rate"],
	):
		item_tax_templates.setdefault(detail.parent, []).append(
			{"account_head": detail.tax_type, "rate": flt(detail.tax_rate)}
		)

	return {
		"sales_taxes_and_charges": sales_taxes,
		"item_tax_templates": item_tax_templates,
		# Whether ERPNext itself adds a tax row for every account head in an
		# item's tax template (add_taxes_from_tax_template in
		# erpnext/controllers/accounts_controller.py). Off by default, in which
		# case an item tax template only overrides the rate of a head the
		# invoice already charges. The offline estimate has to follow the same
		# setting or its tax lines cannot match the synced invoice's.
		"add_taxes_from_item_tax_template": cint(
			frappe.db.get_single_value("Accounts Settings", "add_taxes_from_item_tax_template")
		),
	}


def get_item_group_condition(pos_profile):
	"""SQL fragment limiting items to the profile's item groups.

	ERPNext 16.31+ returns plain names from get_item_groups. Earlier 16.x
	returned names already wrapped by frappe.db.escape. Quote exactly once.
	"""
	item_groups = [_plain_item_group(name) for name in get_item_groups(pos_profile)]
	if not item_groups:
		return " and 1=1"

	escaped = ", ".join(frappe.db.escape(name) for name in item_groups)
	return f" and item_group in ({escaped})"


def _plain_item_group(name):
	name = str(name)
	if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
		return name[1:-1].replace("''", "'").replace("\\'", "'").replace("%%", "%")
	return name


def get_root_of(doctype):
	"""Get root element of a DocType with a tree structure"""
	# Validate doctype exists to prevent SQL injection via table name
	if not frappe.db.exists("DocType", doctype):
		frappe.throw(_("Invalid DocType: {0}").format(doctype))

	result = frappe.db.sql(  # nosemgrep: frappe-sql-format-injection
		# table name interpolation cannot use parameterized queries;
		# doctype is validated above against the DocType table
		"""select t1.name from `tab{doctype}` t1 where
		(select count(*) from `tab{doctype}` t2 where
			t2.lft < t1.lft and t2.rgt > t1.rgt) = 0
		and t1.rgt > t1.lft""".format(doctype=doctype)  # noqa: UP032
	)
	return result[0][0] if result else None


@frappe.whitelist()
def get_items_groups() -> list:
	return frappe.db.sql(
		"""
        select name
        from `tabItem Group`
        where is_group = 0
        order by name
        LIMIT 0, 200 """,
		as_dict=1,
	)


def get_customer_groups(pos_profile):
	customer_groups = []
	if pos_profile.get("customer_groups"):
		# Get items based on the item groups defined in the POS profile
		for data in pos_profile.get("customer_groups"):
			customer_groups.extend(
				[
					f"{frappe.db.escape(d.get('name'))}"
					for d in get_child_nodes("Customer Group", data.get("customer_group"))
				]
			)

	return list(set(customer_groups))


def get_child_nodes(group_type, root):
	if not frappe.db.exists("DocType", group_type):
		frappe.throw(_("Invalid DocType: {0}").format(group_type))

	lft, rgt = frappe.db.get_value(group_type, root, ["lft", "rgt"])
	return frappe.db.sql(  # nosemgrep: frappe-sql-format-injection
		# table name interpolation cannot use %s; group_type is validated above
		""" Select name, lft, rgt from `tab{group_type}` where
			lft >= %s and rgt <= %s order by lft""".format(group_type=group_type),  # noqa: UP032
		(lft, rgt),
		as_dict=1,
	)


def get_customer_group_condition(pos_profile):
	cond = "disabled = 0"
	customer_groups = get_customer_groups(pos_profile)
	if customer_groups:
		cond += " and customer_group in (%s)" % (", ".join(["%s"] * len(customer_groups)))  # noqa: UP031

	return cond % tuple(customer_groups)


@frappe.whitelist()
def get_customer_names(pos_profile: str | dict) -> list:
	_pos_profile = _load(pos_profile)
	ttl = _pos_profile.get("posa_server_cache_duration")
	if ttl:
		# n * 60 seconds matches custom field “n minutes” on POS Profile.
		ttl = int(ttl) * 60

	def _get_customer_names(pos_profile):
		pos_profile = _load(pos_profile)
		condition = ""
		condition += get_customer_group_condition(pos_profile)
		customers = frappe.db.sql(  # nosemgrep: frappe-sql-format-injection
			# conditions are built from frappe.db.escape() values, not raw user input
			"""
            SELECT name, mobile_no, email_id, tax_id, customer_name, primary_address
            FROM `tabCustomer`
            WHERE """
			+ condition
			+ """
            ORDER by name
            """,
			as_dict=1,
		)
		return customers

	if _pos_profile.get("posa_use_server_cache"):
		profile_name = _pos_profile.get("name") if isinstance(_pos_profile, dict) else None
		if not profile_name:
			return _get_customer_names(pos_profile)

		profile_modified = frappe.db.get_value("POS Profile", profile_name, "modified")
		cache_key = _make_pos_cache_key(f"{CUSTOMERS_KEY_PREFIX}{profile_name}", profile_modified)
		cached_customers = frappe.cache.get_value(cache_key, expires=True)
		if cached_customers is not None:
			return cached_customers

		full_profile = frappe.get_cached_doc("POS Profile", profile_name).as_dict()
		customers = _get_customer_names(full_profile)
		frappe.cache.set_value(cache_key, customers, expires_in_sec=ttl or 1800)
		return customers
	else:
		return _get_customer_names(pos_profile)


@frappe.whitelist()
def get_sales_person_names() -> list:
	sales_persons = frappe.get_list(
		"Sales Person",
		filters={"enabled": 1},
		fields=["name", "sales_person_name"],
		limit_page_length=100000,
	)
	return sales_persons


def add_taxes_from_tax_template(item, parent_doc):
	_set_company_item_tax_template(item, parent_doc)
	accounts_settings = frappe.get_cached_doc("Accounts Settings")
	add_taxes_from_item_tax_template = accounts_settings.add_taxes_from_item_tax_template
	if item.get("item_tax_template") and add_taxes_from_item_tax_template:
		item_tax_template = item.get("item_tax_template")
		taxes_template_details = frappe.get_all(
			"Item Tax Template Detail",
			filters={"parent": item_tax_template},
			fields=["tax_type"],
		)

		for tax_detail in taxes_template_details:
			tax_type = tax_detail.get("tax_type")

			found = any(tax.account_head == tax_type for tax in parent_doc.taxes)
			if not found:
				tax_row = parent_doc.append("taxes", {})
				tax_row.update(
					{
						"description": str(tax_type).split(" - ")[0],
						"charge_type": "On Net Total",
						"account_head": tax_type,
					}
				)

				if parent_doc.doctype == "Purchase Order":
					tax_row.update({"category": "Total", "add_deduct_tax": "Add"})
				tax_row.db_insert()


def _set_company_item_tax_template(item, parent_doc):
	"""Replace an item tax template from another company with the one ERPNext picks for this company.

	Item and Item Group tax tables hold templates for every company. One from another company
	adds that company's tax account to the invoice and fails the account-company validation.
	"""
	# Returns keep the sale's template, same as ERPNext's validate_item_tax_template.
	if not item.get("item_code") or (parent_doc.get("is_return") and parent_doc.get("return_against")):
		return
	template = item.get("item_tax_template")
	if template and frappe.get_cached_value("Item Tax Template", template, "company") == parent_doc.company:
		return
	item.item_tax_template = get_item_tax_template(
		{
			"item_code": item.item_code,
			"company": parent_doc.company,
			"tax_category": parent_doc.get("tax_category"),
			"posting_date": parent_doc.get("posting_date"),
			"base_net_rate": item.get("base_net_rate"),
		}
	)


def _expand_offline_taxes(invoice_doc):
	"""Re-derive the tax table for an offline-origin invoice.

	Offline invoices reach submit_invoice with empty `taxes` (the live-only
	update_invoice tax step was skipped), so without this they book zero tax.
	Re-expand from the same sources the online flow uses. No-op when taxes are
	already present (online) or no tax source is configured.
	"""
	if invoice_doc.get("taxes"):
		return
	template = None
	if invoice_doc.get("pos_profile"):
		template = frappe.get_cached_value("POS Profile", invoice_doc.pos_profile, "taxes_and_charges")
	if template:
		invoice_doc.taxes_and_charges = template
		invoice_doc.set_taxes()
	for item in invoice_doc.items:
		add_taxes_from_tax_template(item, invoice_doc)
	# Inclusive: flag rows so tax is extracted from the price, not added on top.
	if invoice_doc.get("inclusive_tax"):
		for tax in invoice_doc.get("taxes") or []:
			tax.included_in_rate = 1
			tax.included_in_print_rate = 1


def _preserve_offline_generated_tax_rows(invoice_doc, invoice):
	"""Keep ERPNext-generated tax rows from being cleared by offline payloads."""
	if not invoice_doc.get("pos_offline_id") or not isinstance(invoice, dict):
		return

	for fieldname in ("taxes", "item_wise_tax_details"):
		if fieldname in invoice and not invoice.get(fieldname):
			invoice.pop(fieldname, None)


@frappe.whitelist()
def update_invoice_from_order(data: str | dict):
	data = _load(data)
	invoice_doc = frappe.get_doc("Sales Invoice", data.get("name"))
	invoice_doc.update(data)
	invoice_doc.save()
	return invoice_doc


@frappe.whitelist()
def update_invoice(data: str | dict):
	data = _load(data)
	incoming_customer = data.get("customer")
	if data.get("name"):
		invoice_doc = frappe.get_doc("Sales Invoice", data.get("name"))
		data.pop("customer", None)
		data.pop("customer_name", None)
		data.pop("title", None)
		invoice_doc.update(data)

		# Set customer on draft invoices after update() to avoid overwrite
		if invoice_doc.docstatus == 0 and incoming_customer:
			if not frappe.db.exists("Customer", incoming_customer):
				frappe.throw(_("Invalid customer: {0}").format(incoming_customer))

			invoice_doc.customer = incoming_customer
			invoice_doc.customer_name = frappe.get_cached_value(
				"Customer", incoming_customer, "customer_name"
			)
			invoice_doc.title = invoice_doc.customer_name
	else:
		if data.get("pospire_terminal_number"):
			release_stale_draft(data["pospire_terminal_number"], data.get("pos_profile"))
		invoice_doc = frappe.get_doc(data)

	deleted_items = data.get("custom_deleted_pos_items", [])
	# clear old rows to avoid duplicates
	invoice_doc.set("custom_deleted_pos_items", [])

	for d in deleted_items:
		invoice_doc.append(
			"custom_deleted_pos_items",
			{
				"item_code": d.get("item_code"),
				"item_name": d.get("item_name"),
				"qty": d.get("qty"),
				"rate": d.get("rate"),
				"amount": d.get("amount"),
			},
		)
	invoice_doc.set_missing_values()
	invoice_doc.flags.ignore_permissions = True
	frappe.flags.ignore_account_permission = True

	# Map custom accounting dimensions and custom fields from POS Profile to Sales Invoice
	if invoice_doc.pos_profile and invoice_doc.is_pos:
		# Get meta objects once (cached by Frappe, but explicit for clarity)
		pos_profile_meta = frappe.get_meta("POS Profile")
		sales_invoice_meta = frappe.get_meta("Sales Invoice")

		accounting_dimensions_fields = []
		accounting_dimensions = []
		all_fields_to_fetch = []

		# Step 1: Handle accounting dimensions (custom + standard)
		try:
			# ERPNext v16's get_accounting_dimensions() already filters disabled
			# dimensions and no longer accepts a `filters` kwarg.
			accounting_dimensions = get_accounting_dimensions(as_list=False)
			accounting_dimensions_fields = [d.fieldname for d in accounting_dimensions]

			# Include standard dimensions
			standard_dimensions = ["cost_center", "project"]
			all_dimension_fields = accounting_dimensions_fields + standard_dimensions
			all_fields_to_fetch.extend(all_dimension_fields)
		except Exception as e:
			frappe.log_error(
				message=f"Error getting accounting dimensions: {e!s}", title="Accounting Dimensions Error"
			)
			# Fallback to standard dimensions only
			accounting_dimensions = []
			accounting_dimensions_fields = []
			all_dimension_fields = ["cost_center", "project"]
			all_fields_to_fetch.extend(all_dimension_fields)

		# Step 2: Prepare custom fields to fetch (excluding accounting dimensions and standard fields)
		custom_fields_to_copy = set()
		try:
			# Exclude layout/non-data fieldtypes (these don't have values to copy)
			excluded_fieldtypes = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Table"}

			# Exclude fields already handled by set_pos_fields() or system fields
			# These are set by ERPNext's set_pos_fields() method called earlier via set_missing_values()
			fields_handled_by_set_pos_fields = {
				"currency",
				"letter_head",
				"tc_name",
				"company",
				"select_print_heading",
				"write_off_account",
				"taxes_and_charges",
				"write_off_cost_center",
				"apply_discount_on",
				"cost_center",
				"tax_category",
				"ignore_pricing_rule",
				"company_address",
				"account_for_change_amount",
			}
			# System/metadata fields that shouldn't be copied
			system_fields = {
				"name",
				"owner",
				"creation",
				"modified",
				"modified_by",
				"docstatus",
				"company",
				"customer",
				"is_pos",
				"pos_profile",
			}
			excluded_fields = fields_handled_by_set_pos_fields | system_fields

			# Get field sets for both doctypes (only data fields, not read-only)
			pos_profile_fields = {
				f.fieldname
				for f in pos_profile_meta.fields
				if f.fieldtype not in excluded_fieldtypes and not f.read_only
			}
			sales_invoice_fields = {
				f.fieldname
				for f in sales_invoice_meta.fields
				if f.fieldtype not in excluded_fieldtypes and not f.read_only
			}

			# Find common fields and exclude already handled ones
			accounting_dimension_fields_set = set(accounting_dimensions_fields) | {"cost_center", "project"}
			custom_fields_to_copy = (
				(pos_profile_fields & sales_invoice_fields)
				- excluded_fields
				- accounting_dimension_fields_set
			)

			if custom_fields_to_copy:
				all_fields_to_fetch.extend(custom_fields_to_copy)
		except Exception as e:
			frappe.log_error(
				message=f"Error preparing custom fields: {e!s}", title="Custom Fields Preparation Error"
			)

		# Step 3: Fetch all field values from POS Profile in a single query
		if all_fields_to_fetch:
			try:
				pos_profile_values = frappe.db.get_value(
					"POS Profile",
					invoice_doc.pos_profile,
					list(set(all_fields_to_fetch)),  # Remove duplicates
					as_dict=1,
				)

				if pos_profile_values:
					# Direct mapping: Copy accounting dimensions and custom fields from POS Profile
					# This includes profit_center and any other accounting dimension/custom fields
					# Build set of fields we want to copy (accounting dimensions + custom fields)
					fields_to_copy = (
						set(accounting_dimensions_fields) | {"cost_center", "project"} | custom_fields_to_copy
					)

					for fieldname in fields_to_copy:
						# Skip if already set on invoice (preserve user-entered values)
						if invoice_doc.get(fieldname):
							continue

						# Verify field exists on Sales Invoice before setting
						if not sales_invoice_meta.has_field(fieldname):
							continue

						value = pos_profile_values.get(fieldname)
						# Set the value if it exists and is not empty
						if value is not None and value != "":
							invoice_doc.set(fieldname, value)
			except Exception as e:
				frappe.log_error(
					message=f"Error mapping fields from POS Profile to Sales Invoice: {e!s}",
					title="POS Profile Field Mapping Error",
				)

	if invoice_doc.is_return and invoice_doc.return_against:
		ref_doc = frappe.get_cached_doc(invoice_doc.doctype, invoice_doc.return_against)
		invoice_doc.update_stock = ref_doc.update_stock
		if len(invoice_doc.payments) == 0:
			invoice_doc.payments = ref_doc.payments
		invoice_doc.paid_amount = invoice_doc.rounded_total or invoice_doc.grand_total or invoice_doc.total
		for payment in invoice_doc.payments:
			if payment.default:
				payment.amount = invoice_doc.paid_amount
	elif invoice_doc.is_pos and invoice_doc.pos_profile:
		invoice_doc.update_stock = (
			frappe.get_cached_value("POS Profile", invoice_doc.pos_profile, "update_stock") or 0
		)
	allow_zero_rated_items = frappe.get_cached_value(
		"POS Profile", invoice_doc.pos_profile, "posa_allow_zero_rated_items"
	)
	for item in invoice_doc.items:
		if not item.rate or item.rate == 0:
			# Allow zero rate for promotional offer items (giveaway items)
			# or if explicitly marked as free item, or if zero rated items are allowed
			is_promotional_item = (
				getattr(item, "posa_is_offer", 0) == 1 or getattr(item, "is_free_item", 0) == 1
			)
			if is_promotional_item or allow_zero_rated_items:
				item.price_list_rate = 0.00
				item.is_free_item = 1
			else:
				frappe.throw(_("Rate cannot be zero for item {0}").format(item.item_code))
		else:
			item.is_free_item = 0
		add_taxes_from_tax_template(item, invoice_doc)

	if invoice_doc.is_return and invoice_doc.return_against:
		set_return_additional_discount(invoice_doc)

	if invoice_doc.get("inclusive_tax"):
		invoice_doc.ignore_pricing_rule = 1
		# A return keeps the discount base of the sale it reverses, set just above.
		# Its discount is a percentage read against that base, so switching bases
		# here would resize it -- and submit_invoice has no matching override, so
		# the draft the cashier paid against would disagree with what is booked.
		if not invoice_doc.is_return:
			invoice_doc.apply_discount_on = "Grand Total"

		if invoice_doc.get("taxes"):
			for tax in invoice_doc.taxes:
				tax.included_in_rate = 1
				tax.included_in_print_rate = 1

		if data.get("grand_total"):
			invoice_doc.grand_total = data["grand_total"]
			invoice_doc.rounded_total = data["grand_total"]
			invoice_doc.base_grand_total = data["grand_total"]
			invoice_doc.base_rounded_total = data["grand_total"]

		# Always recalculate after delivery/tax changes; the frontend does not
		# guarantee a grand_total payload on every draft update.
		invoice_doc.run_method("calculate_taxes_and_totals")

		if data.get("paid_amount"):
			invoice_doc.paid_amount = data["paid_amount"]
			invoice_doc.change_amount = 0
			invoice_doc.base_change_amount = 0
	else:
		invoice_doc.run_method("calculate_taxes_and_totals")

	today_date = getdate()
	if invoice_doc.get("posting_date") and getdate(invoice_doc.posting_date) != today_date:
		invoice_doc.set_posting_time = 1

	if invoice_doc.is_return:
		# set_missing_values() above already copied the POS Profile's print
		# heading onto this draft (ERPNext's normal behaviour), so a return
		# would otherwise carry the same heading as a sale for as long as
		# it stays a draft — including if someone opens/prints it from the
		# desk before the cashier ever submits. Stamped here (not only at
		# submit_invoice) so it's correct at every save, not just the last
		# one. POS XML receipt templates don't need this — they decide the
		# header themselves from doc.is_return — this is for Desk prints
		# and emailed PDFs, which do read select_print_heading.
		credit_note_heading = frappe.get_cached_value("Print Heading", _("Credit Note"))
		if credit_note_heading:
			invoice_doc.select_print_heading = credit_note_heading

	ensure_typed_batches_exist_for_invoice(invoice_doc)
	invoice_doc.save()
	return invoice_doc


@frappe.whitelist()
def submit_invoice(invoice: str | dict, data: str | dict, offline_id: str | None = None) -> dict:
	# C1 — cross-path idempotency. Frontend's `call()` wrapper stamps an
	# `offline_id` UUID on EVERY offline-capable write before sending live.
	# If the live POST commits server-side but the cashier's network drops
	# before the response arrives, `call()` enqueues a retry under the same
	# offline_id. Without this guard, the retry would insert a SECOND doc,
	# duplicating the receipt. Mirroring the offline endpoint's idempotency
	# check here closes that race.
	if offline_id:
		from pospire.pospire.api.offline import _existing_by_offline_id

		existing = _existing_by_offline_id("Sales Invoice", offline_id)
		if existing:
			doc = frappe.get_doc("Sales Invoice", existing)
			if cint(doc.docstatus) == 1:
				return {
					"name": doc.name,
					"status": doc.docstatus,
					"was_already_submitted": True,
				}
			# docstatus=0 / draft from a prior partial submit — fall through
			# and re-run the posapp logic against this existing doc instead
			# of the one named in `invoice`. The idempotent draft case is
			# rare (live partial replays) but symmetric with offline.py's
			# resume-from-draft branch.
			invoice = _load(invoice) if isinstance(invoice, str | dict) else invoice
			if isinstance(invoice, dict):
				invoice["name"] = doc.name

	data = _load(data)
	invoice = _load(invoice)
	invoice_doc = frappe.get_doc("Sales Invoice", invoice.get("name"))
	# Stamp the offline_id onto the doc so the offline replay endpoint's
	# `_existing_by_offline_id` lookup finds this row on a network-error
	# retry. Live writes that didn't get an offline_id (legacy callers) are
	# unaffected.
	if offline_id and not invoice_doc.get("pos_offline_id"):
		invoice_doc.pos_offline_id = offline_id
	_preserve_offline_generated_tax_rows(invoice_doc, invoice)
	# Print-only fields Invoice.vue stamps onto the payload so an offline
	# reprint can match what was actually charged (see buildPrintContext /
	# get_invoice_doc) — not real Sales Invoice fields, so they're popped
	# here rather than reaching update()/db_insert(). Both the live and
	# offline submit paths converge on this function (offline.py delegates
	# to it), so stripping here covers both.
	invoice.pop("pospire_print_tax_snapshot", None)
	invoice.pop("currency_precision", None)
	invoice_doc.update(invoice)
	# Belt-and-braces floor on item rate. The client clamps before sending
	# (see Invoice.vue::clamp_item_rate), but a stale tab, replayed offline
	# row, or third-party caller could still hand us a row where a stacked
	# offer's discount drove `rate` below 0. ERPNext's `validate_qty` (in
	# erpnext/controllers/status_updater.py) refuses to submit such a doc
	# unless `Selling Settings.allow_negative_rates_for_items` is on. The
	# Pospire policy is "an offer can take a line down to free, never below"
	# — so we clamp here rather than flip a global flag that would let any
	# line go negative without further guardrails.
	for item in invoice_doc.items:
		if flt(item.discount_percentage) > 100:
			item.discount_percentage = 100
		price_list_rate = flt(item.price_list_rate)
		if price_list_rate > 0 and flt(item.discount_amount) > price_list_rate:
			item.discount_amount = price_list_rate
		if flt(item.rate) < 0:
			item.rate = 0
			# Recompute amount so rounded totals stay coherent — leaving
			# the old (negative) amount would skew grand_total downstream.
			item.amount = flt(item.qty) * flt(item.rate)
	_validate_combo_lines(invoice_doc)
	_validate_whole_pack_returns(invoice_doc)
	if invoice.get("posa_delivery_date"):
		invoice_doc.update_stock = 0
	else:
		_validate_pack_stock_update(invoice_doc)
	mop_cash_list = [
		i.mode_of_payment
		for i in invoice_doc.payments
		if "cash" in i.mode_of_payment.lower() and i.type == "Cash"
	]
	if len(mop_cash_list) > 0:
		cash_account = get_bank_cash_account(mop_cash_list[0], invoice_doc.company)
	else:
		cash_account = {"account": frappe.get_value("Company", invoice_doc.company, "default_cash_account")}

	is_cashback = data.get("is_cashback")
	if isinstance(is_cashback, str):
		is_cashback = is_cashback.lower() == "true"

	if invoice_doc.is_return and invoice_doc.return_against:
		# `invoice_doc.update(invoice)` above re-applied the client payload, so
		# size the discount again before the doc is submitted.
		set_return_additional_discount(invoice_doc)
		invoice_doc.update_outstanding_for_self = 0 if is_cashback else 1

		# Only add payments for cashback (immediate refund)
		# For store credit, leave payments empty so outstanding_amount stays negative
		if not is_cashback:
			invoice_doc.payments = []
			invoice_doc.paid_amount = 0

	if data.get("credit_change") and is_cashback:
		advance_payment_entry = frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"mode_of_payment": "Cash",
				"paid_to": cash_account["account"],
				"payment_type": "Receive",
				"party_type": "Customer",
				"party": invoice_doc.get("customer"),
				"paid_amount": flt(data.get("credit_change")),
				"received_amount": flt(data.get("credit_change")),
				"company": invoice_doc.get("company"),
			}
		)
		advance_payment_entry.flags.ignore_permissions = True
		frappe.flags.ignore_account_permission = True
		advance_payment_entry.save()
		advance_payment_entry.submit()

	total_cash = 0
	is_payment_entry = 0
	if data.get("redeemed_customer_credit"):
		total_cash = invoice_doc.total - float(data.get("redeemed_customer_credit"))
		for row in data.get("customer_credit_dict"):
			if row["type"] == "Advance" and row["credit_to_redeem"]:
				advance = frappe.get_doc("Payment Entry", row["credit_origin"])
				advance_payment = {
					"reference_type": "Payment Entry",
					"reference_name": advance.name,
					"remarks": advance.remarks,
					"advance_amount": advance.unallocated_amount,
					"allocated_amount": row["credit_to_redeem"],
				}
				invoice_doc.append("advances", advance_payment)
				invoice_doc.is_pos = 0
				is_payment_entry = 1

	# Re-expand taxes for offline-origin invoices (no-op online).
	_expand_offline_taxes(invoice_doc)

	set_batch_nos_for_bundels(invoice_doc, "warehouse", throw=True)

	invoice_doc.flags.ignore_permissions = True
	frappe.flags.ignore_account_permission = True
	invoice_doc.posa_is_printed = 1
	ensure_typed_batches_exist_for_invoice(invoice_doc)
	invoice_doc.save()

	if data.get("due_date"):
		frappe.db.set_value(
			"Sales Invoice",
			invoice_doc.name,
			"due_date",
			data.get("due_date"),
			update_modified=False,
		)

	if frappe.get_value("POS Profile", invoice_doc.pos_profile, "posa_allow_submissions_in_background_job"):
		invoices_list = frappe.get_all(
			"Sales Invoice",
			filters={
				"posa_pos_opening_shift": invoice_doc.posa_pos_opening_shift,
				"docstatus": 0,
				"posa_is_printed": 1,
			},
		)
		for invoice in invoices_list:
			enqueue(
				method=submit_in_background_job,
				queue="short",
				timeout=1000,
				is_async=True,
				kwargs={
					"invoice": invoice.name,
					"data": data,
					"is_payment_entry": is_payment_entry,
					"total_cash": total_cash,
					"cash_account": cash_account,
					"payments": invoice_doc.payments,
				},
			)
	else:
		try:
			submit_sales_invoice(invoice_doc)
		except NegativeStockError as e:
			frappe.throw(str(e), title=_("Insufficient Stock"))
		if invoice_doc.is_return and invoice_doc.return_against and not is_cashback:
			original_invoice = frappe.get_doc("Sales Invoice", invoice_doc.return_against)
			custom_delivery_charge = flt(original_invoice.get("custom_delivery_charge_rate") or 0)
			return_grand_total = flt(invoice_doc.grand_total) - custom_delivery_charge
			original_grand_total = flt(original_invoice.grand_total)
			new_outstanding = -(return_grand_total + original_grand_total)
			original_invoice.db_set("outstanding_amount", new_outstanding)
			original_invoice.set_status()

		redeeming_customer_credit(
			invoice_doc, data, is_payment_entry, total_cash, cash_account, invoice_doc.payments
		)

	return {
		"name": invoice_doc.name,
		"status": invoice_doc.docstatus,
		"return_against": invoice_doc.return_against,
		"update_outstanding_for_self": invoice_doc.update_outstanding_for_self,
	}


def set_batch_nos_for_bundels(doc, warehouse_field, throw=False):
	"""Automatically select `batch_no` for outgoing items in item table"""
	for d in doc.packed_items:
		qty = d.get("stock_qty") or d.get("transfer_qty") or d.get("qty") or 0
		has_batch_no = frappe.db.get_value("Item", d.item_code, "has_batch_no")
		warehouse = d.get(warehouse_field, None)
		if has_batch_no and warehouse and qty > 0:
			if not d.batch_no:
				d.batch_no = get_batch_no(d.item_code, warehouse, qty, throw, d.serial_no)
			else:
				batch_qty = get_batch_qty(batch_no=d.batch_no, warehouse=warehouse)
				if flt(batch_qty, d.precision("qty")) < flt(qty, d.precision("qty")):
					frappe.throw(
						_(
							"Row #{0}: The batch {1} has only {2} qty. Please select another batch which has {3} qty available or split the row into multiple rows, to deliver/issue from multiple batches"
						).format(d.idx, d.batch_no, batch_qty, qty)
					)


def redeeming_customer_credit(invoice_doc, data, is_payment_entry, total_cash, cash_account, payments):
	# redeeming customer credit with journal voucher
	today = nowdate()
	if data.get("redeemed_customer_credit"):
		cost_center = frappe.get_value("POS Profile", invoice_doc.pos_profile, "cost_center")
		if not cost_center:
			cost_center = frappe.get_value("Company", invoice_doc.company, "cost_center")
		if not cost_center:
			frappe.throw(_("Cost Center is not set in pos profile {}").format(invoice_doc.pos_profile))
		# snapshot already-booked entries so a retry skips them without collapsing equal rows
		booked_journal_entries = _booked_customer_credit_journal_counter(invoice_doc)
		for row in data.get("customer_credit_dict"):
			if row["type"] == "Invoice" and row["credit_to_redeem"]:
				journal_key = (row.get("credit_origin"), flt(row.get("credit_to_redeem")))
				if booked_journal_entries.get(journal_key, 0) > 0:
					booked_journal_entries[journal_key] -= 1
					continue
				outstanding_invoice = frappe.get_doc("Sales Invoice", row["credit_origin"])

				jv_doc = frappe.get_doc(
					{
						"doctype": "Journal Entry",
						"voucher_type": "Journal Entry",
						"posting_date": today,
						"company": invoice_doc.company,
					}
				)

				jv_debit_entry = {
					"account": outstanding_invoice.debit_to,
					"party_type": "Customer",
					"party": invoice_doc.customer,
					"reference_type": "Sales Invoice",
					"reference_name": outstanding_invoice.name,
					"debit_in_account_currency": row["credit_to_redeem"],
					"cost_center": cost_center,
				}

				jv_credit_entry = {
					"account": invoice_doc.debit_to,
					"party_type": "Customer",
					"party": invoice_doc.customer,
					"reference_type": "Sales Invoice",
					"reference_name": invoice_doc.name,
					"credit_in_account_currency": row["credit_to_redeem"],
					"cost_center": cost_center,
				}

				jv_doc.append("accounts", jv_debit_entry)
				jv_doc.append("accounts", jv_credit_entry)

				jv_doc.flags.ignore_permissions = True
				frappe.flags.ignore_account_permission = True
				jv_doc.set_missing_values()
				jv_doc.save()
				jv_doc.submit()

	if is_payment_entry and total_cash > 0:
		# snapshot already-booked entries so a retry skips them without collapsing equal rows
		booked_payment_entries = _booked_customer_credit_payment_counter(invoice_doc)
		for payment in payments or []:
			if not flt(payment.get("amount")):
				continue
			payment_key = (
				payment.get("account"),
				payment.get("mode_of_payment"),
				flt(payment.get("amount")),
			)
			if booked_payment_entries.get(payment_key, 0) > 0:
				booked_payment_entries[payment_key] -= 1
				continue
			payment_entry_doc = frappe.get_doc(
				{
					"doctype": "Payment Entry",
					"posting_date": today,
					"payment_type": "Receive",
					"party_type": "Customer",
					"party": invoice_doc.customer,
					"paid_amount": payment.get("amount"),
					"received_amount": payment.get("amount"),
					"paid_from": invoice_doc.debit_to,
					"paid_to": payment.get("account"),
					"company": invoice_doc.company,
					"mode_of_payment": payment.get("mode_of_payment"),
					"reference_no": invoice_doc.posa_pos_opening_shift,
					"reference_date": today,
				}
			)

			payment_reference = {
				"allocated_amount": payment.get("amount"),
				"due_date": data.get("due_date"),
				"reference_doctype": "Sales Invoice",
				"reference_name": invoice_doc.name,
			}

			payment_entry_doc.append("references", payment_reference)
			payment_entry_doc.flags.ignore_permissions = True
			frappe.flags.ignore_account_permission = True
			payment_entry_doc.save()
			payment_entry_doc.submit()


def _booked_customer_credit_journal_counter(invoice_doc) -> Counter:
	"""Count redemption journal entries already booked for this invoice, by (origin, amount)."""
	credit_lines = frappe.get_all(
		"Journal Entry Account",
		filters={
			"reference_type": "Sales Invoice",
			"reference_name": invoice_doc.name,
			"party_type": "Customer",
			"party": invoice_doc.customer,
			"docstatus": 1,
		},
		fields=["parent", "credit_in_account_currency"],
	)
	if not credit_lines:
		return Counter()

	parent_amounts = {row.parent: flt(row.credit_in_account_currency) for row in credit_lines}
	debit_lines = frappe.get_all(
		"Journal Entry Account",
		filters={
			"parent": ["in", list(parent_amounts)],
			"reference_type": "Sales Invoice",
			"party_type": "Customer",
			"party": invoice_doc.customer,
			"docstatus": 1,
		},
		fields=["parent", "reference_name", "debit_in_account_currency"],
	)

	counter = Counter()
	for row in debit_lines:
		amount = parent_amounts.get(row.parent)
		if amount is not None and flt(row.debit_in_account_currency) == amount:
			counter[(row.reference_name, amount)] += 1
	return counter


def _booked_customer_credit_payment_counter(invoice_doc) -> Counter:
	"""Count payment entries already booked for this invoice, by (account, mode, paid_amount)."""
	references = frappe.get_all(
		"Payment Entry Reference",
		filters={
			"reference_doctype": "Sales Invoice",
			"reference_name": invoice_doc.name,
			"docstatus": 1,
		},
		fields=["parent"],
	)
	parents = list({row.parent for row in references})
	if not parents:
		return Counter()

	entries = frappe.get_all(
		"Payment Entry",
		filters={
			"name": ["in", parents],
			"docstatus": 1,
			"payment_type": "Receive",
			"party_type": "Customer",
			"party": invoice_doc.customer,
		},
		fields=["paid_to", "mode_of_payment", "paid_amount"],
	)
	return Counter((e.paid_to, e.mode_of_payment, flt(e.paid_amount)) for e in entries)


def submit_in_background_job(kwargs):
	invoice = kwargs.get("invoice")
	invoice_doc = kwargs.get("invoice_doc")
	data = kwargs.get("data")
	is_payment_entry = kwargs.get("is_payment_entry")
	total_cash = kwargs.get("total_cash")
	cash_account = kwargs.get("cash_account")
	payments = kwargs.get("payments")

	invoice_doc = frappe.get_doc("Sales Invoice", invoice)
	submit_sales_invoice(invoice_doc)
	if data.get("redeemed_customer_credit"):
		redeeming_customer_credit(invoice_doc, data, is_payment_entry, total_cash, cash_account, payments)


@frappe.whitelist()
def get_available_credit(customer: str, company: str) -> list:
	"""
	Get available customer credit from two sources:
	1. Credit Notes (Return Invoices with outstanding credit)
	2. Advance Payments (Unallocated payment entries)
	"""
	total_credit = []

	# Get credit from Credit Notes (Return Invoices)
	credit_notes = frappe.get_all(
		"Sales Invoice",
		{
			"outstanding_amount": ["<", 0],  # Has available credit (negative outstanding)
			"docstatus": 1,
			"is_return": 1,  # Only return invoices (credit notes)
			"customer": customer,
			"company": company,
		},
		["name", "outstanding_amount", "return_against"],
	)

	for row in credit_notes:
		outstanding_amount = -(row.outstanding_amount)  # Convert to positive for display
		credit_entry = {
			"type": "Invoice",  # Keep as "Invoice" for compatibility with redemption code
			"credit_origin": row.name,
			"total_credit": outstanding_amount,
			"credit_to_redeem": 0,
			"return_against": row.return_against,  # Reference to original invoice
		}

		total_credit.append(credit_entry)

	advances = frappe.get_all(
		"Payment Entry",
		{
			"unallocated_amount": [">", 0],
			"party_type": "Customer",
			"party": customer,
			"company": company,
			"docstatus": 1,
		},
		["name", "unallocated_amount"],
	)

	for row in advances:
		row = {
			"type": "Advance",
			"credit_origin": row.name,
			"total_credit": row.unallocated_amount,
			"credit_to_redeem": 0,
		}

		total_credit.append(row)

	return total_credit


@frappe.whitelist()
def get_draft_invoices(pos_opening_shift: str) -> list:
	invoices_list = frappe.get_list(
		"Sales Invoice",
		filters={
			"posa_pos_opening_shift": pos_opening_shift,
			"docstatus": 0,
			"posa_is_printed": 0,
		},
		fields=["name"],
		limit_page_length=0,
		order_by="modified desc",
	)
	pos_profile = frappe.db.get_value("POS Opening Shift", pos_opening_shift, "pos_profile")
	prefix = pos_profile and frappe.db.get_value("POS Profile", pos_profile, "pospire_invoice_prefix")
	data = []
	for invoice in invoices_list:
		parsed = parse_number(invoice["name"])
		# This till's numbered draft is an unused Pay slot, unless a payment request used the number.
		if prefix and parsed and parsed[0] == prefix and not _has_payment_request(invoice["name"]):
			continue
		data.append(frappe.get_cached_doc("Sales Invoice", invoice["name"]))
	return data


@frappe.whitelist()
def delete_invoice(invoice: str) -> str:
	invoice_details = frappe.db.get_value(
		"Sales Invoice",
		invoice,
		["posa_is_printed", "posa_pos_opening_shift"],
		as_dict=True,
	)
	if invoice_details and invoice_details.posa_is_printed:
		frappe.throw(_("This invoice {0} cannot be deleted").format(invoice))
	pos_opening_shift = invoice_details.posa_pos_opening_shift if invoice_details else None
	if pos_opening_shift:
		frappe.db.sql(
			"""
			UPDATE `tabPOS Opening Shift`
			SET custom_cancelled_count = COALESCE(custom_cancelled_count, 0) + 1
			WHERE name = %s
			""",
			(pos_opening_shift,),
		)
	frappe.delete_doc("Sales Invoice", invoice, force=1)
	return _("Invoice {0} Deleted").format(invoice)


@frappe.whitelist()
def get_items_details(pos_profile: str | dict, items_data: str | list) -> list:
	"""Per-item stock, serial, batch, and UOM data for the POS grid.

	Not Redis-cached: responses include live quantities and serial/batch availability.
	`posa_use_server_cache` affects `get_customer_names` always; `get_items` only when
	`posa_display_items_in_stock` is off (see docs/api-caching-and-stale-data.md).
	"""
	pos_profile = _load(pos_profile)
	items_data = _load(items_data)
	today = nowdate()
	warehouse = pos_profile.get("warehouse")
	result = []

	if len(items_data) > 0:
		for item in items_data:
			item_code = item.get("item_code")
			bundle_items = [dict(child) for child in get_bundle_items([item_code]).get(item_code, [])]
			if bundle_items:
				item_stock_qty = add_bundle_stock(bundle_items, warehouse)
			else:
				item_stock_qty = get_stock_availability(item_code, warehouse)
			(has_batch_no, has_serial_no) = frappe.db.get_value(
				"Item", item_code, ["has_batch_no", "has_serial_no"]
			)
			uoms = frappe.get_all(
				"UOM Conversion Detail",
				filters={"parent": item_code},
				fields=["uom", "conversion_factor"],
			)

			serial_no_data = frappe.get_all(
				"Serial No",
				filters={
					"item_code": item_code,
					"status": "Active",
					"warehouse": warehouse,
				},
				fields=["name as serial_no"],
			)

			batch_no_data = []

			batch_list = get_batch_qty(warehouse=warehouse, item_code=item_code)

			if batch_list:
				for batch in batch_list:
					if batch.qty > 0 and batch.batch_no:
						batch_doc = frappe.get_cached_doc("Batch", batch.batch_no)
						if (
							str(batch_doc.expiry_date) > str(today) or batch_doc.expiry_date in ["", None]
						) and batch_doc.disabled == 0:
							batch_no_data.append(
								{
									"batch_no": batch.batch_no,
									"batch_qty": batch.qty,
									"expiry_date": batch_doc.expiry_date,
									"batch_price": batch_doc.posa_batch_price,
									"manufacturing_date": batch_doc.manufacturing_date,
								}
							)

			row = {}
			row.update(item)
			row.update(
				{
					"item_uoms": uoms or [],
					"serial_no_data": serial_no_data or [],
					"batch_no_data": batch_no_data or [],
					"actual_qty": item_stock_qty or 0,
					"has_batch_no": has_batch_no,
					"has_serial_no": has_serial_no,
					"is_bundle": 1 if bundle_items else 0,
					"bundle_items": bundle_items,
				}
			)

			result.append(row)

	return result


@frappe.whitelist()
def get_item_detail(
	item: str | dict,
	doc: str | dict | None = None,
	warehouse: str | None = None,
	price_list: str | None = None,
):
	item = _load(item)
	today = nowdate()
	item_code = item.get("item_code")
	batch_no_data = []
	serial_no_data = []
	if warehouse and item.get("has_batch_no"):
		batch_list = get_batch_qty(warehouse=warehouse, item_code=item_code)
		if batch_list:
			for batch in batch_list:
				if batch.qty > 0 and batch.batch_no:
					batch_doc = frappe.get_cached_doc("Batch", batch.batch_no)
					if (
						str(batch_doc.expiry_date) > str(today) or batch_doc.expiry_date in ["", None]
					) and batch_doc.disabled == 0:
						batch_no_data.append(
							{
								"batch_no": batch.batch_no,
								"batch_qty": batch.qty,
								"expiry_date": batch_doc.expiry_date,
								"batch_price": batch_doc.posa_batch_price,
								"manufacturing_date": batch_doc.manufacturing_date,
							}
						)
	if warehouse and item.get("has_serial_no"):
		serial_no_data = frappe.get_all(
			"Serial No",
			filters={
				"item_code": item_code,
				"status": "Active",
				"warehouse": warehouse,
			},
			fields=["name as serial_no"],
		)

	item["selling_price_list"] = price_list

	max_discount = frappe.get_value("Item", item_code, "max_discount")
	res = get_item_details(
		item,
		doc,
		overwrite_warehouse=False,
	)
	if item.get("is_stock_item") and warehouse:
		res["actual_qty"] = get_stock_availability(item_code, warehouse)
	res["max_discount"] = max_discount
	res["batch_no_data"] = batch_no_data
	res["serial_no_data"] = serial_no_data
	return res


def _validate_pack_stock_update(invoice_doc) -> None:
	"""Refuse a sale of physical packs when the invoice would not move stock.

	A pack is a non-stock item whose children leave the shelf. With Update Stock off
	nothing is deducted at all, so the children would silently stay in stock.
	Sales with a delivery date are exempt: stock moves later, on the delivery.
	"""
	if cint(invoice_doc.get("update_stock")):
		return

	item_codes = [row.get("item_code") for row in invoice_doc.get("items") or [] if row.get("item_code")]
	packs = get_bundle_items(item_codes)
	if not packs:
		return

	frappe.throw(
		_(
			"Pack {0} cannot be sold because Update Stock is off for this POS Profile, "
			"so the items inside the pack would stay in stock. Turn on Update Stock "
			"in the POS Profile, or remove the pack from the invoice."
		).format(frappe.bold(", ".join(sorted(packs)))),
		title=_("Update Stock is off"),
	)


def _validate_whole_pack_returns(invoice_doc) -> None:
	"""Refuse a return that takes back part of a pack (for example half a pack).

	A pack is sold and returned whole: the children inside it are never split.
	Only return invoices are checked.
	"""
	if not cint(invoice_doc.get("is_return")):
		return

	rows = [row for row in invoice_doc.get("items") or [] if row.get("item_code")]
	packs = get_bundle_items([row.get("item_code") for row in rows])
	for row in rows:
		if row.get("item_code") in packs and abs(flt(row.get("qty"))) % 1:
			frappe.throw(
				_("Pack {0} can only be returned whole. Return a whole number of packs.").format(
					frappe.bold(row.get("item_code"))
				),
				title=_("Return the whole pack"),
			)


def get_bundle_items(item_codes: list[str]) -> dict[str, list[dict]]:
	"""Physical packs among `item_codes`, found with one query on Product Bundle.

	Returns `{pack item code: [{item_code, item_name, qty, uom, stock_uom, conversion_factor}]}`
	for every enabled Product Bundle whose parent item is in `item_codes`. Items that are
	not packs are left out. `qty` is the amount of the child in one pack, in `uom`;
	`conversion_factor` turns it into the child's stock UOM.
	"""
	if not item_codes:
		return {}

	bundles = frappe.get_all(
		"Product Bundle",
		filters={"new_item_code": ["in", list(item_codes)], "disabled": 0},
		pluck="name",
	)
	if not bundles:
		return {}

	rows = frappe.get_all(
		"Product Bundle Item",
		filters={"parent": ["in", bundles], "parenttype": "Product Bundle"},
		fields=["parent", "item_code", "qty", "uom", "idx"],
		order_by="parent asc, idx asc",
	)
	child_codes = list({row.item_code for row in rows})
	child_info = {
		d.name: d
		for d in frappe.get_all(
			"Item", filters={"name": ["in", child_codes]}, fields=["name", "item_name", "stock_uom"]
		)
	}

	result: dict[str, list[dict]] = {parent: [] for parent in bundles}
	for row in rows:
		info = child_info.get(row.item_code)
		if not info:
			continue
		uom = row.uom or info.stock_uom
		factor = 1.0
		if uom != info.stock_uom:
			factor = (
				flt(
					frappe.db.get_value(
						"UOM Conversion Detail", {"parent": row.item_code, "uom": uom}, "conversion_factor"
					)
				)
				or 1.0
			)
		result[row.parent].append(
			{
				"item_code": row.item_code,
				"item_name": info.item_name,
				"qty": flt(row.qty),
				"uom": uom,
				"stock_uom": info.stock_uom,
				"conversion_factor": factor,
			}
		)
	# Bundle name equals its parent item code in ERPNext.
	return {parent: children for parent, children in result.items() if children}


def add_bundle_stock(bundle_items: list[dict], warehouse: str | None) -> float:
	"""Add `actual_qty` (stock in the profile warehouse) to each child, in place, and
	return how many whole packs that stock can make: the lowest of
	floor(child stock / child qty per pack)."""
	available = None
	for child in bundle_items:
		child["actual_qty"] = flt(get_stock_availability(child["item_code"], warehouse))
		per_pack = flt(child["qty"]) * flt(child.get("conversion_factor") or 1)
		packs = int(max(child["actual_qty"], 0) // per_pack) if per_pack > 0 else 0
		available = packs if available is None else min(available, packs)
	return float(available or 0)


def get_stock_availability(item_code, warehouse):
	actual_qty = (
		frappe.db.get_value(
			"Stock Ledger Entry",
			filters={
				"item_code": item_code,
				"warehouse": warehouse,
				"is_cancelled": 0,
			},
			fieldname="qty_after_transaction",
			order_by="posting_date desc, posting_time desc, creation desc",
		)
		or 0.0
	)
	return actual_qty


@frappe.whitelist()
def create_customer(
	customer_id: str,
	customer_name: str,
	company: str,
	pos_profile_doc: str | dict[str, Any],
	tax_id: str | None = None,
	mobile_no: str | None = None,
	email_id: str | None = None,
	referral_code: str | None = None,
	birthday: str | None = None,
	customer_group: str | None = None,
	territory: str | None = None,
	customer_type: str | None = None,
	gender: str | None = None,
	method: str = "create",
	offline_id: str | None = None,
) -> dict | None:
	# C1 — cross-path idempotency. Live + queued retries share the same
	# `offline_id` so a network-failure replay must not insert a second
	# Customer.
	if offline_id and method == "create":
		from pospire.pospire.api.offline import _existing_by_offline_id

		existing = _existing_by_offline_id("Customer", offline_id)
		if existing:
			doc = frappe.get_doc("Customer", existing)
			return {"name": doc.name, "customer_name": doc.customer_name}

	pos_profile = _load(pos_profile_doc)
	if method == "create":
		# With a Customer Identifier set, uniqueness is enforced on that field by the Customer validate hook.
		is_exist = not get_identifier() and frappe.db.exists("Customer", {"customer_name": customer_name})
		if pos_profile.get("posa_allow_duplicate_customer_names") or not is_exist:
			customer = frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": customer_name,
					"posa_referral_company": company,
					"tax_id": tax_id,
					"mobile_no": mobile_no,
					"email_id": email_id,
					"posa_referral_code": referral_code,
					"posa_birthday": birthday,
					"customer_type": customer_type,
					"gender": gender,
				}
			)
			customer.customer_group = customer_group or get_default_customer_group(pos_profile.get("name"))
			customer.territory = territory or frappe.db.get_single_value("Selling Settings", "territory")
			# Stamp offline_id so a network-failure replay (or the offline
			# endpoint's own dedup) finds this row instead of inserting a
			# duplicate.
			if offline_id:
				customer.pos_offline_id = offline_id
			customer.save()
			return {"name": customer.name}
		else:
			frappe.throw(_("Customer already exists"))

	elif method == "update":
		customer_doc = frappe.get_doc("Customer", customer_id)
		customer_doc.customer_name = customer_name
		customer_doc.posa_referral_company = company
		customer_doc.tax_id = tax_id
		# posa_referral_code is set once at creation; the edit dialog does not load it, so never overwrite it here.
		customer_doc.posa_birthday = birthday
		customer_doc.customer_type = customer_type
		if territory:
			customer_doc.territory = territory
		customer_doc.customer_group = customer_group
		customer_doc.gender = gender
		customer_doc.save()
		if mobile_no != customer_doc.mobile_no:
			set_customer_info(customer_doc.name, "mobile_no", mobile_no)
		if email_id != customer_doc.email_id:
			set_customer_info(customer_doc.name, "email_id", email_id)
		return {"name": customer_doc.name}


@frappe.whitelist()
def get_items_from_barcode(selling_price_list: str, currency: str, barcode: str):
	search_item = frappe.get_all(
		"Item Barcode",
		filters={"barcode": barcode},
		fields=["parent", "barcode", "posa_uom"],
	)
	if len(search_item) == 0:
		return ""
	item_code = search_item[0].parent
	item_list = frappe.get_all(
		"Item",
		filters={"name": item_code},
		fields=[
			"name",
			"item_name",
			"description",
			"stock_uom",
			"image",
			"is_stock_item",
			"has_variants",
			"variant_of",
			"item_group",
			"has_batch_no",
			"has_serial_no",
		],
	)

	if item_list[0]:
		item = item_list[0]
		filters = {"price_list": selling_price_list, "item_code": item_code}
		prices_with_uom = frappe.db.count(
			"Item Price",
			filters={
				"price_list": selling_price_list,
				"item_code": item_code,
				"uom": item.stock_uom,
			},
		)

		if prices_with_uom > 0:
			filters["uom"] = item.stock_uom
		else:
			filters["uom"] = ["is", "not set"]

		item_prices_data = frappe.get_all(
			"Item Price",
			fields=["item_code", "price_list_rate", "currency"],
			filters=filters,
		)

		item_price = 0
		if len(item_prices_data):
			item_price = item_prices_data[0].get("price_list_rate")
			currency = item_prices_data[0].get("currency")

		item.update(
			{
				"rate": item_price,
				"currency": currency,
				"item_code": item_code,
				"barcode": barcode,
				"actual_qty": 0,
				"item_barcode": search_item,
			}
		)
		# Pack contents only: this call has no warehouse, so no stock is computed here
		# (actual_qty stays 0, as for any scanned item).
		bundle_items = get_bundle_items([item_code]).get(item_code, [])
		item.update({"is_bundle": 1 if bundle_items else 0, "bundle_items": bundle_items})
		return item


@frappe.whitelist()
def set_customer_info(customer: str, fieldname: str, value: str = ""):
	if fieldname == "loyalty_program":
		frappe.db.set_value("Customer", customer, "loyalty_program", value)

	contact = frappe.get_cached_value("Customer", customer, "customer_primary_contact") or ""

	if contact:
		contact_doc = frappe.get_doc("Contact", contact)
		# Only the primary row changes; the Contact on_update hook copies it onto the Customer.
		if fieldname == "email_id":
			_set_primary_contact_row(contact_doc, "email_ids", "email_id", "is_primary", value)
		elif fieldname == "mobile_no":
			_set_primary_contact_row(contact_doc, "phone_nos", "phone", "is_primary_mobile_no", value)
		contact_doc.save()

	else:
		contact_doc = frappe.new_doc("Contact")
		contact_doc.first_name = customer
		contact_doc.is_primary_contact = 1
		contact_doc.is_billing_contact = 1
		if fieldname == "mobile_no":
			contact_doc.add_phone(value, is_primary_mobile_no=1, is_primary_phone=1)

		if fieldname == "email_id":
			contact_doc.add_email(value, is_primary=1)

		contact_doc.append("links", {"link_doctype": "Customer", "link_name": customer})

		contact_doc.flags.ignore_mandatory = True
		contact_doc.save()
		frappe.set_value("Customer", customer, "customer_primary_contact", contact_doc.name)


def _set_primary_contact_row(contact_doc, table: str, field: str, flag: str, value: str) -> None:
	row = next((r for r in contact_doc.get(table) if r.get(flag)), None)
	if not value:
		if row:
			contact_doc.remove(row)
	elif row:
		row.set(field, value)
	else:
		contact_doc.append(table, {field: value, flag: 1})


@frappe.whitelist()
def search_invoices_with_items(invoice_name: str, company: str) -> list:
	invoices_list = frappe.get_list(
		"Sales Invoice",
		filters={
			"name": ["like", f"%{invoice_name}%"],
			"company": company,
			"docstatus": 1,
			"is_return": 0,
		},
		fields=["name"],
		limit_page_length=0,
		order_by="customer",
	)
	data = []
	for invoice in invoices_list:
		data.append(frappe.get_doc("Sales Invoice", invoice["name"]))
	return data


def get_return_discount_percentage(invoice) -> float:
	"""The invoice-level Additional Discount the sale gave, as a percentage.

	Returns carry the discount as a percentage rather than an amount so ERPNext
	sizes it against the returned lines instead of the whole original invoice.
	A percentage is also the only form that stays exact when lines are taxed at
	different rates: ERPNext splits a discount amount across lines in proportion
	to their tax-exclusive value, so reusing per-line amounts under-refunds the
	lower-taxed lines and over-refunds the higher-taxed ones.
	"""
	discount = flt(invoice.discount_amount)
	if not discount:
		return 0.0

	# The total ERPNext subtracted the discount from, before it did so.
	charged = flt(invoice.net_total if invoice.apply_discount_on == "Net Total" else invoice.grand_total)
	base = charged + discount
	if not base:
		return 0.0

	return discount / base * 100


def set_return_additional_discount(invoice_doc) -> None:
	"""Size a return's Additional Discount to the lines actually being returned.

	A return refunds what the customer paid, so it reverses only the discount
	that belongs to the returned qty. Copying the whole invoice discount onto a
	partial return overshoots the returned lines and turns the credit note into
	a debit, which ERPNext then refuses to submit.

	The cart sends its own figure so the cashier sees the right total before
	paying; this recomputes it from the original invoice so a stale tab, a
	replayed offline row or a direct API caller cannot book the wrong discount.
	`calculate_taxes_and_totals` derives `discount_amount` from the percentage
	on validate, which is what prorates it to the returned lines.
	"""
	original = frappe.get_cached_doc("Sales Invoice", invoice_doc.return_against)
	# The percentage is read against this base, so it has to be the sale's own.
	invoice_doc.apply_discount_on = original.apply_discount_on or invoice_doc.apply_discount_on
	invoice_doc.additional_discount_percentage = get_return_discount_percentage(original)
	# Never carry the sale's amount over: on a return it is both unprorated and
	# the wrong sign, and a stale value here would survive an empty percentage.
	invoice_doc.discount_amount = 0


@frappe.whitelist()
def get_invoice_return_status(invoice_name: str) -> list:
	"""
	Get return status for each line item in an invoice.

	Uses ERPNext's native return tracking to calculate:
	- original_qty: Original quantity sold
	- already_returned_qty: Total quantity already returned across all return invoices
	- remaining_qty: Quantity still available for return

	Returns list of items with their return status.
	"""
	invoice = frappe.get_doc("Sales Invoice", invoice_name)

	# Query to get already returned quantities grouped by sales_invoice_item
	already_returned_data = frappe.db.sql(
		"""
        SELECT
            child.sales_invoice_item,
            child.item_code,
            SUM(ABS(child.qty)) as returned_qty,
            SUM(ABS(child.stock_qty)) as returned_stock_qty
        FROM
            `tabSales Invoice Item` child
        INNER JOIN
            `tabSales Invoice` parent ON child.parent = parent.name
        WHERE
            parent.docstatus = 1
            AND parent.is_return = 1
            AND parent.return_against = %s
        GROUP BY
            child.sales_invoice_item, child.item_code
        """,
		(invoice_name,),
		as_dict=True,
	)

	# Build lookup dict by sales_invoice_item (the line item reference)
	returned_qty_map = {}
	for row in already_returned_data:
		returned_qty_map[row.sales_invoice_item] = {
			"qty": row.returned_qty or 0,
			"stock_qty": row.returned_stock_qty or 0,
		}

	packs = get_bundle_items([row.item_code for row in invoice.items if row.item_code])

	return_status = []
	for item in invoice.items:
		original_qty = abs(item.qty)
		returned_info = returned_qty_map.get(item.name, {"qty": 0, "stock_qty": 0})
		already_returned_qty = returned_info["qty"]
		remaining_qty = original_qty - already_returned_qty

		return_status.append(
			{
				"item_code": item.item_code,
				"item_name": item.item_name,
				"sales_invoice_item": item.name,
				"original_qty": original_qty,
				"already_returned_qty": already_returned_qty,
				"remaining_qty": max(0, remaining_qty),  # Ensure non-negative
				"can_return": remaining_qty > 0,
				"uom": item.uom,
				"stock_uom": item.stock_uom,
				"conversion_factor": item.conversion_factor,
				"rate": item.rate,
				"amount": item.amount,
				"batch_no": item.batch_no,
				"serial_no": item.serial_no,
				"warehouse": item.warehouse,
				# A pack is returned whole: the screen shows what is inside and only takes whole packs.
				"is_bundle": 1 if packs.get(item.item_code) else 0,
				"bundle_items": [dict(child) for child in packs.get(item.item_code, [])],
			}
		)

	return return_status


@frappe.whitelist()
def search_invoices_for_return(invoice_name: str | None, company: str, customer: str | None = None) -> list:
	"""
	Search for invoices available for return.

	If invoice_name is empty/None, returns the 20 most recent submitted invoices.
	Includes return status metadata (has_returns, fully_returned) for each invoice.
	"""
	filters = {
		"company": company,
		"docstatus": 1,
		"is_return": 0,
	}

	if customer and customer.strip():
		filters["customer"] = customer.strip()

	# If search term provided, filter by invoice name
	if invoice_name and invoice_name.strip():
		filters["name"] = ["like", f"%{invoice_name.strip()}%"]

	invoices_list = frappe.get_list(
		"Sales Invoice",
		filters=filters,
		fields=["name"],
		limit_page_length=20,  # Limit to 20 most recent
		order_by="posting_date desc, creation desc",  # Most recent first
	)

	data = []
	for invoice in invoices_list:
		try:
			invoice_doc = frappe.get_doc("Sales Invoice", invoice["name"])
			invoice_dict = invoice_doc.as_dict()

			# Get return status for this invoice
			return_status = get_invoice_return_status(invoice["name"])

			# Add return metadata
			has_returns = any(item["already_returned_qty"] > 0 for item in return_status)
			fully_returned = all(item["remaining_qty"] == 0 for item in return_status)

			invoice_dict["has_returns"] = has_returns
			invoice_dict["fully_returned"] = fully_returned
			invoice_dict["return_status"] = return_status

			data.append(invoice_dict)
		except Exception as e:
			frappe.log_error(f"Error processing invoice {invoice['name']}: {e!s}")
			continue

	return data


@frappe.whitelist()
def search_orders(company: str, currency: str, order_name: str | None = None) -> list:
	filters = {
		"billing_status": ["in", ["Not Billed", "Partly Billed"]],
		"docstatus": 1,
		"company": company,
		"currency": currency,
	}
	if order_name:
		filters["name"] = ["like", f"%{order_name}%"]
	orders_list = frappe.get_list(
		"Sales Order",
		filters=filters,
		fields=["name"],
		limit_page_length=0,
		order_by="customer",
	)
	data = []
	for order in orders_list:
		data.append(frappe.get_doc("Sales Order", order["name"]))
	return data


@frappe.whitelist()
def get_offers(profile: str) -> list:
	pos_profile = frappe.get_doc("POS Profile", profile)
	company = pos_profile.company
	warehouse = pos_profile.warehouse
	date = nowdate()

	values = {
		"company": company,
		"pos_profile": profile,
		"warehouse": warehouse,
		"valid_from": date,
		"valid_upto": date,
	}
	data = frappe.db.sql(
		"""
        SELECT *
        FROM `tabPOS Offer`
        WHERE
        disable = 0 AND
        company = %(company)s AND
        (pos_profile is NULL OR pos_profile  = '' OR  pos_profile = %(pos_profile)s) AND
        (warehouse is NULL OR warehouse  = '' OR  warehouse = %(warehouse)s) AND
        (valid_from is NULL OR valid_from  = '' OR  valid_from <= %(valid_from)s) AND
        (valid_upto is NULL OR valid_upto  = '' OR  valid_upto >= %(valid_upto)s)
    """,
		values=values,
		as_dict=1,
	)
	_attach_combo_slots(data)
	return data


def _attach_combo_slots(offers: list) -> None:
	"""Add `combo_slots` to every Combo offer, in place.

	POS Offer rows come from a raw SELECT, so child tables are not included. The
	POS caches the whole `get_offers` response, so slots added here are available
	offline with no extra cache code. For item-group slots, `item_groups` lists the
	group and all of its sub-groups so the browser can match items without a lookup.
	"""
	combos = [o for o in offers if o.get("apply_on") == "Combo" or o.get("offer") == "Combo"]
	if not combos:
		return

	rows = frappe.get_all(
		"POS Offer Combo Slot",
		filters={"parent": ["in", [o["name"] for o in combos]], "parenttype": "POS Offer"},
		fields=["parent", "slot_no", "slot_label", "apply_on", "item", "item_group", "qty", "idx"],
		order_by="parent asc, slot_no asc, idx asc",
	)

	groups_cache: dict[str, list[str]] = {}
	slots_by_offer: dict[str, list] = {}
	for row in rows:
		if row.apply_on == "Item Group" and row.item_group:
			if row.item_group not in groups_cache:
				groups_cache[row.item_group] = [
					row.item_group,
					*get_descendants_of("Item Group", row.item_group),
				]
			row["item_groups"] = groups_cache[row.item_group]
		slots_by_offer.setdefault(row.pop("parent"), []).append(row)

	for offer in combos:
		offer["combo_slots"] = slots_by_offer.get(offer["name"], [])


def _validate_combo_lines(invoice_doc) -> None:
	"""Re-check every combo on the invoice, so a stale or tampered client cannot underprice it.

	Each `Combo` row in `posa_offers` names an offer and lists the row ids of the lines
	that carry it. The lines must cost what the offer says: Combo Value x sets (fixed
	price) or the normal total less the percentage. The offer must still exist, be
	enabled and be valid on the posting date. A row without `combo_sets` comes from an
	older offline-queued invoice and is left alone. Returns are skipped.
	"""
	if cint(invoice_doc.get("is_return")):
		return

	for row in invoice_doc.get("posa_offers") or []:
		sets = cint(row.get("combo_sets"))
		if row.get("offer") != "Combo" or not sets:
			continue

		name = row.get("offer_name")
		offer = frappe.db.get_value(
			"POS Offer",
			name,
			["apply_on", "disable", "valid_from", "valid_upto", "combo_price_type", "combo_value"],
			as_dict=True,
		)
		if not offer or offer.apply_on != "Combo":
			frappe.throw(_("Combo {0} no longer exists.").format(name))
		if cint(offer.disable):
			frappe.throw(_("Combo {0} is disabled.").format(name))
		posting_date = getdate(invoice_doc.get("posting_date") or nowdate())
		if (offer.valid_from and getdate(offer.valid_from) > posting_date) or (
			offer.valid_upto and getdate(offer.valid_upto) < posting_date
		):
			frappe.throw(_("Combo {0} is not valid on {1}.").format(name, posting_date))

		try:
			row_ids = set(json.loads(row.get("items") or "[]"))
		except ValueError:
			row_ids = set()
		lines = [item for item in invoice_doc.get("items") or [] if item.get("posa_row_id") in row_ids]
		if not lines:
			frappe.throw(_("Combo {0} has no lines on this invoice.").format(name))

		normal_total = sum(flt(item.qty) * flt(item.price_list_rate) for item in lines)
		charged = sum(flt(item.qty) * flt(item.rate) for item in lines)
		if offer.combo_price_type == "Set Percentage Off":
			expected = normal_total * (1 - flt(offer.combo_value) / 100)
		else:
			expected = flt(offer.combo_value) * sets

		if abs(charged - expected) > 0.01 * len(lines) + 0.005:
			frappe.throw(
				_("Combo {0} is priced wrongly: expected {1}, got {2}.").format(
					name, flt(expected, 2), flt(charged, 2)
				)
			)


@frappe.whitelist()
def get_customer_addresses(customer: str) -> list:
	return frappe.db.sql(
		"""
        SELECT
            address.name,
            address.address_line1,
            address.address_line2,
            address.address_title,
            address.city,
            address.state,
            address.country,
            address.address_type
        FROM `tabAddress` as address
        INNER JOIN `tabDynamic Link` AS link
				ON address.name = link.parent
        WHERE link.link_doctype = 'Customer'
            AND link.link_name = %s
            AND address.disabled = 0
        ORDER BY address.name
        """,
		(customer,),
		as_dict=1,
	)


@frappe.whitelist()
def make_address(address_data: str | dict):
	address_data = _load(address_data)
	address = frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": address_data.get("name"),
			"address_line1": address_data.get("address_line1"),
			"address_line2": address_data.get("address_line2"),
			"city": address_data.get("city"),
			"state": address_data.get("state"),
			"pincode": address_data.get("pincode"),
			"country": address_data.get("country"),
			"address_type": "Shipping",
			"links": [
				{"link_doctype": address_data.get("doctype"), "link_name": address_data.get("customer")}
			],
		}
	).insert()

	return address


def build_item_cache(item_code):
	parent_item_code = item_code

	attributes = [
		a.attribute
		for a in frappe.db.get_all(
			"Item Variant Attribute",
			{"parent": parent_item_code},
			["attribute"],
			order_by="idx asc",
		)
	]

	item_variants_data = frappe.db.get_all(
		"Item Variant Attribute",
		{"variant_of": parent_item_code},
		["parent", "attribute", "attribute_value"],
		order_by="name",
		as_list=1,
	)

	disabled_items = set([i.name for i in frappe.db.get_all("Item", {"disabled": 1})])

	attribute_value_item_map = frappe._dict({})
	item_attribute_value_map = frappe._dict({})

	item_variants_data = [r for r in item_variants_data if r[0] not in disabled_items]
	for row in item_variants_data:
		item_code, attribute, attribute_value = row
		# (attr, value) => [item1, item2]
		attribute_value_item_map.setdefault((attribute, attribute_value), []).append(item_code)
		# item => {attr1: value1, attr2: value2}
		item_attribute_value_map.setdefault(item_code, {})[attribute] = attribute_value

	optional_attributes = set()
	for _item_code, attr_dict in item_attribute_value_map.items():
		for attribute in attributes:
			if attribute not in attr_dict:
				optional_attributes.add(attribute)

	frappe.cache().hset("attribute_value_item_map", parent_item_code, attribute_value_item_map)
	frappe.cache().hset("item_attribute_value_map", parent_item_code, item_attribute_value_map)
	frappe.cache().hset("item_variants_data", parent_item_code, item_variants_data)
	frappe.cache().hset("optional_attributes", parent_item_code, optional_attributes)


def get_item_optional_attributes(item_code):
	val = frappe.cache().hget("optional_attributes", item_code)

	if not val:
		build_item_cache(item_code)

	return frappe.cache().hget("optional_attributes", item_code)


@frappe.whitelist()
def get_item_attributes(item_code: str) -> list:
	attributes = frappe.db.get_all(
		"Item Variant Attribute",
		fields=["attribute"],
		filters={"parenttype": "Item", "parent": item_code},
		order_by="idx asc",
	)

	optional_attributes = get_item_optional_attributes(item_code)

	for a in attributes:
		values = frappe.db.get_all(
			"Item Attribute Value",
			fields=["attribute_value", "abbr"],
			filters={"parenttype": "Item Attribute", "parent": a.attribute},
			order_by="idx asc",
		)
		a.values = values
		if a.attribute in optional_attributes:
			a.optional = True

	return attributes


@frappe.whitelist()
def create_payment_request(doc: str | dict):
	doc = _load(doc)
	for pay in doc.get("payments"):
		if pay.get("type") == "Phone":
			if pay.get("amount") <= 0:
				frappe.throw(_("Payment amount cannot be less than or equal to 0"))

			if not doc.get("contact_mobile"):
				frappe.throw(_("Please enter the phone number first"))

			pay_req = get_existing_payment_request(doc, pay)
			if not pay_req:
				pay_req = get_new_payment_request(doc, pay)
				pay_req.submit()
			else:
				pay_req.request_phone_payment()

			return pay_req


def get_new_payment_request(doc, mop):
	payment_gateway_account = frappe.db.get_value(
		"Payment Gateway Account",
		{
			"payment_account": mop.get("account"),
		},
		["name"],
	)

	args = {
		"dt": "Sales Invoice",
		"dn": doc.get("name"),
		"recipient_id": doc.get("contact_mobile"),
		"mode_of_payment": mop.get("mode_of_payment"),
		"payment_gateway_account": payment_gateway_account,
		"payment_request_type": "Inward",
		"party_type": "Customer",
		"party": doc.get("customer"),
		"return_doc": True,
	}
	return make_payment_request(**args)


def get_payment_gateway_account(gateway_filters):
	return frappe.db.get_value(
		"Payment Gateway Account",
		gateway_filters,
		["name", "payment_gateway", "payment_account", "message"],
		as_dict=1,
	)


def get_existing_payment_request(doc, pay):
	payment_gateway_account = frappe.db.get_value(
		"Payment Gateway Account",
		{
			"payment_account": pay.get("account"),
		},
		["name"],
	)

	args = {
		"doctype": "Payment Request",
		"reference_doctype": "Sales Invoice",
		"reference_name": doc.get("name"),
		"payment_gateway_account": payment_gateway_account,
		"email_to": doc.get("contact_mobile"),
	}
	pr = frappe.db.exists(args)
	if pr:
		return frappe.get_doc("Payment Request", pr)


def make_payment_request(**args):
	"""Make payment request"""

	args = frappe._dict(args)

	ref_doc = frappe.get_doc(args.dt, args.dn)
	gateway_account = get_payment_gateway_account(args.get("payment_gateway_account"))
	if not gateway_account:
		frappe.throw(_("Payment Gateway Account not found"))

	grand_total = get_amount(ref_doc, gateway_account.get("payment_account"))
	if args.loyalty_points and args.dt == "Sales Order":
		from erpnext.accounts.doctype.loyalty_program.loyalty_program import (
			validate_loyalty_points,
		)

		loyalty_amount = validate_loyalty_points(ref_doc, int(args.loyalty_points))
		frappe.db.set_value(
			"Sales Order",
			args.dn,
			"loyalty_points",
			int(args.loyalty_points),
			update_modified=False,
		)
		frappe.db.set_value(
			"Sales Order",
			args.dn,
			"loyalty_amount",
			loyalty_amount,
			update_modified=False,
		)
		grand_total = grand_total - loyalty_amount

	bank_account = (
		get_party_bank_account(args.get("party_type"), args.get("party")) if args.get("party_type") else ""
	)

	existing_payment_request = None
	if args.order_type == "Shopping Cart":
		existing_payment_request = frappe.db.get_value(
			"Payment Request",
			{
				"reference_doctype": args.dt,
				"reference_name": args.dn,
				"docstatus": ("!=", 2),
			},
		)

	if existing_payment_request:
		frappe.db.set_value(
			"Payment Request",
			existing_payment_request,
			"grand_total",
			grand_total,
			update_modified=False,
		)
		pr = frappe.get_doc("Payment Request", existing_payment_request)
	else:
		if args.order_type != "Shopping Cart":
			existing_payment_request_amount = get_existing_payment_request_amount(args.dt, args.dn)

			if existing_payment_request_amount:
				grand_total -= existing_payment_request_amount

		pr = frappe.new_doc("Payment Request")
		pr.update(
			{
				"payment_gateway_account": gateway_account.get("name"),
				"payment_gateway": gateway_account.get("payment_gateway"),
				"payment_account": gateway_account.get("payment_account"),
				"payment_channel": gateway_account.get("payment_channel"),
				"payment_request_type": args.get("payment_request_type"),
				"currency": ref_doc.currency,
				"grand_total": grand_total,
				"mode_of_payment": args.mode_of_payment,
				"email_to": args.recipient_id or ref_doc.owner,
				"subject": _("Payment Request for {0}").format(args.dn),
				"message": gateway_account.get("message") or get_dummy_message(ref_doc),
				"reference_doctype": args.dt,
				"reference_name": args.dn,
				"party_type": args.get("party_type") or "Customer",
				"party": args.get("party") or ref_doc.get("customer"),
				"bank_account": bank_account,
			}
		)

		if args.order_type == "Shopping Cart" or args.mute_email:
			pr.flags.mute_email = True

		pr.insert(ignore_permissions=True)
		if args.submit_doc:
			pr.submit()

	if args.order_type == "Shopping Cart":
		frappe.db.commit()  # nosemgrep: frappe-manual-commit — Shopping Cart redirect requires committed data
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = pr.get_payment_url()

	if args.return_doc:
		return pr

	return pr.as_dict()


def get_amount(ref_doc, payment_account=None):
	"""get amount based on doctype"""
	grand_total = 0
	for pay in ref_doc.payments:
		if pay.type == "Phone" and pay.account == payment_account:
			grand_total = pay.amount
			break

	if grand_total > 0:
		return grand_total

	else:
		frappe.throw(_("Payment Entry is already created or payment account is not matched"))


@frappe.whitelist()
def get_pos_coupon(coupon: str, customer: str, company: str):
	res = check_coupon_code(coupon, customer, company)
	return res


@frappe.whitelist()
def get_active_gift_coupons(customer: str, company: str) -> list:
	coupons = []
	coupons_data = frappe.get_all(
		"POS Coupon",
		filters={
			"company": company,
			"coupon_type": "Gift Card",
			"customer": customer,
			"used": 0,
		},
		fields=["coupon_code"],
	)
	if len(coupons_data):
		coupons = [i.coupon_code for i in coupons_data]
	return coupons


@frappe.whitelist()
def get_customer_info(customer: str) -> dict:
	customer = frappe.get_doc("Customer", customer)

	res = {"loyalty_points": None, "conversion_factor": None}

	res["email_id"] = customer.email_id
	res["mobile_no"] = customer.mobile_no
	res["image"] = customer.image
	res["loyalty_program"] = customer.loyalty_program
	res["customer_price_list"] = customer.default_price_list
	res["customer_group"] = customer.customer_group
	res["customer_type"] = customer.customer_type
	res["territory"] = customer.territory
	res["birthday"] = customer.posa_birthday
	res["gender"] = customer.gender
	res["tax_id"] = customer.tax_id
	res["posa_discount"] = customer.posa_discount
	res["name"] = customer.name
	res["customer_name"] = customer.customer_name
	res["customer_group_price_list"] = frappe.get_value(
		"Customer Group", customer.customer_group, "default_price_list"
	)

	if customer.loyalty_program:
		lp_details = get_loyalty_program_details_with_points(
			customer.name,
			customer.loyalty_program,
			silent=True,
			include_expired_entry=False,
		)
		res["loyalty_points"] = lp_details.get("loyalty_points")
		res["conversion_factor"] = lp_details.get("conversion_factor")

	return res


def get_company_domain(company):
	return frappe.get_cached_value("Company", cstr(company), "domain")


@frappe.whitelist()
def get_applicable_delivery_charges(
	company: str,
	pos_profile: str,
	customer: str,
	shipping_address_name: str | None = None,
) -> list:
	return _get_applicable_delivery_charges(company, pos_profile, customer, shipping_address_name)


def auto_create_items():
	# create 20000 items
	for i in range(20000):
		item_code = f"AUTO-ITEM-{i}"
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item_code,
				"item_name": item_code,
				"description": item_code,
				"item_group": "Auto Items",
				"stock_uom": "Nos",
				"is_sales_item": 1,
				"is_purchase_item": 0,
				"is_fixed_asset": 0,
				"is_sub_contracted_item": 0,
				"is_pro_applicable": 0,
				"is_manufactured_item": 0,
				"is_service_item": 0,
				"is_non_stock_item": 0,
				"is_batch_item": 0,
				"is_table_item": 0,
				"is_variant_item": 0,
				"is_stock_item": 1,
				"opening_stock": 1000,
				"valuation_rate": 50 + i,
				"standard_rate": 100 + i,
			}
		)
		item.insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit — batch item creation utility; commit per iteration to avoid losing progress


@frappe.whitelist()
def search_serial_or_batch_or_barcode_number(search_value: str, search_serial_no: str) -> dict:
	# search barcode no
	barcode_data = frappe.db.get_value(
		"Item Barcode",
		{"barcode": search_value},
		["barcode", "parent as item_code"],
		as_dict=True,
	)
	if barcode_data:
		return barcode_data
	# search serial no
	if search_serial_no:
		serial_no_data = frappe.db.get_value(
			"Serial No", search_value, ["name as serial_no", "item_code"], as_dict=True
		)
		if serial_no_data:
			return serial_no_data
	# search batch no
	batch_no_data = frappe.db.get_value(
		"Batch", search_value, ["name as batch_no", "item as item_code"], as_dict=True
	)
	if batch_no_data:
		return batch_no_data
	return {}


def get_seearch_items_conditions(item_code, serial_no, batch_no, barcode):
	if serial_no or batch_no or barcode:
		return f" and name = {frappe.db.escape(item_code)}"
	return """ and (name like {item_code} or item_name like {item_code})""".format(
		item_code=frappe.db.escape("%" + item_code + "%")
	)


@frappe.whitelist()
def create_sales_invoice_from_order(
	sales_order: str, terminal_number: str | None = None, pos_profile: str | None = None
):
	sales_invoice = make_sales_invoice(sales_order, ignore_permissions=True)
	if terminal_number:
		sales_invoice.pos_profile = pos_profile
		release_stale_draft(terminal_number, pos_profile)
		sales_invoice.pospire_terminal_number = terminal_number
	sales_invoice.save()
	return sales_invoice


@frappe.whitelist()
def delete_sales_invoice(sales_invoice: str):
	frappe.delete_doc("Sales Invoice", sales_invoice)


@frappe.whitelist()
def get_sales_invoice_child_table(sales_invoice: str, sales_invoice_item: str):
	parent_doc = frappe.get_doc("Sales Invoice", sales_invoice)
	child_doc = frappe.get_doc("Sales Invoice Item", {"parent": parent_doc.name, "name": sales_invoice_item})
	return child_doc
