import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import { AuthProvider } from "./auth/AuthContext";
import { hasToken, setToken } from "./api/client";
import { ApiError } from "./api/client";
import { renderWithClient } from "./test/utils";

vi.mock("./api/endpoints", async (orig) => ({
  ...(await orig<typeof import("./api/endpoints")>()),
  getMeta: vi.fn(), login: vi.fn(), signup: vi.fn(), demoToken: vi.fn(), getProfile: vi.fn(), getCart: vi.fn(), searchRestaurants: vi.fn(), listOrders: vi.fn(), updateProfile: vi.fn(),
}));
import * as api from "./api/endpoints";

const profile = { id: 1, email: "a@b.co", name: "", diet: "veg", allergens: ["peanut"], unverified_allergens: [], city: "Pune", budget_paise: null, address_text: "Pune" } as const;
const mount = () => renderWithClient(<AuthProvider><App /></AuthProvider>);

beforeEach(() => {
  vi.resetAllMocks();
  setToken(null);
  vi.mocked(api.getMeta).mockResolvedValue({ cities: ["Pune", "Mumbai"], cuisines: ["Chinese"], diets: ["veg", "jain", "eggetarian", "nonveg"], allergens: ["peanut", "soy"], eval_token_enabled: true });
  vi.mocked(api.getCart).mockResolvedValue({ restaurant: null, items: [], subtotal_paise: 0, delivery_fee_paise: 0, total_paise: 0, eta_minutes: null, cart_version: 0 });
  vi.mocked(api.searchRestaurants).mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
});

test("signing in stores the token in memory only and shows the app", async () => {
  vi.mocked(api.login).mockResolvedValue({ token: "tg_abc" });
  vi.mocked(api.getProfile).mockResolvedValue({ ...profile } as never);
  mount();
  await userEvent.type(await screen.findByLabelText("Email"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Password"), "password123");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { name: "Restaurants in Pune" })).toBeInTheDocument();
  expect(hasToken()).toBe(true);
  expect(JSON.stringify({ ...localStorage })).not.toContain("tg_abc");
  expect(JSON.stringify({ ...sessionStorage })).not.toContain("tg_abc");
});

test("bad credentials show the server's message and stay on the sign-in screen", async () => {
  vi.mocked(api.login).mockRejectedValue(new ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect."));
  mount();
  await userEvent.type(await screen.findByLabelText("Email"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Password"), "wrongwrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Email or password is incorrect.")).toBeInTheDocument();
  expect(hasToken()).toBe(false);
});

test("the quick demo creates a profile with the chosen diet, allergies and city", async () => {
  vi.mocked(api.demoToken).mockResolvedValue({ token: "tg_demo" });
  vi.mocked(api.getProfile).mockResolvedValue({ ...profile } as never);
  mount();
  await userEvent.click(await screen.findByRole("tab", { name: "Quick demo" }));
  await userEvent.selectOptions(await screen.findByLabelText("Diet"), "veg");
  await userEvent.click(screen.getByLabelText("peanuts"));
  await userEvent.type(screen.getByLabelText(/Other allergies/), "sesame");
  await userEvent.click(screen.getByRole("button", { name: "Start demo" }));
  await waitFor(() => expect(api.demoToken).toHaveBeenCalledWith({ diet: "veg", allergens: ["peanut", "sesame"], city: "Pune", budget: undefined }));
});

test("a rejected token (expired session) signs the user out with an explanation", async () => {
  vi.mocked(api.demoToken).mockResolvedValue({ token: "tg_demo" });
  vi.mocked(api.getProfile).mockResolvedValue({ ...profile } as never);
  vi.mocked(api.listOrders).mockRejectedValue(new ApiError(401, "INVALID_TOKEN", "The bearer token is not valid."));
  mount();
  await userEvent.click(await screen.findByRole("tab", { name: "Quick demo" }));
  await userEvent.click(await screen.findByRole("button", { name: "Start demo" }));
  await screen.findByRole("heading", { name: "Restaurants in Pune" });
  const { api: raw } = await import("./api/client");
  await raw("/me").catch(() => {}); // any request that gets a 401 while signed in
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 401, json: async () => ({ error: { code: "INVALID_TOKEN", message: "x" } }) }) as Response));
  await raw("/orders").catch(() => {});
  expect(await screen.findByText("Your session ended. Please sign in again.")).toBeInTheDocument();
  expect(hasToken()).toBe(false);
  vi.unstubAllGlobals();
});

test("signing out clears the token and cached data", async () => {
  vi.mocked(api.demoToken).mockResolvedValue({ token: "tg_demo" });
  vi.mocked(api.getProfile).mockResolvedValue({ ...profile } as never);
  const { client } = mount();
  await userEvent.click(await screen.findByRole("tab", { name: "Quick demo" }));
  await userEvent.click(await screen.findByRole("button", { name: "Start demo" }));
  await screen.findByRole("heading", { name: "Restaurants in Pune" });
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Twiggy Genie" })).toBeInTheDocument();
  expect(hasToken()).toBe(false);
  const left = client.getQueryCache().getAll().map((q) => q.queryKey[0]);
  expect(left.filter((k) => k !== "meta")).toEqual([]); // nothing of the previous user remains (only the public city list)
});

test("phone navigation switches between browsing and Genie without losing the chat", async () => {
  vi.mocked(api.demoToken).mockResolvedValue({ token: "tg_demo" });
  vi.mocked(api.getProfile).mockResolvedValue({ ...profile } as never);
  mount();
  await userEvent.click(await screen.findByRole("tab", { name: "Quick demo" }));
  await userEvent.click(await screen.findByRole("button", { name: "Start demo" }));
  await screen.findByRole("heading", { name: "Restaurants in Pune" });
  const genie = screen.getByRole("complementary");
  const content = screen.getByRole("main");
  expect(genie.className).toContain("hidden lg:block");
  const sections = screen.getByRole("navigation", { name: "Sections" });
  await userEvent.click(within(sections).getByRole("button", { name: "Genie" }));
  expect(genie.className).not.toContain("hidden lg:block");
  expect(content.className).toContain("hidden lg:block");
  await userEvent.click(within(sections).getByRole("button", { name: "Orders" }));
  expect(content.className).not.toContain("hidden");
});
import { within } from "@testing-library/react";

test("a slow first request says the free-tier host may be waking up, and only once it is actually slow", async () => {
  vi.mocked(api.getMeta).mockImplementation(() => new Promise(() => {})); // never answers: a cold start
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    mount();
    expect(screen.queryByText(/Connecting to the demo/)).toBeNull();
    await vi.advanceTimersByTimeAsync(3100);
    expect(await screen.findByText(/Connecting to the demo/)).toBeInTheDocument();
    expect(screen.getByText(/up to about a minute/)).toBeInTheDocument();
  } finally { vi.useRealTimers(); }
});

test("when the server does not answer there is an honest error with a retry that works", async () => {
  vi.mocked(api.getMeta).mockRejectedValueOnce(new ApiError(0, "TIMEOUT", "The server took too long to answer."));
  mount();
  expect(await screen.findByText(/demo server isn't responding yet/)).toBeInTheDocument();
  expect(screen.queryByText(/Connecting to the demo/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(screen.queryByText(/demo server isn't responding yet/)).toBeNull());
  expect(api.getMeta).toHaveBeenCalledTimes(2);
});
