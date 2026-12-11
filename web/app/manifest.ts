import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Sahay Care Assistant",
    short_name: "Sahay",
    description: "Family health, orders, claims and care journeys.",
    start_url: "/app",
    display: "standalone",
    background_color: "#fbf8f6",
    theme_color: "#5f7230",
    icons: [192, 512].map((n) => ({ src: `/icon-${n}.png`, sizes: `${n}x${n}`, type: "image/png" })),
  };
}
