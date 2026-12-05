import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

const TOKEN_STORAGE_KEY = "parkflow_auth_session";

export interface StoredSession {
  access_token: string;
  refresh_token: string;
  active_organization_id: string | null;
}

export function getStoredSession(): StoredSession | null {
  try {
    const raw = sessionStorage.getItem(TOKEN_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setStoredSession(session: StoredSession | null) {
  if (!session) {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } else {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(session));
  }
}

api.interceptors.request.use((config) => {
  const session = getStoredSession();
  if (session?.access_token) {
    config.headers.Authorization = `Bearer ${session.access_token}`;
  }
  if (session?.active_organization_id) {
    config.headers["X-Organization-Id"] = session.active_organization_id;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && !original.url?.includes("/auth/")) {
      original._retry = true;
      const session = getStoredSession();
      if (!session?.refresh_token) {
        setStoredSession(null);
        return Promise.reject(error);
      }

      if (!refreshPromise) {
        refreshPromise = axios
          .post(`${API_BASE_URL}/auth/refresh`, { refresh_token: session.refresh_token })
          .then((res) => {
            const next: StoredSession = {
              access_token: res.data.access_token,
              refresh_token: res.data.refresh_token,
              active_organization_id: res.data.active_organization_id,
            };
            setStoredSession(next);
            return next.access_token;
          })
          .catch(() => {
            setStoredSession(null);
            return null;
          })
          .finally(() => {
            refreshPromise = null;
          });
      }

      const newToken = await refreshPromise;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return api(original);
      }
    }
    return Promise.reject(error);
  }
);
