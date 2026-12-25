import { ImageResponse } from "next/og";

export const alt = "Sahay. An AI care assistant that asks before it acts.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: 80, background: "#fbf8f6", color: "#1f2614" }}>
        <div style={{ display: "flex", fontSize: 44, fontWeight: 700, color: "#5f7230" }}>Sahay</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ display: "flex", fontSize: 76, lineHeight: 1.1 }}>A care assistant that asks before it acts.</div>
          <div style={{ display: "flex", fontSize: 32, color: "#55603f" }}>Four demo organisations. Synthetic patients. No login.</div>
        </div>
      </div>
    ),
    size,
  );
}
