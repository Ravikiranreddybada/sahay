import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/address";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/api/", "/app", "/auth/", "/brief", "/connect", "/console", "/join", "/report", "/widget/", "/workspace"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
