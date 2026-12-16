// The Streamlit app's links (/player?league=&id=, /team?league=&id=&season=, /season?league=&name=) still work: shared links, bookmarks
// and the installed app's history land on the same page at its new path.
import { redirect, notFound } from "next/navigation";
import { league } from "./menu";

export function legacy(request: Request, page: (q: URLSearchParams, lg: string) => string | null): never {
  const q = new URL(request.url).searchParams, lg = q.get("league") ?? "shl";
  const to = league(lg) ? page(q, lg) : null;
  if (!to) notFound();
  redirect(to);
}
