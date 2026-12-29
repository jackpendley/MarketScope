// A phone screenshot made small enough to send (MS-163). Claude reads at most 2,576 px on the long edge and
// shrinks anything larger itself, so more would only slow the upload.

export const MAX_EDGE = 2576;
/** One picture per request: Vercel refuses a request over 4.5 MB, and next.config.ts allows 4 MB. */
export const MAX_JPEG_BYTES = 3_800_000;

export function fitWithin(width: number, height: number, edge = MAX_EDGE) {
  const scale = Math.min(1, edge / Math.max(width, height));
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

/** In the browser: any picture it can open, as a JPEG whose small print is still sharp. */
export async function toJpeg(file: Blob): Promise<Blob> {
  const bitmap = await createImageBitmap(file);
  const { width, height } = fitWithin(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d")!;
  context.imageSmoothingQuality = "high";
  context.fillStyle = "#fff"; // a transparent picture would turn black
  context.fillRect(0, 0, width, height);
  context.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  for (const quality of [0.9, 0.75]) {
    const jpeg = await new Promise<Blob | null>((done) =>
      canvas.toBlob(done, "image/jpeg", quality),
    );
    if (jpeg && jpeg.size <= MAX_JPEG_BYTES) return jpeg;
  }
  throw new Error("The picture is too large.");
}
