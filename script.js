let cachedSyncData = null;

async function reloadLiveUpdates(force = false) {
  const btn = [...document.querySelectorAll("button")].find(el =>
    el.textContent.trim().toLowerCase().includes("reload") ||
    el.textContent.trim().toLowerCase().includes("syncing")
  );
  if (btn && force) {
    btn.disabled = true;
    btn.textContent = "Syncing...";
  }
  try {
    if (force || !cachedSyncData) {
      const res = await fetch(`./updates.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error("updates.json not found");
      cachedSyncData = await res.json();
    }
    const data = cachedSyncData;
    const historyPara = [...document.querySelectorAll("p")].find(p =>
      p.textContent.includes("Initial public records compiled") ||
      p.textContent.includes("Last background sync")
    );
    if (historyPara && data.last_sync_ist) {
      const newText = `Last background sync: ${data.last_sync_ist}. ${data.new_this_run || 0} new items found (${data.total_records || 0} total in queue).`;
      if (historyPara.textContent !== newText) historyPara.textContent = newText;
    }
    const queueBtn = [...document.querySelectorAll("button,a,div")].find(el =>
      el.textContent.includes("Recent review queue")
    );
    if (queueBtn && typeof data.total_records === "number") {
      const updated = queueBtn.textContent.replace(/\(\s*\d+\s*\)/, `(${data.total_records})`);
      if (queueBtn.textContent !== updated) queueBtn.textContent = updated;
    }
  } catch (err) {
    console.warn("Reload sync error:", err.message);
  } finally {
    if (btn && force) {
      btn.disabled = false;
      btn.textContent = "Reload";
    }
  }
}

document.addEventListener("click", (e) => {
  const target = e.target.closest("button");
  if (target && target.textContent.trim().toLowerCase() === "reload") {
    e.preventDefault();
    e.stopImmediatePropagation(); // React ko purana 24 Dec text wapas likhne se roke
    reloadLiveUpdates(true);
  }
}, true);

setInterval(() => reloadLiveUpdates(false), 1000);
