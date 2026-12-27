// The game's program to C++: the port's two translators (recomp/ in the sources), then its three hand-written loops.
const NEW_LINES = '#include "units.hpp"\n', INCLUDE = "#include <ps2/native_loops.hpp>\n";

// The programs of the vector units, put together from their places in the game's own program.
export function vectorPrograms(program, { programs }) {
  return programs.map(([name, order, pieces]) => {
    const code = new Uint8Array(16384);
    for (const [to, size, at] of pieces) code.set(program.subarray(at, at + size), to);
    return { name, order, code };
  });
}

// As scripts/native_functions.py: a loop's call goes in front of its turn.
export function nativeLoops(files, native) {
  const text = new Map(), units = [...files.keys()].filter((n) => n.startsWith("unit_"));
  for (const n of units) text.set(n, new TextDecoder().decode(files.get(n)));
  const changed = new Set();
  for (const [address, call] of Object.entries(native)) {
    const label = `\nL_${address}:`, found = units.filter((n) => text.get(n).includes(label));
    if (found.length !== 1) throw new Error(`${address} is in ${found.length} files`);
    let t = text.get(found[0]);
    const at = t.indexOf("\n", t.indexOf(label) + 1) + 1;
    t = `${t.slice(0, at)}    ps2::native::${call};\n${t.slice(at)}`;
    if (!t.includes(INCLUDE)) t = t.replace(NEW_LINES, NEW_LINES + INCLUDE);
    text.set(found[0], t);
    changed.add(found[0]);
  }
  for (const n of changed) files.set(n, new TextEncoder().encode(text.get(n)));
}

// `create(name)` gives a fresh copy of a translator.
export async function translate({ program, entries, vu, native }, create, log) {
  const out = new Map();
  const collect = (fs) => { for (const n of fs.readdir("/out")) if (n[0] !== ".") out.set(n, fs.readFile(`/out/${n}`)); };
  const go = (it, name, args) => { const code = it.callMain(args); if (code) throw new Error(`${name} stopped with ${code}.`); collect(it.FS); };
  const ee = await create("eerecomp", log);
  ee.FS.mkdir("/out");
  ee.FS.writeFile("/program", program);
  ee.FS.writeFile("/entries.txt", entries);
  go(ee, "The translator", ["/program", "--entries", "/entries.txt", "--out", "/out"]);
  const v = await create("vurecomp", log);
  for (const d of ["/out", "/vu0", "/vu1"]) v.FS.mkdir(d);
  const recorded = vectorPrograms(program, vu).sort((a, b) => (a.name < b.name ? -1 : 1)); // as a folder on the PC lists them
  for (const { name, order, code } of recorded) {
    v.FS.writeFile(`/vu1/${name}.bin`, code);
    const time = 1e12 + order * 1000; // the time a file was made gives the order in the output
    v.FS.utime(`/vu1/${name}.bin`, time, time);
  }
  v.FS.writeFile("/vu1/hops.txt", vu.hops);
  go(v, "The vector translator", ["/vu1", "/out", "--vu0-dir", "/vu0"]);
  nativeLoops(out, native);
  return out;
}
