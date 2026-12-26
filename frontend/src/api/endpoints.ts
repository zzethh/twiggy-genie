import { api } from "./client";
import type { Cart, Dish, Diet, Menu, Meta, Order, Page, Profile, Restaurant } from "../types";

export type Credentials = { token: string };
export type SignupInput = { email: string; password: string; name?: string; diet: Diet; allergens: string[]; city: string; budget?: number };
export type DemoInput = { diet: Diet; allergens: string[]; city: string; budget?: number };

// Free-tier hosting can need about a minute to wake after inactivity, so the first calls get a longer timeout than the default.
const COLD_START_MS = 75_000;
export const getMeta = () => api<Meta>("/cities", { timeoutMs: COLD_START_MS });
export const signup = (b: SignupInput) => api<Credentials>("/auth/signup", { method: "POST", body: b, timeoutMs: COLD_START_MS });
export const login = (email: string, password: string) => api<Credentials>("/auth/login", { method: "POST", body: { email, password }, timeoutMs: COLD_START_MS });
export const demoToken = (b: DemoInput) => api<Credentials>("/eval/token", { method: "POST", body: b, timeoutMs: COLD_START_MS });
export const getProfile = () => api<Profile>("/me");
export const updateProfile = (b: Partial<{ city: string; diet: Diet; allergens: string[]; budget: number }>) => api<Profile>("/me", { method: "PATCH", body: b });

export type RestaurantFilters = { q?: string; cuisine?: string; veg_only?: boolean; min_rating?: number; max_price?: number; max_eta?: number; open_only?: boolean; dish?: string };
export const searchRestaurants = (f: RestaurantFilters) => api<Page<Restaurant>>("/restaurants", { query: { ...f, open_only: f.open_only ?? true, limit: 100 } });
export const getMenu = (id: string) => api<Menu>(`/restaurants/${id}/menu`);
export const searchDishes = (q: string) => api<Page<Dish>>("/dishes", { query: { q, limit: 30 } });

export const getCart = () => api<Cart>("/cart");
export const addToCart = (dish_id: string, quantity = 1) => api<Cart>("/cart/items", { method: "POST", body: { dish_id, quantity } });
export const setQuantity = (dish_id: string, quantity: number) => api<Cart>(`/cart/items/${dish_id}`, { method: "PATCH", body: { quantity } });
export const removeFromCart = (dish_id: string) => api<Cart>(`/cart/items/${dish_id}`, { method: "DELETE" });
export const clearCart = () => api<Cart>("/cart", { method: "DELETE" });

export const listOrders = () => api<Page<Order>>("/orders", { query: { limit: 20 } });
export const cancelOrder = (id: string) => api<Order>(`/orders/${id}/cancel`, { method: "POST" });
