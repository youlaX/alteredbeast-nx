// From a disc image to a "switch" folder. Everything happens in this tab.
import { openDisc, Stop } from "./disc.js";
import { Kit, fetchPacked, pack, entries } from "./files.js";
import { iconFrom } from "./cover.js";

const ENGINE = new URL("../engine/", import.meta.url);
const HOME = "switch/ABEAST/", CODE = "/w/generated/ABEAST/";
const PROGRAM = { name: "SLES_530.24", sha256: "b1e2051f60a3eaa0d9fb23f2343408b5fd5e3d4fc84419cd7cfcc2d0cec33d0e" };
const CHUNK = 8 << 20;

const hex = (b) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");
const sha256 = async (b) => hex(await crypto.subtle.digest("SHA-256", b));

// Everything a wrong disc could be found out by, before the long work starts.
export async function checkDisc(file) {
  const disc = await openDisc(file);
  if (await sha256(disc.program) !== PROGRAM.sha256) throw new Stop("The game's program on this disc image is not the original one (a changed or damaged copy). The port needs an unchanged copy of the disc.");
  return disc;
}

class Job { // one worker
  constructor(log) { this.worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" }); this.log = log; }
  run(message, moved = []) {
    return new Promise((done, fail) => {
      this.worker.onmessage = ({ data }) => (data.log !== undefined ? this.log?.(data.log) : data.error !== undefined ? fail(new Error(data.error)) : done(data.result));
      this.worker.onerror = (e) => { e.preventDefault?.(); fail(new Error(e.message || "A part of the installer stopped. The browser may be out of memory: close other tabs and try again.")); };
      this.worker.postMessage(message, moved);
    });
  }
  end() { this.worker.terminate(); }
}

// Compilers side by side. Each needs about half a gigabyte.
class Pool {
  constructor(size, setup, log) { this.waiting = []; this.ended = false; this.workers = Array.from({ length: size }, () => new Job(log)); for (const w of this.workers) this.loop(w, setup); }
  add(message) { return new Promise((done, fail) => { this.waiting.push({ message, done, fail }); this.wake?.(); this.wake = null; }); }
  async loop(worker, setup) {
    let ready = false;
    while (!this.ended) {
      const job = this.waiting.shift();
      if (!job) { await new Promise((r) => { const before = this.wake; this.wake = () => { before?.(); r(); }; }); continue; }
      try {
        if (!ready) { await worker.run({ job: "setup", ...setup }); ready = true; }
        job.done(await worker.run({ job: "compile", ...job.message }));
      } catch (e) { job.fail(e); }
    }
  }
  end() { this.ended = true; this.wake?.(); for (const w of this.workers) w.end(); }
}

export function compilers() {
  const cores = navigator.hardwareConcurrency || 4, memory = navigator.deviceMemory || 8;
  return Math.max(1, Math.min(cores - 1, memory >= 16 ? 6 : memory >= 8 ? 4 : 2));
}

// `report` gets { load, files, translate, compile, link } as fractions, and log lines go through `log`.
export async function build({ disc, cover, output, size = compilers(), report = () => {}, log = () => {}, signal }) {
  const open = new Set(), stopAll = () => { for (const w of open) w.end(); open.clear(); };
  signal?.addEventListener("abort", stopAll);
  const state = { load: 0, files: 0, translate: 0, compile: 0, link: 0 };
  const show = (change) => { change?.(state); report(state); };
  const aborted = new Promise((_, fail) => signal?.addEventListener("abort", () => fail(new Stop("Stopped."))));
  aborted.catch(() => {});
  try {
    return await Promise.race([aborted, work()]);
  } finally { stopAll(); }

  async function work() {
    const manifest = await (await fetch(new URL("manifest.json", ENGINE))).json();
    const total = Object.values(manifest).reduce((a, b) => a + b, 0);
    let got = 0;
    const load = (name) => fetchPacked(new URL(name, ENGINE), (n) => { got += n; show((s) => { s.load = Math.min(got / total, 1); }); });
    const [clang, lld, kit] = await Promise.all([load("clang.wasm.gz").then((r) => WebAssembly.compileStreaming(r)),
      load("lld.wasm.gz").then((r) => WebAssembly.compileStreaming(r)), load("alteredbeast.kit").then((r) => r.arrayBuffer()).then((b) => new Kit(b))]);
    if (kit.info.program.sha256 !== PROGRAM.sha256) throw new Error("The parts of this page do not belong together. Reload it.");
    const text = async (name) => new Uint8Array(await (await fetch(new URL(name, import.meta.url))).arrayBuffer());
    const icon = cover ? await iconFrom(cover) : await text("../icon.jpg"), settings = await text("../launch.txt");
    show((s) => { s.load = 1; });
    log(`Ready to build, ${size} compilers side by side.`);
    await Promise.all([copyFiles(settings), buildGame()]);
    return output.end();

    async function job(message, use) {
      const worker = new Job(log);
      open.add(worker);
      try { return use(await worker.run(message)); } finally { worker.end(); open.delete(worker); }
    }

    async function buildGame() {
      const began = performance.now(), seconds = () => Math.round((performance.now() - began) / 1000);
      show((s) => { s.translate = 0.1; });
      const sources = await job({ job: "translate", program: disc.program, entries: kit.get("/in/entries.txt").slice(), vu: kit.info.vu, native: kit.info.native }, (r) => new Map(entries(r)));
      log(`Translated in ${seconds()} s, ${sources.size} files`);
      show((s) => { s.translate = 1; });

      const object = (p) => /\.(o|a|ld)$/.test(p), pool = new Pool(size, { module: clang, headers: kit.pick((p) => /^\/(w|t|n|clang)\//.test(p) && !object(p)) }, log);
      open.add(pool);
      const header = [`${CODE}units.hpp`, sources.get("units.hpp")], noSticky = new Set(kit.info.nosticky);
      const names = [...sources.keys()].filter((n) => n.endsWith(".cpp")).sort();
      // Vector programs take much longer for their size. The long ones go first.
      const weight = (n) => sources.get(n).length * (n.startsWith("vu") ? 3 : 1) + 1e5, all = names.reduce((n, u) => n + weight(u), 0);
      const objects = new Map();
      let done = 0;
      await Promise.all([...names].sort((a, b) => weight(b) - weight(a)).map(async (n) => {
        const args = ["-resource-dir", "/clang", ...kit.info.flags, ...(noSticky.has(n) ? ["-DPS2_VU4_NO_STICKY"] : []), "-fprofile-instr-use=/w/game.profdata"];
        objects.set(n, await pool.add({ args, source: CODE + n, threads: n.startsWith("vu"), files: pack([header, [CODE + n, sources.get(n)]]) }));
        done += weight(n);
        show((s) => { s.compile = done / all; });
      }));
      pool.end();
      open.delete(pool);
      log(`${names.length} files compiled, ${seconds()} s`);
      show((s) => { s.link = 0.2; });
      const made = names.map((n) => [`/game/${n.replace(/cpp$/, "o")}`, objects.get(n)]);
      const args = kit.info.link.flatMap((a) => (a === "@game@" ? ["--start-lib", ...made.map((m) => m[0]), "--end-lib"] : [a]));
      const nro = await job({ job: "link", module: lld, args, files: [kit.pick(object), pack(made)], icon, nacp: kit.get("/nro/nacp").slice(), romfs: pack([]) }, (r) => r);
      await output.add(`${HOME}ABEAST.nro`, nro.length, nro);
      log(`ABEAST.nro, ${nro.length} bytes, ${seconds()} s`);
      show((s) => { s.link = 1; });
    }

    async function copyFiles(settings) {
      await output.add(`${HOME}launch.txt`, settings.length, settings);
      await output.add(`${HOME}disc/${PROGRAM.name}`, disc.program.length, disc.program);
      await output.add(`${HOME}disc.iso`, disc.size, (async function* () {
        for (let at = 0; at < disc.size; at += CHUNK) {
          const part = await disc.read(at, Math.min(CHUNK, disc.size - at));
          yield part;
          show((s) => { s.files = Math.min(1, (at + CHUNK) / disc.size); });
        }
      })());
      show((s) => { s.files = 1; });
      log(`The disc is copied, ${Math.round(disc.size / 1048576)} MB`);
    }
  }
}
