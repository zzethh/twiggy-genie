import { allergenLabel, formatPrice, formatRupees, isFinalStatus, statusLabel } from "./format";

test("formats integer paise as Indian rupees without inventing decimals", () => {
  expect(formatPrice(28600)).toBe("₹286");
  expect(formatPrice(24950)).toBe("₹249.50");
  expect(formatPrice(200000)).toBe("₹2,000");
  expect(formatPrice(123456700)).toBe("₹12,34,567");
  expect(formatPrice(0)).toBe("₹0");
});

test("agent payloads in rupees format the same way", () => {
  expect(formatRupees(686)).toBe("₹686");
  expect(formatRupees(1234.5)).toBe("₹1,234.50");
});

test("allergen and status labels never invent meaning", () => {
  expect(allergenLabel("tree_nut")).toBe("tree nuts");
  expect(allergenLabel("sesame")).toBe("sesame");
  expect(statusLabel("OUT_FOR_DELIVERY")).toBe("Out for delivery");
  expect(statusLabel("SOMETHING_ELSE")).toBe("Status unknown");
  expect(isFinalStatus("DELIVERED") && isFinalStatus("CANCELLED") && !isFinalStatus("PLACED")).toBe(true);
});
