import { useEffect, useState } from "react";
import { dashboard } from "@/api/client";

export interface AuthState {
  user: string | null;
  isAuthenticated: boolean;
}

export function useAuth(): AuthState {
  const [user, setUser] = useState<string | null>(null);

  useEffect(() => {
    dashboard
      .get<{ user: string | null }>("/whoami")
      .then((data) => {
        if (typeof data.user === "string" && data.user.length > 0) {
          setUser(data.user);
        }
      })
      .catch(() => {});
  }, []);

  return { user, isAuthenticated: user !== null };
}
