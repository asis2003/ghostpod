const POLL_MS = 3000;

function formatEta(minutes) {
  if (minutes === null || minutes === undefined) return "no risk";
  if (minutes <= 0) return "now";
  return `${minutes.toFixed(1)} min`;
}

function pctOfLimit(current, limit) {
  return Math.min(100, Math.max(0, (current / limit) * 100));
}

function renderPods(pods) {
  const grid = document.getElementById("pod-grid");

  if (!pods.length) {
    grid.innerHTML = `<p class="empty-state">Waiting for first metrics poll...</p>`;
    return;
  }

  grid.innerHTML = pods.map(pod => {
    const memPct = pctOfLimit(pod.memory_trend.current_value, pod.memory_trend.limit_value);
    const cpuPct = pctOfLimit(pod.cpu_trend.current_value, pod.cpu_trend.limit_value);
    const eta = pod.minutes_to_memory_breach ?? pod.minutes_to_cpu_breach;

    return `
      <div class="pod-card ${pod.risk_level}">
        <span class="risk-badge ${pod.risk_level}">${pod.risk_level}</span>
        <h3>${pod.pod_name}</h3>
        <div class="namespace">${pod.namespace}</div>

        <div class="metric-row">
          <span class="label">Memory</span>
          <span>${pod.memory_trend.current_value.toFixed(0)} / ${pod.memory_trend.limit_value.toFixed(0)} MB</span>
        </div>
        <div class="bar-track"><div class="bar-fill" style="width:${memPct}%"></div></div>

        <div class="metric-row">
          <span class="label">CPU</span>
          <span>${pod.cpu_trend.current_value.toFixed(0)} / ${pod.cpu_trend.limit_value.toFixed(0)} m</span>
        </div>
        <div class="bar-track"><div class="bar-fill" style="width:${cpuPct}%"></div></div>

        <div class="metric-row">
          <span class="label">Time to breach</span>
          <span>${formatEta(eta)}</span>
        </div>

        <div class="reason">${pod.reason}</div>
      </div>
    `;
  }).join("");
}

function renderAlerts(alerts) {
  const list = document.getElementById("alert-list");
  if (!alerts.length) {
    list.innerHTML = `<li class="empty-state" style="border:none;background:none;">No alerts yet</li>`;
    return;
  }
  list.innerHTML = alerts.map(a => `
    <li class="${a.risk_level}">
      <strong>${a.namespace}/${a.pod_name}</strong> — ${a.message}
    </li>
  `).join("");
}

async function poll() {
  try {
    const [podsRes, alertsRes] = await Promise.all([
      fetch("/api/pods"),
      fetch("/api/alerts"),
    ]);
    renderPods(await podsRes.json());
    renderAlerts(await alertsRes.json());
  } catch (err) {
    console.error("Poll failed", err);
  }
}

poll();
setInterval(poll, POLL_MS);
