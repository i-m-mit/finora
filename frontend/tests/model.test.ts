import { describe, it, expect } from "vitest";
import { blank, formatPaise, validate } from "../src/lib/model";
describe("profile", () => {
  it("validates Indian PAN and calendar dates", () => {
    const p = {
      ...blank(),
      name: "Synthetic User",
      dob: "2000-02-29",
      pan: "ABCDE1234F",
    };
    expect(validate(p)).toBe("");
    expect(validate({ ...p, dob: "2001-02-29" })).toContain("birth");
    expect(validate({ ...p, pan: "1234" })).toContain("PAN");
    expect(validate({ ...p, name: " " })).toContain("name");
  });
  it("formats integer paise beyond safe JS numbers", () => {
    expect(formatPaise("1250000000")).toBe("₹1,25,00,000.00");
    expect(formatPaise("-1")).toBe("−₹0.01");
    expect(formatPaise("9007199254740993")).toBe("₹9,00,71,99,25,47,409.93");
  });
});
