// The heavy work, away from the page: translate the game to C++, compile a file, link the program.
// Each worker does one kind of job. Files travel as one block of bytes with an index: see pack() in files.js.
import { entries, pack } from "./files.js";
import { nro } from "./nro.js";
import { translate } from "./translate.js";

let setup = null;

// A fresh copy of a compiler for every job: its memory starts clean, like a new process.
async function tool(name, module, args, files, output) {
  const lines = [];
  const { default: create } = await import(new URL(`../engine/${name}.js`, import.meta.url));
  const it = await create({
    thisProgram: name === "lld" ? "ld.lld" : name,
    instantiateWasm: (imports, done) => { WebAssembly.instantiate(module, imports).then((i) => done(i, module)); return {}; },
    print: (l) => lines.push(l), printErr: (l) => lines.push(l),
  });
  for (const part of files) for (const [path, data] of entries(part)) {
    it.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")) || "/");
    it.FS.writeFile(path, data);
  }
  const code = it.callMain(args);
  if (code) throw new Error(`${name} stopped with ${code}:\n${lines.slice(0, 12).join("\n")}`);
  return it.FS.readFile(output);
}

const jobs = {
  // What every following compile job shares: the compiler and the headers.
  setup(data) { setup = data; return []; },

  async compile({ args, source, files, threads }) {
    let object;
    if (threads) {
      // clang finds a thread's own variables through tpidr_el0; the Switch's library keeps them at tpidrro_el0 + 504.
      const asm = new TextDecoder().decode(await tool("clang", setup.module, [...args, "-S", "-ftls-model=local-exec", source, "-o", "/out.s"], [setup.headers, files], "/out.s"))
        .replace(/^([ \t]+)mrs[ \t]+(x[0-9]+), TPIDR_EL0/gm, "$1mrs\t$2, TPIDRRO_EL0\n$1ldr\t$2, [$2, #504]");
      if (/tpidr_el0|tlsdesc/i.test(asm)) throw new Error(`A thread variable of ${source} is read in a way the Switch does not know.`);
      object = await tool("clang", setup.module, ["--target=aarch64-none-elf", "-mcpu=cortex-a57+crypto", "-c", "/in.s", "-o", "/out.o"], [pack([["/in.s", new TextEncoder().encode(asm)]])], "/out.o");
    } else object = await tool("clang", setup.module, [...args, "-c", source, "-o", "/out.o"], [setup.headers, files], "/out.o");
    return [object, [object.buffer]];
  },

  async link({ module, args, files, icon, romfs, nacp }) {
    const elf = await tool("lld", module, [...args, "-o", "/ps2run.elf"], files, "/ps2run.elf");
    const program = nro(elf, { icon, nacp, files: new Map(entries(romfs)) });
    return [program, [program.buffer]];
  },

  async translate(data) {
    const create = async (name, log) => (await import(new URL(`../engine/${name}.js`, import.meta.url))).default({ print: log, printErr: log });
    const out = pack(await translate(data, create, (l) => postMessage({ log: l })));
    return [out, [out.data.buffer]];
  },
};

addEventListener("message", async ({ data }) => {
  try {
    const [result, moved = []] = await jobs[data.job](data);
    postMessage({ result }, moved);
  } catch (e) {
    postMessage({ error: String(e?.message ?? e) });
  }
});
