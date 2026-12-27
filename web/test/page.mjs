// The page in a real Edge or Chrome without a window: the disc image is picked in the page's own file box and the finished
// files are sent to serve.py.   node page.mjs <browser.exe> <page url> <disc image> <profile folder> [compilers [folder for the .zip]]
// With the last one the page behaves as in a browser that cannot write to folders, and its .zip is saved there.
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync, statSync } from "node:fs";
const [exe, url, disc, profile, size, zip] = process.argv.slice(2), port = 9341;
mkdirSync(profile, { recursive: true });
const browser = spawn(exe, ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-first-run", "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let socket, next = 0;
const waiting = new Map();
const send = (method, params = {}) => new Promise((ok, no) => { waiting.set(++next, [ok, no]); socket.send(JSON.stringify({ id: next, method, params })); });
const run = async (expression) => {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
try {
  let page;
  for (let i = 0; i < 50 && !page; i++) { await sleep(300); page = await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).then((l) => l.find((t) => t.type === "page")).catch(() => null); }
  if (!page) throw new Error("the browser did not start");
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok, no) => { socket.onopen = ok; socket.onerror = no; });
  socket.onmessage = ({ data }) => { const m = JSON.parse(data), w = waiting.get(m.id); if (w) { waiting.delete(m.id); m.error ? w[1](new Error(m.error.message)) : w[0](m.result); } };
  for (const d of ["Page", "DOM", "Runtime"]) await send(`${d}.enable`);
  if (zip) await send("Page.addScriptToEvaluateOnNewDocument", { source: "delete window.showDirectoryPicker" });
  await send("Page.navigate", { url });
  await sleep(4000);
  const { root } = await send("DOM.getDocument"), { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#image" });
  await send("DOM.setFileInputFiles", { nodeId, files: [disc] });
  await sleep(2000);
  console.log("disc:", await run(`document.getElementById("image-note").textContent`));
  if (size === "0") throw new Error("only the disc was to be checked"); // a wrong disc
  // Only a person can let a page write to a folder, so the page gets the browser's own private one, which works the same; the files are
  // then sent to serve.py, which puts them where its last argument says.
  await run(`(async () => { const top = await navigator.storage.getDirectory(); await top.removeEntry("out", { recursive: true }).catch(() => {}); window.folder = await top.getDirectoryHandle("out", { create: true }); })()`);
  // The page's own button; only the folder picker, a window of the system, is replaced.
  await run(`${size ? `Object.defineProperty(navigator, "hardwareConcurrency", { value: ${Number(size) + 1} });` : ""} ${zip ? "" : "window.showDirectoryPicker = async () => window.folder;"} document.getElementById("form").requestSubmit(); 1`);
  let last = "", began = Date.now();
  for (;;) {
    await sleep(5000);
    const now = await run(`JSON.stringify([document.getElementById("result").hidden, [...document.querySelectorAll("#steps li")].map((l) => l.textContent).join(" | "), document.getElementById("result-title").textContent])`);
    if (now !== last) console.log(Math.round((Date.now() - began) / 1000), "s", now);
    last = now;
    if (!JSON.parse(now)[0]) break;
  }
  if (zip) {
    await send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: zip });
    await run(`document.getElementById("save").click(); 1`);
    for (let n = -1, i = 0; i < 100; i++) { await sleep(3000); const f = readdirSync(zip).find((x) => x.endsWith(".zip")), s = f ? statSync(`${zip}/${f}`).size : -2; if (s === n && s > 0) { console.log("saved", f, s, "bytes"); break; } n = s; }
  } else console.log("files sent:", await run(`(async () => { let n = 0; const walk = async (dir, path) => { for await (const [name, h] of dir.entries()) {
    if (h.kind === "directory") { await walk(h, path + name + "/"); continue; }
    const f = await h.getFile(); let at = 0;
    do { const r = await fetch("/out/" + encodeURI(path + name) + (at ? "" : "?new"), { method: "POST", body: f.slice(at, at + (32 << 20)) }); if (!r.ok) throw new Error(path + name); at += 32 << 20; } while (at < f.size);
    n++; } }; await walk(folder, ""); return n; })()`));
  console.log(await run(`document.getElementById("result-text").textContent + "\\n----\\n" + document.getElementById("log").textContent.slice(-1500)`));
} catch (e) { console.log("ENDED", e.message); process.exitCode = 1; } finally {
  try { await Promise.race([send("Browser.close"), sleep(2000)]); } catch {}
  await sleep(1000); browser.kill(); process.exit();
}
