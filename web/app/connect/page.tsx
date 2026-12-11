import type { Metadata } from "next";
import { ConnectApproval } from "@/components/ConnectApproval";

export const metadata: Metadata = { title: "Connect an app · Sahay" };

export default function Page() {
  return <ConnectApproval />;
}
