"use client";
// Installed on a phone, the app loses its connection now and then: say so (Next.js waits and retries the navigation meanwhile), and
// register the service worker that shows an offline page when the app is opened with no connection at all.
import { useOffline } from "next/offline";
import { useEffect } from "react";

export function Offline() {
  const offline = useOffline();
  useEffect(() => { navigator.serviceWorker?.register("/sw.js").catch(() => {}); }, []);
  return offline ? <div className="offline" role="status">Offline: waiting for the connection…</div> : null;
}
