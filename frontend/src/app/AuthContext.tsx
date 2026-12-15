import React, { createContext, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, getStoredSession, setStoredSession } from "@/lib/api";
import type { MembershipSummary, TokenResponse, UserSummary } from "@/types/api";

interface AuthContextValue {
  user: UserSummary | null;
  activeOrganizationId: string | null;
  activeRole: string | null;
  memberships: MembershipSummary[];
  wsConnected: boolean;
  isLoading: boolean;
  login: (email: string, password: string, orgSlug?: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    organization_slug: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchOrganization: (orgId: string) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserSummary | null>(null);
  const [activeOrganizationId, setActiveOrganizationId] = useState<string | null>(null);
  const [activeRole, setActiveRole] = useState<string | null>(null);
  const [memberships, setMemberships] = useState<MembershipSummary[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  const applyTokenResponse = (data: TokenResponse) => {
    setStoredSession({
      access_token: data.access_token,
      refresh_token: data.refresh_token,
      active_organization_id: data.active_organization_id,
    });
    setUser(data.user);
    setActiveOrganizationId(data.active_organization_id);
    setActiveRole(data.active_role);
    setMemberships(data.memberships);
  };

  useEffect(() => {
    const restore = async () => {
      const session = getStoredSession();
      if (!session?.refresh_token) {
        setIsLoading(false);
        return;
      }
      try {
        const res = await api.post<TokenResponse>("/auth/refresh", {
          refresh_token: session.refresh_token,
        });
        applyTokenResponse(res.data);
      } catch {
        setStoredSession(null);
      } finally {
        setIsLoading(false);
      }
    };
    restore();
  }, []);

  useEffect(() => {
    const session = getStoredSession();
    if (!user || !activeOrganizationId || !session?.access_token) {
      setWsConnected(false);
      return;
    }

    let stopped = false;
    let ws: WebSocket | null = null;
    let retryMs = 1500;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (stopped) return;
      const latestSession = getStoredSession();
      const token = latestSession?.access_token;
      if (!token) return;

      const wsBase = (import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000/api/v1").replace(/^http/, "ws");
      const url = `${wsBase}/ws/${activeOrganizationId}?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        setWsConnected(true);
        retryMs = 1500;
      };
      ws.onclose = () => {
        setWsConnected(false);
        if (!stopped) {
          timer = setTimeout(connect, retryMs);
          retryMs = Math.min(retryMs * 2, 30_000);
        }
      };
      ws.onerror = () => {
        ws?.close();
      };
      ws.onmessage = () => {
        queryClient.invalidateQueries({ queryKey: ["dashboard"] });
        queryClient.invalidateQueries({ queryKey: ["slots"] });
        queryClient.invalidateQueries({ queryKey: ["slots-paged"] });
        queryClient.invalidateQueries({ queryKey: ["reservations"] });
        queryClient.invalidateQueries({ queryKey: ["gate-logs"] });
        queryClient.invalidateQueries({ queryKey: ["gate-dashboard"] });
        queryClient.invalidateQueries({ queryKey: ["notifications"] });
      };
    };

    connect();

    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      ws?.close();
    };
  }, [user, activeOrganizationId, queryClient]);

  const login = async (email: string, password: string, orgSlug?: string) => {
    const res = await api.post<TokenResponse>("/auth/login", {
      email,
      password,
      organization_slug: orgSlug || undefined,
    });
    applyTokenResponse(res.data);
  };

  const register = async (payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    organization_slug: string;
  }) => {
    const res = await api.post<TokenResponse>("/auth/register", payload);
    applyTokenResponse(res.data);
  };

  const logout = async () => {
    const session = getStoredSession();
    if (session?.refresh_token) {
      try {
        await api.post("/auth/logout", { refresh_token: session.refresh_token });
      } catch {
        // ignore
      }
    }
    setStoredSession(null);
    setUser(null);
    setActiveOrganizationId(null);
    setActiveRole(null);
    setMemberships([]);
    queryClient.clear();
  };

  const switchOrganization = (orgId: string) => {
    const session = getStoredSession();
    if (session) {
      setStoredSession({ ...session, active_organization_id: orgId });
    }
    setActiveOrganizationId(orgId);
    const found = memberships.find((m) => m.organization_id === orgId);
    if (found) setActiveRole(found.role);
    queryClient.invalidateQueries();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        activeOrganizationId,
        activeRole,
        memberships,
        wsConnected,
        isLoading,
        login,
        register,
        logout,
        switchOrganization,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
