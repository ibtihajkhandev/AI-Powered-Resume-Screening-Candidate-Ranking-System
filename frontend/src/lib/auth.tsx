import {
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest, type AuthResponse, type Profile, type UserRole } from "@/lib/api";
import { AuthContext, type AuthContextValue } from "@/lib/auth-context";

const SESSION_KEY = "resume-screening-session";
const PROFILE_QUERY_KEY = ["auth", "profile"];

interface StoredSession {
  accessToken: string;
  refreshToken: string;
}

function readSession(): StoredSession | null {
  const rawSession = localStorage.getItem(SESSION_KEY);
  if (!rawSession) return null;
  try {
    const session = JSON.parse(rawSession) as StoredSession;
    return session.accessToken && session.refreshToken ? session : null;
  } catch {
    localStorage.removeItem(SESSION_KEY);
    return null;
  }
}

function persistSession(response: AuthResponse): boolean {
  if (!response.access_token || !response.refresh_token) return false;
  localStorage.setItem(
    SESSION_KEY,
    JSON.stringify({
      accessToken: response.access_token,
      refreshToken: response.refresh_token,
    } satisfies StoredSession),
  );
  return true;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<StoredSession | null>(readSession);
  const profileQuery = useQuery({
    queryKey: PROFILE_QUERY_KEY,
    queryFn: () =>
      apiRequest<Profile>("/auth/me", {}, session?.accessToken),
    enabled: Boolean(session),
    retry: false,
  });

  const setAuthenticatedUser = useCallback(
    (profile: Profile) => {
      queryClient.setQueryData(PROFILE_QUERY_KEY, profile);
    },
    [queryClient],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const response = await apiRequest<AuthResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (!persistSession(response)) {
        throw new Error("No session was returned. Check your email for a confirmation link.");
      }
      setSession(readSession());
      setAuthenticatedUser(response.user);
    },
    [setAuthenticatedUser],
  );

  const register = useCallback(
    async (email: string, password: string, role: UserRole) => {
      const response = await apiRequest<AuthResponse>("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email, password, role }),
      });
      const hasSession = persistSession(response);
      if (hasSession) {
        setSession(readSession());
        setAuthenticatedUser(response.user);
      }
      return hasSession;
    },
    [setAuthenticatedUser],
  );

  const logout = useCallback(async () => {
    const currentSession = readSession();
    try {
      if (currentSession) {
        await apiRequest<void>(
          "/auth/logout",
          { method: "POST" },
          currentSession.accessToken,
        );
      }
    } finally {
      localStorage.removeItem(SESSION_KEY);
      setSession(null);
      queryClient.clear();
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: session ? profileQuery.data ?? null : null,
      accessToken: session?.accessToken ?? null,
      isLoading: Boolean(session) && profileQuery.isPending,
      login,
      register,
      logout,
    }),
    [session, profileQuery.data, profileQuery.isPending, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider.");
  return context;
}
