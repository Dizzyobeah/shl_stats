import type { NextConfig } from "next";

// The Streamlit app's menu pages, so old bookmarks keep working (its league came from the sidebar, so they land on SHL).
const OLD_PAGES: [string, string][] = [
  ["/top_players", "/shl/players"],
  ["/top_players_current", "/shl/players?current=1"],
  ["/top_goalies", "/shl/goalies"],
  ["/top_goalies_current", "/shl/goalies?current=1"],
  ["/titles_page", "/shl/titles"],
  ["/team_games_page", "/shl/games"],
  ["/series_page", "/hockeyallsvenskan/series"],
  ["/search_page", "/search"],
];

const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  experimental: { useOffline: true }, // a navigation without a connection waits and retries (components/Offline.tsx)
  images: { unoptimized: true },
  async redirects() {
    return OLD_PAGES.map(([source, destination]) => ({ source, destination, permanent: true }));
  },
};

export default nextConfig;
