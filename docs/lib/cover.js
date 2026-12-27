// The player's own picture as the program's icon: the middle square of it, 256 by 256. It stays in this tab.
import { Stop } from "./disc.js";

export async function iconFrom(file) {
  let image;
  try { image = await createImageBitmap(file); } catch { throw new Stop("The cover picture could not be read. Pick a .jpg, .png or .webp picture, or leave it out."); }
  const c = new OffscreenCanvas(256, 256), g = c.getContext("2d"), side = Math.min(image.width, image.height);
  g.fillStyle = "#000";
  g.fillRect(0, 0, 256, 256);
  g.imageSmoothingQuality = "high";
  g.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 256, 256);
  return new Uint8Array(await (await c.convertToBlob({ type: "image/jpeg", quality: 0.9 })).arrayBuffer());
}
