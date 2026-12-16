import type { MetadataRoute } from "next";

// Installable as an app (Next.js serves /manifest.webmanifest and links it from every page).
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Hockey stats",
    short_name: "Hockey",
    description: "Swedish hockey history: season race, league titles, top players and goalies.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0a1317",
    theme_color: "#0a1317",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "maskable" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
