/**
 * Combo engine: pure, framework-free pricing of POS Offer "Combo" offers.
 *
 * Follows "POSpire Packs and Combos – Solution Design v2", sections 5.3 / 5.4.
 *
 * `computeCombos(lines, combos, opts)` never mutates its input. It returns a
 * new `lines` array (cart lines may be split or merged back), one `details`
 * row per applied combo, and `notes` that the Offers panel can show
 * ("Applied x2", "Add 1 Drink to get this", the reason a combo was skipped).
 *
 * The result is idempotent: feeding the returned `lines` back in gives the
 * same lines again, because the first step undoes everything an earlier run
 * did (discounts removed, split lines merged back) before recomputing.
 *
 * Cart line fields used (all plain values):
 *   posa_row_id, item_code, item_group, qty, price_list_rate, uom, batch_no,
 *   serial_no, max_discount, conversion_factor, posa_is_offer, posa_is_replace,
 *   posa_offers (JSON string of offer row ids), posa_offer_applied.
 * Fields the engine writes on combo lines:
 *   discount_amount (per unit), discount_percentage (0), rate,
 *   posa_offer_applied (1), posa_offers, posa_combo (offer name),
 *   posa_combo_title, posa_combo_row_id, posa_combo_split_from (split lines).
 */

const DEFAULT_PRECISION = 2;
const DEFAULT_PRIORITY = 10;

export const COMBO_NOTE = {
	APPLIED: "applied",
	NEAR_MISS: "near_miss",
	SKIPPED: "skipped",
	NEEDS_COUPON: "needs_coupon",
	NOT_MATCHED: "not_matched",
};

export const COMBO_SKIP = {
	NO_DISCOUNT: "no_discount",
	MAX_DISCOUNT: "max_discount",
};

export function comboRowId(offer) {
	return `combo-${offer.name}`;
}

/**
 * The items of a promo pack: a combo whose every slot holds exactly one specific item.
 * Returns `[{ item_code, qty, slot_label }]` (the same item in two slots is merged), or
 * `[]` when any slot is a group, a choice of several items, or when there are no slots.
 * The Offers panel shows an Add button only for combos with a non-empty list.
 */
export function comboPackItems(offer) {
	const slots = buildSlots(offer || {});
	if (!slots.length) return [];
	const items = new Map();
	for (const slot of slots) {
		const [row] = slot.rows;
		if (slot.rows.length !== 1 || row.apply_on !== "Item Code" || !row.item) return [];
		const found = items.get(row.item);
		if (found) found.qty += slot.qty;
		else items.set(row.item, { item_code: row.item, qty: slot.qty, slot_label: slot.label });
	}
	return [...items.values()];
}

/** Whether the cart still carries combo state (so the engine must run to clear it). */
export function hasComboState(lines) {
	return (lines || []).some(isComboLine);
}

function roundTo(value, precision) {
	const factor = 10 ** precision;
	// toPrecision first so 28.499999999999996 rounds like 28.5
	return Math.round(Number((value * factor).toPrecision(12))) / factor;
}

function parseIds(value) {
	if (Array.isArray(value)) return [...value];
	if (typeof value === "string" && value) {
		try {
			const parsed = JSON.parse(value);
			return Array.isArray(parsed) ? parsed : [];
		} catch {
			return [];
		}
	}
	return [];
}

function setQty(line, qty) {
	line.qty = qty;
	if (line.conversion_factor) {
		line.stock_qty = qty * line.conversion_factor;
	}
}

function splitSerials(line, take) {
	if (!line.serial_no || typeof line.serial_no !== "string") return null;
	const serials = line.serial_no.split("\n").filter(Boolean);
	return { taken: serials.slice(0, take).join("\n"), rest: serials.slice(take).join("\n") };
}

function isEligible(line) {
	const qty = Number(line.qty);
	return (
		!line.posa_is_offer &&
		!line.posa_is_replace &&
		Number.isInteger(qty) &&
		qty > 0 &&
		Number(line.price_list_rate) > 0
	);
}

/* ---------------------------------------------------------------- reset */

const COMBO_ID_PREFIX = "combo-";

/** True for a line that carries a combo, in memory or restored from a saved draft. */
function isComboLine(line) {
	return (
		!!line.posa_combo ||
		parseIds(line.posa_offers).some((id) => String(id).startsWith(COMBO_ID_PREFIX))
	);
}

function clearComboLine(line) {
	const ids = parseIds(line.posa_offers).filter((id) => !String(id).startsWith(COMBO_ID_PREFIX));
	line.posa_offers = JSON.stringify(ids);
	line.posa_offer_applied = ids.length ? 1 : 0;
	line.discount_amount = 0;
	line.discount_percentage = 0;
	if (line.price_list_rate) line.rate = line.price_list_rate;
	delete line.posa_combo;
	delete line.posa_combo_title;
	delete line.posa_combo_row_id;
}

function canMerge(origin, piece) {
	return (
		origin.item_code === piece.item_code &&
		(origin.uom || null) === (piece.uom || null) &&
		(origin.batch_no || null) === (piece.batch_no || null) &&
		Number(origin.price_list_rate) === Number(piece.price_list_rate) &&
		!!origin.posa_offer_applied === !!piece.posa_offer_applied &&
		(origin.posa_offers || "[]") === (piece.posa_offers || "[]")
	);
}

/** Step 1: take combo discounts off the lines and merge split lines back. */
function resetCombos(input) {
	const lines = input.map((line) => ({ ...line }));
	for (const line of lines) {
		if (isComboLine(line)) clearComboLine(line);
	}
	const byId = new Map(lines.map((line) => [line.posa_row_id, line]));
	const out = [];
	for (const line of lines) {
		if (line.posa_combo_split_from) {
			const origin = byId.get(line.posa_combo_split_from);
			if (origin && origin !== line && canMerge(origin, line)) {
				setQty(origin, Number(origin.qty) + Number(line.qty));
				if (origin.serial_no || line.serial_no) {
					origin.serial_no = [line.serial_no, origin.serial_no].filter(Boolean).join("\n");
				}
				continue;
			}
			delete line.posa_combo_split_from;
		}
		out.push(line);
	}
	return out;
}

/* -------------------------------------------------------------- matching */

function buildSlots(offer) {
	const slots = new Map();
	for (const row of offer.combo_slots || []) {
		const no = Number(row.slot_no);
		if (!slots.has(no)) {
			slots.set(no, {
				no,
				label: row.slot_label || `Slot ${no}`,
				qty: Math.max(1, Math.floor(Number(row.qty) || 1)),
				rows: [],
			});
		}
		slots.get(no).rows.push(row);
	}
	return [...slots.values()].sort((a, b) => a.no - b.no);
}

function lineMatchesSlot(line, slot) {
	return slot.rows.some((row) => {
		if (row.apply_on === "Item Code") return !!row.item && row.item === line.item_code;
		const groups = row.item_groups && row.item_groups.length ? row.item_groups : [row.item_group];
		return !!line.item_group && groups.includes(line.item_group);
	});
}

/** Free lines matching each slot, highest price_list_rate first. */
function matchLines(slots, free) {
	const matches = new Map();
	for (const slot of slots) {
		matches.set(
			slot.no,
			free
				.filter((line) => lineMatchesSlot(line, slot))
				.sort((a, b) => Number(b.price_list_rate) - Number(a.price_list_rate)),
		);
	}
	return matches;
}

function candidateCount(slot, matches) {
	return matches.get(slot.no).reduce((sum, line) => sum + Number(line.qty), 0);
}

/**
 * Try to claim `sets` sets: slots with the fewest candidates are filled first,
 * highest price first. Returns the units claimed per line and any shortfall.
 */
function fillSets(slots, matches, sets) {
	const left = new Map();
	const claims = new Map();
	const missing = [];
	const order = [...slots].sort(
		(a, b) => candidateCount(a, matches) - candidateCount(b, matches) || a.no - b.no,
	);
	for (const slot of order) {
		let need = slot.qty * sets;
		for (const line of matches.get(slot.no)) {
			if (!need) break;
			const available = left.has(line) ? left.get(line) : Number(line.qty);
			const take = Math.min(available, need);
			if (take > 0) {
				left.set(line, available - take);
				claims.set(line, (claims.get(line) || 0) + take);
				need -= take;
			}
		}
		if (need > 0) missing.push({ slot, qty: need });
	}
	return { ok: missing.length === 0, claims, missing };
}

function claimedTotal(claims) {
	let total = 0;
	for (const [line, qty] of claims) total += Number(line.price_list_rate) * qty;
	return total;
}

function discountFor(offer, normalTotal, sets, precision) {
	const value = Number(offer.combo_value) || 0;
	const raw =
		offer.combo_price_type === "Set Percentage Off"
			? (normalTotal * value) / 100
			: normalTotal - sets * value;
	return roundTo(raw, precision);
}

/** Saving per set at current prices; used only to order combos that tie on priority. */
function savingPerSet(offer, slots, free, precision) {
	const matches = matchLines(slots, free);
	const fill = fillSets(slots, matches, 1);
	if (!fill.ok) return 0;
	return discountFor(offer, claimedTotal(fill.claims), 1, precision);
}

/* ----------------------------------------------------------- application */

function defaultMakeId(base, counters) {
	const next = (counters.get(base) || 0) + 1;
	counters.set(base, next);
	return `${base}~c${next}`;
}

/** Move `qty` units of `line` into a new line placed just before it. */
function splitOff(out, line, qty, nextId) {
	const piece = { ...line };
	const base = line.posa_combo_split_from || line.posa_row_id;
	piece.posa_row_id = nextId(base);
	piece.posa_combo_split_from = base;
	const serials = splitSerials(line, qty);
	if (serials) {
		piece.serial_no = serials.taken;
		line.serial_no = serials.rest;
	}
	setQty(piece, qty);
	setQty(line, Number(line.qty) - qty);
	out.splice(out.indexOf(line), 0, piece);
	return piece;
}

/** Split off one unit that carries the rounding remainder, placed after `line`. */
function splitRemainderUnit(out, line, nextId) {
	const piece = { ...line };
	const base = line.posa_combo_split_from || line.posa_row_id;
	piece.posa_row_id = nextId(base);
	piece.posa_combo_split_from = base;
	const serials = splitSerials(line, Number(line.qty) - 1);
	if (serials) {
		line.serial_no = serials.taken;
		piece.serial_no = serials.rest;
	}
	setQty(piece, 1);
	setQty(line, Number(line.qty) - 1);
	out.splice(out.indexOf(line) + 1, 0, piece);
	return piece;
}

function markComboLine(line, offer, rowId, unitDiscount, precision) {
	line.discount_amount = unitDiscount;
	line.discount_percentage = 0;
	line.rate = roundTo(Number(line.price_list_rate) - unitDiscount, precision);
	line.posa_offer_applied = 1;
	line.posa_combo = offer.name;
	line.posa_combo_title = offer.title || offer.name;
	line.posa_combo_row_id = rowId;
	const ids = parseIds(line.posa_offers);
	if (!ids.includes(rowId)) ids.push(rowId);
	line.posa_offers = JSON.stringify(ids);
}

/**
 * Apply one accepted combo: split lines where only some units were claimed,
 * spread the discount by value share, and put the rounding remainder on the
 * last combo line (splitting a unit off it when it has more than one unit).
 * Returns the combo lines.
 */
function applyClaims(out, offer, claims, discount, normalTotal, precision, nextId) {
	const rowId = comboRowId(offer);
	let pieces = [];
	for (const [line, qty] of claims) {
		pieces.push(qty === Number(line.qty) ? line : splitOff(out, line, qty, nextId));
	}
	pieces.sort((a, b) => out.indexOf(a) - out.indexOf(b));

	const units = pieces.map((piece) => {
		const share = (discount * (Number(piece.price_list_rate) * piece.qty)) / normalTotal;
		return roundTo(share / piece.qty, precision);
	});
	const allocated = pieces.reduce((sum, piece, i) => sum + units[i] * piece.qty, 0);
	const remainder = roundTo(discount - allocated, precision);

	const lastIndex = pieces.length - 1;
	if (remainder !== 0) {
		const last = pieces[lastIndex];
		if (last.qty > 1) {
			const extra = splitRemainderUnit(out, last, nextId);
			pieces.push(extra);
			units.push(roundTo(units[lastIndex] + remainder, precision));
		} else {
			units[lastIndex] = roundTo(units[lastIndex] + remainder, precision);
		}
	}
	pieces.forEach((piece, i) => markComboLine(piece, offer, rowId, units[i], precision));
	return pieces;
}

/* ------------------------------------------------------------------ main */

/**
 * @param {Array<object>} lines   cart lines (not mutated)
 * @param {Array<object>} combos  POS Offers with apply_on "Combo", each with
 *                                combo_slots (as returned by get_offers)
 * @param {object} [opts]
 * @param {number} [opts.precision=2]  currency precision
 * @param {(offer: object) => boolean} [opts.couponOk]  false when a
 *        coupon-based combo has no coupon in the cart
 * @param {(base: string) => string} [opts.makeId]  row id for a split line
 * @returns {{ lines: object[], details: object[], notes: object[], savings: number }}
 */
export function computeCombos(lines, combos, opts = {}) {
	const precision = opts.precision ?? DEFAULT_PRECISION;
	const couponOk = opts.couponOk || (() => true);
	const counters = new Map();
	const nextId = opts.makeId || ((base) => defaultMakeId(base, counters));

	const out = resetCombos(lines || []);
	const details = [];
	const notes = [];
	let savings = 0;

	const active = (combos || []).filter((offer) => offer && offer.apply_on === "Combo");
	const prepared = active.map((offer) => ({ offer, slots: buildSlots(offer) }));
	const initialFree = out.filter(isEligible);
	for (const entry of prepared) {
		entry.saving = savingPerSet(entry.offer, entry.slots, initialFree, precision);
	}
	prepared.sort((a, b) => {
		const pa = a.offer.combo_priority ?? DEFAULT_PRIORITY;
		const pb = b.offer.combo_priority ?? DEFAULT_PRIORITY;
		return pa - pb || b.saving - a.saving || String(a.offer.name).localeCompare(String(b.offer.name));
	});

	for (const { offer, slots } of prepared) {
		const note = {
			offer: offer.name,
			title: offer.title || offer.name,
			pack_items: comboPackItems(offer),
		};
		if (!slots.length) continue;
		if (!couponOk(offer)) {
			notes.push({ ...note, state: COMBO_NOTE.NEEDS_COUPON });
			continue;
		}

		const free = out.filter((line) => isEligible(line) && !line.posa_combo);
		const matches = matchLines(slots, free);

		const maxSets = Math.min(
			...slots.map((slot) => Math.floor(candidateCount(slot, matches) / slot.qty)),
		);
		let fill = null;
		let sets = 0;
		for (let tryingSets = maxSets; tryingSets >= 1; tryingSets--) {
			const attempt = fillSets(slots, matches, tryingSets);
			if (attempt.ok) {
				fill = attempt;
				sets = tryingSets;
				break;
			}
		}

		if (!fill) {
			const one = fillSets(slots, matches, 1);
			const missingUnits = one.missing.reduce((sum, m) => sum + m.qty, 0);
			if (missingUnits === 1) {
				const [short] = one.missing;
				notes.push({
					...note,
					state: COMBO_NOTE.NEAR_MISS,
					missing: { slot_no: short.slot.no, slot_label: short.slot.label, qty: 1 },
				});
			} else {
				notes.push({ ...note, state: COMBO_NOTE.NOT_MATCHED });
			}
			continue;
		}

		const normalTotal = claimedTotal(fill.claims);
		const discount = discountFor(offer, normalTotal, sets, precision);
		if (discount <= 0) {
			notes.push({ ...note, state: COMBO_NOTE.SKIPPED, reason: COMBO_SKIP.NO_DISCOUNT, sets });
			continue;
		}
		const percent = (discount / normalTotal) * 100;
		const limited = [...fill.claims.keys()].find(
			(line) => Number(line.max_discount) > 0 && percent > Number(line.max_discount) + 1e-9,
		);
		if (limited) {
			notes.push({
				...note,
				state: COMBO_NOTE.SKIPPED,
				reason: COMBO_SKIP.MAX_DISCOUNT,
				item_code: limited.item_code,
				max_discount: Number(limited.max_discount),
				sets,
			});
			continue;
		}

		const pieces = applyClaims(out, offer, fill.claims, discount, normalTotal, precision, nextId);
		details.push({
			offer_name: offer.name,
			offer: "Combo",
			apply_on: "Combo",
			row_id: comboRowId(offer),
			items: pieces.map((piece) => piece.posa_row_id),
			combo_sets: sets,
			coupon: offer.coupon || null,
			offer_applied: 1,
		});
		notes.push({ ...note, state: COMBO_NOTE.APPLIED, sets, discount });
		savings = roundTo(savings + discount, precision);
	}

	return { lines: out, details, notes, savings };
}
