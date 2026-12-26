import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CartSummary, OrderPreviewCard, PlacedOrderCard, RecommendationCard, SecondConfirmation, ToolTrace, UnknownOutcome } from "./cards";
import { DishCard, RestaurantCard } from "../restaurant/cards";
import { option, preview, renderWithClient } from "../../test/utils";
import { listOrders } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import type { Dish, Order, Restaurant } from "../../types";

vi.mock("../../api/endpoints", async (orig) => ({ ...(await orig<typeof import("../../api/endpoints")>()), listOrders: vi.fn() }));
const orders = vi.mocked(listOrders);

const dish = (over: Partial<Dish> = {}): Dish => ({
  id: "D0001", restaurant_id: "R001", name: "Mysore Masala Dosa", veg_type: "veg", jain_friendly: false, spice_level: 4, allergens: ["peanut", "dairy"],
  price_paise: 34300, prep_minutes: 10, eta_minutes: 37, rating: 4.1, is_available: true, safe_for_user: true, violations: [], ...over,
});
const restaurant = (over: Partial<Restaurant> = {}): Restaurant => ({
  id: "R001", name: "Chaat Hub 1", city: "Bengaluru", cuisine: "South Indian", rating: 4.7, price_band: 2, is_open: true, open_hours: "10:00-23:00",
  distance_km: 8.7, eta_minutes: 37, matching_dishes: 18, ...over,
});

describe("dish and restaurant cards", () => {
  test("a dish shows only real fields, highlights the user's allergens and can be added", async () => {
    const onAdd = vi.fn();
    render(<DishCard d={dish()} cuisine="South Indian" myAllergens={["peanut"]} canOrder pending={false} onAdd={onAdd} />);
    expect(screen.getByText("₹343")).toBeInTheDocument();
    expect(screen.getByText(/peanuts \(yours\)/)).toBeInTheDocument();
    expect(screen.getByText("Vegetarian")).toBeInTheDocument();
    expect(screen.getByText("Hot")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add Mysore Masala Dosa to cart" }));
    expect(onAdd).toHaveBeenCalledWith("D0001");
  });

  test("unknown allergen data is shown as unknown, never as none", () => {
    render(<DishCard d={dish({ allergens: null })} cuisine="x" myAllergens={[]} canOrder pending={false} onAdd={vi.fn()} />);
    expect(screen.getByText("Allergen data not available")).toBeInTheDocument();
    expect(screen.queryByText(/No listed allergens/)).toBeNull();
  });

  test("an unsafe, unavailable or closed dish cannot be added, and says why", () => {
    const { rerender } = render(<DishCard d={dish({ safe_for_user: false, violations: [{ code: "ALLERGEN_PRESENT", detail: "Contains peanut." }] })} cuisine="x" myAllergens={["peanut"]} canOrder pending={false} onAdd={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Add Mysore/ })).toBeDisabled();
    expect(screen.getByText(/Not suitable for you: Contains peanut\./)).toBeInTheDocument();
    rerender(<DishCard d={dish({ is_available: false })} cuisine="x" myAllergens={[]} canOrder pending={false} onAdd={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Add Mysore/ })).toBeDisabled();
    expect(screen.getByText("Currently unavailable")).toBeInTheDocument();
    rerender(<DishCard d={dish()} cuisine="x" myAllergens={[]} canOrder={false} pending={false} onAdd={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Add Mysore/ })).toBeDisabled();
  });

  test("a pending add disables the button to prevent double clicks", () => {
    render(<DishCard d={dish()} cuisine="x" myAllergens={[]} canOrder pending onAdd={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Add Mysore/ })).toBeDisabled();
  });

  test("restaurant card shows real metadata and the open state in words", () => {
    const { rerender } = render(<RestaurantCard r={restaurant()} onOpen={vi.fn()} />);
    expect(screen.getByText("Chaat Hub 1")).toBeInTheDocument();
    expect(screen.getByText("Open now")).toBeInTheDocument();
    expect(screen.getByText(/8.7 km away/)).toBeInTheDocument();
    expect(screen.getByText(/about 37 min/)).toBeInTheDocument();
    rerender(<RestaurantCard r={restaurant({ is_open: false })} onOpen={vi.fn()} />);
    expect(screen.getByText("Closed, can't take orders")).toBeInTheDocument();
  });
});

describe("chat cards", () => {
  test("recommendation actions send agent messages and only when enabled", async () => {
    const send = vi.fn();
    const { rerender } = render(<ul><RecommendationCard o={option(2)} enabled onSend={send} /></ul>);
    await userEvent.click(screen.getByRole("button", { name: /Add option 2/ }));
    await userEvent.click(screen.getByRole("button", { name: /Details of option 2/ }));
    expect(send.mock.calls).toEqual([["add option 2"], ["what about option 2"]]);
    rerender(<ul><RecommendationCard o={option(2)} enabled={false} onSend={send} /></ul>);
    expect(screen.queryByRole("button", { name: /Add option 2/ })).toBeNull(); // stale list: no buttons
    expect(screen.queryByText(/buy now/i)).toBeNull();
  });

  test("recommendation shows warnings and unknown allergen data", () => {
    render(<ul><RecommendationCard o={option(1, { allergens: null, warnings: ["Allergen information is not available for this dish."] })} enabled onSend={vi.fn()} /></ul>);
    expect(screen.getByText("Allergen data not available")).toBeInTheDocument();
    expect(screen.getByText("Allergen information is not available for this dish.")).toBeInTheDocument();
    expect(screen.getByText(/Why: rated 4.2/)).toBeInTheDocument();
  });

  test("the preview shows backend figures and the first confirmation only while it is current", async () => {
    const send = vi.fn();
    const pending = { stage: "first" as const, total: 686, requires_second: false };
    const { rerender } = render(<OrderPreviewCard p={preview()} pending={pending} active busy={false} onSend={send} />);
    expect(screen.getByText("Total").nextSibling).toHaveTextContent("₹686");
    expect(screen.getByText("2 × Mysore Masala Dosa")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, place this order" }));
    expect(send).toHaveBeenCalledWith("yes");
    await userEvent.click(screen.getByRole("button", { name: "No, don't place it" }));
    expect(send).toHaveBeenLastCalledWith("no");
    rerender(<OrderPreviewCard p={preview()} pending={pending} active={false} busy={false} onSend={send} />);
    expect(screen.queryByRole("button", { name: "Yes, place this order" })).toBeNull();
    expect(screen.getByText("This preview is no longer current.")).toBeInTheDocument();
  });

  test("confirmation buttons are disabled while a request is in flight", () => {
    render(<OrderPreviewCard p={preview()} pending={{ stage: "first", total: 686, requires_second: false }} active busy onSend={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Yes, place this order" })).toBeDisabled();
  });

  test("the second confirmation is a separate card with the exact total, and the first card has no yes button for it", async () => {
    const send = vi.fn();
    const second = { stage: "second" as const, total: 2208, requires_second: true };
    render(<><OrderPreviewCard p={preview({ total: 2208, requires_reconfirmation: true, reconfirm_reasons: ["HIGH_VALUE", "OVER_BUDGET"] })} pending={second} active busy={false} onSend={send} /><SecondConfirmation pending={second} busy={false} onSend={send} /></>);
    expect(screen.queryByRole("button", { name: "Yes, place this order" })).toBeNull();
    expect(screen.getByText(/confirm a second time/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing has been placed yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, place it for ₹2,208" }));
    expect(send).toHaveBeenCalledWith("yes");
  });

  test("a placed order is shown from the backend's order, with a way to track it", async () => {
    orders.mockResolvedValue({ items: [], total: 0 } as never);
    const open = vi.fn();
    renderWithClient(<PlacedOrderCard o={{ order_id: "ORD-1", status: "PLACED", restaurant: { id: "R001", name: "Chaat Hub 1" }, items: preview().items, total: 686, eta_minutes: 37 }} onOpenOrders={open} />);
    expect(screen.getByText("Order ORD-1 placed")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Track this order" }));
    expect(open).toHaveBeenCalled();
  });

  test("an unknown placement outcome is described honestly", () => {
    render(<UnknownOutcome onOpenOrders={vi.fn()} />);
    expect(screen.getByText(/couldn't be confirmed\. It has not been retried/)).toBeInTheDocument();
    expect(screen.queryByText(/failed/i)).toBeNull();
  });

  test("cart summary and tool trace render real data", () => {
    render(<><CartSummary cart={{ is_empty: false, restaurant: { id: "R001", name: "Chaat Hub 1" }, items: preview().items, total: 686, cart_version: 2 }} /><ToolTrace calls={[{ tool: "search_restaurants", ok: true, error_code: null, ms: 12 }, { tool: "place_order", ok: false, error_code: "STALE_PREVIEW", ms: 5 }]} /></>);
    expect(screen.getByText(/Cart · Chaat Hub 1/)).toBeInTheDocument();
    expect(screen.getByText(/Searched restaurants: done/)).toBeInTheDocument();
    expect(screen.getByText(/Placed the order: did not succeed \(STALE_PREVIEW\)/)).toBeInTheDocument();
  });

  test("model-written text is rendered as text, never as HTML", () => {
    render(<ul><RecommendationCard o={option(1, { dish_name: "<img src=x onerror=alert(1)>", reason: "<b>bold</b>" })} enabled onSend={vi.fn()} /></ul>);
    expect(document.querySelector("img")).toBeNull();
    expect(screen.getByText(/<img src=x/)).toBeInTheDocument();
  });
});


describe("placed-order card keeps its status consistent with the backend", () => {
  const placed = (id: string, status = "PLACED") => ({ order_id: id, status, restaurant: { id: "R001", name: "Chaat Hub 1" }, items: preview().items, total: 686, eta_minutes: 37 });
  const listed = (id: string, status: string) => ({ id, status }) as unknown as Order;
  beforeEach(() => { orders.mockReset(); });

  test("shows the status from the orders list when it differs from the one at placement", async () => {
    orders.mockResolvedValue({ items: [listed("ORD-1", "PREPARING")], total: 1 } as never);
    renderWithClient(<PlacedOrderCard o={placed("ORD-1")} onOpenOrders={vi.fn()} />);
    expect(await screen.findByText(/Being prepared/)).toBeInTheDocument();
    expect(screen.queryByText(/Order placed ·/)).toBeNull();
  });

  test("two orders are independent and a delivered order drops the delivery estimate", async () => {
    orders.mockResolvedValue({ items: [listed("ORD-1", "DELIVERED"), listed("ORD-2", "ACCEPTED")], total: 2 } as never);
    renderWithClient(<><PlacedOrderCard o={placed("ORD-1")} onOpenOrders={vi.fn()} /><PlacedOrderCard o={placed("ORD-2")} onOpenOrders={vi.fn()} /></>);
    await waitFor(() => expect(screen.getByTestId("card-status-ORD-1")).toHaveTextContent("Delivered"));
    expect(screen.getByTestId("card-status-ORD-1")).not.toHaveTextContent("about");
    expect(screen.getByTestId("card-status-ORD-2")).toHaveTextContent("Accepted by the restaurant");
    expect(screen.getByTestId("card-status-ORD-2")).toHaveTextContent("about 37 min");
  });

  test("a failed refresh keeps the last known status and says it may be out of date; nothing is invented", async () => {
    orders.mockRejectedValue(new ApiError(503, "UNAVAILABLE", "down"));
    renderWithClient(<PlacedOrderCard o={placed("ORD-1")} onOpenOrders={vi.fn()} />);
    await waitFor(() => expect(screen.getByTestId("card-status-ORD-1")).toHaveTextContent("may be out of date"));
    expect(screen.getByTestId("card-status-ORD-1")).toHaveTextContent("Order placed");
  });

  test("an order missing from the list keeps the status it was placed with", async () => {
    orders.mockResolvedValue({ items: [listed("ORD-9", "DELIVERED")], total: 1 } as never);
    renderWithClient(<PlacedOrderCard o={placed("ORD-1")} onOpenOrders={vi.fn()} />);
    await waitFor(() => expect(orders).toHaveBeenCalled());
    expect(screen.getByTestId("card-status-ORD-1")).toHaveTextContent("Order placed");
  });
});
