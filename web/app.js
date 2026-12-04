// Kural browser client.
// Mic -> 16 kHz PCM -> WebSocket -> Gemini Live (via ADK). Plays 24 kHz PCM replies.
// Shows one chat bubble per turn, a readable action log, owner approvals, live stock and speed against the Shopify admin.
const $ = (id) => document.getElementById(id);
let ws, micCtx, micNode, micStream, playCtx, playTime = 0, live = false;
let sources = [];

// ---------- status ----------
function status(kind, text) {
  const p = $("statusPill"); p.className = "pill status " + kind; p.querySelector("b").textContent = text;
}

// ---------- chat: merge streaming chunks into one bubble per turn ----------
const cur = { user: null, agent: null };   // bubble still receiving text
const norm = (s) => (s || "").replace(/\s+/g, "").toLowerCase();

function bubble(role) {
  $("chatEmpty")?.remove();
  const d = document.createElement("div");
  d.className = `msg ${role} streaming`;
  d.innerHTML = `<div class="who">${role === "user" ? "You" : "Kural"}</div><div class="txt"></div>`;
  d.dataset.text = "";
  $("chat").appendChild(d);
  return d;
}
function setText(d, t) { d.dataset.text = t; d.querySelector(".txt").textContent = t; $("chat").scrollTop = 1e9; }
function closeTurn(role) { if (cur[role]) { cur[role].classList.remove("streaming"); cur[role] = null; } }

function onTranscript(role, m) {
  const other = role === "user" ? "agent" : "user";
  closeTurn(other);                         // a new speaker ends the other side's turn
  if (!cur[role]) {
    // A full text that repeats the bubble just closed replaces it instead of adding a second one.
    const last = [...$("chat").querySelectorAll(`.msg.${role}`)].pop();
    if (!m.partial && last && last === $("chat").lastElementChild && norm(m.text).startsWith(norm(last.dataset.text).slice(0, 12))) {
      setText(last, m.text.trim()); return;
    }
    cur[role] = bubble(role);
  }
  const d = cur[role];
  if (m.partial) setText(d, (d.dataset.text + m.text).replace(/\s+/g, " "));
  else {
    // Final text: replace if it covers what streamed so far, otherwise append.
    const sofar = d.dataset.text;
    setText(d, norm(m.text).includes(norm(sofar).slice(0, 12)) || !sofar ? m.text.trim() : (sofar + " " + m.text).trim());
  }
  if (m.finished) closeTurn(role);
}
function sysLine(t) { const d = document.createElement("div"); d.className = "msg sys"; d.textContent = t; $("chat").appendChild(d); }

// ---------- action log ----------
const pending = {};    // tool name -> queue of log rows waiting for a result
const ICON = { find_product: "🔎", adjust_stock: "📦", create_cod_order: "🧾", mark_fulfilled: "🚚", issue_refund: "↩️",
  undo_last: "⟲", order_status: "📋", check_approval: "🛡️", list_pending_approvals: "🛡️" };
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN");

function callLabel(name, a) {
  switch (name) {
    case "find_product": return [`Look up “${a.name}”`, "Shopify catalogue"];
    case "adjust_stock": return [`Stock ${a.delta > 0 ? "+" : ""}${a.delta}`, "Inventory"];
    case "create_cod_order": return [`COD order × ${a.quantity}`, a.customer_name || "Customer"];
    case "mark_fulfilled": return [`Fulfil ${a.order_name}`, "Orders"];
    case "issue_refund": return [`Refund ${rupees(a.amount_inr)}`, a.order_name || ""];
    case "undo_last": return ["Undo last change", "Safety"];
    case "check_approval": return ["Check owner approval", a.approval_id || ""];
    case "order_status": return [`Order ${a.order_name}`, "Lookup"];
    default: return [name, ""];
  }
}
function resultLabel(name, r, row) {
  if (r.error) return ["err", r.error];
  if (r.needs_approval) return ["wait", "Waiting for owner"];
  if (r.needs_confirmation) return ["wait", "Confirm the number"];
  switch (name) {
    case "find_product": { const n = (r.matches || r.data?.products?.nodes || []).length; return ["ok", `${n} match${n === 1 ? "" : "es"}`]; }
    case "adjust_stock": if (r.title) row.querySelector(".s").textContent = `${r.title} · ${r.before} → ${r.after}`; return ["ok", "Updated"];
    case "create_cod_order": if (r.order) row.querySelector(".s").textContent = `${r.order.name} · ${r.order.item} · ${rupees(r.order.total_inr)}`; return ["ok", "Created"];
    case "issue_refund": return ["ok", "Refunded"];
    case "undo_last": return ["ok", "Undone"];
    case "check_approval": return [r.status === "approved" ? "ok" : "wait", r.status];
    default: return ["ok", "Done"];
  }
}
function logCall(m) {
  const box = $("timeline"); box.querySelector(".muted")?.remove();
  const [t, s] = callLabel(m.name, m.args || {});
  const row = document.createElement("div"); row.className = "ev";
  row.innerHTML = `<div class="ic">${ICON[m.name] || "•"}</div><div><div class="t"></div><div class="s"></div></div><span class="chip run">running</span>`;
  row.querySelector(".t").textContent = t; row.querySelector(".s").textContent = s;
  box.prepend(row);
  (pending[m.name] = pending[m.name] || []).push(row);
  status("think", "Working");
}
function logResult(m) {
  let r = {}; try { r = JSON.parse(m.result || "{}"); } catch (e) {}
  const row = (pending[m.name] || []).shift();
  if (!row) return r;
  const [kind, text] = resultLabel(m.name, r, row);
  const chip = row.querySelector(".chip"); chip.className = "chip " + kind;
  chip.textContent = text + (m.ms != null ? ` · ${m.ms} ms` : "");
  status(live ? "live" : "on", live ? "Listening" : "Connected");
  return r;
}

// ---------- speed vs Shopify admin ----------
let taskStart = null; const done = [];
const KIND = { adjust_stock: "stock", create_cod_order: "order", mark_fulfilled: "fulfil", issue_refund: "refund" };
["stock", "order", "fulfil", "refund"].forEach((k) => {
  const el = $("b_" + k); el.value = localStorage.getItem("b_" + k) || "";
  el.onchange = () => { localStorage.setItem("b_" + k, el.value); kpis(); };
});
function timeTask(name, r) {
  const kind = KIND[name];
  if (!kind || !taskStart || r.error || r.needs_approval || r.needs_confirmation) return;
  done.push({ kind, secs: (performance.now() - taskStart) / 1000 });
  taskStart = null; kpis();
}
function kpis() {
  $("kTasks").textContent = done.length;
  if (!done.length) return;
  const avg = done.reduce((a, d) => a + d.secs, 0) / done.length;
  $("kAvg").textContent = avg.toFixed(1) + " s";
  const ratios = done.map((d) => parseFloat($("b_" + d.kind).value) / d.secs).filter((x) => x > 0);
  $("kFaster").textContent = ratios.length ? (ratios.reduce((a, b) => a + b, 0) / ratios.length).toFixed(1) + "×" : "–";
}

// ---------- owner approvals ----------
async function pollApprovals() {
  try {
    const r = await (await fetch("/api/approvals")).json(), box = $("approvals"), list = r.pending || [];
    $("apCount").textContent = list.length; $("apCount").classList.toggle("hot", list.length > 0);
    box.innerHTML = list.length ? "" : '<div class="muted">Nothing waiting. Refunds over ₹2,000 land here.</div>';
    list.forEach((a) => {
      const d = document.createElement("div"); d.className = "ap";
      d.innerHTML = `<div><div class="t"></div><div class="s"></div></div><div class="b"><button class="yes">Approve</button><button>Reject</button></div>`;
      d.querySelector(".t").textContent = (a.action || "action").replace(/^\w/, (c) => c.toUpperCase());
      d.querySelector(".s").textContent = `${a.details} · id ${a.id}`;
      const [yes, no] = d.querySelectorAll("button");
      yes.onclick = () => decide(a.id, "approve"); no.onclick = () => decide(a.id, "reject");
      box.appendChild(d);
    });
  } catch (e) {}
}
async function decide(id, dec) {
  await fetch(`/api/approvals/${id}/${dec}`, { method: "POST" });
  sysLine(`Owner ${dec === "approve" ? "approved" : "rejected"} ${id}. Tell Kural “owner approved” to finish.`);
  pollApprovals();
}

// ---------- live stock ----------
let lastStock = {};
async function loadStore() {
  try {
    const r = await (await fetch("/api/store")).json(), tb = $("inv"); tb.innerHTML = "";
    (r.products || []).forEach((p) => {
      const tr = document.createElement("tr");
      if (lastStock[p.title] != null && lastStock[p.title] !== p.available) tr.className = "flash";
      tr.innerHTML = `<td></td><td>${rupees(p.price_inr)}</td><td class="${p.available < 5 ? "low" : ""}">${p.available}</td>`;
      tr.firstChild.textContent = p.title; tb.appendChild(tr);
      lastStock[p.title] = p.available;
    });
  } catch (e) {}
}

// ---------- audio ----------
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/web-${Date.now()}`);
  ws.binaryType = "arraybuffer";
  ws.onmessage = (e) => {
    if (e.data instanceof ArrayBuffer) return playPcm(e.data);
    const m = JSON.parse(e.data);
    if (m.type === "user_text") { if (!taskStart) taskStart = performance.now(); onTranscript("user", m); }
    if (m.type === "agent_text") onTranscript("agent", m);
    if (m.type === "interrupted") { stopPlayback(); closeTurn("agent"); }
    if (m.type === "tool_call") logCall(m);
    if (m.type === "tool_result") { const r = logResult(m); timeTask(m.name, r); loadStore(); if (m.name === "issue_refund") pollApprovals(); }
    if (m.type === "turn_complete") { closeTurn("agent"); closeTurn("user"); }
  };
  ws.onclose = () => { status("", "Disconnected"); live = false; $("talk").classList.remove("live"); $("micLabel").textContent = "Tap to reconnect"; };
  return new Promise((r) => (ws.onopen = () => { status("on", "Connected"); r(); }));
}
function playPcm(buf) {
  playCtx = playCtx || new AudioContext({ sampleRate: 24000 });
  const pcm = new Int16Array(buf), f = new Float32Array(pcm.length);
  for (let i = 0; i < pcm.length; i++) f[i] = pcm[i] / 32768;
  const b = playCtx.createBuffer(1, f.length, 24000); b.copyToChannel(f, 0);
  const src = playCtx.createBufferSource(); src.buffer = b; src.connect(playCtx.destination);
  playTime = Math.max(playTime, playCtx.currentTime); src.start(playTime); playTime += b.duration;
  sources.push(src); src.onended = () => { sources = sources.filter((s) => s !== src); };
}
function stopPlayback() {   // barge-in: cut Kural off the moment the user speaks
  sources.forEach((s) => { try { s.stop(); } catch (e) {} }); sources = [];
  if (playCtx) playTime = playCtx.currentTime;
}
async function startMic() {
  micStream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  micCtx = new AudioContext({ sampleRate: 16000 });
  const src = micCtx.createMediaStreamSource(micStream);
  micNode = micCtx.createScriptProcessor(2048, 1, 1);
  micNode.onaudioprocess = (e) => {
    const f = e.inputBuffer.getChannelData(0);
    let peak = 0; for (let i = 0; i < f.length; i += 8) peak = Math.max(peak, Math.abs(f[i]));
    $("ring").style.transform = `scale(${1 + Math.min(peak * 2.5, 0.6)})`;
    if (!live || ws.readyState !== 1) return;
    const out = new Int16Array(f.length);
    for (let i = 0; i < f.length; i++) out[i] = Math.max(-1, Math.min(1, f[i])) * 0x7fff;
    ws.send(out.buffer);
  };
  src.connect(micNode); micNode.connect(micCtx.destination);
}

$("talk").onclick = async () => {
  if (!ws || ws.readyState !== 1) await connect();
  if (!micCtx) await startMic();
  live = !live;
  $("talk").classList.toggle("live", live);
  $("micLabel").textContent = live ? "Listening… tap to pause" : "Paused · tap to talk";
  status(live ? "live" : "on", live ? "Listening" : "Connected");
};
$("typeForm").onsubmit = async (e) => {
  e.preventDefault();
  const t = $("typed").value.trim(); if (!t) return;
  if (!ws || ws.readyState !== 1) await connect();
  closeTurn("agent"); const d = bubble("user"); setText(d, t); d.classList.remove("streaming");
  taskStart = performance.now();
  ws.send(JSON.stringify({ type: "text", text: t })); $("typed").value = "";
};
$("settingsBtn").onclick = () => $("settings").showModal();

// Cloud Run reserves /healthz, so the page asks /api/health.
fetch("/api/health").then((r) => r.json()).then((h) => {
  if (h.version) $("modelPill").textContent = "Gemini Live · " + h.version.split(" ")[0]; $("storePill").textContent = h.store; $("storeHint").textContent = h.store + " · live stock";
}).catch(() => {});
loadStore(); pollApprovals();
setInterval(pollApprovals, 3000); setInterval(loadStore, 10000);
