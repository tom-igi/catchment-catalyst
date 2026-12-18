// Takes the screenshots on the right of the admin page: for each dashboard panel in worked.py, its page of the
// published dashboard with that panel picked out (a yellow and black frame, the rest of the page faded).
//
// It reads the panels from the admin page (so from worked.py: each one's page, address and CSS selector), opens
// each page in a headless browser, picks the panel out and saves `<id>.webp` here, with screenshots.json, which
// says when they were taken and of which waterbody. The admin page shows only what screenshots.json lists.
//
// Run it on your own machine, with the dashboards published and the admin page running
// (docker compose up -d): see README.md in this folder.
//
//     node backend/catalyst/admin/screenshots/take.mjs
//
// Settings, from the environment (each has a default that suits `docker compose up -d`):
//     CHROME            the browser: Chromium, Chrome or Playwright's chrome-headless-shell
//     DASHBOARD_URL     the published location's address (http://localhost:8080/north-devon/)
//     ADMIN_URL         the admin page's address (http://localhost:8000)
//     ADMIN_NAME, ADMIN_PASSWORD     a login for it (admin, admin)
//     ONLY              take only this panel's screenshot (its id in worked.py), and keep the others

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DASHBOARD = (process.env.DASHBOARD_URL || "http://localhost:8080/north-devon/").replace(/\/?$/, "/");
const ADMIN = (process.env.ADMIN_URL || "http://localhost:8000").replace(/\/$/, "");
const LOGIN = { name: process.env.ADMIN_NAME || "admin", password: process.env.ADMIN_PASSWORD || "admin" };
const ONLY = process.env.ONLY || null;
const WIDTH = 1600;  // CSS pixels: the dashboard is at most 1100 wide, so it's laid out as on a laptop
const SCALE = 1.25;  // pixels per CSS pixel, so the text is sharp when it's opened full size
const QUALITY = 84;  // WebP quality
const MARGIN = 14;  // CSS pixels round the dashboard

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function chrome() {  // the newest Playwright headless shell, unless CHROME says otherwise
  if (process.env.CHROME) return process.env.CHROME;
  const cache = path.join(os.homedir(), ".cache/ms-playwright");
  const shells = fs.existsSync(cache) ? fs.readdirSync(cache).filter(n => n.startsWith("chromium_headless_shell-")).sort() : [];
  if (!shells.length) throw new Error("No browser found: set CHROME to Chromium or Chrome (see README.md)");
  return path.join(cache, shells[shells.length - 1], "chrome-headless-shell-linux64/chrome-headless-shell");
}

async function adminModel() {
  // Log in to the admin page and read its model: each panel, with its page's address and selector.
  const login = await fetch(`${ADMIN}/admin/login`, {
    method: "POST", redirect: "manual", body: new URLSearchParams({ name: LOGIN.name, password: LOGIN.password }),
  });
  const cookie = (login.headers.get("set-cookie") || "").split(";")[0];
  if (login.status !== 303 || !cookie) throw new Error(`Couldn't log in to ${ADMIN}/admin as ${LOGIN.name} (set ADMIN_NAME and ADMIN_PASSWORD)`);
  const page = await (await fetch(`${ADMIN}/admin`, { headers: { cookie } })).text();
  const found = page.match(/<script id="model" type="application\/json">([\s\S]*?)<\/script>/);
  if (!found) throw new Error(`${ADMIN}/admin doesn't have the diagram's model`);
  return JSON.parse(found[1]);
}

async function browser() {
  const exe = chrome();
  if (!fs.existsSync(exe)) throw new Error(`No browser at ${exe}: set CHROME to Chromium or Chrome`);
  const port = 9400 + Math.floor(Math.random() * 400);
  const proc = spawn(exe, [`--remote-debugging-port=${port}`, "--headless=new", "--no-sandbox", "--hide-scrollbars",
    "--force-color-profile=srgb", `--window-size=${WIDTH},1000`, "about:blank"], { stdio: "ignore" });
  let target;
  for (let i = 0; i < 100 && !target; i++) {
    try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === "page"); } catch { /* not up yet */ }
    if (!target) await sleep(150);
  }
  if (!target) { proc.kill(); throw new Error("The browser didn't start (see README.md for the libraries it needs)"); }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let id = 0;
  const waiting = new Map();
  ws.onmessage = message => {
    const data = JSON.parse(message.data);
    if (data.id && waiting.has(data.id)) { waiting.get(data.id)(data); waiting.delete(data.id); }
  };
  const send = (method, params = {}) => new Promise(resolve => { const n = ++id; waiting.set(n, resolve); ws.send(JSON.stringify({ id: n, method, params })); });
  const run = async expression => {
    const reply = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (reply.error || reply.result.exceptionDetails) throw new Error(JSON.stringify(reply.error || reply.result.exceptionDetails));
    return reply.result.result.value;
  };
  await send("Page.enable");
  return { send, run, close: () => { ws.close(); proc.kill(); } };
}

const size = (b, height) => b.send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height, deviceScaleFactor: SCALE, mobile: false });

async function settle(b) {  // the page, its fonts and the maps' pictures
  for (let i = 0; i < 100; i++) {
    await sleep(150);
    const ready = await b.run(`document.readyState === "complete" &&
      [...document.querySelectorAll("img.leaflet-tile")].every(img => img.classList.contains("leaflet-tile-loaded"))`).catch(() => false);
    if (ready) break;
  }
  await b.run("document.fonts.ready.then(() => true)");
  await sleep(600);  // the maps' last moves
}

// Runs in the page: frames the panel, fades the rest, and says where the dashboard is (null if the panel isn't there).
function pickOut(selector, margin) {
  const target = document.querySelector(selector);
  const dashboard = document.querySelector(".dashboard") || document.body;
  if (!target) return null;
  const r = target.getBoundingClientRect();
  const frame = document.createElement("div");
  Object.assign(frame.style, {
    position: "absolute", left: (r.left + scrollX - 7) + "px", top: (r.top + scrollY - 7) + "px",
    width: (r.width + 14) + "px", height: (r.height + 14) + "px", boxSizing: "border-box",
    border: "5px solid #ffdd00", outline: "3px solid #0b0c0c",
    boxShadow: "0 0 0 100000px rgba(255, 255, 255, .6)", zIndex: 2147483647, pointerEvents: "none",
  });
  document.body.appendChild(frame);
  const d = dashboard.getBoundingClientRect();
  return {
    x: Math.max(0, d.left + scrollX - margin), y: Math.max(0, d.top + scrollY - margin),
    width: d.width + 2 * margin, height: d.height + 2 * margin,
    waterbody: document.querySelector("h1.title-bar")?.textContent.trim() || null,
  };
}

async function take(b, view) {
  await size(b, 1000);
  await b.send("Page.navigate", { url: DASHBOARD + view.path });
  await settle(b);
  // The window as tall as the page, so it's laid out as it will be in the screenshot before the panel's framed.
  for (let i = 0, height = 0; i < 4; i++) {
    const now = await b.run("document.documentElement.scrollHeight");
    if (now === height) break;
    height = now;
    await size(b, height);
    await b.run("scrollTo(0, 0)");
    await sleep(500);
  }
  await settle(b);
  const clip = await b.run(`(${pickOut})(${JSON.stringify(view.selector)}, ${MARGIN})`);
  if (!clip) throw new Error(`${view.page}: ${view.panel} isn't on ${DASHBOARD + view.path} (${view.selector}): change its selector in worked.py`);
  const reply = await b.send("Page.captureScreenshot", {
    format: "webp", quality: QUALITY, clip: { x: clip.x, y: clip.y, width: clip.width, height: clip.height, scale: 1 },
  });
  if (!reply.result) throw new Error(`${view.page}: ${view.panel}: the screenshot failed: ${JSON.stringify(reply.error)}`);
  const file = view.id + ".webp";
  fs.writeFileSync(path.join(HERE, file), Buffer.from(reply.result.data, "base64"));
  return {
    shot: { id: view.id, file, page: view.page, panel: view.panel, path: view.path,
            width: Math.round(clip.width * SCALE), height: Math.round(clip.height * SCALE) },
    waterbody: clip.waterbody,
  };
}

const model = await adminModel();
const views = (model.views || []).filter(v => !ONLY || v.id === ONLY);
if (!views.length) throw new Error(ONLY ? `No panel ${ONLY} in worked.py` : "worked.py has no panels");
const listFile = path.join(HERE, "screenshots.json");
const before = fs.existsSync(listFile) ? JSON.parse(fs.readFileSync(listFile, "utf8")) : { shots: [] };

const b = await browser();
const taken = [];
let waterbody = null;
try {
  for (const view of views) {
    const result = await take(b, view);
    taken.push(result.shot);
    waterbody = waterbody || result.waterbody;
    console.log(`${result.shot.file}  ${view.page}: ${view.panel}`);
  }
} finally {
  b.close();
}
// Kept: the others' screenshots when only one was taken, in worked.py's order.
const order = (model.views || []).map(v => v.id);
const kept = ONLY ? (before.shots || []).filter(s => s.id !== ONLY && order.includes(s.id)) : [];
const shots = [...kept, ...taken].sort((x, y) => order.indexOf(x.id) - order.indexOf(y.id));
const id = (views[0].path.match(/GB\w+/) || [null])[0];
fs.writeFileSync(listFile, JSON.stringify({
  taken: new Date().toISOString().slice(0, 10), dashboard: DASHBOARD, waterbody: { id, name: waterbody }, shots,
}, null, 2) + "\n");
console.log(`Saved ${taken.length} screenshot${taken.length === 1 ? "" : "s"} and screenshots.json in ${HERE}`);
