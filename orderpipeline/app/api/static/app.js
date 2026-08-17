const STATUS_ORDER = [
  "placed", "confirmed", "preparing", "ready", "out_for_delivery", "delivered", "cancelled", "failed",
];
const TERMINAL = new Set(["delivered", "cancelled", "failed"]);

const boardEl = document.getElementById("board");
const healthEl = document.getElementById("health");
const resourcesEl = document.getElementById("resources");
const feedEl = document.getElementById("feed");
const connDot = document.getElementById("connDot");
const connLabel = document.getElementById("connLabel");
const canvas = document.getElementById("sparkline");
const ctx = canvas.getContext("2d");

const HISTORY_LEN = 60;
const history = { ingested: [], delivered: [], failed: [] };
let latestCounts = Object.fromEntries(STATUS_ORDER.map((s) => [s, 0]));

function fmtRate(n) {
  return (n ?? 0).toFixed(1);
}

function renderTiles(totals, rates, statusCounts) {
  document.getElementById("tileIngested").textContent = fmtRate(rates?.ingested_total);
  document.getElementById("tileDelivered").textContent = fmtRate(rates?.delivered_total);
  document.getElementById("tileFailed").textContent = totals?.failed_total ?? 0;
  document.getElementById("tileCancelled").textContent = totals?.cancelled_total ?? 0;

  const inFlight = STATUS_ORDER.filter((s) => !TERMINAL.has(s)).reduce((sum, s) => sum + (statusCounts[s] ?? 0), 0);
  document.getElementById("tileInFlight").textContent = inFlight;

  const deliveredTotal = totals?.delivered_total ?? 0;
  const terminal = deliveredTotal + (totals?.failed_total ?? 0) + (totals?.cancelled_total ?? 0);
  const successRate = terminal > 0 ? ((deliveredTotal / terminal) * 100).toFixed(1) + "%" : "—";
  document.getElementById("tileSuccess").textContent = successRate;
}

// ---- Kanban board ----

let boardData = Object.fromEntries(STATUS_ORDER.map((s) => [s, []]));

function renderBoard() {
  boardEl.innerHTML = STATUS_ORDER.map((status) => {
    const cards = boardData[status] || [];
    const count = latestCounts[status] ?? 0;
    const cardsHtml = cards.length
      ? cards.map((order) => renderCard(order, status)).join("")
      : `<div class="board-empty">empty</div>`;
    return `
      <div class="board-column" style="--col-color:var(--c-${status})">
        <div class="board-column-header">
          <span>${status.replace(/_/g, " ")}</span>
          <span class="board-column-count">${count}</span>
        </div>
        <div class="board-column-body">${cardsHtml}</div>
      </div>`;
  }).join("");

  boardEl.querySelectorAll("button[data-advance]").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.disabled = true;
      fetch(`/api/orders/${btn.dataset.advance}/advance`, { method: "POST" }).finally(() => setTimeout(refreshBoard, 400));
    });
  });
  boardEl.querySelectorAll("button[data-decline]").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.disabled = true;
      fetch(`/api/orders/${btn.dataset.decline}/decline`, { method: "POST" }).finally(() => setTimeout(refreshBoard, 400));
    });
  });
  boardEl.querySelectorAll("button[data-info]").forEach((btn) => {
    btn.addEventListener("click", () => showOrderDetails(btn.dataset.info));
  });
}

function renderCard(order, status) {
  const shortId = order.id.slice(0, 8);
  const actionButtons = TERMINAL.has(status)
    ? ""
    : `<button data-advance="${order.id}">Next →</button>
       <button data-decline="${order.id}">✕</button>`;
  return `
    <div class="board-card">
      <span class="board-card-id">${shortId}</span>
      <span class="board-card-customer">${order.customer_name}</span>
      <div class="board-card-buttons">
        ${actionButtons}
        <button data-info="${order.id}" title="Order details">ℹ</button>
      </div>
    </div>`;
}

// ---- order details modal ----

const modalOverlay = document.getElementById("orderModal");
const modalBody = document.getElementById("modalBody");

function fmtMoney(value) {
  return `$${Number(value).toFixed(2)}`;
}

async function showOrderDetails(orderId) {
  try {
    const resp = await fetch(`/api/orders/${orderId}`);
    const body = await resp.json();
    if (!body.success) return;
    const o = body.data;
    const itemRows = o.items
      .map((item) => `<tr><td>${item.name}</td><td>${item.quantity}</td><td>${fmtMoney(item.unit_price)}</td></tr>`)
      .join("");
    modalBody.innerHTML = `
      <h3>Order <span class="dim">${o.id}</span></h3>
      <span class="badge" style="background:var(--c-${o.status});color:#0b0e14">${o.status.replace(/_/g, " ")}</span>
      <div class="modal-grid">
        <span class="dim">customer</span><span>${o.customer_name}</span>
        <span class="dim">restaurant</span><span>${o.restaurant_id}</span>
        <span class="dim">courier</span><span>${o.courier_id ?? "—"}</span>
        <span class="dim">total</span><span>${fmtMoney(o.total_amount)}</span>
        <span class="dim">placed</span><span>${new Date(o.created_at).toLocaleString()}</span>
        <span class="dim">last update</span><span>${new Date(o.updated_at).toLocaleString()}</span>
        ${o.failure_reason ? `<span class="dim">reason</span><span>${o.failure_reason}</span>` : ""}
      </div>
      <table class="modal-items">
        <thead><tr><th>Item</th><th>Qty</th><th>Price</th></tr></thead>
        <tbody>${itemRows}</tbody>
      </table>
      <div class="dim modal-footnote">client_order_id: ${o.client_order_id}</div>`;
    modalOverlay.classList.remove("hidden");
  } catch {
    // transient - user can just click the info button again
  }
}

document.getElementById("modalClose").addEventListener("click", () => modalOverlay.classList.add("hidden"));
modalOverlay.addEventListener("click", (e) => {
  if (e.target === modalOverlay) modalOverlay.classList.add("hidden");
});

async function refreshBoard() {
  try {
    const resp = await fetch("/api/orders/board?limit=6");
    const body = await resp.json();
    if (body.success) {
      boardData = body.data;
      renderBoard();
    }
  } catch {
    // transient - next poll retries
  }
}

// ---- system health ----

function renderHealth(downstream) {
  if (!downstream) return;
  const rows = [];
  for (const system of ["restaurant", "courier"]) {
    const inOutage = downstream[`${system}_in_outage`];
    const cls = !downstream.reachable ? "down" : inOutage ? "degraded" : "ok";
    const label = !downstream.reachable ? "unreachable" : inOutage ? "outage" : "ok";
    rows.push(`
      <div class="health-row">
        <span class="health-name">${system}</span>
        <span class="health-status"><span class="dot ${cls}"></span>${label}</span>
      </div>`);
  }
  if (downstream.reachable) {
    rows.push(`
      <div class="health-row">
        <span class="health-name">latency</span>
        <span class="health-status">${downstream.latency_ms}ms</span>
      </div>`);
  }
  healthEl.innerHTML = rows.join("");
}

function renderResources(resources) {
  if (!resources) return;
  const rows = [];
  for (const [name, usage] of [["app", resources.app], ["downstream-simulator", resources.downstream_simulator]]) {
    rows.push(
      usage
        ? `<div class="health-row">
             <span class="health-name">${name}</span>
             <span class="health-status">${usage.cpu_percent}% cpu · ${usage.memory_mb}MB</span>
           </div>`
        : `<div class="health-row">
             <span class="health-name">${name}</span>
             <span class="health-status">unavailable</span>
           </div>`
    );
  }
  resourcesEl.innerHTML = rows.join("");
}

// ---- throughput sparkline ----

function pushHistory(rates) {
  history.ingested.push(rates?.ingested_total ?? 0);
  history.delivered.push(rates?.delivered_total ?? 0);
  history.failed.push(rates?.failed_total ?? 0);
  for (const key of Object.keys(history)) {
    if (history[key].length > HISTORY_LEN) history[key].shift();
  }
  drawSparkline();
}

function drawSparkline() {
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const allValues = [...history.ingested, ...history.delivered, ...history.failed];
  const max = Math.max(1, ...allValues);
  const series = [
    { data: history.ingested, color: "#5b8cff" },
    { data: history.delivered, color: "#3ecf8e" },
    { data: history.failed, color: "#f2555a" },
  ];
  for (const { data, color } of series) {
    if (data.length < 2) continue;
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    data.forEach((value, i) => {
      const x = (i / (HISTORY_LEN - 1)) * w;
      const y = h - (value / max) * (h - 10) - 5;
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }
}

// ---- recent activity feed ----

function renderFeedEntry(event) {
  const time = new Date((event.created_at ?? event.ts * 1000) || Date.now());
  const timeLabel = time.toLocaleTimeString();
  const shortId = (event.order_id || "").slice(0, 8);
  const to = event.to_status || event.status || "";
  const row = document.createElement("div");
  row.className = "feed-row";
  row.innerHTML = `
    <span class="feed-order">${shortId}</span>
    <span class="feed-customer">${event.customer_name ?? ""}</span>
    <span class="badge" style="background:var(--c-${to});color:#0b0e14">${to.replace(/_/g, " ")}</span>
    <span class="feed-time">${timeLabel}</span>`;
  feedEl.prepend(row);
  while (feedEl.children.length > 40) feedEl.removeChild(feedEl.lastChild);
}

// ---- websocket ----

function setConnected(connected) {
  connDot.classList.toggle("ok", connected);
  connLabel.textContent = connected ? "live" : "reconnecting…";
}

let socket;
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${proto}://${location.host}/ws`);

  socket.onopen = () => setConnected(true);
  socket.onclose = () => {
    setConnected(false);
    setTimeout(connect, 1500);
  };
  socket.onerror = () => socket.close();

  socket.onmessage = (raw) => {
    const msg = JSON.parse(raw.data);
    if (msg.type === "snapshot") {
      latestCounts = msg.status_counts;
      renderTiles(msg.totals, {}, latestCounts);
      renderHealth(msg.downstream);
      renderResources(msg.resources);
      renderBoard();
      (msg.recent_events || []).slice().reverse().forEach(renderFeedEntry);
    } else if (msg.type === "stats") {
      latestCounts = msg.status_counts;
      renderTiles(msg.totals, msg.rates, latestCounts);
      renderBoard();
      pushHistory(msg.rates);
    } else if (msg.type === "system_health") {
      renderHealth(msg.downstream);
      renderResources(msg.resources);
    } else if (msg.type === "order_created" || msg.type === "order_updated") {
      renderFeedEntry(msg);
      refreshBoard();
    }
  };
}

connect();
refreshBoard();
setInterval(refreshBoard, 2000);

// ---- place order ----

document.getElementById("placeOrderBtn").addEventListener("click", async () => {
  await fetch("/api/orders/demo", { method: "POST" });
  refreshBoard();
});

// ---- automatic load controls ----

async function refreshLoadStatus() {
  try {
    const resp = await fetch("/api/control/status");
    const body = await resp.json();
    if (!body.success) return;
    const data = body.data;
    document.getElementById("rateEffective").textContent = `${data.effective_rate.toFixed(1)}/s`;
    document.getElementById("rushStatus").textContent = data.rush_active
      ? `rush ${data.rush_rate.toFixed(0)}/s — ${Math.round(data.rush_seconds_remaining)}s left`
      : data.base_rate > 0
        ? `steady at ${data.base_rate.toFixed(1)}/s`
        : data.processing_enabled
          ? "generation paused, draining backlog"
          : "not running";
  } catch {
    // downstream briefly unreachable - health panel already shows this
  }
}

async function setRate(rate) {
  await fetch("/api/control/rate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ orders_per_second: Math.max(0, rate) }),
  });
  refreshLoadStatus();
}

document.getElementById("autoStartBtn").addEventListener("click", async () => {
  await fetch("/api/control/start", { method: "POST" });
  refreshLoadStatus();
});
document.getElementById("autoStopBtn").addEventListener("click", async () => {
  await fetch("/api/control/pause", { method: "POST" });
  refreshLoadStatus();
});

document.querySelectorAll("button[data-rate]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const status = await (await fetch("/api/control/status")).json();
    const current = status?.data?.base_rate ?? 0;
    setRate(current + Number(btn.dataset.rate));
  });
});

refreshLoadStatus();
setInterval(refreshLoadStatus, 2000);

// ---- chaos toggle ----

document.querySelectorAll("button[data-chaos]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    await fetch(`/api/control/chaos/${btn.dataset.chaos}/toggle`, { method: "POST" });
  });
});
