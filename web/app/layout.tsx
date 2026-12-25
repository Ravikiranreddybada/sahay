import type { Metadata } from "next";
import { Geist, Inter, JetBrains_Mono, Noto_Sans_Devanagari, Urbanist } from "next/font/google";
import { connection } from "next/server";
import { ServerWake } from "@/components/ServerWake";
import { OfflineSupport } from "@/components/OfflineSupport";
import { ShowcaseNote } from "@/components/ShowcaseNote";
import "./globals.css";

// Urbanist is the above-the-fold face. Other fonts load when their text needs them.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", preload: false });
const sans = Geist({ subsets: ["latin"], variable: "--font-geist", preload: false });
const deva = Noto_Sans_Devanagari({ subsets: ["devanagari"], variable: "--font-deva", preload: false });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", preload: false });
// Urbanist is the brand face: landing, log in, sign up and the app all use it.
const urbanist = Urbanist({ subsets: ["latin"], display: "swap", variable: "--font-urbanist" });

export const metadata: Metadata = {
  title: "Sahay Care Assistant",
  description: "A grounded care assistant for family health, orders, claims, and care journeys.",
  icons: { icon: "/icon-192.png", apple: "/icon-192.png" },
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // proxy.ts sends a per-request CSP nonce. Next.js can only put that nonce on its
  // scripts when a page renders per request; a prerendered page has no nonce and the
  // browser blocks all of its JavaScript. Render every page dynamically.
  await connection();
  return (
    <html lang="en" className={`${inter.variable} ${sans.variable} ${deva.variable} ${mono.variable} ${urbanist.variable}`}>
      <body><ShowcaseNote />{children}<ServerWake /><OfflineSupport /></body>
    </html>
  );
}
