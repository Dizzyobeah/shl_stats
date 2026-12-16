import { LeaderPage } from "@/components/LeaderPage";

export const metadata = { title: "Top players" };

export default function Page(props: PageProps<"/[league]/players">) {
  return <LeaderPage kind="players" {...props} />;
}
