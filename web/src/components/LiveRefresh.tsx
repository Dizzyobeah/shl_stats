"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// While a game is on, fetch the page's data again every minute (the server's copy is at most a minute old).
export function LiveRefresh() {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => router.refresh(), 60_000);
    return () => clearInterval(id);
  }, [router]);
  return null;
}
