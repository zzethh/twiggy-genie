import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getProfile } from "../api/endpoints";
import { hasToken, setToken, setUnauthorizedHandler } from "../api/client";
import type { Profile } from "../types";

type Auth = {
  profile: Profile | null;
  expired: boolean;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
  refreshProfile: () => Promise<void>;
};
const Ctx = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [expired, setExpired] = useState(false);
  const queries = useQueryClient();

  const signOut = useCallback(() => {
    setToken(null);
    setProfile(null);
    queries.clear(); // nothing of the previous user may linger in the cache
  }, [queries]);

  useEffect(() => {
    setUnauthorizedHandler(() => { if (hasToken()) { signOut(); setExpired(true); } });
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  const signIn = useCallback(async (token: string) => {
    setToken(token);
    setExpired(false);
    try { setProfile(await getProfile()); } catch (e) { setToken(null); throw e; }
  }, []);

  const refreshProfile = useCallback(async () => { setProfile(await getProfile()); }, []);
  const value = useMemo(() => ({ profile, expired, signIn, signOut, refreshProfile }), [profile, expired, signIn, signOut, refreshProfile]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): Auth {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
