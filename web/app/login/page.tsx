import type { Metadata } from "next";
import AuthForm from "@/components/auth/AuthForm";

export const metadata: Metadata = { title: "Log in · Sahay" };

export default function Page() {
  return <AuthForm mode="login" />;
}
