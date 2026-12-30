"use client";

import { AuthProvider } from "../features/auth/AuthProvider";
import { useEffect } from "react";

export default function Providers({ children }) {
  useEffect(() => {
    import("../lib/telemetry");
  }, []);
  return <AuthProvider>{children}</AuthProvider>;
}
