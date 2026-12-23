import { useEffect, useState } from "react";
import { request } from "../api/client";

const REFRESH_INTERVAL = 10 * 60 * 1000;

/** Keeps the access token fresh while the page is open. */
export function useSession() {
  const [token, setToken] = useState<string | undefined>();

  useEffect(() => {
    if (!token) return;
    const timer = setInterval(async () => {
      const renewed = await request<{ token: string }>("POST", "/token/refresh", token);
      setToken(renewed.token);
    }, REFRESH_INTERVAL);
    return () => clearInterval(timer);
  }, [token]);

  return { token, setToken };
}
