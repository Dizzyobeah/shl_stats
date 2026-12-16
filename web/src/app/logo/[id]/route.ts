// Team logos: the API (internal) serves them from the database; the browser asks this route, cached for a day.
const API = process.env.API_URL ?? "http://localhost:8000";

export async function GET(_request: Request, { params }: RouteContext<"/logo/[id]">) {
  const res = await fetch(`${API}/logo/${encodeURIComponent((await params).id)}`);
  if (!res.ok) return new Response(null, { status: res.status });
  return new Response(res.body, {
    headers: { "content-type": res.headers.get("content-type") ?? "image/png", "cache-control": "public, max-age=86400" },
  });
}
