import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>Not found</h1>
      <p className="caption">No such league, player, team or season. <Link href="/">Back to the start page</Link>.</p>
    </>
  );
}
