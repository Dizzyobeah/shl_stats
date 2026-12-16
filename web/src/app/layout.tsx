import type { Metadata, Viewport } from "next";
import { Montserrat } from "next/font/google";
import { ThemeProvider } from "next-themes";
import { Nav } from "@/components/Nav";
import { LEAGUES } from "@/lib/menu";
import "./globals.css";

// Optimistic VF (DESIGN.md) is proprietary, so its first fallback is the face we ship.
const display = Montserrat({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  title: { default: "Hockey stats", template: "%s · Hockey stats" },
  description: `Swedish hockey history: season race, league titles, top players and goalies for ${LEAGUES.map((l) => l.label).join(", ")}.`,
};

export const viewport: Viewport = {
  themeColor: [{ media: "(prefers-color-scheme: light)", color: "#ffffff" }, { media: "(prefers-color-scheme: dark)", color: "#0a1317" }],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={display.variable} suppressHydrationWarning>
      <body>
        <ThemeProvider attribute="data-theme" defaultTheme="system" enableSystem>
          <Nav />
          <main>{children}</main>
        </ThemeProvider>
      </body>
    </html>
  );
}
