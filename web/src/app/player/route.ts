import { legacy } from "@/lib/legacy";

export function GET(request: Request) {
  return legacy(request, (q, lg) => (q.get("id") ? `/${lg}/player/${encodeURIComponent(q.get("id")!)}` : null));
}
