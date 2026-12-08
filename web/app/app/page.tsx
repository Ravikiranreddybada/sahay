import { connection } from "next/server";
import Home from "@/components/Home";

export default async function Page() {
  await connection();
  return <Home />;
}
