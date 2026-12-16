"use client";
// The two menus: the leagues, then the sections of the chosen league. Plain links (prefetched, shareable, back button works).
// Switching league keeps the section when the other league has it; a player, team or season page goes to the league's home.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect } from "react";
import { LEAGUES, league as findLeague } from "@/lib/menu";
import { ThemeToggle } from "./ThemeToggle";

const SECTIONS = [
  { path: "", label: "Standings" },
  { path: "race", label: "Seasons race" },
  { path: "titles", label: "League titles" },
  { path: "players", label: "Top players" },
  { path: "goalies", label: "Top goalies" },
  { path: "games", label: "Team games" },
  { path: "series", label: "Series menu" },
];

export function Nav() {
  return <Suspense fallback={<NavView path="/" />}><LiveNav /></Suspense>; // the shell has the menus; the highlight streams in
}

function LiveNav() {
  const path = usePathname();
  useEffect(() => { // on a phone the current league or section may sit past the edge of its scrolling row: bring it into view
    for (const a of document.querySelectorAll<HTMLElement>("header nav [aria-current=page]")) {
      const nav = a.parentElement!;
      nav.scrollLeft = a.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2;
    }
  }, [path]);
  return <NavView path={path} />;
}

function NavView({ path }: { path: string }) {
  const [, first = "", second = ""] = path.split("/");
  const current = findLeague(first) ?? LEAGUES[0];
  const section = findLeague(first) ? second : "";
  const top = current.parent ?? current.key; // a legacy league is listed under its parent, which stays highlighted
  const family = LEAGUES.filter((l) => l.key === top || l.parent === top); // the parent and its legacy leagues
  const sections = SECTIONS.filter((s) => s.path !== "series" || current.series_menu);
  const keep = (key: string) => {
    const target = findLeague(key)!;
    const ok = SECTIONS.some((s) => s.path === section) && (section !== "series" || target.series_menu);
    return `/${key}${ok && section ? `/${section}` : ""}`;
  };
  return (
    <header>
      <div className="row">
        <Link href="/" className="brand">Hockey stats</Link>
        <nav className="pills" aria-label="League">
          {LEAGUES.filter((l) => !l.parent).map((l) => (
            <Link key={l.key} href={keep(l.key)} className="pill" aria-current={l.key === top && first !== "search" ? "page" : undefined}>
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
      {family.length > 1 && (
        <div className="row">
          <nav className="pills" aria-label="Legacy groups">
            {family.map((l) => (
              <Link key={l.key} href={keep(l.key)} className="pill" aria-current={l.key === current.key && first !== "search" ? "page" : undefined}>
                {l.parent ? l.label : `${l.label} (Norra + Södra)`}
              </Link>
            ))}
          </nav>
        </div>
      )}
      <div className="row">
        <nav className="pills" aria-label="Section">
          {sections.map((s) => (
            <Link key={s.path} href={`/${current.key}${s.path ? `/${s.path}` : ""}`} className="pill"
                  aria-current={findLeague(first) && section === s.path ? "page" : undefined}>
              {s.label}
            </Link>
          ))}
          <Link href="/search" className="pill" aria-current={first === "search" ? "page" : undefined}>Search</Link>
        </nav>
        <span className="spacer" />
        <ThemeToggle />
      </div>
    </header>
  );
}
