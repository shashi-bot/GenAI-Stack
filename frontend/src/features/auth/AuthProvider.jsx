import { useCallback, useEffect, useState } from "react";
import api, { raw } from "../../lib/api";
import { AuthContext } from "./context";

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let active = true;
    const restore = async () => {
      try {
        const profile = await api.get("/api/auth/me");
        if (active) setUser(profile);
      } catch {
        if (active) setUser(null);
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
    await raw.post("/api/auth/login", { email, password });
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
    await raw.post("/api/auth/logout");
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, ready, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
