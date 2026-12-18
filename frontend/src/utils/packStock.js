/**
 * Physical packs (Product Bundle): what a cart asks of the shelf.
 *
 * A pack line is one cart line with `is_bundle = 1` and `bundle_items`
 * (`[{item_code, item_name, qty, conversion_factor, actual_qty?}]`, one pack
 * of each child). The pack has no stock; its children do. So the stock check
 * has to add up, per child, what every pack line takes plus what loose lines
 * of the same item take, and compare that with the child's stock.
 *
 * `actual_qty` on a child is only present once the server computed stock
 * (get_items_details always does). A child without a number is unknown, not
 * zero, and is never reported short.
 */

const isLive = (line) => line && !line.posa_deleted;

const lineStockQty = (line) => {
	const stockQty = Number(line.stock_qty);
	if (Number.isFinite(stockQty) && stockQty !== 0) return Math.abs(stockQty);
	return Math.abs(Number(line.qty) || 0);
};

/** One-line text for the cart: "Men's Sandals ×1, Crew Neck T-Shirt ×2". */
export function packContentsText(line) {
	if (!line || !line.is_bundle || !Array.isArray(line.bundle_items)) return "";
	return line.bundle_items
		.map((child) => `${child.item_name || child.item_code} ×${Number(child.qty) || 0}`)
		.join(", ");
}

/**
 * Children that the cart takes more of than the warehouse holds.
 * Returns `[{item_code, item_name, required, available}]`, empty when fine.
 * Only children that sit in at least one pack are looked at: the existing
 * check already covers items that are only ever sold loose.
 */
export function packShortages(lines) {
	const live = (lines || []).filter(isLive);
	const demand = new Map();

	for (const line of live) {
		if (!line.is_bundle || !Array.isArray(line.bundle_items)) continue;
		const packQty = lineStockQty(line);
		for (const child of line.bundle_items) {
			const perPack = (Number(child.qty) || 0) * (Number(child.conversion_factor) || 1);
			const entry = demand.get(child.item_code) || {
				item_code: child.item_code,
				item_name: child.item_name || child.item_code,
				required: 0,
				available: undefined,
			};
			entry.required += packQty * perPack;
			if (Number.isFinite(Number(child.actual_qty)) && child.actual_qty !== null) {
				entry.available = Number(child.actual_qty);
			}
			demand.set(child.item_code, entry);
		}
	}

	if (!demand.size) return [];

	// Loose lines of an item that is also inside a pack share the same stock.
	for (const line of live) {
		if (line.is_bundle || !demand.has(line.item_code)) continue;
		demand.get(line.item_code).required += lineStockQty(line);
	}

	return [...demand.values()].filter(
		(entry) => entry.available !== undefined && entry.required > entry.available,
	);
}
