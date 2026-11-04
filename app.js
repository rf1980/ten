/* RIATOTAI — aplicação (SPA sem dependências, dados guardados em localStorage) */
(function () {
  "use strict";

  const app = document.getElementById("app");
  const KEY_CURRENT = "riatotai_current";
  const KEY_REPORTS = "riatotai_reports";

  /* ---------------- utilidades ---------------- */
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const dimById = (id) => DIMENSIONS.find((d) => d.id === id);
  const fmtDate = (iso) => new Date(iso).toLocaleDateString("pt-PT", { day: "2-digit", month: "short", year: "numeric" });
  const levelOf = (score) => LEVELS.find((l) => score >= l.min && score < l.max) || LEVELS[0];

  function load(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
  }
  function save(key, value) { localStorage.setItem(key, JSON.stringify(value)); }

  function genCode() {
    const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let c = "";
    for (let i = 0; i < 8; i++) c += chars[Math.floor(Math.random() * chars.length)];
    return c.slice(0, 4) + "-" + c.slice(4);
  }

  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.remove("show"), 2600);
  }

  const ICONS = {
    compass: '<path d="M12 2a10 10 0 100 20 10 10 0 000-20z"/><path d="M16.2 7.8l-2.1 6.3-6.3 2.1 2.1-6.3z"/>',
    bulb: '<path d="M9 18h6M10 22h4"/><path d="M12 2a7 7 0 00-4 12.7V17h8v-2.3A7 7 0 0012 2z"/>',
    levels: '<path d="M4 20V14M10 20V9M16 20V5M22 20H2"/>',
    team: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0113 0"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.2a5 5 0 016 4.8"/>',
    globe: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 010 20M12 2a15 15 0 000 20"/>',
    chart: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    leaf: '<path d="M5 21c0-9 5-15 16-16-1 11-7 16-16 16z"/><path d="M5 21l7-7"/>',
    people: '<circle cx="12" cy="7" r="3.5"/><path d="M5 21v-1a7 7 0 0114 0v1"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    doc: '<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>',
    spark: '<path d="M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z"/>'
  };
  const icon = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ICONS.spark}</svg>`;

  /* ---------------- pontuação ---------------- */
  function questionScore(q, ans) {
    if (!ans || ans.value === undefined || ans.value === null || ans.value === "na") return null;
    if (q.type === "scale") return ((Number(ans.value) - 1) / 4) * 100;
    if (q.type === "trl") return ((Number(ans.value) - 1) / 8) * 100;
    return null;
  }
  const isScored = (q) => q.type === "scale" || q.type === "trl";

  function dimensionScore(dim, answers) {
    const vals = dim.questions.filter(isScored).map((q) => questionScore(q, answers[q.id])).filter((v) => v !== null);
    if (!vals.length) return null;
    return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  }

  function computeReport(a) {
    const dims = a.dimensions.map((id) => {
      const d = dimById(id);
      return { id, name: d.name, code: d.code, score: dimensionScore(d, a.answers) };
    });
    const valid = dims.filter((d) => d.score !== null);
    const overall = valid.length ? Math.round(valid.reduce((s, d) => s + d.score, 0) / valid.length) : 0;

    const recs = [];
    const strengths = [];
    a.dimensions.forEach((id) => {
      const d = dimById(id);
      d.questions.filter(isScored).forEach((q) => {
        const s = questionScore(q, a.answers[q.id]);
        if (s === null) return;
        if (s < 50) recs.push({ prio: "alta", dim: d.name, text: q.rec, q: q.text, s });
        else if (s < 75) recs.push({ prio: "media", dim: d.name, text: q.rec, q: q.text, s });
        else strengths.push({ dim: d.name, q: q.text, s });
      });
    });
    recs.sort((x, y) => x.s - y.s);
    return { dims, overall, recs, strengths };
  }

  function answeredCount(dim, answers) {
    return dim.questions.filter((q) => {
      const a = answers[q.id];
      return a && a.value !== undefined && a.value !== "";
    }).length;
  }

  /* ---------------- estado ---------------- */
  function newAssessment() {
    return { id: Date.now().toString(36), code: genCode(), created: new Date().toISOString(), company: {}, phase: null, dimensions: [], answers: {}, step: 0 };
  }
  const current = () => load(KEY_CURRENT, null);
  const setCurrent = (a) => { a.updated = new Date().toISOString(); save(KEY_CURRENT, a); };

  /* ---------------- router ---------------- */
  const routes = [
    [/^#?\/?$/, viewHome, "home"],
    [/^#\/empresa$/, viewCompany, "assess"],
    [/^#\/dimensoes$/, viewDimensions, "assess"],
    [/^#\/avaliacao\/(\d+)$/, viewAssessment, "assess"],
    [/^#\/relatorio\/([A-Z0-9-]+)$/, viewReport, "reports"],
    [/^#\/relatorios$/, viewReports, "reports"],
    [/^#\/sobre$/, viewAbout, "about"]
  ];

  function router() {
    const h = location.hash || "#/";
    document.body.classList.remove("nav-open");
    for (const [re, fn, nav] of routes) {
      const m = h.match(re);
      if (m) {
        $$(".nav-links a").forEach((a) => a.classList.toggle("active", a.dataset.route === nav));
        fn(...m.slice(1));
        window.scrollTo(0, 0);
        return;
      }
    }
    app.innerHTML = `<section class="section center"><div class="container"><h2>404 — Página não encontrada</h2><p class="muted">A página que procura não existe.</p><a class="btn btn-primary" href="#/">Voltar ao início</a></div></section>`;
  }
  window.addEventListener("hashchange", router);

  function stepper(active) {
    const steps = ["Identificação da empresa", "Critérios a avaliar", "Questionário", "Relatório"];
    return `<div class="stepper">${steps.map((s, i) => `<div class="step ${i === active ? "active" : ""} ${i < active ? "done" : ""}"><b>${i < active ? "✓" : i + 1}</b>${s}</div>`).join("")}</div>`;
  }

  /* ---------------- vistas ---------------- */
  function viewHome() {
    const cur = current();
    app.innerHTML = `
    <section class="hero">
      <div class="container hero-inner">
        <div>
          <span class="hero-tag">RIAT Optimization Through Artificial Intelligence</span>
          <h1>Quão preparada está a sua empresa para a <span>candidatura aos apoios</span>?</h1>
          <p>Faça a autoavaliação para contextualizar a empresa, perceber em que ponto está face aos critérios de avaliação e saber o que melhorar antes de submeter a proposta.</p>
          <div class="hero-actions">
            <a class="btn btn-light" href="#/empresa" data-new>Iniciar avaliação</a>
            ${cur && cur.dimensions.length ? `<a class="btn btn-outline" href="#/avaliacao/${cur.step || 0}">Retomar avaliação</a>` : `<a class="btn btn-outline" href="#/sobre">Saber mais</a>`}
          </div>
        </div>
        <div class="hero-visual"><img src="assets/logo-light.png" alt="Logótipo RIATOTAI" /></div>
      </div>
    </section>

    <section class="section section-white">
      <div class="container split">
        <div>
          <div class="eyebrow">O que é o RIATOTAI?</div>
          <h2>Uma ferramenta de diagnóstico para a análise de propostas</h2>
          <p>O RIATOTAI faz um conjunto de questões estruturadas sobre a empresa e o projeto. As respostas permitem contextualizar a empresa para a análise da proposta e medir o grau de desenvolvimento em cada critério de avaliação da candidatura.</p>
          <p class="muted">Não pretende fazer juízos de valor. O objetivo é ajudar a refletir e a melhorar de forma contínua, com três níveis de preparação: baixo, médio e alto.</p>
        </div>
        <ul class="check-list card">
          <li><strong>Contextualização da empresa</strong><br><span class="muted small">Setor, dimensão, mercados, estratégia e objetivos do investimento.</span></li>
          <li><strong>Diagnóstico por critério</strong><br><span class="muted small">Pontuação de maturidade em cada critério de mérito da candidatura.</span></li>
          <li><strong>Recomendações priorizadas</strong><br><span class="muted small">Ações concretas para reforçar os pontos fracos antes da submissão.</span></li>
          <li><strong>Relatório com código único</strong><br><span class="muted small">Consulte, imprima ou exporte o relatório a qualquer momento.</span></li>
        </ul>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div class="eyebrow">Como funciona</div>
          <h2>Quatro passos até ao relatório</h2>
        </div>
        <div class="grid grid-4">
          ${[["doc", "1. Identificação", "Registe os dados da empresa, o programa de apoio e a fase do projeto."],
             ["target", "2. Critérios", "Escolha os critérios de avaliação que pretende analisar."],
             ["search", "3. Questionário", "Responda às afirmações na escala de maturidade e justifique as respostas."],
             ["chart", "4. Relatório", "Obtenha a pontuação por critério, os pontos fortes e as recomendações."]]
            .map(([i, t, p]) => `<div class="card feature"><div class="card-icon">${icon(i)}</div><h3>${t}</h3><p>${p}</p></div>`).join("")}
        </div>
      </div>
    </section>

    <section class="section section-white">
      <div class="container">
        <div class="section-head">
          <div class="eyebrow">Fases</div>
          <h2>Quando usar o RIATOTAI?</h2>
          <p class="muted">A avaliação deve ser feita pelo responsável do projeto em três momentos distintos.</p>
        </div>
        <div class="grid grid-3">
          ${PHASES.map((p) => `<div class="card phase-card"><div class="phase-num">${p.id}</div><h3>${esc(p.name.split("— ")[1])}</h3><p class="muted" style="margin:0">${esc(p.desc)}</p></div>`).join("")}
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div class="eyebrow">Critérios de avaliação</div>
          <h2>Dimensões analisadas</h2>
          <p class="muted">As dimensões seguem os critérios de mérito usados na análise de candidaturas a sistemas de incentivos.</p>
        </div>
        <div class="grid grid-3">
          ${DIMENSIONS.map((d) => `<div class="dim-chip"><div class="card-icon">${icon(d.icon)}</div><div><h4>${esc(d.name)}<span class="code-badge">${d.code}</span></h4><p>${esc(d.short)}</p></div></div>`).join("")}
        </div>
      </div>
    </section>

    <section class="section" style="padding-top:0">
      <div class="container">
        <div class="cta">
          <div><h2>Pronto para começar?</h2><p>A avaliação completa demora cerca de ${DIMENSIONS.reduce((s, d) => s + d.time, 0)} minutos.</p></div>
          <a class="btn btn-light" href="#/empresa" data-new>Iniciar avaliação</a>
        </div>
      </div>
    </section>`;

    $$("[data-new]").forEach((b) => b.addEventListener("click", (e) => {
      const cur = current();
      if (cur && Object.keys(cur.answers).length && !confirmInline(b)) { e.preventDefault(); return; }
      save(KEY_CURRENT, newAssessment());
    }));
  }

  // Confirmação sem diálogo do browser: primeiro clique pede confirmação, segundo confirma.
  function confirmInline(btn) {
    if (btn.dataset.armed) return true;
    btn.dataset.armed = "1";
    const old = btn.textContent;
    btn.textContent = "Clique de novo para descartar a avaliação atual";
    setTimeout(() => { delete btn.dataset.armed; btn.textContent = old; }, 3500);
    return false;
  }

  function viewCompany() {
    let a = current() || newAssessment();
    save(KEY_CURRENT, a);
    const c = a.company;
    const field = (id, label, opts = {}) => {
      const req = opts.req ? ' <span class="req">*</span>' : "";
      const cls = opts.full ? "full" : "";
      let control;
      if (opts.options) {
        control = `<select class="input" id="${id}" ${opts.req ? "required" : ""}><option value="">Selecione…</option>${opts.options.map((o) => `<option ${c[id] === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
      } else if (opts.textarea) {
        control = `<textarea class="input" id="${id}" maxlength="${opts.max || 500}" ${opts.req ? "required" : ""} placeholder="${esc(opts.ph || "")}">${esc(c[id] || "")}</textarea>`;
      } else {
        control = `<input class="input" id="${id}" type="${opts.type || "text"}" value="${esc(c[id] || "")}" ${opts.req ? "required" : ""} ${opts.max ? `maxlength="${opts.max}"` : ""} placeholder="${esc(opts.ph || "")}" />`;
      }
      return `<div class="${cls}"><label class="lbl" for="${id}">${label}${req}</label>${control}${opts.hint ? `<div class="hint">${opts.hint}</div>` : ""}</div>`;
    };

    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>Identificação da empresa</h1><p>Estes dados contextualizam a empresa e ajudam a adaptar a análise da proposta. Os campos com <span style="color:#ff8a95">*</span> são obrigatórios.</p></div></section>
    <section class="page-body"><div class="container">
      ${stepper(0)}
      <form class="card" id="companyForm" novalidate>
        <div class="form-grid">
          <div class="form-section-title">Dados da empresa</div>
          ${field("name", "Nome da empresa", { req: true, max: 100 })}
          ${field("nif", "NIF", { max: 9, ph: "500000000", hint: "9 dígitos" })}
          ${field("sector", "Setor de atividade", { req: true, options: ["Indústria transformadora", "Tecnologias de informação e comunicação", "Agroalimentar", "Turismo", "Saúde e ciências da vida", "Energia e ambiente", "Construção", "Comércio e serviços", "Mobilidade e transportes", "Outro"] })}
          ${field("cae", "CAE principal", { max: 5, ph: "ex.: 62010" })}
          ${field("size", "Dimensão", { req: true, options: ["Micro empresa (< 10 trabalhadores)", "Pequena empresa (10–49)", "Média empresa (50–249)", "Small Mid Cap (250–499)", "Grande empresa (≥ 250)"] })}
          ${field("employees", "Número de trabalhadores", { type: "number", ph: "0" })}
          ${field("turnover", "Volume de negócios (último ano)", { options: ["Até 500 mil €", "500 mil € – 2 M€", "2 M€ – 10 M€", "10 M€ – 50 M€", "Mais de 50 M€"] })}
          ${field("region", "Região (NUTS II)", { req: true, options: ["Norte", "Centro", "Oeste e Vale do Tejo", "Grande Lisboa", "Península de Setúbal", "Alentejo", "Algarve", "R. A. Açores", "R. A. Madeira"] })}
          ${field("founded", "Ano de constituição", { type: "number", ph: "ex.: 2015" })}
          ${field("website", "Website", { type: "url", ph: "https://" })}

          <div class="form-section-title">Candidatura</div>
          ${field("program", "Programa / aviso de candidatura", { req: true, options: PROGRAMS })}
          ${field("investment", "Investimento previsto", { options: ["Até 250 mil €", "250 mil € – 1 M€", "1 M€ – 5 M€", "5 M€ – 25 M€", "Mais de 25 M€"] })}
          ${field("project", "Título do projeto", { full: true, max: 150 })}

          <div class="form-section-title">Responsável pela avaliação</div>
          ${field("person", "Nome", { req: true, max: 80 })}
          ${field("role", "Função na empresa", { options: ["Administração / Gerência", "Direção financeira", "Direção técnica / I&D", "Gestão de projetos", "Consultor externo", "Outro"] })}
          ${field("email", "Email", { type: "email" })}

          <div class="form-section-title">Em que fase está o projeto? <span class="req" style="color:var(--danger)">*</span></div>
          <div class="full radio-cards">
            ${PHASES.map((p) => `<label class="radio-card"><input type="radio" name="phase" value="${p.id}" ${a.phase === p.id ? "checked" : ""}/><div class="rc-body"><strong>${esc(p.name)}</strong><span>${esc(p.desc)}</span></div></label>`).join("")}
          </div>
        </div>
        <div class="actions">
          <a class="btn btn-ghost" href="#/">Cancelar</a>
          <button class="btn btn-primary" type="submit">Seguinte →</button>
        </div>
      </form>
    </div></section>`;

    const form = $("#companyForm");
    const collect = () => {
      $$(".input", form).forEach((el) => { a.company[el.id] = el.value.trim(); });
      const ph = $("input[name=phase]:checked", form);
      a.phase = ph ? Number(ph.value) : null;
      setCurrent(a);
    };
    form.addEventListener("change", collect);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      collect();
      let ok = true;
      $$("[required]", form).forEach((el) => {
        const bad = !el.value.trim();
        el.classList.toggle("invalid", bad);
        if (bad) ok = false;
      });
      const nif = $("#nif");
      if (nif.value && !/^\d{9}$/.test(nif.value)) { nif.classList.add("invalid"); ok = false; }
      if (!a.phase) ok = false;
      if (!ok) { toast("Preencha os campos obrigatórios assinalados."); return; }
      location.hash = "#/dimensoes";
    });
  }

  function viewDimensions() {
    const a = current();
    if (!a || !a.company.name) { location.hash = "#/empresa"; return; }
    const selected = new Set(a.dimensions.length ? a.dimensions : DIMENSIONS.map((d) => d.id));

    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>Critérios a avaliar</h1><p>Escolha os critérios de avaliação que pretende analisar. Pode selecionar um ou mais, conforme as necessidades do projeto de <strong>${esc(a.company.name)}</strong>.</p></div></section>
    <section class="page-body"><div class="container">
      ${stepper(1)}
      <div class="card">
        <div class="select-bar">
          <span class="muted" id="selInfo"></span>
          <div><button class="btn btn-sm btn-outline" id="selAll" type="button">Selecionar todos</button> <button class="btn btn-sm btn-ghost" id="selNone" type="button">Limpar</button></div>
        </div>
        <div class="dim-select">
          ${DIMENSIONS.map((d) => `
            <label class="dim-option">
              <input type="checkbox" value="${d.id}" ${selected.has(d.id) ? "checked" : ""}/>
              <div class="do-body">
                <div class="card-icon">${icon(d.icon)}</div>
                <h4>${esc(d.name)} <span class="code-badge">${d.code}</span></h4>
                <p>${esc(d.short)}</p>
                <div class="meta"><span>${d.questions.length} questões</span><span>~${d.time} min</span></div>
              </div>
              <span class="tick">✓</span>
            </label>`).join("")}
        </div>
        <div class="actions">
          <a class="btn btn-ghost" href="#/empresa">← Anterior</a>
          <button class="btn btn-primary" id="startBtn">Iniciar questionário →</button>
        </div>
      </div>
    </div></section>`;

    const boxes = $$(".dim-option input");
    const update = () => {
      const sel = boxes.filter((b) => b.checked);
      const mins = sel.reduce((s, b) => s + dimById(b.value).time, 0);
      $("#selInfo").textContent = `${sel.length} de ${DIMENSIONS.length} critérios selecionados · tempo estimado: ${mins} min`;
      $("#startBtn").disabled = !sel.length;
    };
    boxes.forEach((b) => b.addEventListener("change", update));
    $("#selAll").onclick = () => { boxes.forEach((b) => (b.checked = true)); update(); };
    $("#selNone").onclick = () => { boxes.forEach((b) => (b.checked = false)); update(); };
    update();
    $("#startBtn").onclick = () => {
      // manter a ordem do modelo
      a.dimensions = DIMENSIONS.map((d) => d.id).filter((id) => boxes.find((b) => b.value === id).checked);
      a.step = 0;
      setCurrent(a);
      location.hash = "#/avaliacao/0";
    };
  }

  function ring(pct, size = 28) {
    const r = size / 2 - 3, c = 2 * Math.PI * r;
    return `<svg class="ring" viewBox="0 0 ${size} ${size}"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#dee2e6" stroke-width="3"/><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${pct >= 100 ? "#198754" : "#008bbe"}" stroke-width="3" stroke-dasharray="${(c * pct) / 100} ${c}" transform="rotate(-90 ${size / 2} ${size / 2})" stroke-linecap="round"/></svg>`;
  }

  function viewAssessment(idxStr) {
    const a = current();
    if (!a || !a.dimensions.length) { location.hash = "#/empresa"; return; }
    const idx = Math.min(Number(idxStr), a.dimensions.length - 1);
    const d = dimById(a.dimensions[idx]);
    a.step = idx;
    setCurrent(a);

    const totalQ = a.dimensions.reduce((s, id) => s + dimById(id).questions.length, 0);
    const doneQ = a.dimensions.reduce((s, id) => s + answeredCount(dimById(id), a.answers), 0);
    const pct = Math.round((doneQ / totalQ) * 100);
    const isLast = idx === a.dimensions.length - 1;

    const renderQ = (q, i) => {
      const ans = a.answers[q.id] || {};
      let body = "";
      if (q.type === "scale") {
        body = `<div class="scale">${SCALE.map((s) => `<label class="scale-opt" title="${esc(s.desc)}"><input type="radio" name="${q.id}" value="${s.v}" ${String(ans.value) === String(s.v) ? "checked" : ""}/><div class="so-body"><b>${s.v}</b><span>${s.label}</span></div></label>`).join("")}</div>`;
      } else if (q.type === "trl") {
        body = `<div class="scale trl">${q.levels.map((l, k) => `<label class="scale-opt" title="${esc(l)}"><input type="radio" name="${q.id}" value="${k + 1}" ${String(ans.value) === String(k + 1) ? "checked" : ""}/><div class="so-body"><b>${k + 1}</b></div></label>`).join("")}</div>
                <div class="trl-desc" data-trl="${q.id}">${ans.value && ans.value !== "na" ? `Nível ${ans.value}: ${esc(q.levels[ans.value - 1])}` : "Selecione o nível para ver a descrição."}</div>`;
      } else if (q.type === "select") {
        body = `<select class="input" name="${q.id}"><option value="">Selecione…</option>${q.options.map((o) => `<option ${ans.value === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
      } else {
        body = `<textarea class="input" name="${q.id}" maxlength="${q.max || 500}" placeholder="A sua resposta">${esc(ans.value || "")}</textarea><div class="hint">Máximo ${q.max || 500} caracteres</div>`;
      }
      const scored = isScored(q);
      return `
      <div class="question" data-q="${q.id}">
        <div class="q-head"><div class="q-num">${i + 1}</div><div class="q-text">${esc(q.text)}<span class="q-type">${scored ? "Critério pontuado" : "Questão de contexto"}</span></div></div>
        ${body}
        ${scored ? `
        <div class="q-extra">
          <label class="na"><input type="checkbox" data-na="${q.id}" ${ans.value === "na" ? "checked" : ""}/> Prefiro não responder / não se aplica</label>
          <button type="button" class="link-btn" data-just="${q.id}">${ans.note ? "Editar justificação" : "+ Justificar a resposta"}</button>
        </div>
        <div class="justify ${ans.note ? "open" : ""}" id="just_${q.id}"><textarea class="input" data-note="${q.id}" maxlength="300" placeholder="Explique porque escolheu esta opção (evidências, documentos, exemplos)">${esc(ans.note || "")}</textarea></div>` : ""}
      </div>`;
    };

    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>${esc(d.name)}</h1><p>${esc(d.short)}</p></div></section>
    <section class="page-body"><div class="container">
      ${stepper(2)}
      <div class="assess-layout">
        <aside class="card sidebar">
          <h4>Critérios</h4>
          ${a.dimensions.map((id, k) => {
            const dd = dimById(id);
            const p = Math.round((answeredCount(dd, a.answers) / dd.questions.length) * 100);
            return `<button class="side-item ${k === idx ? "active" : ""}" data-go="${k}">${ring(p)}<span>${esc(dd.name)}</span></button>`;
          }).join("")}
          <div class="progress"><div style="width:${pct}%"></div></div>
          <div class="small muted">${doneQ} de ${totalQ} respostas · ${pct}%</div>
        </aside>
        <div class="card">
          ${d.info ? `<div class="info-box">${esc(d.info)}</div>` : ""}
          ${d.questions.some((q) => q.type === "scale") ? `<div class="scale-legend">${SCALE.map((s) => `<span><b>${s.v}</b> ${s.label} — ${s.desc}</span>`).join("")}</div>` : ""}
          <div id="qs">${d.questions.map(renderQ).join("")}</div>
          <div class="actions">
            ${idx > 0 ? `<a class="btn btn-ghost" href="#/avaliacao/${idx - 1}">← Anterior</a>` : `<a class="btn btn-ghost" href="#/dimensoes">← Critérios</a>`}
            ${isLast ? `<button class="btn btn-primary" id="submitBtn">Submeter avaliação ✓</button>` : `<a class="btn btn-primary" href="#/avaliacao/${idx + 1}">Seguinte →</a>`}
          </div>
        </div>
      </div>
    </div></section>`;

    const qs = $("#qs");
    const setAns = (id, patch) => {
      a.answers[id] = Object.assign({}, a.answers[id], patch);
      setCurrent(a);
      refreshProgress();
    };
    qs.addEventListener("change", (e) => {
      const t = e.target;
      if (t.dataset.na) {
        const id = t.dataset.na;
        if (t.checked) {
          $$(`input[name="${id}"]`, qs).forEach((r) => (r.checked = false));
          setAns(id, { value: "na" });
          const td = $(`[data-trl="${id}"]`); if (td) td.textContent = "Selecione o nível para ver a descrição.";
        } else setAns(id, { value: undefined });
      } else if (t.name) {
        setAns(t.name, { value: t.value });
        const na = $(`[data-na="${t.name}"]`); if (na) na.checked = false;
        const q = d.questions.find((x) => x.id === t.name);
        if (q.type === "trl") $(`[data-trl="${q.id}"]`).textContent = `Nível ${t.value}: ${q.levels[t.value - 1]}`;
      }
    });
    qs.addEventListener("input", (e) => {
      const t = e.target;
      if (t.dataset.note) setAns(t.dataset.note, { note: t.value });
      else if (t.tagName === "TEXTAREA" && t.name) setAns(t.name, { value: t.value });
    });
    qs.addEventListener("click", (e) => {
      const id = e.target.dataset && e.target.dataset.just;
      if (id) { $(`#just_${id}`).classList.toggle("open"); $(`[data-note="${id}"]`).focus(); }
    });
    $$("[data-go]").forEach((b) => (b.onclick = () => (location.hash = `#/avaliacao/${b.dataset.go}`)));

    function refreshProgress() {
      const done = a.dimensions.reduce((s, id) => s + answeredCount(dimById(id), a.answers), 0);
      const p = Math.round((done / totalQ) * 100);
      $(".progress > div").style.width = p + "%";
      $(".sidebar .small").textContent = `${done} de ${totalQ} respostas · ${p}%`;
      const active = $(".side-item.active .ring");
      if (active) active.outerHTML = ring(Math.round((answeredCount(d, a.answers) / d.questions.length) * 100));
    }

    const sb = $("#submitBtn");
    if (sb) sb.onclick = () => {
      const scoredAnswered = a.dimensions.some((id) => dimensionScore(dimById(id), a.answers) !== null);
      if (!scoredAnswered) { toast("Responda a pelo menos um critério pontuado antes de submeter."); return; }
      const missing = totalQ - a.dimensions.reduce((s, id) => s + answeredCount(dimById(id), a.answers), 0);
      if (missing > 0 && !sb.dataset.armed) {
        sb.dataset.armed = "1";
        sb.textContent = `Faltam ${missing} respostas — clique de novo para submeter`;
        return;
      }
      const reports = load(KEY_REPORTS, []);
      const rep = Object.assign({}, a, { submitted: new Date().toISOString() });
      rep.result = computeReport(rep);
      const i = reports.findIndex((r) => r.code === rep.code);
      if (i >= 0) reports[i] = rep; else reports.unshift(rep);
      save(KEY_REPORTS, reports);
      localStorage.removeItem(KEY_CURRENT);
      location.hash = `#/relatorio/${rep.code}`;
    };
  }

  /* ---------------- gráficos SVG ---------------- */
  function scoreRing(score, color) {
    const r = 80, c = 2 * Math.PI * r;
    return `<svg class="score-ring" viewBox="0 0 190 190">
      <circle cx="95" cy="95" r="${r}" fill="none" stroke="#e9ecef" stroke-width="14"/>
      <circle cx="95" cy="95" r="${r}" fill="none" stroke="${color}" stroke-width="14" stroke-linecap="round" stroke-dasharray="${(c * score) / 100} ${c}" transform="rotate(-90 95 95)"/>
      <text x="95" y="100" text-anchor="middle" font-family="Space Grotesk" font-weight="700" font-size="44" fill="#0d141c">${score}%</text>
      <text x="95" y="126" text-anchor="middle" font-family="Inter" font-size="12" fill="#6c757d">pontuação global</text>
    </svg>`;
  }

  function radar(dims) {
    const data = dims.filter((d) => d.score !== null);
    if (data.length < 3) return `<p class="muted center">O gráfico radar requer pelo menos 3 critérios com resposta.</p>`;
    const W = 460, cx = W / 2, cy = 210, R = 150, n = data.length;
    const pt = (i, v) => {
      const ang = -Math.PI / 2 + (2 * Math.PI * i) / n;
      return [cx + Math.cos(ang) * R * v, cy + Math.sin(ang) * R * v];
    };
    let g = "";
    [0.25, 0.5, 0.75, 1].forEach((lv) => {
      g += `<polygon points="${data.map((_, i) => pt(i, lv).join(",")).join(" ")}" fill="none" stroke="#dee2e6"/>`;
    });
    data.forEach((d, i) => {
      const [x, y] = pt(i, 1);
      g += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#dee2e6"/>`;
      const [lx, ly] = pt(i, 1.17);
      const anchor = Math.abs(lx - cx) < 10 ? "middle" : lx > cx ? "start" : "end";
      g += `<text x="${lx}" y="${ly}" text-anchor="${anchor}" dominant-baseline="middle" font-size="12" font-family="Inter" fill="#212529"><tspan font-weight="700">${d.code}</tspan> ${d.score}%</text>`;
    });
    g += `<polygon points="${data.map((d, i) => pt(i, d.score / 100).join(",")).join(" ")}" fill="rgba(0,139,190,.22)" stroke="#008bbe" stroke-width="2.5" stroke-linejoin="round"/>`;
    data.forEach((d, i) => { const [x, y] = pt(i, d.score / 100); g += `<circle cx="${x}" cy="${y}" r="4.5" fill="#008bbe" stroke="#fff" stroke-width="2"><title>${esc(d.name)}: ${d.score}%</title></circle>`; });
    return `<svg viewBox="0 0 ${W} 420" role="img" aria-label="Gráfico radar das pontuações por critério">${g}</svg>`;
  }

  function aiSummary(rep) {
    const r = rep.result;
    const valid = r.dims.filter((d) => d.score !== null).sort((x, y) => y.score - x.score);
    if (!valid.length) return "";
    const best = valid[0], worst = valid[valid.length - 1];
    const lvl = levelOf(r.overall);
    const ctx = rep.answers;
    const objective = ctx.c0_q2 && ctx.c0_q2.value;
    const scope = ctx.a1_q1 && ctx.a1_q1.value;
    const trl = ctx.a2_q1 && ctx.a2_q1.value !== "na" ? ctx.a2_q1.value : null;
    const parts = [];
    parts.push(`A ${esc(rep.company.name)} (${esc((rep.company.size || "").split(" (")[0].toLowerCase() || "empresa")}, setor ${esc((rep.company.sector || "—").toLowerCase())}, região ${esc(rep.company.region || "—")}) obteve uma pontuação global de <strong>${r.overall}%</strong>, o que corresponde a um nível de preparação <strong>${lvl.name.toLowerCase()}</strong> para a candidatura ao ${esc(rep.company.program || "programa de apoio")}.`);
    if (objective || scope) parts.push(`O investimento tem como objetivo principal ${objective ? `"${esc(objective.toLowerCase())}"` : "—"}${scope ? `, com uma inovação de âmbito "${esc(scope.toLowerCase())}"` : ""}.`);
    if (valid.length > 1) parts.push(`O critério mais desenvolvido é <strong>${esc(best.name)}</strong> (${best.score}%). O critério que mais necessita de atenção é <strong>${esc(worst.name)}</strong> (${worst.score}%).`);
    if (trl) parts.push(Number(trl) < 5 ? `Com um TRL ${trl}, a solução está numa fase precoce; avisos de I&D são mais adequados do que avisos de inovação produtiva.` : `Com um TRL ${trl}, a solução tem maturidade suficiente para avisos orientados para a industrialização e o mercado.`);
    const high = r.recs.filter((x) => x.prio === "alta").length;
    if (high) parts.push(`Foram identificadas <strong>${high}</strong> ações de prioridade alta. Recomenda-se tratá-las antes da submissão para aumentar a pontuação de mérito.`);
    return parts.map((p) => `<p>${p}</p>`).join("");
  }

  function viewReport(code) {
    const reports = load(KEY_REPORTS, []);
    const rep = reports.find((r) => r.code === code);
    if (!rep) {
      app.innerHTML = `<section class="page-head"><div class="container"><h1>Relatório não disponível</h1><p>Não existe nenhum relatório com o código ${esc(code)} neste navegador.</p></div></section>
      <section class="page-body"><div class="container"><div class="card empty"><a class="btn btn-primary" href="#/relatorios">Ver relatórios</a></div></div></section>`;
      return;
    }
    const r = rep.result;
    const lvl = levelOf(r.overall);
    const phase = PHASES.find((p) => p.id === rep.phase);
    const contextQs = [];
    rep.dimensions.forEach((id) => dimById(id).questions.filter((q) => !isScored(q)).forEach((q) => {
      const v = rep.answers[q.id] && rep.answers[q.id].value;
      if (v) contextQs.push({ q: q.text, v });
    }));
    const notes = [];
    rep.dimensions.forEach((id) => dimById(id).questions.forEach((q) => {
      const n = rep.answers[q.id] && rep.answers[q.id].note;
      if (n) notes.push({ q: q.text, v: n });
    }));

    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>Relatório de preparação da candidatura</h1><p>${esc(rep.company.name)} · ${esc(rep.company.program || "")} · submetido a ${fmtDate(rep.submitted)}</p></div></section>
    <section class="page-body"><div class="container">
      <div class="no-print">${stepper(3)}</div>
      <div class="report-top">
        <div class="card score-card">
          ${scoreRing(r.overall, lvl.color)}
          <span class="level-badge" style="background:${lvl.color}">Nível ${lvl.name}</span>
          <p class="muted small" style="margin-top:14px">${lvl.text}</p>
          <p class="small" style="margin:0">Código do relatório<br><span class="report-code">${esc(rep.code)}</span></p>
        </div>
        <div class="card">
          <h3>Identificação</h3>
          <dl class="kv">
            <dt>Empresa</dt><dd>${esc(rep.company.name)}${rep.company.nif ? ` · NIF ${esc(rep.company.nif)}` : ""}</dd>
            <dt>Setor</dt><dd>${esc(rep.company.sector || "—")}${rep.company.cae ? ` · CAE ${esc(rep.company.cae)}` : ""}</dd>
            <dt>Dimensão</dt><dd>${esc(rep.company.size || "—")}${rep.company.employees ? ` · ${esc(rep.company.employees)} trabalhadores` : ""}</dd>
            <dt>Região</dt><dd>${esc(rep.company.region || "—")}</dd>
            <dt>Programa</dt><dd>${esc(rep.company.program || "—")}</dd>
            ${rep.company.project ? `<dt>Projeto</dt><dd>${esc(rep.company.project)}</dd>` : ""}
            ${rep.company.investment ? `<dt>Investimento</dt><dd>${esc(rep.company.investment)}</dd>` : ""}
            <dt>Fase</dt><dd>${esc(phase ? phase.name : "—")}</dd>
            <dt>Responsável</dt><dd>${esc(rep.company.person || "—")}${rep.company.role ? ` · ${esc(rep.company.role)}` : ""}</dd>
          </dl>
          <div class="actions no-print" style="justify-content:flex-start;margin-top:20px">
            <button class="btn btn-primary btn-sm" id="printBtn">Imprimir / PDF</button>
            <button class="btn btn-outline btn-sm" id="jsonBtn">Exportar JSON</button>
            <button class="btn btn-outline btn-sm" id="csvBtn">Exportar CSV</button>
            <button class="btn btn-ghost btn-sm" id="editBtn">Rever respostas</button>
          </div>
        </div>
      </div>

      <div class="card ai-box" style="margin-top:24px">
        <h3><img src="assets/logo-light.png" alt="" /> Análise RIATOTAI</h3>
        ${aiSummary(rep)}
        <p class="ai-note">Síntese gerada automaticamente a partir das respostas (modo protótipo). Não substitui a análise técnica da proposta.</p>
      </div>

      <div class="grid grid-2" style="margin-top:24px">
        <div class="card"><h3>Pontuação por critério</h3>
          <div class="bars">${r.dims.map((d) => d.score === null
            ? `<div class="bar-row"><span>${esc(d.name)}</span><div class="bar-track"></div><span class="bar-val muted">—</span></div>`
            : `<div class="bar-row"><span>${esc(d.name)}</span><div class="bar-track"><div class="bar-fill" style="width:${d.score}%;background:${levelOf(d.score).color}"></div></div><span class="bar-val">${d.score}%</span></div>`).join("")}
          </div>
          <p class="small muted" style="margin:18px 0 0">Níveis: <span style="color:${LEVELS[0].color}">■</span> Baixo (&lt; 40%) · <span style="color:${LEVELS[1].color}">■</span> Médio (40–69%) · <span style="color:${LEVELS[2].color}">■</span> Alto (≥ 70%)</p>
        </div>
        <div class="card"><h3>Perfil de maturidade</h3><div class="radar-wrap">${radar(r.dims)}</div></div>
      </div>

      <div class="grid grid-2" style="margin-top:24px">
        <div class="card"><h3>Recomendações</h3>
          ${r.recs.length ? `<ul class="rec-list">${r.recs.map((x) => `<li><span class="prio prio-${x.prio}">${x.prio === "alta" ? "Alta" : "Média"}</span><div><div>${esc(x.text)}</div><div class="rec-dim">${esc(x.dim)}</div></div></li>`).join("")}</ul>` : `<p class="muted">Sem recomendações: todos os critérios respondidos estão em nível alto.</p>`}
        </div>
        <div class="card"><h3>Pontos fortes</h3>
          ${r.strengths.length ? `<ul class="check-list">${r.strengths.map((x) => `<li>${esc(x.q)}<br><span class="small muted">${esc(x.dim)}</span></li>`).join("")}</ul>` : `<p class="muted">Ainda não há afirmações em nível consolidado ou otimizado.</p>`}
        </div>
      </div>

      ${contextQs.length || notes.length ? `
      <div class="grid grid-2" style="margin-top:24px">
        ${contextQs.length ? `<div class="card"><h3>Contexto da empresa</h3><dl class="context-list">${contextQs.map((x) => `<dt>${esc(x.q)}</dt><dd>${esc(x.v)}</dd>`).join("")}</dl></div>` : ""}
        ${notes.length ? `<div class="card"><h3>Justificações</h3><dl class="context-list">${notes.map((x) => `<dt>${esc(x.q)}</dt><dd>${esc(x.v)}</dd>`).join("")}</dl></div>` : ""}
      </div>` : ""}
    </div></section>`;

    $("#printBtn").onclick = () => window.print();
    $("#jsonBtn").onclick = () => download(`riatotai-${rep.code}.json`, JSON.stringify(rep, null, 2), "application/json");
    $("#csvBtn").onclick = () => download(`riatotai-${rep.code}.csv`, toCSV(rep), "text/csv");
    $("#editBtn").onclick = () => {
      const copy = JSON.parse(JSON.stringify(rep));
      delete copy.result; delete copy.submitted;
      copy.step = 0;
      save(KEY_CURRENT, copy);
      location.hash = "#/avaliacao/0";
    };
  }

  function toCSV(rep) {
    const rows = [["Critério", "Código", "Questão", "Tipo", "Resposta", "Pontuação (%)", "Justificação"]];
    rep.dimensions.forEach((id) => {
      const d = dimById(id);
      d.questions.forEach((q) => {
        const a = rep.answers[q.id] || {};
        const s = questionScore(q, a);
        rows.push([d.name, d.code, q.text, q.type, a.value ?? "", s === null ? "" : Math.round(s), a.note || ""]);
      });
    });
    return "﻿" + rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(";")).join("\n");
  }

  function download(name, content, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function viewReports() {
    const reports = load(KEY_REPORTS, []);
    const cur = current();
    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>Relatórios</h1><p>Avaliações submetidas neste navegador. Use o código único para aceder a um relatório.</p></div></section>
    <section class="page-body"><div class="container">
      <div class="card" style="margin-bottom:24px">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap">
          <div><h3 style="margin-bottom:4px">Aceder por código</h3><p class="muted small" style="margin:0">Introduza o código do relatório (ex.: ABCD-1234).</p></div>
          <form class="code-form" id="codeForm"><input class="input" id="codeIn" placeholder="XXXX-XXXX" maxlength="9" style="text-transform:uppercase" /><button class="btn btn-primary">Abrir</button></form>
        </div>
      </div>
      ${cur && cur.company && cur.company.name ? `
      <div class="card" style="margin-bottom:24px;display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap">
        <div><span class="tag">Em curso</span> <strong style="margin-left:8px">${esc(cur.company.name)}</strong> <span class="muted small">· atualizada a ${fmtDate(cur.updated || cur.created)}</span></div>
        <a class="btn btn-outline btn-sm" href="${cur.dimensions.length ? `#/avaliacao/${cur.step || 0}` : "#/dimensoes"}">Retomar avaliação</a>
      </div>` : ""}
      <div class="card">
        ${reports.length ? `
        <div class="table-wrap"><table class="table">
          <thead><tr><th>Código</th><th>Empresa</th><th>Programa</th><th>Fase</th><th>Data</th><th>Pontuação</th><th></th></tr></thead>
          <tbody>${reports.map((r) => { const l = levelOf(r.result.overall); return `
            <tr>
              <td><span class="report-code" style="font-size:.85rem">${esc(r.code)}</span></td>
              <td><strong>${esc(r.company.name)}</strong><br><span class="small muted">${esc(r.company.sector || "")}</span></td>
              <td class="small">${esc(r.company.program || "—")}</td>
              <td class="small">Fase ${r.phase || "—"}</td>
              <td class="small">${fmtDate(r.submitted)}</td>
              <td><span class="level-badge" style="background:${l.color};font-size:.8rem;padding:3px 12px">${r.result.overall}% · ${l.name}</span></td>
              <td style="white-space:nowrap"><a class="btn btn-sm btn-outline" href="#/relatorio/${esc(r.code)}">Ver</a> <button class="btn btn-sm btn-ghost" data-del="${esc(r.code)}">Apagar</button></td>
            </tr>`; }).join("")}
          </tbody></table></div>` : `
        <div class="empty"><img src="assets/logo-dark.png" alt="" /><p>Ainda não existem relatórios.</p><a class="btn btn-primary" href="#/empresa">Iniciar avaliação</a></div>`}
      </div>
    </div></section>`;

    $("#codeForm").onsubmit = (e) => {
      e.preventDefault();
      const c = $("#codeIn").value.trim().toUpperCase();
      if (!reports.some((r) => r.code === c)) { toast("Código não encontrado."); return; }
      location.hash = `#/relatorio/${c}`;
    };
    $$("[data-del]").forEach((b) => (b.onclick = () => {
      if (!b.dataset.armed) { b.dataset.armed = "1"; b.textContent = "Confirmar"; b.classList.add("btn-danger"); return; }
      save(KEY_REPORTS, reports.filter((r) => r.code !== b.dataset.del));
      toast("Relatório apagado.");
      viewReports();
    }));
  }

  function viewAbout() {
    app.innerHTML = `
    <section class="page-head"><div class="container"><h1>Sobre o RIATOTAI</h1><p>RIAT Optimization Through Artificial Intelligence</p></div></section>
    <section class="page-body"><div class="container">
      <div class="card">
        <div class="split" style="align-items:start">
          <div>
            <h3>Objetivo</h3>
            <p>O RIATOTAI é uma ferramenta de autoavaliação que faz questões às empresas para as contextualizar na análise de propostas e para perceber em que ponto estão no desenvolvimento dos critérios de avaliação da candidatura aos apoios.</p>
            <h3>Como é calculada a pontuação?</h3>
            <p>Cada afirmação é avaliada numa escala de maturidade de 1 a 5. Os níveis TRL e MRL usam uma escala de 1 a 9. As respostas são normalizadas para 0–100%. A pontuação de cada critério é a média das suas afirmações, e a pontuação global é a média dos critérios avaliados. As questões de contexto e as respostas "prefiro não responder" não contam para a pontuação.</p>
            <h3>Níveis de preparação</h3>
            <ul class="check-list">${LEVELS.map((l) => `<li><strong style="color:${l.color}">${l.name}</strong> — ${l.text}</li>`).join("")}</ul>
          </div>
          <div>
            <h3>Escala de maturidade</h3>
            <div class="table-wrap"><table class="table"><thead><tr><th>Nível</th><th>Designação</th><th>Descrição</th></tr></thead>
            <tbody>${SCALE.map((s) => `<tr><td><strong>${s.v}</strong></td><td>${s.label}</td><td class="small">${s.desc}</td></tr>`).join("")}</tbody></table></div>
            <h3 style="margin-top:28px">Privacidade</h3>
            <p class="muted">Nesta versão, todos os dados ficam guardados apenas no navegador (localStorage). Nenhuma informação é enviada para servidores externos.</p>
          </div>
        </div>
      </div>
    </div></section>`;
  }

  router();
})();
