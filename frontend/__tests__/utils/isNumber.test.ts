import { describe, expect, it } from "vitest";
import format from "@/utils/format";

const isNumber = format.methods.isNumber;

describe("isNumber rule", () => {
	it.each(["3", "3.00", "-2.50", "1,234.50", "1.234,50", "1,23,456.00", "1'234.5", "1,5"])("accepts %s", (v) => {
		expect(isNumber(v)).toBe(true);
	});

	it.each(["", "abc", "12a", "1..2", "1,,2", ".5", "--1"])("rejects %s", (v) => {
		expect(isNumber(v)).toBe("invalid number");
	});
});
