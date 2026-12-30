// Shows collected reports separately from verified project milestones.
const root = document.getElementById("root");
const relevance = /\b(pinaka|drdo|tejas|amca|brahmos|indian navy|indian air force|indian army|iaf|india.{0,30}defen[cs]e|defen[cs]e.{0,30}india|hal|bdl|project 75|akash|agni|rudram|prachand|indian submarine)\b|रक्षा|नौसेना|वायुसेना|डीआरडीओ|भारतीय सेना/i;
let lastSnapshot = null;
let loading = false;

function currentContainer() {
  if (location.hash.split("/")[0].toLowerCase() !== "#updates") return null;
  const h = [...root.querySelectorAll("h1")].find(x => x.textContent.trim().toLowerCase() === "what changed");
  return h?.parentElement || null;
}
function renderFeed() {
  const heading = currentContainer();
  if (!heading || document.getElementById("recent-source-reports")) return;
  const panel = document.createElement("section");
  panel.id = "recent-source-reports";
  panel.className = "panel";
  panel.style.cssText = "padding:22px;margin:20px 0;border:1px solid #383838";
  const title = document.createElement("h2");
  title.textContent = "Latest source reports";
  const description = document.createElement("p");
  description.textContent = "Automatically collected reports for review. Project milestones below are verified separately.";
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.textContent = lastSnapshot ? "Last source check: " + (lastSnapshot.last_sync_ist || "unknown") : "Loading source reports…";
  const button = document.createElement("button");
  button.className = "btn";
  button.textContent = "Reload latest reports";
  button.addEventListener("click", () => loadReports(true));
  const list = document.createElement("div");
  list.id = "recent-source-list";
  const health = document.createElement("details");
  health.id = "source-health";
  const summary = document.createElement("summary");
  summary.textContent = "Source check status";
  health.append(summary);
  panel.append(title, description, button, status, health, list);
  heading.insertAdjacentElement("afterend", panel);
  if (lastSnapshot) populate(panel, lastSnapshot);
}
function populate(panel, snapshot) {
  const list = panel.querySelector("#recent-source-list");
  const status = panel.querySelector('[role="status"]');
  if (!list || !status) return;
  list.replaceChildren();
  status.textContent = "Last source check: " + (snapshot.last_sync_ist || "unknown") + ". Reload fetches the latest published snapshot.";
  const health = panel.querySelector("#source-health");
  if (health) {
    health.querySelectorAll("p").forEach(node => node.remove());
    const names = {pib:"PIB", drdo:"DRDO", et_defence:"ET Defence", theprint:"ThePrint", raksha_anirveda:"Raksha Anirveda", indian_express:"Indian Express", hindustan_times:"Hindustan Times", india_today:"India Today", toi:"Times of India", tribune:"The Tribune", ani_search:"ANI search"};
    for (const [id, name] of Object.entries(names)) {
      const info = snapshot.source_health?.[id];
      const p = document.createElement("p");
      const label = !info ? "not checked in this snapshot" : info.status === "ok" ? "checked" : info.status === "fallback_ok" ? "fallback search returned leads" : "unavailable or no matching results";
      p.textContent = name + ": " + label;
      health.append(p);
    }
  }
  const records = snapshot.records.filter(item =>
    item.title && relevance.test(item.title) && /^https?:\/\//i.test(item.url || "") &&
    !(item.source_id === "pib" && /^\\d{4}-\\d\\d-\\d\\dT/.test(item.published_raw || "")) && Number.isFinite(Date.parse(item.published_raw || ""))
  ).sort((a,b) => Date.parse(b.published_raw) - Date.parse(a.published_raw)).slice(0,30);
  if (!records.length) {
    list.textContent = "No dated matching reports in the latest snapshot.";
    return;
  }
  for (const item of records) {
    const row = document.createElement("article");
    row.style.cssText = "border-top:1px solid #383838;padding:16px 0";
    const meta = document.createElement("small");
    const date = new Date(item.published_raw).toLocaleDateString("en-IN", {timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric"});
    meta.textContent = date + " · " + (item.publisher || "Source") + " · " + (item.verification === "OFFICIAL" ? "Official source" : "Reported");
    const link = document.createElement("a");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = item.title;
    link.style.cssText = "display:block;margin-top:7px;font-weight:600;font-size:1.05rem;color:inherit";
    row.append(meta, link);
    list.append(row);
  }
}
async function loadReports(manual = false) {
  if (loading) return;
  loading = true;
  let panel = document.getElementById("recent-source-reports");
  let status = panel?.querySelector('[role="status"]');
  if (status && manual) status.textContent = "Loading latest published reports…";
  try {
    const response = await fetch("./updates.json?t=" + Date.now(), {cache:"no-store"});
    if (!response.ok) throw new Error("HTTP " + response.status);
    const data = await response.json();
    if (!Array.isArray(data.records)) throw new Error("Invalid snapshot");
    lastSnapshot = data;
    panel = document.getElementById("recent-source-reports");
    if (panel) populate(panel, data);
  } catch (error) {
    panel = document.getElementById("recent-source-reports");
    status = panel?.querySelector('[role="status"]');
    if (status) status.textContent = "Could not reload reports. Please try again.";
    console.warn("Source reports unavailable", error);
  } finally { loading = false; }
}
const observer = new MutationObserver(renderFeed);
observer.observe(root, {childList:true, subtree:true});
window.addEventListener("hashchange", renderFeed);
renderFeed();
loadReports();
setInterval(() => loadReports(), 6 * 60 * 60 * 1000);
