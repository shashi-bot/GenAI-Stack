import { useCallback, useEffect, useState } from "react";
import api, { raw, setAccessToken } from "../../lib/api";
import { AuthContext } from "./context";

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let active = true;
    const restore = async () => {
      try {
        const response = await raw.post("/api/auth/refresh");
        setAccessToken(response.data.access_token);
        const profile = await api.get("/api/auth/me");
        if (active) setUser(profile);
      } catch {
        setAccessToken(null);
      } finally {
        if (active) setReady(true);
      }
    };
    restore();
    const expired = () => setUser(null);
    window.addEventListener("genai:session-expired", expired);
    return () => {
      active = false;
      window.removeEventListener("genai:session-expired", expired);
    };
  }, []);

  const login = useCallback(async (email, password) => {
    const response = await raw.post("/api/auth/login", { email, password });
    setAccessToken(response.data.access_token);
    const profile = await api.get("/api/auth/me");
    setUser(profile);
  }, []);

  const register = useCallback(
    async (email, password, fullName) => {
      await raw.post("/api/auth/register", {
        email,
        password,
        full_name: fullName,
      });
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    try {
      await raw.post("/api/auth/logout");
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, ready, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
