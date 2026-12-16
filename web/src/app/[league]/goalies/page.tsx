import { LeaderPage } from "@/components/LeaderPage";

export const metadata = { title: "Top goalies" };

export default function Page(props: PageProps<"/[league]/goalies">) {
  return <LeaderPage kind="goalies" {...props} />;
}
