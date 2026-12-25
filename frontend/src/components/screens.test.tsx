import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CartView } from "./cart/CartView";
import { OrdersView } from "./orders/OrdersView";
import { renderWithClient } from "../test/utils";
import type { Cart, Order } from "../types";

vi.mock("../api/endpoints", async (orig) => ({ ...(await orig<typeof import("../api/endpoints")>()), getCart: vi.fn(), setQuantity: vi.fn(), removeFromCart: vi.fn(), clearCart: vi.fn(), listOrders: vi.fn(), cancelOrder: vi.fn() }));
import * as api from "../api/endpoints";

const line = { dish_id: "D1", name: "Paneer Biryani", quantity: 2, unit_price_paise: 28600, line_total_paise: 57200, is_available: true, safe_for_user: true, violations: [] };
const cart = (over: Partial<Cart> = {}): Cart => ({ restaurant: { id: "R1", name: "Masala Cafe", is_open: true }, items: [line], subtotal_paise: 57200, delivery_fee_paise: 0, total_paise: 57200, eta_minutes: 40, cart_version: 3, ...over });

describe("cart", () => {
  beforeEach(() => vi.resetAllMocks());

  test("shows the backend's cart and totals", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart());
    renderWithClient(<CartView onCheckout={vi.fn()} />);
    expect(await screen.findByText("Paneer Biryani")).toBeInTheDocument();
    expect(screen.getByText("Total").nextSibling).toHaveTextContent("₹572");
    expect(screen.queryByText("Delivery")).toBeNull(); // no invented charge
  });

  test("changing quantity calls the backend and shows its answer, with controls locked meanwhile", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart());
    let resolve!: (c: Cart) => void;
    vi.mocked(api.setQuantity).mockReturnValue(new Promise((r) => { resolve = r; }));
    renderWithClient(<CartView onCheckout={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Increase quantity of Paneer Biryani" }));
    expect(api.setQuantity).toHaveBeenCalledWith("D1", 3);
    expect(screen.getByRole("button", { name: "Increase quantity of Paneer Biryani" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Clear cart" })).toBeDisabled();
    resolve(cart({ items: [{ ...line, quantity: 3, line_total_paise: 85800 }], total_paise: 85800, subtotal_paise: 85800 }));
    await waitFor(() => expect(screen.getByText("Total").nextSibling).toHaveTextContent("₹858"));
  });

  test("an empty cart explains what to do", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart({ items: [], restaurant: null, total_paise: 0, subtotal_paise: 0 }));
    renderWithClient(<CartView onCheckout={vi.fn()} />);
    expect(await screen.findByText("Your cart is empty.")).toBeInTheDocument();
  });

  test("unavailable items and closed restaurants block checkout", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart({ items: [{ ...line, is_available: false }], restaurant: { id: "R1", name: "Masala Cafe", is_open: false } }));
    renderWithClient(<CartView onCheckout={vi.fn()} />);
    expect(await screen.findByText(/no longer available/)).toBeInTheDocument();
    expect(screen.getByText(/closed, so it can't take your order/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review order with Genie" })).toBeDisabled();
  });

  test("checkout is handed to Genie, not placed here", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart());
    const onCheckout = vi.fn();
    renderWithClient(<CartView onCheckout={onCheckout} />);
    await userEvent.click(await screen.findByRole("button", { name: "Review order with Genie" }));
    expect(onCheckout).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /place order|buy/i })).toBeNull();
  });

  test("a failed update shows the problem and refetches the real cart", async () => {
    vi.mocked(api.getCart).mockResolvedValue(cart());
    vi.mocked(api.removeFromCart).mockRejectedValue(Object.assign(new Error("That item isn't in your cart."), { code: "ITEM_NOT_IN_CART" }));
    renderWithClient(<CartView onCheckout={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove Paneer Biryani" }));
    expect(await screen.findByText("That item isn't in your cart.")).toBeInTheDocument();
    expect(vi.mocked(api.getCart).mock.calls.length).toBeGreaterThan(1);
  });
});

describe("orders", () => {
  const order = (status: string): Order => ({ id: "ORD-1", status, restaurant: { id: "R1", name: "Masala Cafe" }, items: [{ dish_id: "D1", name: "Paneer Biryani", quantity: 2, unit_price_paise: 28600, line_total_paise: 57200 }], subtotal_paise: 57200, delivery_fee_paise: 0, total_paise: 57200, eta_minutes: 40, delivery_address: "Pune (city centre)", created_at: "2026-01-01T00:00:00Z", status_updated_at: "2026-01-01T00:00:00Z" });
  const page = (o: Order[]) => ({ items: o, total: o.length, limit: 20, offset: 0 });
  beforeEach(() => vi.resetAllMocks());

  test.each([["PLACED", "Order placed"], ["PREPARING", "Being prepared"], ["OUT_FOR_DELIVERY", "Out for delivery"], ["DELIVERED", "Delivered"], ["CANCELLED", "Cancelled"]])("%s is shown as %s", async (status, label) => {
    vi.mocked(api.listOrders).mockResolvedValue(page([order(status)]));
    renderWithClient(<OrdersView />);
    expect(await screen.findByTestId("status-ORD-1")).toHaveTextContent(label);
  });

  test("an unrecognised status is shown as unknown, not as failed or delivered", async () => {
    vi.mocked(api.listOrders).mockResolvedValue(page([order("WHO_KNOWS")]));
    renderWithClient(<OrdersView />);
    expect(await screen.findByTestId("status-ORD-1")).toHaveTextContent("Status unknown");
    expect(screen.queryByText(/failed/i)).toBeNull();
  });

  test("only orders that can still be cancelled offer the button", async () => {
    vi.mocked(api.listOrders).mockResolvedValue(page([order("PLACED")]));
    const { unmount } = renderWithClient(<OrdersView />);
    expect(await screen.findByRole("button", { name: "Cancel order" })).toBeInTheDocument();
    unmount();
    vi.mocked(api.listOrders).mockResolvedValue(page([order("PREPARING")]));
    renderWithClient(<OrdersView />);
    await screen.findByTestId("status-ORD-1");
    expect(screen.queryByRole("button", { name: "Cancel order" })).toBeNull();
  });

  test("shows an empty state and an error state", async () => {
    vi.mocked(api.listOrders).mockResolvedValueOnce(page([]));
    const { unmount } = renderWithClient(<OrdersView />);
    expect(await screen.findByText("No orders yet.")).toBeInTheDocument();
    unmount();
    vi.mocked(api.listOrders).mockRejectedValue(Object.assign(new Error("boom"), { message: "Can't reach the server." }));
    renderWithClient(<OrdersView />);
    expect(await screen.findByText(/Couldn't load your orders/)).toBeInTheDocument();
  });
});
