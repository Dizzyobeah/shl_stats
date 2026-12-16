import { legacy } from "@/lib/legacy";

export function GET(request: Request) {
  return legacy(request, (q, lg) => {
    const id = q.get("id"), season = q.get("season");
    return id ? `/${lg}/team/${encodeURIComponent(id)}${season ? `?season=${encodeURIComponent(season)}` : ""}` : null;
  });
}
