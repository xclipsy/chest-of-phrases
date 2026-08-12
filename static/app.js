"use strict";

const $ = (id) => document.getElementById(id);
const loader = $("loader");

function setLoading(on) {
  loader.classList.toggle("hidden", !on);
}

async function api(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Algo sali\u00f3 mal en el servidor.");
  return data;
}

function esc(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function errorBox(msg, container) {
  container.innerHTML = `<div class="error-box">${esc(msg)}</div>`;
}

/* ---------- Tabs ---------- */
for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    $("panel-" + tab.dataset.tab).classList.add("active");
  });
}

/* ---------- Estado inicial ---------- */
fetch("/api/phrases")
  .then((r) => r.json())
  .then((d) => {
    const st = $("status");
    st.classList.add("ok");
    st.innerHTML = `<span class="dot"></span> ${d.total} frases scrapeadas en vivo desde quotes.toscrape.com`;
  })
  .catch(() => {
    const st = $("status");
    st.classList.add("err");
    st.innerHTML = `<span class="dot"></span> No se pudo conectar con la base de frases.`;
  });

/* ---------- Buscador de Vibras ---------- */
$("search-btn").addEventListener("click", async () => {
  const query = $("search-input").value.trim();
  const box = $("search-results");
  if (!query) return errorBox("Escribe una emoci\u00f3n, situaci\u00f3n o pensamiento para buscar.", box);
  setLoading(true);
  try {
    const d = await api("/api/search", { query });
    box.innerHTML = d.results.map((r) => `
      <div class="card">
        <div class="quote-text">\u201c${esc(r.phrase)}\u201d</div>
        <div class="meta">
          <span class="author">${esc(r.author)}</span>
          <div class="tags">${r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
        </div>
        <div class="scorebar"><span style="width:${(r.score * 100).toFixed(0)}%"></span></div>
      </div>`).join("");
  } catch (e) {
    errorBox(e.message, box);
  } finally {
    setLoading(false);
  }
});

/* ---------- Orador de Debates ---------- */
$("debate-btn").addEventListener("click", async () => {
  const question = $("debate-input").value.trim();
  const box = $("debate-results");
  if (!question) return errorBox("Escribe una pregunta filos\u00f3fica o compleja.", box);
  setLoading(true);
  try {
    const d = await api("/api/debate", { question });
    if (!d.has_sources) {
      box.innerHTML = `<div class="card"><p class="no-sources">${esc(d.message)}</p></div>`;
      return;
    }
    box.innerHTML = `
      <div class="card essay">
        ${d.paragraphs.map((p) => `<p>${esc(p)}</p>`).join("")}
        <div class="sources">
          <strong>Fuentes citadas:</strong><br>
          ${d.sources.map((s) => `\u2014 ${esc(s.author)}: \u201c${esc(s.phrase)}\u201d`).join("<br>")}
        </div>
      </div>`;
  } catch (e) {
    errorBox(e.message, box);
  } finally {
    setLoading(false);
  }
});

/* ---------- Optimizador de Presupuesto ---------- */
const limitRange = $("limit-tokens");
$("limit-value").textContent = limitRange.value;
limitRange.addEventListener("input", () => {
  $("limit-value").textContent = limitRange.value;
});

$("batch-btn").addEventListener("click", async () => {
  const box = $("batch-results");
  setLoading(true);
  try {
    const d = await api("/api/batch", {
      limit_tokens: Number(limitRange.value),
      simulate_translation: $("simulate-translation").checked,
      include_history: $("include-history").checked,
    });
    const grid = `
      <div class="receipt-grid">
        <div class="receipt-item"><div class="num">${d.total_units}</div><div class="lbl">Unidades totales consumidas</div></div>
        <div class="receipt-item"><div class="num">${d.total_input_units}</div><div class="lbl">Unidades enviadas</div></div>
        <div class="receipt-item"><div class="num">${d.total_output_units}</div><div class="lbl">Unidades recibidas (japon\u00e9s)</div></div>
        <div class="receipt-item"><div class="num">${d.total_requests}</div><div class="lbl">Peticiones necesarias</div></div>
        <div class="receipt-item"><div class="num">${d.total_phrases}</div><div class="lbl">Frases empaquetadas</div></div>
        <div class="receipt-item"><div class="num">${d.limit_tokens_per_request}</div><div class="lbl">L\u00edmite por petici\u00f3n</div></div>
      </div>`;
    const rows = d.batches.map((b) => `
      <div class="batch-row ${b.over_limit ? "warn" : ""}">
        <span>Lote ${b.id} &middot; ${b.phrases_count} frases &middot; ${b.units} unidades ${b.over_limit ? "&nbsp;\u26a0\ufe0f excede el l\u00edmite" : ""}</span>
        <div class="bar"><span style="width:${b.fill_pct}%"></span></div>
        <span>${b.fill_pct}%</span>
      </div>`).join("");
    box.innerHTML = grid + `<div class="card"><strong>Empaquetado:</strong> ${esc(d.packing_method)}</div>` + rows;
  } catch (e) {
    errorBox(e.message, box);
  } finally {
    setLoading(false);
  }
});