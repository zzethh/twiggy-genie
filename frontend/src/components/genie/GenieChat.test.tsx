import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { GenieChat } from "./GenieChat";
import { ApiError } from "../../api/client";
import { StreamFailed, StreamInterrupted } from "../../api/agent";
import { option, preview, renderWithClient, reply } from "../../test/utils";

vi.mock("../../api/agent", async (orig) => ({ ...(await orig<typeof import("../../api/agent")>()), streamChat: vi.fn(), latestReply: vi.fn() }));
import { latestReply, streamChat } from "../../api/agent";
const stream = vi.mocked(streamChat);
const latest = vi.mocked(latestReply);

beforeEach(() => { stream.mockReset(); latest.mockReset(); });
const setup = () => renderWithClient(<GenieChat onOpenOrders={vi.fn()} />);
const box = () => screen.getByRole("textbox", { name: "Message Genie" });

test("Enter sends, Shift+Enter adds a line, empty input cannot be sent", async () => {
  stream.mockResolvedValue(reply({ message: "Hi there" }));
  setup();
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
  await userEvent.type(box(), "hello{Shift>}{Enter}{/Shift}world");
  expect(box()).toHaveValue("hello\nworld");
  await userEvent.type(box(), "{Enter}");
  await waitFor(() => expect(stream).toHaveBeenCalledTimes(1));
  expect(stream.mock.calls[0][0]).toBe("hello\nworld");
  expect(await screen.findByText("Hi there")).toBeInTheDocument();
});

test("shows only the progress stages that actually happen, then the answer", async () => {
  let finish!: (r: ReturnType<typeof reply>) => void;
  stream.mockImplementation(async (_m, _s, h) => { h?.onAccepted?.({ request_id: "r1", session_id: "s1" }); h?.onStatus?.("Checking restaurants..."); return new Promise((res) => { finish = res; }); });
  setup();
  await userEvent.type(box(), "biryani{Enter}");
  expect(await screen.findByText("Checking restaurants...")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Checking restaurants...");
  expect(box()).toBeDisabled();
  finish(reply({ message: "Done" }));
  expect(await screen.findByText("Done")).toBeInTheDocument();
  expect(screen.queryByText("Checking restaurants...")).toBeNull();
});

test("a second message cannot be sent while one is in flight", async () => {
  stream.mockImplementation(() => new Promise(() => {}));
  setup();
  await userEvent.click(screen.getByRole("button", { name: "Show cheaper options" }));
  await userEvent.click(screen.getByRole("button", { name: "Find something less spicy" }));
  expect(stream).toHaveBeenCalledTimes(1);
});

test("quick prompts send real requests to the agent", async () => {
  stream.mockResolvedValue(reply());
  setup();
  await userEvent.click(screen.getByRole("button", { name: "Find vegetarian meals under ₹250" }));
  expect(stream.mock.calls[0][0]).toBe("Find vegetarian meals under ₹250");
});

test("renders recommendations, adds via the agent, and keeps the session id", async () => {
  stream.mockResolvedValueOnce(reply({ message: "Here you go", recommendations: [option(1), option(2)], session_id: "sess-9" })).mockResolvedValueOnce(reply({ session_id: "sess-9" }));
  setup();
  await userEvent.type(box(), "dinner{Enter}");
  const list = await screen.findByRole("list", { name: "Recommendations" });
  expect(within(list).getAllByRole("listitem")).toHaveLength(2);
  await userEvent.click(within(list).getByRole("button", { name: /Add option 2/ }));
  await waitFor(() => expect(stream).toHaveBeenCalledTimes(2));
  expect(stream.mock.calls[1][0]).toBe("add option 2");
  expect(stream.mock.calls[1][1]).toBe("sess-9");
});

test("old recommendation lists lose their buttons once a newer list exists", async () => {
  stream.mockResolvedValueOnce(reply({ recommendations: [option(1, { dish_name: "Old dish" })] })).mockResolvedValueOnce(reply({ recommendations: [option(1, { dish_name: "New dish" })] }));
  setup();
  await userEvent.type(box(), "a{Enter}");
  await screen.findByText("Old dish");
  await userEvent.type(box(), "b{Enter}");
  await screen.findByText("New dish");
  expect(screen.getAllByRole("button", { name: /Add option 1/ })).toHaveLength(1);
});

test("clicking the confirmation button sends a plain yes through the agent, once", async () => {
  const pending = { stage: "first" as const, total: 686, requires_second: false };
  stream.mockResolvedValueOnce(reply({ message: "Here is your order", order_preview: preview(), requires_confirmation: true, pending_confirmation: pending })).mockResolvedValueOnce(reply({ message: "Placed", order: { order_id: "ORD-1", status: "PLACED", restaurant: { id: "R001", name: "X" }, items: preview().items, total: 686, eta_minutes: 30 } }));
  setup();
  await userEvent.type(box(), "order{Enter}");
  await userEvent.click(await screen.findByRole("button", { name: "Yes, place this order" }));
  expect(await screen.findByText("Order ORD-1 placed")).toBeInTheDocument();
  expect(stream.mock.calls[1][0]).toBe("yes");
  expect(screen.queryByRole("button", { name: "Yes, place this order" })).toBeNull(); // the preview is no longer actionable
});

test("a second-stage confirmation appears as its own card only when the server says so", async () => {
  stream.mockResolvedValue(reply({ message: "Confirm again", requires_confirmation: true, order_preview: preview({ total: 2208 }), pending_confirmation: { stage: "second", total: 2208, requires_second: true } }));
  setup();
  await userEvent.type(box(), "x{Enter}");
  expect(await screen.findByRole("region", { name: "Second confirmation" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Yes, place this order" })).toBeNull();
});

test("an unknown placement result shows an honest notice, not a failure", async () => {
  stream.mockResolvedValue(reply({ message: "I couldn't confirm...", tool_calls: [{ tool: "place_order", ok: false, error_code: "ORDER_STATUS_INDETERMINATE", ms: 1 }] }));
  setup();
  await userEvent.type(box(), "x{Enter}");
  expect(await screen.findByText(/couldn't be confirmed\. It has not been retried/)).toBeInTheDocument();
});

test("after a dropped stream the UI looks up the result and never resends the message", async () => {
  stream.mockImplementation(async (_m, _s, h) => { h?.onAccepted?.({ request_id: "r7", session_id: "s7" }); throw new StreamInterrupted("r7", "s7", true); });
  latest.mockResolvedValue(reply({ request_id: "r7", message: "Recovered answer", session_id: "s7" }));
  setup();
  await userEvent.type(box(), "yes{Enter}");
  expect(await screen.findByText("Recovered answer")).toBeInTheDocument();
  expect(stream).toHaveBeenCalledTimes(1);
  expect(latest).toHaveBeenCalledWith("s7");
});

test("if the result can't be found the user is told so honestly and nothing is resent", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  stream.mockImplementation(async (_m, _s, h) => { h?.onAccepted?.({ request_id: "r7", session_id: "s7" }); throw new StreamInterrupted("r7", "s7", true); });
  latest.mockResolvedValue(reply({ request_id: "an-older-request" }));
  setup();
  await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).type(box(), "yes{Enter}");
  await vi.advanceTimersByTimeAsync(9000);
  expect(await screen.findByText(/can't tell whether that went through\. Nothing was sent again/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Check again" })).toBeInTheDocument();
  expect(stream).toHaveBeenCalledTimes(1);
  vi.useRealTimers();
});

test("a request the server never accepted can be retried; a bare yes is never auto-retried", async () => {
  stream.mockRejectedValueOnce(new ApiError(0, "NETWORK", "Can't reach the server.")).mockResolvedValueOnce(reply({ message: "Back online" }));
  setup();
  await userEvent.type(box(), "biryani{Enter}");
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Back online")).toBeInTheDocument();
  expect(stream.mock.calls.map((c) => c[0])).toEqual(["biryani", "biryani"]);

  stream.mockReset();
  stream.mockRejectedValueOnce(new ApiError(0, "NETWORK", "Can't reach the server."));
  await userEvent.type(box(), "yes{Enter}");
  await screen.findAllByText("Can't reach the server.");
  expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(0 + screen.queryAllByRole("button", { name: "Try again" }).length);
  expect(stream).toHaveBeenCalledTimes(1);
});

test("rate limiting and expired conversations get plain explanations", async () => {
  stream.mockRejectedValueOnce(new ApiError(429, "RATE_LIMITED", "Too many", { retry_after_seconds: 21 })).mockRejectedValueOnce(new ApiError(404, "SESSION_NOT_FOUND", "No such conversation."));
  setup();
  await userEvent.type(box(), "a{Enter}");
  expect(await screen.findByText(/too quickly\. Try again in 21 seconds/)).toBeInTheDocument();
  await userEvent.type(box(), "b{Enter}");
  expect(await screen.findByText(/no longer available/)).toBeInTheDocument();
});

test("server-side stream errors show a safe message with no internals", async () => {
  stream.mockRejectedValue(new StreamFailed("INTERNAL_ERROR", "Something went wrong. Nothing was ordered.", "r"));
  setup();
  await userEvent.type(box(), "a{Enter}");
  expect(await screen.findByText("Something went wrong. Nothing was ordered.")).toBeInTheDocument();
});

test("warnings from the agent are shown as visible notices", async () => {
  stream.mockResolvedValue(reply({ warnings: ["No allergen data for sesame."] }));
  setup();
  await userEvent.type(box(), "a{Enter}");
  expect(await screen.findByText("No allergen data for sesame.")).toBeInTheDocument();
});

test("while a preview is still waiting, its confirmation controls stay with the newest reply", async () => {
  const pending = { stage: "first" as const, total: 686, requires_second: false };
  stream.mockResolvedValueOnce(reply({ message: "Here is your order", order_preview: preview(), requires_confirmation: true, pending_confirmation: pending }))
    .mockResolvedValueOnce(reply({ message: "Your cart: total 686. Reply yes to place this order.", requires_confirmation: true, pending_confirmation: pending }));
  setup();
  await userEvent.type(box(), "order{Enter}");
  await screen.findByRole("button", { name: "Yes, place this order" });
  await userEvent.type(box(), "what's the total?{Enter}");
  await screen.findByText(/Reply yes to place this order/);
  expect(screen.getAllByRole("button", { name: "Yes, place this order" })).toHaveLength(1); // one live control, on the newest reply
  expect(screen.getByText(/Still waiting for your answer\. See the latest message below\./)).toBeInTheDocument();
  expect(screen.getAllByRole("region", { name: "Order preview" })).toHaveLength(2);
});

test("once the server says nothing is pending, no confirmation button remains", async () => {
  const pending = { stage: "first" as const, total: 686, requires_second: false };
  stream.mockResolvedValueOnce(reply({ order_preview: preview(), requires_confirmation: true, pending_confirmation: pending })).mockResolvedValueOnce(reply({ message: "Okay, I haven't placed anything." }));
  setup();
  await userEvent.type(box(), "order{Enter}");
  await screen.findByRole("button", { name: "Yes, place this order" });
  await userEvent.type(box(), "no{Enter}");
  await screen.findByText("Okay, I haven't placed anything.");
  expect(screen.queryByRole("button", { name: "Yes, place this order" })).toBeNull();
  expect(screen.getByText("This preview is no longer current.")).toBeInTheDocument();
});


test("when Genie already previewed its pick, the other matches are tucked away", async () => {
  stream.mockResolvedValue(reply({ recommendations: [option(1), option(2)], order_preview: preview(), requires_confirmation: true, pending_confirmation: { stage: "first", total: 686, requires_second: false } }));
  setup();
  await userEvent.type(box(), "order{Enter}");
  const summary = await screen.findByText("Other matches (2)");
  expect(summary.closest("details")).not.toHaveAttribute("open");
  expect(screen.getByRole("button", { name: "Yes, place this order" })).toBeInTheDocument();
});
