import type { Metadata, Viewport } from "next";
import { Montserrat } from "next/font/google";
import { ThemeProvider } from "next-themes";
import { Nav } from "@/components/Nav";
import { Offline } from "@/components/Offline";
import { LEAGUES } from "@/lib/menu";
import "./globals.css";

// Optimistic VF (DESIGN.md) is proprietary, so its first fallback is the face we ship.
const display = Montserrat({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  title: { default: "Hockey stats", template: "%s · Hockey stats" },
  applicationName: "Hockey stats",
  appleWebApp: { capable: true, title: "Hockey", statusBarStyle: "default" }, // installed from Safari's share menu
  description: `Swedish hockey history: season race, league titles, top players and goalies for ${LEAGUES.map((l) => l.label).join(", ")}.`,
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover", // an installed app uses the whole screen; globals.css keeps content clear of the notch
  themeColor: [{ media: "(prefers-color-scheme: light)", color: "#ffffff" }, { media: "(prefers-color-scheme: dark)", color: "#0a1317" }],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={display.variable} suppressHydrationWarning>
      <body>
        <ThemeProvider attribute="data-theme" defaultTheme="system" enableSystem>
          <Nav />
          <main>{children}</main>
          <Offline />
        </ThemeProvider>
      </body>
    </html>
  );
}
