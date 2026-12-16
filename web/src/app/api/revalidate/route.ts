// The importer calls this when it has refreshed a league: POST {"league": "shl"} with the shared secret in x-revalidate-secret.
// Every cached read of that league (and the search index) is then stale, and is fetched again on its next visit.
import { revalidateTag } from "next/cache";

export async function POST(request: Request) {
  const secret = process.env.REVALIDATE_SECRET;
  if (!secret || request.headers.get("x-revalidate-secret") !== secret) return Response.json({ ok: false }, { status: 401 });
  const { league } = (await request.json().catch(() => ({}))) as { league?: string };
  if (!league) return Response.json({ ok: false, error: "league missing" }, { status: 400 });
  revalidateTag(league, "max");
  revalidateTag("search", "max");
  return Response.json({ ok: true, league });
}
