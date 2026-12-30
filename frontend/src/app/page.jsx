"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../features/auth/useAuth";
import Workspace from "../features/workspace/Workspace";

function Home() {
  const { user, ready } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);
  if (!ready) return <div className="loading-screen">Loading GenAI Stack…</div>;
  return user ? <Workspace /> : null;
}

export default function Page() {
  return <Home />;
}
