# Copyright (c) 2021, Youssef Restom and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt
from frappe.utils.nestedset import get_descendants_of

COMBO = "Combo"
COMBO_PRICE_FIXED = "Set Fixed Price"
COMBO_PRICE_PERCENT = "Set Percentage Off"

# Fields the standard-offer rules look at. The rules below used to live only in
# pos_offer.js, so offers saved earlier may break them. They are enforced for new
# offers and when one of these fields changes, so an old offer is not blocked
# by an unrelated edit (for example disabling it).
_STANDARD_RULE_FIELDS = (
	"apply_on",
	"offer",
	"discount_type",
	"given_qty",
	"min_amt",
	"loyalty_points",
)


class POSOffer(Document):
	def validate(self):
		if self.apply_on == COMBO or self.offer == COMBO:
			self.validate_combo()
		elif self._standard_rules_apply():
			self.validate_standard_offer()

	# ------------------------------------------------------------------
	# Standard offers (Item Price, Give Product, Grand Total, Loyalty Point)
	# ------------------------------------------------------------------
	def _standard_rules_apply(self) -> bool:
		return self.is_new() or any(self.has_value_changed(f) for f in _STANDARD_RULE_FIELDS)

	def validate_standard_offer(self):
		if self.apply_on == "Transaction" and not flt(self.min_amt) > 0:
			frappe.throw(_("Min Amount must be more than zero"))

		if self.offer == "Give Product" and not flt(self.given_qty) > 0:
			frappe.throw(_("Given Quantity must be more than zero"))

		if self.offer == "Loyalty Point" and not flt(self.loyalty_points) > 0:
			frappe.throw(_("Loyalty Points must be more than zero"))

		# An empty Discount Type on a Give Product offer charges the free item at
		# full price, so every offer except Loyalty Point needs one.
		if self.offer != "Loyalty Point" and not self.discount_type:
			frappe.throw(_("Discount Type is required for a {0} offer").format(_(self.offer)))

	# ------------------------------------------------------------------
	# Combo offers
	# ------------------------------------------------------------------
	def validate_combo(self):
		if self.apply_on != COMBO or self.offer != COMBO:
			frappe.throw(_("A Combo offer must have both Apply On and Promo Type set to Combo"))

		self.validate_combo_value()
		self.validate_combo_slots()
		self.warn_about_max_discount()

	def validate_combo_value(self):
		if self.combo_price_type not in (COMBO_PRICE_FIXED, COMBO_PRICE_PERCENT):
			frappe.throw(_("Combo Pricing is required for a Combo offer"))

		value = flt(self.combo_value)
		if value <= 0:
			frappe.throw(_("Combo Value must be more than zero"))
		if self.combo_price_type == COMBO_PRICE_PERCENT and value > 100:
			frappe.throw(_("Combo Value cannot be more than 100 when Combo Pricing is Set Percentage Off"))

		if self.combo_priority in (None, ""):
			self.combo_priority = 10
		elif cint(self.combo_priority) < 0:
			frappe.throw(_("Priority cannot be negative"))

	def validate_combo_slots(self):
		rows = self.get("combo_slots") or []
		if not rows:
			frappe.throw(_("Add at least one slot to the Combo"))

		# slot_no -> {"qty": int, "label": str, "idx": first row idx}
		slots: dict[int, dict] = {}
		for row in rows:
			if row.apply_on == "Item Code":
				if not row.item:
					frappe.throw(_("Row #{0}: Item is required when Apply On is Item Code").format(row.idx))
			elif row.apply_on == "Item Group":
				if not row.item_group:
					frappe.throw(
						_("Row #{0}: Item Group is required when Apply On is Item Group").format(row.idx)
					)
			else:
				frappe.throw(_("Row #{0}: Apply On must be Item Code or Item Group").format(row.idx))

			if cint(row.slot_no) <= 0:
				frappe.throw(_("Row #{0}: Slot No must be a whole number above zero").format(row.idx))

			qty = flt(row.qty)
			if qty <= 0 or qty != cint(qty):
				frappe.throw(_("Row #{0}: Qty must be a whole number above zero").format(row.idx))
			row.qty = cint(qty)

			slot_no = cint(row.slot_no)
			label = (row.slot_label or "").strip()
			slot = slots.setdefault(slot_no, {"qty": row.qty, "label": label, "idx": row.idx})
			if row.qty != slot["qty"]:
				frappe.throw(
					_("Row #{0}: Qty must be the same on every row of slot {1} (row #{2} has {3})").format(
						row.idx, slot_no, slot["idx"], slot["qty"]
					)
				)
			if label != slot["label"]:
				frappe.throw(
					_("Row #{0}: Slot Label must be the same on every row of slot {1} (row #{2})").format(
						row.idx, slot_no, slot["idx"]
					)
				)

		if sum(s["qty"] for s in slots.values()) < 2:
			frappe.throw(
				_(
					"A Combo needs at least 2 units in total. Add another slot, or raise the Qty "
					"of the slot (a single slot with Qty 3 is a valid multi-buy)."
				)
			)

	def warn_about_max_discount(self):
		"""Warn, never block: an Item max_discount can make the POS skip the combo."""
		items: set[str] = set()
		for row in self.combo_slots:
			if row.apply_on == "Item Code" and row.item:
				items.add(row.item)

		groups = {
			row.item_group for row in self.combo_slots if row.apply_on == "Item Group" and row.item_group
		}
		group_names: set[str] = set()
		for group in groups:
			group_names.add(group)
			group_names.update(get_descendants_of("Item Group", group))

		filters = {"max_discount": [">", 0], "disabled": 0}
		or_filters = []
		if items:
			or_filters.append(["name", "in", list(items)])
		if group_names:
			or_filters.append(["item_group", "in", list(group_names)])
		if not or_filters:
			return

		limited = frappe.get_all(
			"Item",
			filters=filters,
			or_filters=or_filters,
			fields=["name", "max_discount"],
			order_by="name",
			limit=6,
		)
		if not limited:
			return

		shown = ", ".join(f"{d.name} ({flt(d.max_discount):g}%)" for d in limited[:5])
		more = " " + _("and more") if len(limited) > 5 else ""
		frappe.msgprint(
			_(
				"These items have a max discount set, so the POS may skip this combo for them "
				"when its discount is higher: {0}{1}"
			).format(shown, more),
			title=_("Max discount on combo items"),
			indicator="orange",
		)
