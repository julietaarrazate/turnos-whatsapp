/** Achica el logo en el navegador (máx. 600×240) y lo devuelve como data URI PNG o JPG ≤ 200 KB. */
export const MAX_LOGO_BYTES = 200 * 1024;

export function dataUriBytes(uri: string): number {
  const base64 = uri.slice(uri.indexOf(",") + 1);
  const padding = base64.endsWith("==") ? 2 : base64.endsWith("=") ? 1 : 0;
  return Math.floor((base64.length * 3) / 4) - padding;
}

export async function logoDataUri(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 600 / bitmap.width, 240 / bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  // PNG conserva el fondo transparente; si pesa mucho (fotos), JPG.
  let uri = canvas.toDataURL("image/png");
  if (dataUriBytes(uri) > MAX_LOGO_BYTES) uri = canvas.toDataURL("image/jpeg", 0.85);
  if (dataUriBytes(uri) > MAX_LOGO_BYTES) throw new Error("El logo pesa demasiado aun achicado. Probá con otro archivo.");
  return uri;
}
