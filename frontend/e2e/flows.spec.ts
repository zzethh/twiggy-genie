import { expect, test } from "@playwright/test";
import { demoLogin, genie, openOrders, say } from "./helpers";

test("browse restaurants, open a menu and add a dish to the cart", async ({ page }) => {
  await demoLogin(page, { diet: "nonveg", city: "Mumbai" });
  await expect(page.getByRole("article").first()).toBeVisible();
  await page.getByLabel("Search for a dish").fill("biryani");
  await expect(page.getByRole("status").filter({ hasText: /restaurants$/ })).toBeVisible();
  await page.getByRole("button", { name: /View menu of/ }).first().click();
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await page.getByRole("button", { name: /^Add .* to cart$/ }).first().click();
  await expect(page.getByText("Added to your cart.")).toBeVisible();
  await page.getByRole("button", { name: /Cart \(1\)/ }).first().click();
  await expect(page.getByRole("heading", { name: "Your cart" })).toBeVisible();
  await expect(page.getByRole("list").filter({ has: page.getByRole("button", { name: /Remove/ }) })).toBeVisible();
});

test("an ambiguous reply never places an order; an explicit yes does, exactly once", async ({ page }) => {
  await demoLogin(page, { diet: "nonveg", city: "Mumbai" });
  await say(page, "chicken biryani for two");
  const preview = genie(page).getByRole("region", { name: "Order preview" });
  await expect(preview).toBeVisible();
  await expect(preview).toContainText("Total");
  await expect(genie(page).getByText("What I checked").first()).toBeVisible();

  for (const vague of ["looks good", "what's the total?", "maybe"]) await say(page, vague);
  await expect(genie(page).getByText(/Reply “yes” to place|still waiting/).last()).toBeVisible();
  await openOrders(page);
  await expect(page.getByText("No orders yet.")).toBeVisible();

  await page.getByRole("button", { name: /^Browse/ }).first().click();
  await genie(page).getByRole("button", { name: "Yes, place this order" }).last().click();
  await expect(genie(page).getByRole("region", { name: "Order placed" })).toBeVisible();
  await openOrders(page);
  await expect(page.getByTestId(/^status-/)).toHaveCount(1);
  await expect(page.getByTestId(/^status-/)).toHaveText("Order placed");
});

test("allergen safety: no suggested dish lists the user's allergen, and the constraint persists", async ({ page }) => {
  await demoLogin(page, { diet: "veg", city: "Pune", allergens: ["peanuts"] });
  await say(page, "Show dishes without peanuts");
  const list = genie(page).getByRole("list", { name: "Recommendations" });
  await expect(list).toBeVisible();
  await expect(list).not.toContainText(/Contains:[^\n]*peanut/i);
  await say(page, "Show cheaper options");
  await expect(genie(page).getByRole("list", { name: "Recommendations" }).last()).not.toContainText(/Contains:[^\n]*peanut/i);
  await openOrders(page);
  await expect(page.getByText("No orders yet.")).toBeVisible(); // suggestions are never added automatically
});

test("a large order needs two separate confirmations", async ({ page }) => {
  await demoLogin(page, { diet: "veg", city: "Mumbai", budget: "400" });
  await say(page, "order 12 paneer biryanis for the office");
  await expect(genie(page).getByText(/confirm a second time/).first()).toBeVisible();
  await genie(page).getByRole("button", { name: "Yes, place this order" }).click();
  const second = genie(page).getByRole("region", { name: "Second confirmation" });
  await expect(second).toBeVisible();
  await expect(second).toContainText("Nothing has been placed yet");
  await openOrders(page);
  await expect(page.getByText("No orders yet.")).toBeVisible();
  await page.getByRole("button", { name: /^Browse/ }).first().click();
  await second.getByRole("button", { name: /^Yes, place it for/ }).click();
  await expect(genie(page).getByRole("region", { name: "Order placed" })).toBeVisible();
});

test("missing data is explained honestly and alternatives are never auto-added", async ({ page }) => {
  await demoLogin(page, { diet: "nonveg", city: "Delhi" });
  await say(page, "highest protein meal");
  await expect(genie(page).getByText(/don't have nutrition information/)).toBeVisible();
  await expect(genie(page).getByText(/won't guess numbers/)).toBeVisible();
  await say(page, "chicken biryani");
  await expect(genie(page).getByText(/couldn't find anything/)).toBeVisible();
  await expect(genie(page).getByText(/not what you asked for/)).toBeVisible();
  await page.getByRole("button", { name: /Cart/ }).first().click();
  await expect(page.getByText("Your cart is empty.")).toBeVisible();
});

test("a dropped stream is recovered from the server and the order is not duplicated", async ({ page }) => {
  await demoLogin(page, { diet: "nonveg", city: "Mumbai" });
  await say(page, "chicken biryani for two");
  await expect(genie(page).getByRole("region", { name: "Order preview" })).toBeVisible();

  let calls = 0;
  await page.route("**/api/agent/chat/stream", async (route) => {
    calls += 1;
    const real = await route.fetch(); // the server really does the work
    const text = await real.text();
    const firstFrame = text.split("\n\n")[0] + "\n\n"; // ...but the browser only gets the first frame
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: firstFrame });
  });
  await genie(page).getByRole("button", { name: "Yes, place this order" }).click();
  await expect(genie(page).getByRole("region", { name: "Order placed" })).toBeVisible({ timeout: 30_000 });
  expect(calls).toBe(1); // nothing was resent
  await openOrders(page);
  await expect(page.getByTestId(/^status-/)).toHaveCount(1);
  await expect(page.getByTestId(/^status-/)).toHaveText("Order placed");
});

test("signing out clears the session and returns to sign-in", async ({ page }) => {
  await demoLogin(page, {});
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Twiggy Genie" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "Sign in" })).toBeVisible(); // reload also logs out: the token is memory-only
});
