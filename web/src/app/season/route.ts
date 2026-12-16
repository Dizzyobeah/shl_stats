import { legacy } from "@/lib/legacy";

export function GET(request: Request) {
  return legacy(request, (q, lg) => (q.get("name") ? `/${lg}/season/${q.get("name")!.replace("/", "-")}` : null));
}
