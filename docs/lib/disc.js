// Reads the PlayStation 2 disc image (ISO 9660) in the browser. Nothing is uploaded.
export class Stop extends Error {} // a problem the person can read and act on
const BOOT = "SLES_530.24", SECTOR = 2048;
const latin1 = new TextDecoder("latin1");
const CUT = "This disc image ends too early. It may be damaged or not fully copied: make the copy of your disc again.";

// `source` is a File, or anything with size and slice(a, b).arrayBuffer().
export async function openDisc(source) {
  const read = async (at, size) => {
    if (at + size > source.size) throw new Stop(CUT);
    return new Uint8Array(await source.slice(at, at + size).arrayBuffer());
  };
  const magic = latin1.decode(await read(0, Math.min(8, source.size)));
  if (/^(PK|7z|Rar)/.test(magic)) throw new Stop("This is a packed archive. Unpack it first, then pick the .iso inside.");
  if (/^(MComprHD|CISO|ZISO)/.test(magic)) throw new Stop("This is a compressed disc image. Convert it to .iso first.");
  const not = new Stop("This is not a PlayStation 2 disc image. Pick the .iso file itself.");
  if (source.size < 17 * SECTOR) throw not;
  const volume = await read(16 * SECTOR, SECTOR);
  if (volume[0] !== 1 || latin1.decode(volume.subarray(1, 6)) !== "CD001") throw not;
  const u32 = (b, at) => new DataView(b.buffer, b.byteOffset, b.byteLength).getUint32(at, true);

  const files = new Map(), seen = new Set();
  async function walk(sector, size, folder, depth) {
    if (depth > 16 || seen.has(sector) || !size) return;
    seen.add(sector);
    if (size > 16 << 20) throw new Stop("A folder on this disc image is damaged.");
    const dir = await read(sector * SECTOR, size);
    for (let at = 0; at < size;) {
      const length = dir[at];
      if (!length) { at = (Math.floor(at / SECTOR) + 1) * SECTOR; continue; }
      if (length < 34 || at + length > size) throw new Stop("A folder on this disc image is damaged.");
      const name = dir.subarray(at + 33, at + 33 + dir[at + 32]), first = u32(dir, at + 2), bytes = u32(dir, at + 10), isFolder = dir[at + 25] & 2;
      at += length;
      if (name.length === 1 && name[0] < 2) continue; // the folder itself and the one above it
      const path = folder + latin1.decode(name).split(";")[0];
      if (isFolder) await walk(first, bytes, `${path}/`, depth + 1);
      else files.set(path, { at: first * SECTOR, size: bytes });
    }
  }
  await walk(u32(volume, 158), u32(volume, 166), "", 0);

  const start = files.get("SYSTEM.CNF"), text = start && start.size < 4096 ? latin1.decode(await read(start.at, start.size)) : "";
  const boot = /BOOT2\s*=\s*cdrom0:\\?([^;\s]+)/i.exec(text)?.[1]?.toUpperCase();
  if (!boot) throw new Stop("This disc image has no PlayStation 2 game on it.");
  if (boot !== BOOT) throw new Stop(`This is disc ${boot.replace("_", "-").replace(".", "")}. The port needs the European Altered Beast (SLES-53024): the others hold a different program.`);
  for (const f of files.values()) if (f.at + f.size > source.size) throw new Stop(CUT);
  const exe = files.get(BOOT);
  if (!exe) throw new Stop("The game's program is missing on this disc image.");
  return { files, program: await read(exe.at, exe.size), read, size: source.size };
}
