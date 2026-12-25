import { expect, type Page } from "@playwright/test";

export type Demo = { diet?: string; city?: string; allergens?: string[]; budget?: string };

/** Signs in through the "Quick demo" tab (the dev token endpoint), the same path a reviewer would use. */
export async function demoLogin(page: Page, { diet = "nonveg", city = "Mumbai", allergens = [], budget }: Demo = {}) {
  await page.goto("/");
  await page.getByRole("tab", { name: "Quick demo" }).click();
  await page.getByLabel("City").selectOption(city);
  await page.getByLabel("Diet").selectOption(diet);
  for (const a of allergens) await page.getByLabel(a, { exact: true }).check();
  if (budget) await page.getByLabel(/Usual budget/).fill(budget);
  await page.getByRole("button", { name: "Start demo" }).click();
  await expect(page.getByRole("heading", { name: `Restaurants in ${city}` })).toBeVisible();
}

export async function say(page: Page, text: string) {
  const box = page.getByRole("textbox", { name: "Message Genie" });
  await expect(box).toBeEnabled();
  await box.fill(text);
  await box.press("Enter");
}

export const genie = (page: Page) => page.getByRole("region", { name: "Genie assistant" });

export async function openOrders(page: Page) {
  const nav = page.getByRole("navigation", { name: /Main|Sections/ }).filter({ has: page.getByRole("button", { name: "Orders" }) }).first();
  await nav.getByRole("button", { name: "Orders" }).click();
  await expect(page.getByRole("heading", { name: "Your orders" })).toBeVisible();
}
