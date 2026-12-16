import { redirect } from "next/navigation";

// The start page is SHL's home (the race), as it was in the Streamlit app.
export default function Home() {
  redirect("/shl");
}
