/* Shared helpers: nav, formatting, tiny SVG charts, tables, CSV export. No dependencies. */
/* Each demo page belongs to a room (data / ai / fin) and, where two demos form one project, to a group. */
const PAGES = {
  "01-mcp": { name: "Claude + ERP (MCP)", room: "ai" }, "08-whatsapp": { name: "WhatsApp assistant", room: "ai" }, "05-rag": { name: "SOP chatbot (RAG)", room: "ai" },
  "02-reporting": { name: "ERP reporting", room: "fin" },
  "03-reconciliation": { name: "Reconciliation", room: "fin", group: "sp" }, "04-po-monitor": { name: "PO monitor", room: "fin", group: "sp" },
  "06-forecast": { name: "Demand forecast", room: "data", group: "di" }, "07-inventory": { name: "Inventory", room: "data", group: "di" },
};
const GROUPS = { sp: { title: "Sales & Purchase Control", pages: ["03-reconciliation", "04-po-monitor"] }, di: { title: "Demand & Inventory Planning", pages: ["06-forecast", "07-inventory"] } };
const ROOMS = { data: ["Data Studio", "#0f8b8d"], ai: ["Automation Lab", "#5b4bdb"], fin: ["Finance Desk", "#d9822b"] };
const NAV = ["08-whatsapp", "01-mcp", "05-rag", "02-reporting", "03-reconciliation", "06-forecast"];   // one pill per project
const COLORS = ["#0f8b8d", "#5b4bdb", "#d9822b", "#b4457a", "#8a7a1f", "#2f6fb0"];
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const inr = n => "₹" + Math.round(n).toLocaleString("en-IN");
const inrK = n => n >= 1e7 ? "₹" + (n / 1e7).toFixed(2) + " Cr" : n >= 1e5 ? "₹" + (n / 1e5).toFixed(1) + " L" : inr(n);
const num = n => Math.round(n).toLocaleString("en-IN");
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ROOT = document.currentScript.src.replace(/assets\/common\.js.*$/, "");


/* "From the FLO floor": what each demo mirrors in the real operation. Facts only from FLO's own setup notes and code; no names, addresses, tokens or figures. */
const FLO_NOTES = {
  "01-mcp": ["Two read-only Easy Trade endpoints (current year, older years), each with its own access token", "Tally connector: read tools allowed, <b>ledger-create-update</b> and <b>delete-master</b> blocked", "Questions route to the right company: FLO Wing, FLO Mumbai or FLO Roots, and the answer says which", "Works on the office network; outside it needs a VPN, as in the real setup guide"],
  "02-reporting": ["Mirrors the routines the team runs from Tally and Easy Trade: <b>bills due in 2 days and in 5 days</b>", "Previous billing day's sale bills, and the sales register for the week two weeks back (delivery confirmation)", "Client dues split into one follow-up list per collector", "Output is rewritten each night, so a re-run never double-counts"],
  "03-reconciliation": ["Easy Trade already shapes bills into Tally vouchers through import views; this checks the voucher really exists and matches", "Sale order, challan, bill, voucher is the real document chain", "The live dashboard does the same for the order sheet against the ERP, with an audit log of safe auto-fixes", "Only exceptions are listed, so the team reviews tens of lines, not thousands"],
  "04-po-monitor": ["Easy Trade keeps purchase orders with verify and approve flags; the stage logic reads the same flags", "Fabric POs are tracked per PO: metres ordered, received and pending", "The ops assistant answers overdue-fabric-PO questions from the same numbers", "Late means past due date; very old balances are reported separately instead of chased"],
  "05-rag": ["The real assistant keeps its rules in markdown cards, one card per heading, plus a glossary of about 40 business terms", "Questions arrive in Hinglish and English, with spelling mistakes", "If the cards don't answer, the bot says so and the gap is listed for an admin to write a new card", "This demo isolates the retrieval and the refuse-when-unsure test"],
  "06-forecast": ["Garment demand is seasonal by category, which is why seasonal baselines are tested first", "In the real setup, sales by design and party come from Easy Trade; stock and open POs from the same database", "Reorder suggestion = forecast - stock - open POs", "A complex model is kept only if it beats the simple baseline in backtests"],
  "07-inventory": ["Built for Vidhika Industries, the family handmade paper manufacturing business, not for FLO", "Raw materials and finished paper products are tracked as two stock layers", "Reorder points come from past usage and supplier lead time, the same history-based logic as the FLO forecast", "Slow stock is flagged by age so cash is not locked in old goods"],
  "08-whatsapp": ["Bill and payment messages run from a daily scheduled script: bills generated in the ERP, client details from the accounts package, one row per bill in a spreadsheet", "A new row triggers a workflow in a WhatsApp business platform that sends an approved <b>template</b> message to the client", "Late-order and late-PO nudges go to the team and to suppliers; the owner gets a morning digest and can ask questions in chat", "The owner assistant is rules-first: every number is computed from the database; a question no rule covers is refused and logged"]
};
function mountNote(active) {
  const n = FLO_NOTES[active], h = $(".page-head"); if (!n || !h) return;
  const title = active === "07-inventory" ? "From the Vidhika Industries floor" : active === "08-whatsapp" ? "How it runs in real life" : "From the FLO floor";
  const foot = active === "07-inventory" ? "The data below is generated; no real stock, customer or price appears." : active === "08-whatsapp" ? "Described from the real setup. Everything on this page is generated, so no real party, phone number or figure appears." : "Real workflow facts from FLO's setup. The data below is generated, so no real party, rate or figure appears.";
  h.insertAdjacentHTML("afterend", `<section class="flo"><h3>${title}</h3><ul>${n.map(x => `<li>${x}</li>`).join("")}</ul><div class="real">${foot}</div></section>`);
}
function reveal() {
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: .08 });
  $$(".reveal").forEach(el => io.observe(el));
}

function mountNav(active) {
  const me = PAGES[active], g = me.group && GROUPS[me.group];
  document.body.dataset.room = me.room;
  const links = NAV.map(k => {
    const p = PAGES[k], on = k === active || (g && g.pages.includes(k));
    const title = p.group ? GROUPS[p.group].title : p.name;
    return `<a href="${ROOT}demos/${k}.html" class="${on ? "on" : ""}" style="--dot:${ROOMS[p.room][1]}"><i></i>${title.replace("Planning", "").replace("Control", "")}</a>`;
  }).join("");
  document.body.insertAdjacentHTML("afterbegin",
    `<header class="topbar"><div class="wrap"><a class="brand" href="${ROOT}index.html"><i></i>Vidhika Jain <span>portfolio</span></a><nav>${links}</nav></div></header>`);
  const h = $(".page-head");
  if (h) {
    const c = $(".crumb", h);
    if (c) c.innerHTML = `<a href="${ROOT}index.html#${me.room}">\u2190 Portfolio</a><span class="room">${ROOMS[me.room][0]}</span>`;
    if (g) h.insertAdjacentHTML("beforeend", `<div class="group-tabs" style="margin-top:14px">${g.pages.map(k => `<a href="${ROOT}demos/${k}.html" class="${k === active ? "on" : ""}">${PAGES[k].name}</a>`).join("")}</div>`);
    const h1 = $("h1", h); if (h1 && g) h1.insertAdjacentHTML("beforebegin", `<div class="muted" style="font-size:12px;letter-spacing:.12em;text-transform:uppercase;font-weight:700;margin-bottom:6px">${g.title}</div>`);
  }
  mountNote(active);
  const order = ["08-whatsapp", "01-mcp", "05-rag", "02-reporting", "03-reconciliation", "04-po-monitor", "06-forecast", "07-inventory"], i = order.indexOf(active), nx = order[(i + 1) % order.length], pv = order[(i + order.length - 1) % order.length];
  const f = document.querySelector("footer");
  (f || document.body).insertAdjacentHTML(f ? "beforebegin" : "beforeend", `<div class="nextup"><a href="${ROOT}demos/${pv}.html">\u2190 ${PAGES[pv].name}</a><a href="${ROOT}index.html#${me.room}">Back to the map</a><a href="${ROOT}demos/${nx}.html">${PAGES[nx].name} \u2192</a></div>`);
}
async function loadJSON(p) { const r = await fetch(ROOT + "data/" + p); if (!r.ok) throw new Error(p); return r.json(); }

function table(el, cols, rows, opts = {}) {
  const head = cols.map(c => `<th class="${c.n ? "n" : ""}">${esc(c.h)}</th>`).join("");
  const body = rows.map(r => `<tr>${cols.map(c => {
    const v = c.f ? c.f(r) : esc(r[c.k]);
    return `<td class="${c.n ? "n" : ""} ${c.cls || ""}">${v}</td>`;
  }).join("")}</tr>`).join("");
  el.innerHTML = `<div class="tablewrap" style="${opts.maxH ? "max-height:" + opts.maxH : ""}"><table><thead><tr>${head}</tr></thead><tbody>${body || `<tr><td colspan="${cols.length}" class="muted">No rows.</td></tr>`}</tbody></table></div>`;
}
function downloadCSV(name, cols, rows) {
  const q = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const csv = [cols.map(c => q(c.h)).join(",")].concat(rows.map(r => cols.map(c => q(c.csv ? c.csv(r) : r[c.k])).join(","))).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = name; a.click();
}
const badge = (t, k = "gray") => `<span class="badge ${k}">${esc(t)}</span>`;

/* ---- charts ---- */
function barChart(el, data, o = {}) { // data: [{label, value, color?}]
  const W = o.w || 520, H = o.h || 220, m = { l: 46, r: 10, t: 10, b: 38 };
  const max = Math.max(...data.map(d => d.value), 1) * 1.08, bw = (W - m.l - m.r) / data.length, every = Math.ceil(data.length / 14);
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img">`;
  for (let i = 0; i <= 4; i++) {
    const y = m.t + (H - m.t - m.b) * (1 - i / 4), v = max * i / 4;
    s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="#e8ebef"/><text x="${m.l - 6}" y="${y + 4}" text-anchor="end">${(o.fmt || num)(v)}</text>`;
  }
  data.forEach((d, i) => {
    const h = (H - m.t - m.b) * d.value / max, x = m.l + i * bw + bw * .18;
    s += `<rect x="${x}" y="${H - m.b - h}" width="${bw * .64}" height="${h}" rx="3" fill="${d.color || COLORS[0]}"><title>${esc(d.label)}: ${(o.fmt || num)(d.value)}</title></rect>`;
    if (i % every === 0) s += `<text x="${x + bw * .32}" y="${H - m.b + 14}" text-anchor="middle">${esc(d.label.length > 11 ? d.label.slice(0, 10) + "…" : d.label)}</text>`;
  });
  el.innerHTML = s + "</svg>";
}
function hBars(el, data, o = {}) { // horizontal bars in html
  const max = Math.max(...data.map(d => d.value), 1);
  el.innerHTML = data.map(d => `<div style="display:grid;grid-template-columns:150px 1fr 90px;gap:10px;align-items:center;margin:6px 0">
    <div style="font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(d.label)}">${esc(d.label)}</div>
    <div class="bar"><i style="width:${100 * d.value / max}%;background:${d.color || "var(--accent)"}"></i></div>
    <div class="n right" style="font-size:13px">${(o.fmt || num)(d.value)}</div></div>`).join("");
}
function lineChart(el, series, o = {}) { // series: [{name,color,pts:[{x,y}],dash?,band?:[{x,lo,hi}]}], x are indexes or Date strings
  const W = o.w || 900, H = o.h || 300, m = { l: 50, r: 14, t: 12, b: 30 };
  const xs = series.flatMap(s => s.pts.map(p => p.x)); const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const ys = series.flatMap(s => s.pts.map(p => p.y).concat((s.band || []).flatMap(b => [b.lo, b.hi])));
  const y1 = Math.max(...ys, 1) * 1.08, X = x => m.l + (W - m.l - m.r) * (x - x0) / ((x1 - x0) || 1), Y = y => H - m.b - (H - m.t - m.b) * y / y1;
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img">`;
  for (let i = 0; i <= 4; i++) { const y = Y(y1 * i / 4); s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="#e8ebef"/><text x="${m.l - 6}" y="${y + 4}" text-anchor="end">${(o.fmt || num)(y1 * i / 4)}</text>`; }
  (o.xticks || []).forEach(t => { s += `<text x="${X(t.x)}" y="${H - 10}" text-anchor="middle">${esc(t.label)}</text>`; });
  if (o.vline != null) s += `<line x1="${X(o.vline)}" x2="${X(o.vline)}" y1="${m.t}" y2="${H - m.b}" stroke="#9aa5b1" stroke-dasharray="4 4"/><text x="${X(o.vline) + 4}" y="${m.t + 10}">${esc(o.vlabel || "")}</text>`;
  series.forEach(se => {
    if (se.band) s += `<path d="M${se.band.map(b => `${X(b.x)},${Y(b.hi)}`).join("L")}L${[...se.band].reverse().map(b => `${X(b.x)},${Y(b.lo)}`).join("L")}Z" fill="${se.color}" opacity=".13"/>`;
    s += `<path d="M${se.pts.map(p => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join("L")}" fill="none" stroke="${se.color}" stroke-width="${se.w || 2}" ${se.dash ? 'stroke-dasharray="5 4"' : ""}/>`;
  });
  el.innerHTML = s + "</svg>" + `<div class="legend">${series.map(se => `<span><i style="background:${se.color}"></i>${esc(se.name)}</span>`).join("")}</div>`;
}
function stackBar(el, parts) { // parts [{label,value,color}] -> single horizontal stacked bar
  const t = parts.reduce((a, p) => a + p.value, 0) || 1;
  el.innerHTML = `<div style="display:flex;height:22px;border-radius:7px;overflow:hidden">${parts.map(p => `<div title="${esc(p.label)}: ${num(p.value)}" style="width:${100 * p.value / t}%;background:${p.color}"></div>`).join("")}</div>
  <div class="legend">${parts.map(p => `<span><i style="background:${p.color}"></i>${esc(p.label)} · ${num(p.value)}</span>`).join("")}</div>`;
}
