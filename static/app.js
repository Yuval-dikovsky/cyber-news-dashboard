/* Cyber News Intelligence Dashboard — frontend logic */

(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const state = {
    date: null,
    items: [],
    selectedId: null,
    selectedTitle: "",
  };

  /* ── Markdown renderer ─────────────────────────────────────────────── */

  const escHtml = (s) =>
    s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function renderMarkdown(md) {
    if (!md) return "";
    let src = escHtml(md.trim());

    src = src.replace(
      /```(\w+)?\n?([\s\S]*?)```/g,
      (_, lang, c) => `<pre><code class="language-${lang || "plaintext"}">${c.trim()}</code></pre>`
    );

    const lines = src.split("\n");
    const out = [];
    let inList = false;
    let para = [];

    const flushPara = () => {
      if (para.length) { out.push(`<p>${para.join(" ")}</p>`); para = []; }
    };
    const closeList = () => {
      if (inList) { out.push("</ul>"); inList = false; }
    };

    for (const raw of lines) {
      const line = raw.trim();
      if (!line)               { flushPara(); closeList(); continue; }
      if (line.startsWith("<pre>")) { flushPara(); closeList(); out.push(line); continue; }
      const h = line.match(/^#{1,6}\s+(.*)$/);
      if (h)  { flushPara(); closeList(); out.push(`<h4>${h[1]}</h4>`); continue; }
      const li = line.match(/^[-*]\s+(.*)$/) || line.match(/^\d+\.\s+(.*)$/);
      if (li) {
        flushPara();
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${inline(li[1])}</li>`);
        continue;
      }
      para.push(inline(line));
    }
    flushPara();
    closeList();
    return out.join("\n");

    function inline(s) {
      return s
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");
    }
  }

  /* Colourize any code blocks inside a container (Prism loads async via CDN) */
  function highlightCode(el) {
    if (el && window.Prism && Prism.highlightAllUnder) Prism.highlightAllUnder(el);
  }

  /* ── Key-term highlighting ─────────────────────────────────────────── */

  function highlightTerms(html, terms) {
    if (!terms || !terms.length) return html;
    const sorted = [...terms].filter(t => t.length >= 3).sort((a, b) => b.length - a.length);
    const parts = html.split(/(<[^>]+>)/);
    let inPre = false;
    return parts.map(part => {
      if (part.startsWith("<")) {
        if (/^<pre[\s>]/i.test(part)) inPre = true;
        else if (/^<\/pre>/i.test(part)) inPre = false;
        return part;
      }
      if (inPre) return part;  // never inject marks inside code blocks
      for (const term of sorted) {
        const esc = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        part = part.replace(
          new RegExp(`\\b(${esc})\\b`, "gi"),
          `<mark class="key-term" data-term="$1">$1</mark>`
        );
      }
      return part;
    }).join("");
  }

  /* ── Agent status line ─────────────────────────────────────────────── */

  let statusTimer = null;
  function setAgentStatus(messages) {
    const el = $("agent-status");
    clearInterval(statusTimer);
    if (!messages) { el.textContent = "AGENTS IDLE"; el.classList.remove("working"); return; }
    el.classList.add("working");
    let i = 0;
    el.textContent = messages[0];
    if (messages.length > 1) {
      statusTimer = setInterval(() => { i = (i + 1) % messages.length; el.textContent = messages[i]; }, 3200);
    }
  }

  /* ── API helpers ───────────────────────────────────────────────────── */

  async function api(url, options) {
    const res = await fetch(url, options);
    if (!res.ok) {
      let detail = `${res.status} ${res.statusText}`;
      try { detail = (await res.json()).detail || detail; } catch {}
      throw new Error(detail);
    }
    return res.json();
  }

  /* ── News scan ─────────────────────────────────────────────────────── */

  async function scan(refresh = false) {
    const date = $("date-input").value;
    if (!date) return;
    state.date = date;
    state.selectedId = null;
    state.selectedTitle = "";

    $("news-list").innerHTML = "";
    $("news-count").textContent = "";
    resetDetail();
    resetConcepts();

    const status = $("news-status");
    status.classList.remove("hidden", "error");
    status.classList.add("working");
    status.innerHTML = `<p>Scanning <strong>${date}</strong>…</p><p class="muted">Fetching RSS feeds and ranking by severity…</p>`;
    setAgentStatus(["RSS FETCHER — sweeping news feeds…", "KEYWORD RANKER — scoring severity & buzz…"]);
    $("scan-btn").disabled = true;

    try {
      const news = await api(`/api/news?date=${encodeURIComponent(date)}&refresh=${refresh}`);
      state.items = news.items || [];
      status.classList.add("hidden");
      status.classList.remove("working");
      renderNewsList();
    } catch (err) {
      status.classList.remove("working");
      status.classList.add("error");
      status.innerHTML = `<p>Scan failed.</p><p class="muted">${escHtml(err.message)}</p>`;
    } finally {
      $("scan-btn").disabled = false;
      setAgentStatus(null);
    }
  }

  function sevClass(v) { return v >= 70 ? "sev-high" : v >= 40 ? "sev-med" : "sev-low"; }
  function sevChip(v)  { return v >= 70 ? "chip-sev-high" : v >= 40 ? "chip-sev-med" : "chip-sev-low"; }

  function renderNewsList() {
    const list = $("news-list");
    list.innerHTML = "";
    $("news-count").textContent = `${state.items.length} STORIES`;

    if (!state.items.length) {
      const s = $("news-status");
      s.classList.remove("hidden");
      s.innerHTML = `<p>No stories found for ${state.date}.</p><p class="muted">Try a nearby date or hit RESCAN.</p>`;
      return;
    }

    state.items.forEach((item, idx) => {
      const li = document.createElement("li");
      li.className = "news-item" + (item.id === state.selectedId ? " selected" : "");
      li.dataset.id = item.id;
      li.innerHTML = `
        <div class="news-item-top">
          <span class="news-rank">#${String(idx + 1).padStart(2, "0")}</span>
          <span class="chip chip-type">${escHtml(item.threat_type)}</span>
          ${item.source_name ? `<span class="news-source">${escHtml(item.source_name)}</span>` : ""}
        </div>
        <h3>${escHtml(item.title)}</h3>
        <p class="one-liner">${escHtml(item.one_liner)}</p>
        <div class="score-row">
          <span class="score ${sevClass(item.severity)}">SEV ${item.severity}
            <span class="score-bar"><i style="width:${item.severity}%"></i></span>
          </span>
          <span class="score buzz-score">BUZZ ${item.buzz}
            <span class="score-bar"><i style="width:${item.buzz}%"></i></span>
          </span>
        </div>`;
      li.addEventListener("click", () => selectStory(item.id));
      list.appendChild(li);
    });
  }

  /* ── Story analysis ────────────────────────────────────────────────── */

  function resetDetail() {
    $("detail").classList.add("hidden");
    const ph = $("detail-placeholder");
    ph.classList.remove("hidden", "error", "working");
    ph.innerHTML = `<p>Select a story from the threat feed.</p>
      <p class="muted">The Analyst agent will generate a deep analysis. Select any word to get an instant AI explanation.</p>`;
  }

  function resetConcepts() {
    $("concepts-list").innerHTML = "";
    $("concepts-explains").innerHTML = "";
    $("concepts-count").textContent = "";
    $("concepts-status").classList.remove("hidden");
  }

  async function selectStory(id) {
    state.selectedId = id;
    renderNewsList();
    resetConcepts();
    hideSelectTooltip();

    const item = state.items.find(i => i.id === id);
    if (!item) return;
    state.selectedTitle = item.title;

    const ph = $("detail-placeholder");
    $("detail").classList.add("hidden");
    ph.classList.remove("hidden", "error");
    ph.classList.add("working");
    ph.innerHTML = `<p>Analyzing <strong>${escHtml(item.title)}</strong>…</p>
      <p class="muted">Groq is generating the SOC investigation — usually a few seconds.</p>`;
    setAgentStatus([
      "GROQ ANALYST — reading the article…",
      "GROQ ANALYST — mapping the ATT&CK chain…",
      "CONCEPT EXTRACTOR — identifying key terms…",
    ]);

    try {
      const analysis = await api(
        `/api/news/${encodeURIComponent(id)}/analysis?date=${encodeURIComponent(state.date)}`
      );
      if (state.selectedId !== id) return;
      ph.classList.add("hidden");
      ph.classList.remove("working");
      renderDetail(item, analysis);
      renderConcepts(analysis.concepts || []);
    } catch (err) {
      if (state.selectedId !== id) return;
      ph.classList.remove("working");
      ph.classList.add("error");
      ph.innerHTML = `<p>Analysis failed.</p><p class="muted">${escHtml(err.message)}</p>`;
    } finally {
      setAgentStatus(null);
    }
  }

  function renderDetail(item, analysis) {
    $("detail-explains").innerHTML = "";  // clear inline explanations from the previous story
    $("detail-title").textContent = item.title;

    const titleLink = $("detail-title-link");
    if (item.source_url) {
      titleLink.href = item.source_url;
      titleLink.classList.remove("hidden");
    } else {
      titleLink.classList.add("hidden");
    }

    $("detail-affected").textContent = `Affected: ${item.affected}`;
    $("detail-type").textContent = item.threat_type;
    const sev = $("detail-severity");
    sev.textContent = `SEVERITY ${item.severity}`;
    sev.className = `chip ${sevChip(item.severity)}`;
    $("detail-buzz").textContent = `BUZZ ${item.buzz}`;

    const terms = analysis.key_terms || [];
    $("detail-summary").innerHTML   = highlightTerms(renderMarkdown(analysis.summary), terms);
    $("detail-technical").innerHTML = highlightTerms(renderMarkdown(analysis.technical_explanation), terms);
    highlightCode($("detail"));

    // Key-term click → explain
    $("detail").querySelectorAll("mark.key-term").forEach(el => {
      el.addEventListener("click", e => {
        e.stopPropagation();
        explainInto($("detail-explains"), el.dataset.term || el.textContent);
      });
    });

    // Source row
    const src = $("detail-source");
    if (item.source_url || item.source_name) {
      const link = item.source_url
        ? `<a href="${escHtml(item.source_url)}" target="_blank" rel="noopener">${escHtml(item.source_name || item.source_url)}</a>`
        : escHtml(item.source_name);
      src.innerHTML = `<span>SOURCE:</span>${link}<span class="source-ai-badge">✦ AI by Groq</span>`;
      src.classList.remove("hidden");
    } else {
      src.innerHTML = `<span class="source-ai-badge">✦ AI analysis by Groq</span>`;
      src.classList.remove("hidden");
    }

    $("detail").classList.remove("hidden");
  }

  function renderConcepts(concepts) {
    const list = $("concepts-list");
    list.innerHTML = "";
    $("concepts-explains").innerHTML = "";  // clear inline concept cards from the previous story
    $("concepts-status").classList.add("hidden");
    $("concepts-count").textContent = `${concepts.length} TERMS`;

    concepts.forEach(c => {
      const li = document.createElement("li");
      li.className = "concept-item";
      li.innerHTML = `
        <div class="concept-term">${escHtml(c.term)}</div>
        <div class="concept-cat">${escHtml(c.category)}</div>`;
      li.addEventListener("click", () => appendConceptCard(c));
      list.appendChild(li);
    });
  }

  /* ── Text selection → explain ──────────────────────────────────────── */

  let _selectionTerm = "";
  let _selectionContainer = null;  // which *-explains container to stack into

  function handleSelection() {
    const sel = window.getSelection();
    const text = (sel.toString() || "").trim();

    if (!text || text.length < 2 || text.length > 120) { hideSelectTooltip(); return; }
    if (!sel.rangeCount) { hideSelectTooltip(); return; }

    const range = sel.getRangeAt(0);
    const node = range.commonAncestorContainer;

    // Route the explanation to the panel the selection was made in.
    const detail = $("detail");
    const conceptsPanel = document.querySelector(".panel-concepts");
    let container = null;
    if (detail && !detail.classList.contains("hidden") && detail.contains(node)) {
      container = $("detail-explains");
    } else if (conceptsPanel && conceptsPanel.contains(node)) {
      container = $("concepts-explains");
    }
    if (!container) { hideSelectTooltip(); return; }

    _selectionTerm = text;
    _selectionContainer = container;
    showSelectTooltip(range.getBoundingClientRect());
  }

  function showSelectTooltip(rect) {
    const tip = $("selection-tooltip");
    tip.classList.remove("hidden");
    const x = rect.left + rect.width / 2;
    const y = rect.top + window.scrollY - 8;
    tip.style.left = `${Math.max(60, Math.min(x, window.innerWidth - 60))}px`;
    tip.style.top  = `${y - 36}px`;
  }

  function hideSelectTooltip() {
    $("selection-tooltip").classList.add("hidden");
    _selectionTerm = "";
  }

  let _explainSeq = 0;

  // Explain a word/phrase. The explanation stacks as a closeable inline card in
  // the given container (analysis panel or concepts panel). Selecting text inside
  // a card explains recursively.
  async function explainInto(container, term) {
    term = (term || "").trim();
    if (!term || !container) return;
    hideSelectTooltip();
    window.getSelection()?.removeAllRanges();

    const card = document.createElement("div");
    card.className = "explain-card";
    card.dataset.seq = String(++_explainSeq);
    card.innerHTML = `
      <div class="explain-card-head">
        <span class="explain-card-term" title="${escHtml(term)}">↳ ${escHtml(term)}</span>
        <button class="explain-card-close" aria-label="Close explanation">✕</button>
      </div>
      <div class="prose explain-card-body"><p class="muted">Fetching explanation…</p></div>`;
    container.appendChild(card);
    card.querySelector(".explain-card-close").addEventListener("click", () => card.remove());
    card.scrollIntoView({ block: "nearest", behavior: "smooth" });

    setAgentStatus([`GROQ EXPLAINER — explaining "${term.slice(0, 30)}"…`]);

    const body = card.querySelector(".explain-card-body");
    try {
      const res = await api("/api/concepts/explain", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ term, context: state.selectedTitle }),
      });
      body.innerHTML = renderMarkdown(res.markdown);
      highlightCode(body);
    } catch (err) {
      body.innerHTML = `<p class="error">${escHtml(err.message)}</p>`;
    } finally {
      setAgentStatus(null);
    }
  }

  /* ── Concept cards (right panel) — inline, stackable, closeable ───────── */

  // Clicking a concept stacks a card showing its definition + technical note
  // (no API call), plus a Deep Dive button for the extended briefing.
  function appendConceptCard(concept) {
    const container = $("concepts-explains");
    if (!container) return;

    const card = document.createElement("div");
    card.className = "explain-card";
    card.innerHTML = `
      <div class="explain-card-head">
        <span class="explain-card-term" title="${escHtml(concept.term)}">${escHtml(concept.term)}</span>
        <button class="explain-card-close" aria-label="Close">✕</button>
      </div>
      ${concept.category ? `<div class="explain-card-cat">${escHtml(concept.category)}</div>` : ""}
      <div class="prose explain-card-body">
        ${concept.short_definition ? `<p><strong>${escHtml(concept.short_definition)}</strong></p>` : ""}
        ${renderMarkdown(concept.technical_explanation || "")}
      </div>
      <button class="explain-dive-btn btn-ghost">⤵ DEEP DIVE</button>
      <div class="prose explain-dive hidden"></div>`;
    container.appendChild(card);

    highlightCode(card.querySelector(".explain-card-body"));
    card.querySelector(".explain-card-close").addEventListener("click", () => card.remove());

    const diveBtn = card.querySelector(".explain-dive-btn");
    const diveOut = card.querySelector(".explain-dive");
    diveBtn.addEventListener("click", () => conceptDeepDive(concept, diveBtn, diveOut));

    card.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  async function conceptDeepDive(concept, btn, out) {
    btn.disabled = true;
    btn.textContent = "GROQ WORKING…";
    setAgentStatus([`GROQ EXPLAINER — deep diving "${concept.term.slice(0, 30)}"…`]);
    try {
      const res = await api("/api/concepts/deep-dive", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ term: concept.term, context: state.selectedTitle }),
      });
      out.innerHTML = renderMarkdown(res.markdown);
      highlightCode(out);
      out.classList.remove("hidden");
      btn.textContent = "✓ DEEP DIVE LOADED";
    } catch (err) {
      out.innerHTML = `<p class="error">${escHtml(err.message)}</p>`;
      out.classList.remove("hidden");
      btn.disabled = false;
      btn.textContent = "⤵ RETRY DEEP DIVE";
    } finally {
      setAgentStatus(null);
    }
  }

  /* ── Panel resize ─────────────────────────────────────────────────── */

  function initResize() {
    const layout = document.querySelector(".layout");
    if (!layout) return;

    function makeDraggable(handleId, cssVar, sign) {
      const handle = $(handleId);
      if (!handle) return;

      handle.addEventListener("mousedown", e => {
        e.preventDefault();
        const startX   = e.clientX;
        const startVal = parseInt(getComputedStyle(layout).getPropertyValue(cssVar)) || (sign > 0 ? 330 : 300);
        handle.classList.add("active");
        document.body.style.cursor = "col-resize";
        document.body.style.userSelect = "none";

        const onMove = e => {
          const delta  = (e.clientX - startX) * sign;
          const clamped = Math.max(180, Math.min(640, startVal + delta));
          layout.style.setProperty(cssVar, clamped + "px");
        };
        const onUp = () => {
          handle.classList.remove("active");
          document.body.style.cursor = "";
          document.body.style.userSelect = "";
          document.removeEventListener("mousemove", onMove);
          document.removeEventListener("mouseup", onUp);
        };
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
      });
    }

    makeDraggable("resize-left",  "--col-news",      1);
    makeDraggable("resize-right", "--col-concepts", -1);
  }

  /* ── Wire up ───────────────────────────────────────────────────────── */

  function todayISO() {
    const d = new Date();
    const p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }

  initResize();
  $("date-input").value = todayISO();
  $("date-input").max   = todayISO();
  $("scan-btn").addEventListener("click", () => scan(false));
  $("refresh-btn").addEventListener("click", () => scan(true));
  $("date-input").addEventListener("keydown", e => { if (e.key === "Enter") scan(false); });
  $("selection-explain-btn").addEventListener("click", () => explainInto(_selectionContainer, _selectionTerm));
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideSelectTooltip(); });
  document.addEventListener("mouseup", handleSelection);
  document.addEventListener("keyup", e => { if (["Shift", "Control", "Meta"].includes(e.key)) handleSelection(); });
  // Hide tooltip when clicking outside the detail panel
  document.addEventListener("mousedown", e => {
    const tip = $("selection-tooltip");
    if (!tip.contains(e.target)) hideSelectTooltip();
  });
})();
