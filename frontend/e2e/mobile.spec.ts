import { expect, test } from "@playwright/test";
import { demoLogin, genie, say } from "./helpers";

const noSideScroll = async (page: import("@playwright/test").Page) => {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  expect(await page.evaluate(() => window.innerWidth)).toBe(page.viewportSize()!.width); // the page never forces the phone to zoom out
};

test("phone layout: bottom navigation, chat-first ordering, no horizontal scroll", async ({ page }) => {
  await demoLogin(page, { diet: "nonveg", city: "Mumbai" });
  await noSideScroll(page);
  const nav = page.getByRole("navigation", { name: "Sections" });
  await expect(nav).toBeVisible();
  await expect(page.getByRole("region", { name: "Genie assistant" })).toBeHidden(); // browsing first
  await nav.getByRole("button", { name: "Genie" }).click();
  await expect(genie(page)).toBeVisible();
  await say(page, "chicken biryani for two");
  const preview = genie(page).getByRole("region", { name: "Order preview" });
  await expect(preview).toBeVisible();
  await noSideScroll(page);
  const yes = genie(page).getByRole("button", { name: "Yes, place this order" });
  const box = await yes.boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(36); // comfortably tappable
  await yes.click();
  await expect(genie(page).getByRole("region", { name: "Order placed" })).toBeVisible();
  await nav.getByRole("button", { name: "Orders" }).click();
  await expect(page.getByRole("heading", { name: "Your orders" })).toBeVisible();
  await expect(page.getByTestId(/^status-/)).toHaveCount(1);
  await expect(page.getByTestId(/^status-/)).toHaveText("Order placed");
  await noSideScroll(page);
  await nav.getByRole("button", { name: /Cart/ }).click();
  await expect(page.getByText("Your cart is empty.")).toBeVisible();
});
