import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { demoLogin, say } from "./helpers";

const scan = async (page: import("@playwright/test").Page) => {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s), e.g. ${v.nodes[0]?.target}`)).toEqual([]);
};

test("sign-in screen has no WCAG A/AA violations", async ({ page }) => {
  await page.goto("/");
  await scan(page);
  await page.getByRole("tab", { name: "Create account" }).click();
  await scan(page);
});

test("browse, menu, chat with a preview, cart and orders have no WCAG A/AA violations", async ({ page }) => {
  await demoLogin(page, { diet: "veg", city: "Mumbai", allergens: ["peanuts"] });
  await expect(page.getByRole("article").first()).toBeVisible();
  await scan(page);
  await say(page, "order 12 paneer biryanis for the office");
  await expect(page.getByRole("region", { name: "Order preview" })).toBeVisible();
  await scan(page);
  await page.getByRole("button", { name: "Yes, place this order" }).click();
  await expect(page.getByRole("region", { name: "Second confirmation" })).toBeVisible();
  await scan(page);
  await page.getByRole("button", { name: /View menu of/ }).first().click();
  await expect(page.getByRole("button", { name: /^Add .* to cart$/ }).first()).toBeVisible();
  await scan(page);
  await page.getByRole("button", { name: /^Cart/ }).first().click();
  await expect(page.getByRole("heading", { name: "Your cart" })).toBeVisible();
  await scan(page);
  await page.getByRole("button", { name: "Orders" }).first().click();
  await expect(page.getByRole("heading", { name: "Your orders" })).toBeVisible();
  await scan(page);
});
