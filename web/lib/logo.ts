const MAX = { width: 480, height: 192, bytes: 48_000 };

/** The largest size that fits the letterhead. A small picture is not made larger. */
export function fitted(width: number, height: number): { width: number; height: number } {
  const by = Math.min(1, MAX.width / width, MAX.height / height);
  return { width: Math.max(1, Math.round(width * by)), height: Math.max(1, Math.round(height * by)) };
}

const bytesOf = (url: string): number => Math.floor(((url.length - url.indexOf(",") - 1) * 3) / 4);

/** Draws the chosen picture again as a small PNG or JPEG. That also removes the hidden details a photo carries. */
export async function readLogo(file: File): Promise<string> {
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) throw new Error("Use a PNG, JPEG or WebP picture.");
  const picture = await createImageBitmap(file).catch(() => { throw new Error("This picture cannot be read."); });
  const canvas = Object.assign(document.createElement("canvas"), fitted(picture.width, picture.height));
  const pen = canvas.getContext("2d");
  if (!pen) throw new Error("This browser cannot read the picture.");
  pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  const png = canvas.toDataURL("image/png");
  if (bytesOf(png) <= MAX.bytes) return png;
  pen.globalCompositeOperation = "destination-over"; // a JPEG has no clear parts, so they become white
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  const jpeg = canvas.toDataURL("image/jpeg", 0.82);
  if (bytesOf(jpeg) > MAX.bytes) throw new Error("This picture has too much detail for a logo. Use a simpler one.");
  return jpeg;
}
