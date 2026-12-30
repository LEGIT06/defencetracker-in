import {i as reactFactory} from "./assets/framework-D_rUT4EX.js";
const {createElement: h, useState} = reactFactory();
const prettyDate = value => new Date(value).toLocaleDateString("en-GB", {
  timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric"
});
const lastCheck = stamp => new Date(stamp).toLocaleString("en-IN", {
  timeZone:"Asia/Kolkata", day:"numeric", month:"short", hour:"2-digit", minute:"2-digit"
}) + " IST";
export const due = stamp => !stamp || Date.now() - stamp > 7 * 3600000;

let pending;
let latestStamp = 0;
const cacheKey = "defencetracker-in:public-snapshot:v2";
function validate(data) {
  if (![data.projects, data.events, data.scans, data.feeds].every(rows => Array.isArray(rows) && rows.length)) {
    throw Error("Incomplete snapshot");
  }
  const ids = new Set(data.projects.map(p => p.id));
  const reviewed = new Set(data.events.filter(e => !e.auto).map(e => e.project));
  if (ids.size !== data.projects.length ||
      data.projects.some(p => !reviewed.has(p.id) || ![p.id, p.name, p.category, p.service].every(x => typeof x === "string" && x)) ||
      data.events.some(e => !ids.has(e.project) || !e.title || !e.status || !e.source || !/^\d{4}-\d{2}-\d{2}$/.test(e.published)) ||
      data.scans.some(scan => !Array.isArray(scan.sources) || !Array.isArray(scan.failed)) ||
      ![data.briefing, data.changes].every(Array.isArray)) throw Error("Invalid snapshot");
  const stamp = data.scans[0].stamp;
  if (!Number.isSafeInteger(stamp) || stamp <= 0 || stamp !== data.saved || stamp < latestStamp) throw Error("Stale snapshot");
  latestStamp = stamp;
  return data;
}

export function savedTracker(fallback) {
  try {
    return validate(JSON.parse(localStorage.getItem(cacheKey)));
  } catch {
    return fallback;
  }
}

export function loadTracker(manual) {
  if (pending) return pending;
  pending = (async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 18000);
    try {
      const url = new URL("./data.json", document.baseURI);
      // Scheduled reads share a short cache window. Manual reads always revalidate.
      url.searchParams.set("v", manual ? Date.now() : Math.floor(Date.now() / 300000));
      const response = await fetch(url, {cache:"no-store", signal:controller.signal});
      if (!response.ok) throw Error("Tracker unavailable");
      const data = validate(await response.json());
      try { localStorage.setItem(cacheKey, JSON.stringify(data)); } catch { /* storage is optional */ }
      return data;
    } finally {
      clearTimeout(timer);
    }
  })().finally(() => { pending = null; });
  return pending;
}

export function reloadMessage(data) {
  const timestamp = data.scans[0]?.stamp;
  return timestamp ? (due(timestamp) ? "Source check overdue · " : "Loaded · Last check ") + lastCheck(timestamp) : "Loaded saved records";
}

function article(row) {
  return h("div", {key:row.id || row.url, className:"log"},
    h("small", null, [prettyDate(row.published), row.source, row.via === "index" ? "Via Google News" : row.confidence,
      row.related && "Related coverage"].filter(Boolean).join(" · ")),
    h("a", {href:row.url, target:"_blank", rel:"noreferrer"}, row.title, " ",
      h("svg", {width:14, height:14, viewBox:"0 0 16 16", fill:"none", stroke:"currentColor",
        strokeWidth:1.5, strokeLinecap:"round", strokeLinejoin:"round", "aria-hidden":true, focusable:false,
        style:{flexShrink:0,verticalAlign:"middle"}}, h("path", {d:"M3 13L13 3M4 3H13V12"}))));
}

export function Briefing({data, busy, reload, keyword, publisher, confidence, filtered, offline, days}) {
  const [limit, setLimit] = useState(3);
  const term = keyword.toLowerCase().trim();
  const cutoff = days ? new Date(Date.now()+19800000 - (Number(days.split(" ")[1])-1)*86400000).toISOString().slice(0,10) : "";
  const stories = (data.briefing || []).filter(row => row.published >= cutoff && (!publisher || publisher === row.source)
    && (!confidence || row.confidence === confidence) && (row.title + " " + row.source).toLowerCase().includes(term));
  const stamp = data.scans?.[0]?.stamp;
  return h("section", {className:"panel digest"},
    h("div", {className:"line"},
      h("h2", null, "Latest source reports"),
      h("button", {className:"btn", disabled:busy, onClick:reload}, busy ? "Loading…" : "Reload")),
    h("p", {className:"meta" + (offline || due(stamp) ? " warning" : "")},
      offline ? "Reload failed. Showing saved records." + (stamp ? " Last check " + lastCheck(stamp) : "") : !stamp ? "Loading source history…" :
      (due(stamp) ? "Check overdue · " : "") + "Last check " + lastCheck(stamp) + " · Every 6 hours" +
      (data.scans[0].failed.length ? " · " + data.scans[0].failed.length + " unavailable" : "")),
    !filtered && stories.slice(0,limit).map(article),
    !filtered && stories.length > limit && h("button", {className:"link", onClick:()=>setLimit(limit+10)}, "More reports ↓"),
    !filtered && limit > 3 && h("button", {className:"link", onClick:()=>setLimit(3)}, "Show less ↑"));
}

export function Checks({data}) {
  return h("section", {className:"panel checks"},
    h("h2", null, "Source checks"),
    h("p", null, "Open a publisher for recent coverage. Indexed reports come via Google News."),
    (data.feeds || []).map(source => {
      const history = data.sourceItems?.[source.key] || [];
      const status = ({direct:"Direct",archive:"Official archive",index:"Indexed",no_matches:"No matches",empty:"Empty feed",unavailable:"Unavailable"})[source.status] || "Unknown";
      return h("details", {key:source.name},
        h("summary", null, h("strong", null, source.name), h("span",{className:"meta"},status)),
        h("p", null, source.lastGood ? "Last read " + lastCheck(source.lastGood) : "No successful read yet",
          source.latest ? " · Latest publication " + prettyDate(source.latest) : "",
          source.routes?.backup === "read" ? " · Official archive from backup check" :
          source.routes?.alternate === "read" ? " · Alternate official archive" :
          source.routes?.direct === "failed" ? " · Direct feed unavailable" : ""),
        history.map(article));
    }));
}
