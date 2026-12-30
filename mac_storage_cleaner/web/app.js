"use strict";
// Names of files and folders come from the disk and can hold anything, so nothing here builds HTML from text:
// every element is made with el(), which only ever sets text.

const $ = id => document.getElementById(id);
const view = $("view");

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "style") Object.assign(node.style, value);
    else if (name === "checked") node.checked = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
  return node;
}

/* ---------------------------------------------------------------- talking to the app */

// The secret arrives after the # of the address. Keep it for reloads of this tab, and take it out of sight.
let token = location.hash.slice(1) || sessionStorage.getItem("token") || "";
sessionStorage.setItem("token", token);
history.replaceState(null, "", "/");

async function api(path, body) {
  const options = { headers: { "X-Token": token } };
  if (body) Object.assign(options, { method: "POST", body: JSON.stringify(body) });
  let answer;
  try {
    answer = await fetch(path, options);
  } catch {
    throw new Error("Mac Storage Cleaner is not running any more. Open it again.");
  }
  const data = await answer.json();
  if (!answer.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

const reveal = path => api("/api/reveal", { path });

/* ---------------------------------------------------------------- small helpers */

let home = "";
const short = path => path === home || path.startsWith(home + "/") ? "~" + path.slice(home.length) : path;
const nameOf = path => path.split("/").pop();
const sum = rows => rows.reduce((total, r) => total + r.kb, 0);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function size(kb) {
  const units = ["KB", "MB", "GB", "TB"];
  let i = 0;
  while (kb >= 1024 && i < 3) { kb /= 1024; i++; }
  return kb.toFixed(i ? 1 : 0) + " " + units[i];
}

function showDisk(d) {
  $("disk-text").textContent = `${size(d.free)} free of ${size(d.total)}`;
  $("disk-used").style.width = (100 * d.used / d.total) + "%";
}

const finderButton = path => el("button", { class: "quiet", onclick: () => reveal(path) }, "Finder");
const waiting = text => el("p", { class: "wait" }, text);
const bar = (kb, most) => el("div", { style: { width: Math.max(1, 100 * kb / most) + "%" } });

function copyButton(text) {
  const button = el("button", { class: "quiet", onclick: async () => {
    button.textContent = await copy(text) ? "Copied" : "Select and copy it";
    setTimeout(() => { button.textContent = "Copy"; }, 1500);
  } }, "Copy");
  return button;
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch { // the Mac app's window may not offer the clipboard, so copy the old way
    const box = el("textarea", { style: { position: "fixed", opacity: 0 } });
    box.value = text;
    document.body.append(box);
    box.select();
    const done = document.execCommand("copy");
    box.remove();
    return done;
  }
}

const command = cmd => el("div", { class: "command" }, el("code", {}, cmd), copyButton(cmd));

/* ---------------------------------------------------------------- dry run */

// A button that opens and closes a read-only preview inside `place`.
function previewButton(key, place) {
  const button = el("button", { class: "quiet", "aria-expanded": "false", onclick: async () => {
    const open = place.childNodes.length > 0;
    button.setAttribute("aria-expanded", String(!open));
    button.textContent = open ? "Preview" : "Hide";
    if (open) return place.replaceChildren();
    const box = el("div", { class: "preview" }, "Looking, without changing anything…");
    place.append(box);
    try {
      const p = await api("/api/preview?key=" + encodeURIComponent(key));
      box.replaceChildren(el("b", {}, "Nothing has changed yet. "), p.summary, ...p.sections.flatMap(previewSection));
    } catch (err) {
      box.replaceChildren(err.message);
    }
  } }, "Preview");
  return button;
}

function previewSection(s) {
  const body = s.text !== undefined ? el("pre", {}, s.text)
    : s.rows.length ? el("table", {}, s.rows.map(([name, kb, note, goes]) =>
      el("tr", { class: goes === true ? "goes" : goes === false ? "stays" : null },
        el("td", {}, name), el("td", { class: "num" }, kb), el("td", {}, note))))
      : el("p", { class: "soft" }, "Nothing here.");
  return [el("h4", {}, s.title), body];
}

/* ---------------------------------------------------------------- ticking, a last look, and moving */

const ticked = new Map(); // offer id -> {id, path, kb}

function tickBox(row, label) {
  return el("input", { type: "checkbox", "data-id": row.id, "aria-label": label, checked: ticked.has(row.id),
    onchange: e => tick([row], e.target.checked) });
}

function tick(rows, on) {
  for (const r of rows) on ? ticked.set(r.id, r) : ticked.delete(r.id);
  view.querySelectorAll("input[data-id]").forEach(box => { box.checked = ticked.has(box.dataset.id); });
  showTray();
}

function showTray() {
  const rows = [...ticked.values()];
  $("tray").hidden = !rows.length;
  $("tray").replaceChildren(
    el("span", {}, el("b", {}, size(sum(rows))), ` in ${plural(rows.length, "item")}`),
    el("button", { class: "quiet", onclick: () => tick(rows, false) }, "Clear"),
    el("button", { class: "act", onclick: () => lastLook([...ticked.keys()]) }, "Review and move"));
}

async function lastLook(ids) {
  const box = $("dialog");
  box.replaceChildren(waiting("Checking each item once more…"));
  if (!box.open) box.showModal();
  let plan;
  try {
    plan = await api("/api/plan", { ids });
  } catch (err) {
    return box.replaceChildren(el("p", {}, err.message), el("div", { class: "foot" }, closeButton("Close")));
  }
  const going = plan.steps.filter(s => !s.stays);
  const staying = plan.steps.filter(s => s.stays);
  box.replaceChildren(
    el("h2", {}, going.length ? `Move ${size(plan.kb)} to the Trash?` : "Nothing to move"),
    el("p", { class: "soft" }, going.length ? "You can put things back until you empty the Trash. The space comes free when you empty it." : ""),
    el("div", { class: "list" }, el("table", {},
      going.map(s => el("tr", {}, el("td", { class: "num" }, size(s.kb)),
        el("td", {}, s.inside ? `${plural(s.count, "item")} inside ` : "", short(s.path)))),
      staying.map(s => el("tr", {}, el("td", { class: "num" }, "stays"), el("td", {}, short(s.path), el("div", { class: "path" }, s.stays)))))),
    el("div", { class: "foot" }, closeButton(going.length ? "Cancel" : "Close"),
      going.length ? el("button", { class: "act", onclick: () => move(going.map(s => s.id)) }, "Move to Trash") : null));
}

const closeButton = text => el("button", { class: "quiet", onclick: () => $("dialog").close() }, text);

async function move(ids) {
  $("dialog").replaceChildren(waiting("Finder is moving them to the Trash…"));
  let note;
  try {
    const { results, disk } = await api("/api/trash", { ids });
    showDisk(disk);
    const moved = results.reduce((n, r) => n + r.moved, 0);
    const stuck = results.filter(r => !r.ok);
    note = el("div", { class: "note" + (stuck.length ? " bad" : ""), role: "status" },
      moved ? `${plural(moved, "item")} moved to the Trash. Empty the Trash in Finder to get the space back.` : "Nothing was moved.",
      stuck.length ? el("ul", {}, stuck.map(r => el("li", {}, `${short(r.path)}: ${r.failed > 1 ? `${r.failed} items stayed. ` : ""}${r.message}`))) : null);
  } catch (err) {
    note = el("div", { class: "note bad", role: "status" }, err.message);
  }
  $("dialog").close();
  ticked.clear();
  showTray();
  folderMemory.clear();
  await open(currentTab);
  view.prepend(note);
  scrollTo(0, 0);
}

/* ---------------------------------------------------------------- Explore */

const folderMemory = new Map();

// Fills a rectangle with tiles whose areas match the sizes, as close to squares as it can.
function treemap(items, w, h) {
  const all = sum(items), out = [];
  let rest = items.map(i => ({ item: i, area: i.kb / all * w * h })), x = 0, y = 0;
  while (rest.length) {
    const side = Math.min(w, h);
    let row = [], worst = Infinity;
    for (const tile of rest) {
      const next = [...row, tile], areas = next.map(t => t.area), total = areas.reduce((a, b) => a + b, 0);
      const ratio = Math.max(side * side * Math.max(...areas) / total ** 2, total ** 2 / (side * side * Math.min(...areas)));
      if (ratio > worst) break;
      worst = ratio;
      row = next;
    }
    const total = row.reduce((a, t) => a + t.area, 0), wide = w >= h, depth = total / side;
    let at = wide ? y : x;
    for (const t of row) {
      const length = t.area / depth;
      out.push(wide ? { ...t, x, y: at, w: depth, h: length } : { ...t, x: at, y, w: length, h: depth });
      at += length;
    }
    if (wide) { x += depth; w -= depth; } else { y += depth; h -= depth; }
    rest = rest.slice(row.length);
  }
  return out;
}

async function explore(show, path = home, fresh = false) {
  if (fresh) folderMemory.clear();
  if (!folderMemory.has(path)) {
    show(waiting(`Measuring ${short(path)}. The first look at a big folder can take a few minutes.`));
    folderMemory.set(path, await api(`/api/explore?${fresh ? "fresh=1&" : ""}path=${encodeURIComponent(path)}`));
  }
  const folder = folderMemory.get(path);
  const go = to => () => open("explore", to);
  const crumbs = [el("button", { onclick: go(home) }, "Home")];
  let at = home;
  for (const part of path.slice(home.length).split("/").filter(Boolean)) {
    at += "/" + part;
    crumbs.push(el("span", {}, "/"), el("button", { onclick: go(at) }, part));
  }
  const items = folder.items.filter(i => i.kb > 0), most = items.length ? items[0].kb : 1;
  const map = el("div", { class: "map" });
  show(
    el("div", { class: "top" }, el("div", { class: "crumbs" }, crumbs), el("span", { class: "grow" }),
      el("span", { class: "total" }, size(folder.kb)),
      el("button", { class: "quiet", onclick: () => open("explore", path, true) }, "Measure again"), finderButton(path)),
    folder.about ? el("p", { class: "about soft" }, folder.about) : null,
    folder.error ? el("p", { class: "note bad" }, folder.error, " You can allow it in System Settings, Privacy & Security, Full Disk Access.") : null,
    items.length ? map : folder.error ? null : el("p", { class: "soft" }, "This folder is empty."),
    items.length ? el("table", {}, el("tr", {}, el("th", { class: "num" }, "Size"), el("th", {}, "Name"), el("th", { class: "length" }), el("th", {})),
      items.slice(0, 60).map(i => el("tr", {},
        el("td", { class: "num" }, size(i.kb)),
        el("td", {}, i.dir ? el("button", { class: "link", onclick: go(i.path) }, i.name) : i.name),
        el("td", { class: "length" }, bar(i.kb, most)), el("td", {}, finderButton(i.path))))) : null);
  if (!items.length || !map.isConnected) return;

  const shown = items.slice(0, 40), rest = items.slice(40);
  if (rest.length) shown.push({ name: `${rest.length} smaller items`, kb: sum(rest), dir: false });
  treemap(shown, map.clientWidth, map.clientHeight).forEach(t => {
    const { item } = t, light = 26 + 34 * (1 - Math.sqrt(item.kb / most)); // the bigger, the deeper
    const label = t.w > 54 && t.h > 40 ? [el("b", {}, item.name), el("small", {}, size(item.kb))] : [];
    map.append(el(item.dir ? "button" : "div", {
      class: "tile", title: `${item.name}, ${size(item.kb)}`, onclick: item.dir ? go(item.path) : null,
      style: { left: t.x + "px", top: t.y + "px", width: Math.max(0, t.w - 2) + "px", height: Math.max(0, t.h - 2) + "px",
        ...(item.dir ? { background: `hsl(172 42% ${light}%)`, color: light > 47 ? "#0b1f1a" : "#fff" } : {}) },
    }, label));
  });
}

/* ---------------------------------------------------------------- Smart */

const SURE = {
  high: ["Safe bets", "Things that come back on their own, or that you have twice."],
  medium: ["Take a look", "Probably not needed. Read the reason, then decide."],
  low: ["Your call", "Only you know if you still want these."],
};

async function smart(show, again) {
  let state = await api("/api/smart", again ? {} : undefined);
  if (!state.running && !state.done) {
    return show(el("div", { class: "intro" },
      el("h2", {}, "Find out what you can let go of"),
      el("p", {}, "I check your projects, downloads, tools and apps, and give a reason for everything I suggest. " +
        "This part only reads. On a full disk it can take several minutes."),
      el("button", { class: "act", onclick: () => open("smart", true) }, "Look for suggestions")));
  }
  while (state.running) {
    const found = state.findings.filter(f => f.kb > 0);
    if (!show(el("div", { class: "dig" },
      el("div", { class: "core" }, el("div", { class: "total" }, size(sum(found))), el("p", { class: "soft" }, "found so far"), layers(found, false)),
      el("ul", { class: "steps" }, state.steps.map(s => el("li", { class: s.status }, s.name)))))) return;
    await new Promise(r => setTimeout(r, 700));
    state = await api("/api/smart");
  }
  const failed = state.steps.filter(s => s.status === "failed");
  show(
    failed.length ? el("div", { class: "note bad" }, `${plural(failed.length, "check")} didn't finish: ${failed.map(s => s.name).join(", ")}.`) : null,
    state.findings.length ? strata(state.findings) : el("div", { class: "intro" }, el("h2", {}, "Nothing to suggest"), el("p", {}, "Your Mac is already tidy.")),
    el("p", {}, el("button", { class: "quiet", onclick: () => { tick([...ticked.values()], false); open("smart", true); } }, "Look again")));
}

function strata(findings) {
  if (!findings.length) return null;
  const groups = Object.keys(SURE).map(sure => [sure, findings.filter(f => f.sure === sure).sort((a, b) => b.kb - a.kb)]).filter(g => g[1].length);
  return el("div", { class: "dig" },
    el("div", { class: "core" }, el("div", { class: "total" }, size(sum(findings))),
      el("p", { class: "soft" }, "at most, if you let it all go"), layers(groups.flatMap(g => g[1]))),
    el("div", {}, groups.map(([sure, list]) => [
      el("div", { class: "sure " + sure }, el("h2", {}, SURE[sure][0]), el("p", { class: "soft" }, SURE[sure][1])),
      list.map(findingCard)])));
}

// A drill core of the disk: one layer for each suggestion, as thick as the space it holds.
function layers(findings, clickable = true) {
  const W = 190, H = 600, NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  const list = findings.filter(f => f.kb > 0), all = sum(list), thin = 7, room = H - 10 - thin * list.length;
  const edge = (y, i) => { // each boundary has its own slope and bend
    const a = 5 * Math.sin(i * 2.4), b = 5 * Math.cos(i * 1.7);
    return { start: y + a, path: `C ${W * .3} ${y + a + b} ${W * .65} ${y - b * 1.4} ${W} ${y - a * .7}`, end: y - a * .7, back: `C ${W * .65} ${y - b * 1.4} ${W * .3} ${y + a + b} 0 ${y + a}` };
  };
  let y = 5;
  list.forEach((f, i) => {
    const height = thin + room * f.kb / all, top = edge(y, i), bottom = edge(y + height, i + 1);
    const layer = document.createElementNS(NS, "path");
    layer.setAttribute("d", `M 0 ${top.start} ${top.path} L ${W} ${bottom.end} ${bottom.back} Z`);
    layer.setAttribute("fill", `var(--${f.sure})`);
    layer.setAttribute("fill-opacity", i % 2 ? .82 : 1);
    layer.setAttribute("class", "layer");
    if (clickable) layer.addEventListener("click", () => $("find-" + f.id).scrollIntoView({ behavior: "smooth" }));
    const title = document.createElementNS(NS, "title");
    title.textContent = `${f.title}, ${size(f.kb)}`;
    layer.append(title);
    svg.append(layer);
    y += height;
  });
  return svg;
}

function findingCard(f) {
  const rows = f.items.map(i => itemRow(i)), few = 5;
  rows.slice(few).forEach(r => { r.hidden = true; });
  const showAll = () => { rows.forEach(r => { r.hidden = false; }); more.remove(); };
  const more = el("button", { class: "quiet", onclick: showAll }, `Show ${rows.length - few} more`);
  const place = el("div");
  return el("section", { class: "find", id: "find-" + f.id },
    el("h3", {}, f.title, el("span", { class: "num" }, f.kb ? size(f.kb) : "")), el("p", {}, f.why), rows,
    f.cmd ? [el("div", { class: "command" }, el("span", { class: "soft" }, "Run in Terminal:"), command(f.cmd), f.preview ? previewButton(f.preview, place) : null), place]
      : el("div", { class: "foot" }, el("button", { class: "quiet", onclick: () => { showAll(); tickAll(f.items); } }, f.items.length > 1 ? `Tick all ${f.items.length}` : "Tick it"),
        rows.length > few ? more : null));
}

const tickAll = items => tick(items, !items.every(i => ticked.has(i.id)));

function itemRow(i) {
  const place = el("div");
  return el("div", {}, el("div", { class: "row" },
    tickBox(i, nameOf(i.path)), el("span", { class: "num" }, size(i.kb)),
    el("div", {}, i.detail, el("div", { class: "path" }, short(i.path))),
    el("div", { class: "buttons" }, previewButton(i.id, place), finderButton(i.path))), place);
}

/* ---------------------------------------------------------------- Junk */

async function junk(show) {
  show(waiting("Looking for caches, logs, build leftovers and old versions…"));
  const rows = await api("/api/junk");
  const safe = rows.filter(r => r.id && r.safety === "SAFE"), android = safe.filter(r => r.group === "android");
  show(
    el("div", { class: "top" }, el("span", { class: "total" }, size(sum(safe))), el("span", { class: "soft" }, "comes back on its own if you need it"),
      el("span", { class: "grow" }),
      android.length ? el("button", { class: "quiet", onclick: () => tickAll(android) }, "Tick unused Android SDK") : null,
      safe.length ? el("button", { class: "quiet", onclick: () => tickAll(safe) }, "Tick all SAFE") : null),
    el("table", {}, el("tr", {}, ["", "Size", "", "What", "Good to know", "Dry run"].map((t, i) => el("th", { class: i === 1 ? "num" : null }, t))),
      rows.map(junkRow)));
}

function junkRow(r) {
  const place = el("td", { colspan: 6 }), under = el("tr", { hidden: true }, place);
  new MutationObserver(() => { under.hidden = !place.childNodes.length; }).observe(place, { childList: true });
  return [el("tr", {},
    el("td", {}, r.id ? tickBox(r, r.label) : null), el("td", { class: "num" }, size(r.kb)),
    el("td", { class: "tag " + r.safety }, r.safety),
    el("td", {}, r.label, r.path ? el("div", { class: "path" }, short(r.path)) : null),
    el("td", {}, r.note, r.cmd ? command(r.cmd) : null),
    el("td", {}, r.preview ? previewButton(r.preview, place) : r.path ? finderButton(r.path) : null)), under];
}

/* ---------------------------------------------------------------- Apps and Big files */

async function apps(show) {
  show(waiting("Measuring your apps…"));
  const rows = await api("/api/apps"), most = rows.length ? rows[0].kb : 1;
  show(el("div", { class: "top" }, el("span", { class: "total" }, size(sum(rows))),
    el("span", { class: "soft" }, `in ${plural(rows.length, "app")}. Red means you haven't opened it for a year.`)),
  el("table", {}, el("tr", {}, el("th", { class: "num" }, "Size"), el("th", {}, "App"), el("th", { class: "length" }), el("th", {}, "Last opened"), el("th", {})),
    rows.map(r => el("tr", {}, el("td", { class: "num" }, size(r.kb)), el("td", {}, r.name, el("div", { class: "path" }, short(r.path))),
      el("td", { class: "length" }, bar(r.kb, most)), el("td", { class: r.old ? "old" : null }, r.last || "macOS doesn't know"),
      el("td", {}, finderButton(r.path))))));
}

async function big(show) {
  show(waiting("Searching for files over 500 MB. This can take a few minutes."));
  const rows = await api("/api/big");
  show(el("div", { class: "top" }, el("span", { class: "total" }, size(sum(rows))),
    el("span", { class: "soft" }, `in ${plural(rows.length, "file")} over 500 MB. Red means nobody opened it for six months.`)),
  el("table", {}, el("tr", {}, el("th", { class: "num" }, "Size"), el("th", {}, "File"), el("th", {}, "Last used"), el("th", {})),
    rows.map(r => el("tr", {}, el("td", { class: "num" }, size(r.kb)), el("td", {}, r.name, el("div", { class: "path" }, short(r.path))),
      el("td", { class: r.old ? "old" : null }, r.days === 0 ? "today" : plural(r.days, "day") + " ago"), el("td", {}, /\.photoslibrary\//i.test(r.path) ? el("button", { class: "quiet", onclick: () => open("photos", "library") }, "See in Photos and videos") : finderButton(r.path))))));
}

/* ---------------------------------------------------------------- Photos */

const pictureMemory = new Map(); // id -> data: address
let mediaKind = "all";

// Asks for a picture only when its place comes into view, so a long list stays quick.
const inView = new IntersectionObserver(entries => entries.filter(e => e.isIntersecting).forEach(e => {
  inView.unobserve(e.target);
  e.target.load();
}), { rootMargin: "200px" });

function thumb(id, name) {
  const box = el("button", { class: "thumb", "aria-label": `Look at ${name}`, onclick: () => lookAt(id, name) }, name.split(".").pop().slice(0, 4).toUpperCase());
  const put = image => box.replaceChildren(el("img", { src: image, alt: "" }));
  if (pictureMemory.has(id)) put(pictureMemory.get(id));
  else {
    box.load = async () => {
      try {
        const { image } = await api("/api/picture?id=" + encodeURIComponent(id));
        if (image) { pictureMemory.set(id, image); put(image); }
      } catch { /* the letters stay */ }
    };
    inView.observe(box);
  }
  return box;
}

// Shows a larger picture. With `remove` it also asks whether to delete the item.
async function lookAt(id, name, remove) {
  const box = $("dialog"), place = el("div", { class: "look" }, "Opening…");
  box.replaceChildren(el("h2", {}, remove ? `Delete ${name}?` : name), place,
    remove ? el("p", { class: "soft" }, "With iCloud Photos it also goes from your other devices. You can get it back from Recently Deleted in Photos for about 30 days.") : null,
    el("div", { class: "foot" }, closeButton(remove ? "Cancel" : "Close"), remove ? el("button", { class: "act", onclick: remove }, "Delete") : null));
  if (!box.open) box.showModal();
  try {
    const { image } = await api("/api/picture?big=1&id=" + encodeURIComponent(id));
    place.replaceChildren(image ? el("img", { src: image, alt: name }) : "macOS can't make a picture of this file.");
  } catch (err) {
    place.replaceChildren(err.message);
  }
}

async function photos(show, part = "files") {
  const tab = (id, text) => el("button", { class: "quiet", "aria-pressed": String(part === id), onclick: () => open("photos", id) }, text);
  const parts = el("div", { class: "top" }, tab("files", "Files on this Mac"), tab("library", "In the Photos app"));
  await (part === "library" ? libraryPart : filesPart)((...nodes) => show(parts, ...nodes));
}

async function filesPart(show) {
  show(waiting("Looking for photos and videos in your folders. This can take a few minutes."));
  const found = await api("/api/media");
  if (!found.items.length) {
    return show(el("p", { class: "soft" }, "No photos or videos over 1 MB in your folders. Yours may all be in the Photos app."));
  }
  const draw = () => {
    const rows = found.items.filter(i => mediaKind === "all" || i.kind === mediaKind), few = 100;
    const lines = rows.map(mediaRow);
    lines.slice(few).forEach(r => { r.hidden = true; });
    const more = el("button", { class: "quiet", onclick: () => { lines.forEach(r => { r.hidden = false; }); more.remove(); } }, `Show ${rows.length - few} more`);
    const filter = (id, text) => el("button", { class: "quiet", "aria-pressed": String(mediaKind === id), onclick: () => { mediaKind = id; draw(); } }, text);
    show(
      el("div", { class: "top" }, el("span", { class: "total" }, size(found.kb)),
        el("span", { class: "soft" }, `in ${plural(found.count, "photo and video file")} over 1 MB`), el("span", { class: "grow" }),
        filter("all", "All"), filter("photo", "Photos"), filter("video", "Videos")),
      el("p", { class: "soft" }, "Tick what you don't want and move it to the Trash. If Desktop and Documents are in iCloud, it also goes from your other devices. " +
        "Files in code projects and in the libraries of apps are left out."),
      el("table", { class: "media" }, lines), rows.length > few ? el("p", {}, more) : null,
      found.count > found.items.length ? el("p", { class: "soft" }, `${found.count - found.items.length} smaller ones not shown.`) : null);
  };
  draw();
}

function mediaRow(i) {
  const name = nameOf(i.path);
  return el("tr", {}, el("td", {}, tickBox(i, name)), el("td", {}, thumb(i.id, name)), el("td", { class: "num" }, size(i.kb)),
    el("td", {}, name, el("div", { class: "path" }, short(i.path))), el("td", { class: "soft" }, i.date), el("td", {}, finderButton(i.path)));
}

async function libraryPart(show) {
  show(waiting("Looking through your Photos library. A big one can take a few minutes."));
  const { libraries } = await api("/api/photos");
  if (!libraries.length) return show(el("p", { class: "soft" }, "There is no Photos library in your home folder."));
  show(
    el("div", { class: "note" }, "Photos itself has to delete these, because moving files out of the library by hand breaks it. ",
      el("b", {}, "With iCloud Photos, what you delete also goes from your other devices.")),
    libraries.map(photoLibrary),
    el("section", { class: "find" }, el("h3", {}, "More ways to save space"), el("ul", { class: "tips" },
      el("li", {}, "If you use iCloud Photos, turn on Optimize Mac Storage in Photos, Settings, iCloud. Your Mac then keeps smaller versions when space runs low, and the originals stay in iCloud."),
      el("li", {}, "Photos finds pictures you have twice. Open Duplicates in its sidebar and choose Merge."),
      el("li", {}, "What you delete goes to Recently Deleted first. The space comes free when you empty that too."))));
}

function photoLibrary(lib) {
  const most = Math.max(1, ...lib.parts.map(p => p.kb));
  return [
    el("div", { class: "top" }, lib.locked ? null : el("span", { class: "total" }, size(lib.kb)),
      el("div", {}, el("b", {}, lib.name), el("div", { class: "path" }, short(lib.path))), el("span", { class: "grow" }), finderButton(lib.path)),
    lib.error ? el("p", { class: "note bad" }, lib.error, lib.locked ? " You can allow it in System Settings, Privacy & Security, Full Disk Access." : "") : null,
    lib.parts.length ? el("table", { class: "parts" }, lib.parts.map(p => el("tr", {}, el("td", { class: "num" }, size(p.kb)),
      el("td", {}, p.label, el("div", { class: "path" }, p.note)), el("td", { class: "length" }, bar(p.kb, most))))) : null,
    lib.away ? el("p", { class: "soft away" }, `${plural(lib.away, "more item")} ${lib.away === 1 ? "has" : "have"} no original on this Mac, so deleting ${lib.away === 1 ? "it" : "them"} frees little here.`) : null,
    lib.groups.map(photoGroup)];
}

function photoGroup(g) {
  const few = 10, rows = g.items.map(i => photoRow(i, g.id !== "deleted", g.id === "cloud"));
  rows.slice(few).forEach(r => { r.hidden = true; });
  const more = el("button", { class: "quiet", onclick: () => { rows.forEach(r => { r.hidden = false; }); more.remove(); } }, `Show ${rows.length - few} more`);
  return el("section", { class: "find" },
    el("h3", {}, `${g.title} (${g.count})`, el("span", { class: "num" }, size(g.kb))), el("p", {}, g.why), el("p", {}, g.how),
    el("table", { class: "media" }, rows), rows.length > few ? el("p", {}, more) : null,
    g.count > g.items.length ? el("p", {}, `${g.count - g.items.length} not listed here.`) : null);
}

function photoRow(i, canShow, canDelete) {
  const problem = el("div", { class: "path", role: "status" });
  const showIt = async () => {
    problem.textContent = "Opening Photos…";
    try {
      problem.textContent = (await api("/api/show", { id: i.id })).problem || "";
    } catch (err) {
      problem.textContent = err.message;
    }
  };
  const deleteIt = async () => {
    $("dialog").close();
    problem.textContent = "macOS is asking you to confirm…";
    buttons.hidden = true;
    try {
      const { deleted, message } = await api("/api/delete-photo", { id: i.id });
      problem.textContent = message;
      buttons.hidden = deleted;
    } catch (err) {
      problem.textContent = err.message;
      buttons.hidden = false;
    }
  };
  const buttons = el("div", { class: "buttons" }, canShow ? el("button", { class: "quiet", onclick: showIt }, "Show in Photos") : null,
    canDelete ? el("button", { class: "quiet", onclick: () => lookAt(i.id, i.name, deleteIt) }, "Delete") : null, copyButton(i.name));
  return el("tr", {}, el("td", {}, thumb(i.id, i.name)), el("td", { class: "num" }, size(i.kb)), el("td", {}, i.name, problem),
    el("td", { class: "soft" }, i.date), el("td", {}, buttons));
}

/* ---------------------------------------------------------------- tabs */

const TABS = { explore, smart, junk, apps, big, photos };
let currentTab = "explore", visit = 0;

// Opens a tab. `show` replaces the view, and does nothing once the person has gone to another tab.
async function open(tab, ...details) {
  const mine = ++visit;
  if (tab !== currentTab) { ticked.clear(); showTray(); }
  currentTab = tab;
  document.querySelectorAll("nav button").forEach(b => b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  const show = (...nodes) => {
    if (mine !== visit) return false;
    view.replaceChildren(...nodes.flat(Infinity).filter(Boolean));
    return true;
  };
  try {
    await TABS[tab](show, ...details);
  } catch (err) {
    show(el("p", { class: "note bad" }, err.message));
  }
}

document.querySelectorAll("nav button").forEach(b => b.addEventListener("click", () => open(b.dataset.tab)));
api("/api/start").then(start => {
  home = start.home;
  $("demo").hidden = !start.demo;
  document.querySelectorAll("footer a[hidden]").forEach(a => { a.hidden = !start.pages.includes(a.getAttribute("href")); });
  showDisk(start.disk);
  open("explore");
}).catch(err => view.replaceChildren(el("p", { class: "note bad" }, err.message)));
