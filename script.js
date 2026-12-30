import {i as reactFactory, t as domFactory} from "./assets/framework-D_rUT4EX.js";
import App from "./assets/page.js";

const react = reactFactory(), dom = domFactory();
const originalFetch = window.fetch.bind(window);

// The tracker is a static GitHub Pages site. Merge the latest scheduled
// source-check snapshot into the application's review queue on each reload.
window.fetch = async (input, options = {}) => {
  const path = typeof input === "string" ? input : input.url;
  if (path === "/api/tracker" && (!options.method || options.method === "GET")) {
    const response = await originalFetch("./data.json", {cache: "no-store"});
    if (!response.ok) return response;
    const data = await response.json();
    try {
      const updatesResponse = await originalFetch("./updates.json?t=" + Date.now(), {cache: "no-store"});
      if (!updatesResponse.ok) throw new Error("Source snapshot unavailable");
      const snapshot = await updatesResponse.json();
      if (!Array.isArray(snapshot.records)) throw new Error("Invalid source snapshot");
      data.pending = snapshot.records.length;
      data.changes = [
        ...(data.changes || []).filter(change => change.kind !== "Review"),
        ...snapshot.records.filter(item => item.title && /^https?:\/\//i.test(item.url || "")).map(item => ({
          kind: "Review",
          source: item.publisher || item.source_id || "Source",
          reason: (item.verification || "REPORTED") + " · Collected " + (item.fetched_at_ist || snapshot.last_sync_ist || "unknown"),
          title: item.title,
          url: item.url
        }))
      ];
      data.feeds = Object.entries(snapshot.source_health || {}).map(([name, info]) => ({
        name, ok: info.status === "ok", count: info.new_items || 0, lastGood: null
      }));
      data.changes.unshift({
        kind: "Review",
        source: "Scheduled source check",
        reason: "Last check · " + (snapshot.last_sync_ist || "unknown"),
        title: "Latest source check: " + (snapshot.new_this_run || 0) + " new items",
        url: "./updates.json"
      });
    } catch (error) {
      console.warn("Could not load the source-check snapshot:", error);
    }
    return new Response(JSON.stringify(data), {status: 200, headers: {"Content-Type": "application/json"}});
  }
  return originalFetch(input, options);
};

dom.createRoot(document.getElementById("root")).render(react.createElement(App));

// GitHub Pages cannot run a source scan from a visitor's browser.
const clean = () => {
  document.querySelectorAll("button,a").forEach(element => {
    if (["Check feeds", "Editor sign-in", "GitHub Actions workflow"].includes(element.textContent.trim())) element.remove();
  });
};
new MutationObserver(clean).observe(document.getElementById("root"), {subtree: true, childList: true});
