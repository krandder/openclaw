export interface AuthState {
  user: string | null;
  isAuthenticated: boolean;
}

export function useAuth(): AuthState {
  const cookie = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("oc_auth="));

  if (!cookie) {
    return { user: null, isAuthenticated: false };
  }

  const rawValue = decodeURIComponent(cookie.split("=")[1] ?? "");
  const username = rawValue.split(":")[0] ?? "";
  const user = username.trim().length > 0 ? username : null;

  return { user, isAuthenticated: user !== null };
}
