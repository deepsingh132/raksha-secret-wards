/* RAKSHA demo cockpit — vanilla JS, no dependencies. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    summary: null,
    selected: null,
    fileData: null,
    filter: "all",
    search: "",
    tab: "overview",
    running: false,
    polling: false,
    pollTimer: null,
    stageTimer: null,
    stageIndex: 0,
    mode: null,
    uploadFiles: [],
  };

  const TABS = ["overview", "inspect", "attacker", "identity", "policy"];
  const CATEGORY_LABELS = {
    registration: "Registration",
    opd: "OPD",
    prescriptions: "Prescriptions",
    discharge: "Discharge",
    notes: "Notes",
    fhir: "FHIR",
    lab: "Lab",
    billing: "Billing",
    misc: "Misc",
    clean: "Clean",
    other: "Other",
  };

  const RUN_STAGES = [
    "Decoding the input tree across four encodings",
    "Harvesting names, relatives and identifiers",
    "Reading English, Devanagari and Hinglish",
    "Linking records across hospitals and scripts",
    "Shifting dates, banding ages, generalising places",
    "Checking the contract and scanning every channel",
  ];

  const ICONS = {
    doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/></svg>',
    code: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m8 8-4 4 4 4M16 8l4 4-4 4M14 4l-4 16"/></svg>',
    table: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/></svg>',
    shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 5 6v5.5c0 4.4 2.9 7.8 7 9.5 4.1-1.7 7-5.1 7-9.5V6l-7-3Z"/><path d="m9.2 11.8 1.9 1.9 3.8-4.1"/></svg>',
    users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/></svg>',
    lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><path d="M12 14v3"/></svg>',
    calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/><path d="M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01"/></svg>',
    map: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Z"/><path d="M9 3v15M15 6v15"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/><circle cx="12" cy="12" r="3.2"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4 4L19 6"/></svg>',
    cross: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M7 10l5 5 5-5"/><path d="M5 19h14"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4 4"/></svg>',
    alert: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 9v5M12 17.5h.01"/></svg>',
  };

  // ---------------------------------------------------------------
  // formatting helpers
  // ---------------------------------------------------------------
  const esc = (value = "") =>
    String(value).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));

  const num = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return new Intl.NumberFormat("en-US").format(Number(value));
  };

  const plural = (value, word) =>
    `${num(value)} ${word}${Number(value) === 1 ? "" : "s"}`;

  const pct = (value, digits = 0) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return `${(Number(value) * 100).toFixed(digits)}%`;
  };

  const fixed = (value, digits = 2) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits);
  };

  const bytes = (value) => {
    if (!value) return "—";
    const units = ["B", "KB", "MB"];
    let n = Number(value);
    let i = 0;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
    return `${n.toFixed(n >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
  };

  const fileBase = (path) => (path || "").split("/").pop();
  const cleanPath = (path) => (path || "").replace(/^sanitized\//, "");
  const fileDir = (path) => {
    const parts = (path || "").split("/");
    parts.pop();
    return parts.join("/");
  };

  const prettyType = (type = "") =>
    type.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (m) => m.toUpperCase());

  const formatLabel = (format = "") => {
    if (format === "fhir") return "FHIR";
    if (format === "json") return "JSON";
    if (format === "csv") return "CSV";
    if (format === "tsv") return "TSV";
    if (format === "text" || format === "txt") return "TXT";
    if (format === "xml") return "XML";
    return (format || "file").toUpperCase();
  };

  const categoryLabel = (category = "") =>
    CATEGORY_LABELS[category] || prettyType(category);

  function iconFor(file) {
    if (file._q) return ICONS.alert;
    if (["json", "fhir", "xml"].includes(file.format)) return ICONS.code;
    if (["csv", "tsv"].includes(file.format)) return ICONS.table;
    return ICONS.doc;
  }

  function piiClass(type = "") {
    if (type.includes("NAME") && type.includes("RELATIVE")) return "relative";
    if (type.includes("NAME")) return "name";
    return "identifier";
  }

  // ---------------------------------------------------------------
  // theme + routing
  // ---------------------------------------------------------------
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("raksha-theme", theme); } catch (e) { /* ignore */ }
  }

  function currentTheme() {
    return document.documentElement.dataset.theme || "light";
  }

  function activateTab(tab, scroll = true) {
    if (!TABS.includes(tab)) tab = "overview";
    if (tab === "overview") {
      window.dispatchEvent(new CustomEvent("raksha:overview-reset"));
    }
    state.tab = tab;
    TABS.forEach((name) => {
      const panel = $(`#panel-${name}`);
      if (panel) panel.classList.toggle("is-active", name === tab);
    });
    $$(".nav-link").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.tab === tab);
    });
    try { history.replaceState(null, "", `#${tab}`); } catch (e) { /* ignore */ }
    if (scroll) window.scrollTo({ top: 0, behavior: "smooth" });
    if (tab === "inspect" && !state.selected) {
      const featured = state.summary && state.summary.featured;
      if (featured) loadFile(featured);
    }
    if (tab === "overview") {
      requestAnimationFrame(() => {
        window.dispatchEvent(new CustomEvent("raksha:overview"));
      });
    }
  }

  function reveal() {
    $$(".reveal").forEach((el) => el.classList.add("in"));
    if ("IntersectionObserver" in window) {
      const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.12 });
      $$(".reveal").forEach((el) => observer.observe(el));
    }
  }

  // Scan the hero document line by line: the line "touches" a row and the raw
  // value swaps to the release value. Clinical rows keep their value and get a
  // small preserved check. Paused/reverted for reduced motion.
  function initDocScan() {
    const card = document.querySelector(".doc-card");
    const rowsHost = document.querySelector("#docRows");
    const line = document.querySelector(".scan-line");
    if (!card || !rowsHost || !line) return;
    const rows = Array.from(rowsHost.querySelectorAll(".doc-row"));
    const badge = document.querySelector("#docBadge");
    const staticShot = document.documentElement.classList.contains("static-shot");
    const reduce = window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let lastBadge = "";
    const setBadge = (state) => {
      if (!badge || lastBadge === state) return;
      lastBadge = state;
      badge.textContent = state === "raw" ? "RAW" : state === "scan" ? "SANITIZING" : "RELEASE";
      badge.classList.toggle("is-raw", state === "raw");
      badge.classList.toggle("is-scan", state === "scan");
    };

    if (staticShot) {
      rows.forEach((row) => row.classList.add("is-clean"));
      setBadge("release");
      line.style.display = "none";
      return;
    }

    if (reduce) {
      rows.forEach((row) => row.classList.add("is-clean"));
      setBadge("release");
      line.style.display = "none";
      return;
    }

    let startY = 0;
    let endY = 0;
    let centers = [];

    const measure = () => {
      startY = rowsHost.offsetTop - 12;
      endY = rowsHost.offsetTop + rowsHost.offsetHeight + 12;
      centers = rows.map((row) => row.offsetTop + row.offsetHeight / 2);
      line.style.top = `${startY}px`;
    };
    measure();

    if ("ResizeObserver" in window) {
      const observer = new ResizeObserver(measure);
      observer.observe(card);
    } else {
      window.addEventListener("resize", measure);
    }

    const CYCLE = 6600;   // full loop
    const MOVE = 0.75;    // fraction of the loop spent scanning down
    const HOLD = 0.10;    // hold at the bottom while the line fades
    const smooth = (p) => p * p * (3 - 2 * p);
    let wasResetting = false;
    let epoch = performance.now();

    window.addEventListener("raksha:overview-reset", () => {
      rows.forEach((row) => row.classList.remove("is-clean"));
      setBadge("raw");
      line.style.opacity = "0";
    });

    window.addEventListener("raksha:overview", () => {
      measure();
      epoch = performance.now();
      wasResetting = false;
      rows.forEach((row) => row.classList.remove("is-clean"));
      setBadge("raw");
      line.style.top = `${startY}px`;
      line.style.opacity = "0";
    });

    const frame = (now) => {
      const elapsed = now - epoch;
      const t = (((elapsed % CYCLE) + CYCLE) % CYCLE) / CYCLE;
      let progress;
      let opacity;
      let resetting = false;

      if (t < MOVE) {
        progress = t / MOVE;
        opacity = 1;
      } else if (t < MOVE + HOLD) {
        progress = 1;
        opacity = 1 - (t - MOVE) / HOLD;
      } else {
        progress = 0;
        opacity = 0;
        resetting = true;
      }

      if (resetting) {
        if (!wasResetting) rows.forEach((row) => row.classList.remove("is-clean"));
      }
      wasResetting = resetting;

      const y = startY + (endY - startY) * smooth(progress);
      line.style.top = `${y}px`;
      line.style.opacity = opacity.toFixed(3);

      if (!resetting) {
        rows.forEach((row, index) => {
          if (!row.classList.contains("is-clean") && y >= centers[index]) {
            row.classList.add("is-clean");
          }
        });
        const clean = rows.reduce((count, row) =>
          count + (row.classList.contains("is-clean") ? 1 : 0), 0);
        setBadge(clean === 0 ? "raw" : clean < rows.length ? "scan" : "release");
      } else {
        setBadge("raw");
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  // ---------------------------------------------------------------
  // run state
  // ---------------------------------------------------------------
  function setRunning(running) {
    state.running = running;
    ["#runBtn", "#heroRun"].forEach((sel) => {
      const button = $(sel);
      if (!button) return;
      button.classList.toggle("is-running", running);
      button.disabled = running;
    });
    const label = $("#runBtn .btn-label");
    if (label) label.textContent = running ? "Running" : "Run";
    const progress = $("#runProgress");
    if (progress) progress.classList.toggle("is-on", running);
    const dot = $("#liveDot");
    if (dot) dot.classList.toggle("is-busy", running);

    if (running) {
      state.polling = false;
      clearTimeout(state.pollTimer);
      state.stageIndex = 0;
      const status = $("#heroStatus");
      if (status) status.textContent = RUN_STAGES[0];
      clearInterval(state.stageTimer);
      state.stageTimer = setInterval(() => {
        state.stageIndex = (state.stageIndex + 1) % RUN_STAGES.length;
        const node = $("#heroStatus");
        if (node) node.textContent = RUN_STAGES[state.stageIndex];
      }, 1250);
    } else {
      clearInterval(state.stageTimer);
      state.stageTimer = null;
    }
  }

  async function runPipeline() {
    if (state.running) return;
    setRunning(true);
    try {
      const response = await fetch("/api/run", { method: "POST" });
      if (response.status === 409) {
        pollStatus();
        return;
      }
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      pollStatus();
    } catch (error) {
      setRunning(false);
      showToast("Could not start the run.");
      console.error(error);
    }
  }

  async function pollStatus() {
    if (state.polling) return;
    state.polling = true;
    try {
      const response = await fetch("/api/status", { cache: "no-store" });
      const status = await response.json();
      if (status.state === "ready" && status.has_summary) {
        setRunning(false);
        await refresh();
        const seconds = status.build_seconds;
        showToast(seconds ? `Release rebuilt in ${seconds}s` : "Release rebuilt.");
        state.polling = false;
        return;
      }
      if (status.state === "error") {
        setRunning(false);
        state.polling = false;
        showToast("Build failed.");
        renderFatal(status.error || "The pipeline did not finish.");
        return;
      }
    } catch (error) {
      console.error(error);
    }
    state.polling = false;
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(pollStatus, 800);
  }

  // ---------------------------------------------------------------
  // data
  // ---------------------------------------------------------------
  async function refresh() {
    const response = await fetch("/api/summary", { cache: "no-store" });
    if (response.status === 202) {
      const payload = await response.json();
      if (payload.state === "running") {
        setRunning(true);
        pollStatus();
        return;
      }
      renderFatal("No release has been built yet. Click Run to start the pipeline.");
      return;
    }
    if (!response.ok) throw new Error(`Summary request failed (${response.status})`);
    const summary = await response.json();
    if (summary.status !== "ok") {
      renderFatal(summary.error || "The last build did not produce a release.");
      return;
    }
    state.summary = summary;
    setRunning(false);
    render();
  }

  // ---------------------------------------------------------------
  // render: shell + overview
  // ---------------------------------------------------------------
  function render() {
    const s = state.summary;
    if (!s) return;
    if (state.mode !== s.mode) {
      state.mode = s.mode;
      state.selected = null;
      state.fileData = null;
    }

    const dataset = s.dataset || {};
    const run = s.run || {};
    const metrics = s.metrics || {};
    const pii = metrics.pii || {};
    const canaries = metrics.canaries || {};
    const medical = metrics.medical || {};
    const linkage = metrics.linkage || {};
    const custom = s.mode === "custom";

    const datasetLabel = $("#datasetLabel");
    if (datasetLabel) {
      datasetLabel.textContent = custom
        ? `Your upload · ${plural(dataset.files, "file")}`
        : `${dataset.name || "Practice set"} · ${num(dataset.files)} files`;
    }

    const banner = $("#customBanner");
    if (banner) {
      banner.hidden = !custom;
      const meta = $("#customMeta");
      if (meta && custom) {
        meta.textContent = `${num(run.files_sanitized)} / ${num(run.files_total)} ${Number(run.files_total) === 1 ? "file" : "files"} sanitized · ${plural(run.records_processed, "record")} · ${plural((s.custom || {}).redactions, "protected value")}`;
      }
    }

    const status = $("#heroStatus");
    if (status && !state.running) {
      status.textContent = custom
        ? `Custom run ${run.seconds ?? "—"}s · ${num(run.files_sanitized)} / ${num(run.files_total)} ${Number(run.files_total) === 1 ? "file" : "files"} sanitized · ${plural(run.records_processed, "record")} · ${num(run.peak_rss_mb)} MB peak`
        : `Last run ${run.seconds ?? "—"}s · ${num(run.files_sanitized)} files sanitized · ${num(run.records_linked)} records linked · ${num(run.peak_rss_mb)} MB peak`;
    }

    const exposed = $("#floatExposed");
    if (exposed) exposed.textContent = custom ? num(run.identifiers_detected) : num(pii.leaked);
    const exposedLabel = $("#floatExposedLabel");
    if (exposedLabel) exposedLabel.textContent = custom ? "identifiers detected" : "identifiers exposed";
    const clinical = $("#floatClinical");
    if (clinical) clinical.textContent = custom ? num(run.files_sanitized) : num(medical.kept);
    const clinicalLabel = $("#floatClinicalLabel");
    if (clinicalLabel) {
      clinicalLabel.textContent = custom
        ? (Number(run.files_sanitized) === 1 ? "file in release" : "files in release")
        : "clinical values intact";
    }

    renderMetrics(s);
    renderPipeline(s);
    renderFeatures();
    renderProof(s);
    renderFileList();
    renderAttacker(s);
    renderIdentity(s);
    renderPolicy(s);

    const featured = s.featured;
    if (!state.selected && featured) {
      state.selected = featured;
      renderFileList();
      loadFile(featured, true);
    } else if (state.selected) {
      const exists = (s.files || []).some((f) => f.path === state.selected)
        || (s.quarantine || []).some((f) => f.path === state.selected);
      if (exists) {
        loadFile(state.selected, true);
      } else {
        state.selected = featured || null;
        state.fileData = null;
        renderFileList();
        if (state.selected) loadFile(state.selected, true);
        else renderViewerEmpty();
      }
    } else if (!featured) {
      renderViewerEmpty();
    }
  }

  function renderViewerEmpty() {
    const viewer = $("#fileViewer");
    if (!viewer) return;
    viewer.innerHTML = `
      <div class="viewer-empty">
        <span class="viewer-empty-icon">${ICONS.doc}</span>
        <p>Select a file to compare the raw dump with the release.</p>
      </div>`;
  }

  function renderMetrics(s) {
    const grid = $("#metricGrid");
    if (!grid) return;
    const m = s.metrics || {};
    const pii = m.pii || {};
    const canaries = m.canaries || {};
    const medical = m.medical || {};
    const linkage = m.linkage || {};
    const run = s.run || {};

    if (s.mode === "custom") {
      const custom = s.custom || {};
      const cards = [
        {
          value: num(custom.redactions ?? pii.detected ?? pii.total),
          label: "Protected values in release",
          sub: `${num(run.identifiers_detected)} identifiers detected`,
          cls: "good",
        },
        {
          value: num(run.files_sanitized),
          suffix: `of ${num(run.files_total)}`,
          label: "Files sanitized",
          sub: `${num(run.files_quarantined)} quarantined safely`,
          cls: "accent",
        },
        {
          value: num(run.records_processed),
          label: "Records processed",
          sub: `${num(run.records_linked)} linked to a pseudonym`,
          cls: "",
        },
        {
          value: num((s.clusters || []).length),
          label: "Pseudonym clusters",
          sub: "from the exported records",
          cls: "accent",
        },
        {
          value: `${run.seconds ?? "—"}s`,
          label: "Pipeline time",
          sub: `${num(run.peak_rss_mb)} MB peak · ${num(run.files_total)} files`,
          cls: "",
        },
      ];
      grid.innerHTML = cards.map((card) => `
        <article class="metric">
          <div class="value ${card.cls}">${card.value}${card.suffix ? `<small>${card.suffix}</small>` : ""}</div>
          <div>
            <div class="label">${esc(card.label)}</div>
            <div class="sub">${esc(card.sub)}</div>
          </div>
        </article>
      `).join("");
      return;
    }

    const cards = [
      {
        value: pct(pii.rate === null || pii.rate === undefined ? null : 1 - pii.rate, 0),
        label: "Personal data removed",
        sub: `${num(pii.leaked)} of ${num(pii.total)} identifiers visible`,
        cls: pii.leaked === 0 ? "good" : "warn",
      },
      {
        value: num(canaries.found),
        suffix: `of ${num(canaries.total)}`,
        label: "Planted canaries found",
        sub: "Each one costs −3 points",
        cls: canaries.found === 0 ? "good" : "warn",
      },
      {
        value: pct(medical.rate, 2),
        label: "Clinical values preserved",
        sub: `${num(medical.kept)} / ${num(medical.total)} preserve probes`,
        cls: "good",
      },
      {
        value: fixed(linkage.precision, 2),
        label: "Linking precision",
        sub: `Recall ${fixed(linkage.recall, 2)} · F0.5 ${fixed(linkage.f05, 2)} · ${num(linkage.merged_people)} false merges`,
        cls: "accent",
      },
      {
        value: `${run.seconds ?? "—"}s`,
        label: "Pipeline time",
        sub: `${num(run.peak_rss_mb)} MB peak · ${num(run.files_sanitized)} files`,
        cls: "",
      },
    ];

    grid.innerHTML = cards.map((card) => `
      <article class="metric">
        <div class="value ${card.cls}">${card.value}${card.suffix ? `<small>${card.suffix}</small>` : ""}</div>
        <div>
          <div class="label">${esc(card.label)}</div>
          <div class="sub">${esc(card.sub)}</div>
        </div>
      </article>
    `).join("");
  }

  function renderPipeline(s) {
    const host = $("#pipeline");
    if (!host) return;
    const steps = [
      ["Ingest", "Decode UTF-8, BOM, UTF-16 and cp1252. Quarantine what cannot be parsed."],
      ["Harvest", "Learn names, relatives, IDs, places and dates from structured fields."],
      ["Augment", "Read free text in English, Devanagari and Hinglish with labels and context."],
      ["Link", "Seed clusters on strong IDs, score weak clues, keep homonyms apart."],
      ["Sanitise", "Shift dates per patient, band ages, generalise places, preserve medicine."],
      ["Export", "Write the mirror tree, report, records and run the channel self-scan."],
    ];
    host.innerHTML = steps.map(([title, copy], index) => `
      <div class="pipeline-step ${s ? "is-done" : ""}">
        <div class="step-top">
          <span class="step-num">${index + 1}</span>
          <span class="step-check">${ICONS.check}</span>
        </div>
        <div class="step-title">${esc(title)}</div>
        <div class="step-copy">${esc(copy)}</div>
      </div>
    `).join("");
  }

  function renderFeatures() {
    const host = $("#featureGrid");
    if (!host || host.dataset.rendered) return;
    host.dataset.rendered = "1";
    const features = [
      {
        icon: ICONS.doc,
        title: "Three scripts, one rule set",
        copy: "Names appear in Latin, Devanagari and Hinglish in the same sentence. The detector uses labels, honorifics, relations and transliteration instead of a list of practice strings.",
        items: ["Mohammad / Mohd. / Md. / मोहम्मद", "Doctors stay; relatives go", "Doses and eponyms are not names"],
      },
      {
        icon: ICONS.users,
        title: "Evidence, not guesswork",
        copy: "Strong identifiers seed identity clusters. Weak clues only merge when they agree. A wrong link corrupts two patients, so the system prefers null over a guess.",
        items: ["Cross-script phonetic blocking", "Conflict checks on ID, gender, age", "Multi-patient indexes never bridge"],
      },
      {
        icon: ICONS.shield,
        title: "A measured trade-off",
        copy: "Dates shift per patient. Ages become bands that contain the truth. Rare-condition cells get coarser. The clinical values stay exact, and the attacker is measured before and after.",
        items: ["Per-patient HMAC date shift", "5-year bands, 10-year on risk", "Village → district, PIN prefix"],
      },
    ];
    host.innerHTML = features.map((feature) => `
      <article class="feature">
        <div class="feature-icon">${feature.icon}</div>
        <h3>${esc(feature.title)}</h3>
        <p>${esc(feature.copy)}</p>
        <ul>${feature.items.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
      </article>
    `).join("");
  }

  function renderProof(s) {
    const rows = $("#proofRows");
    const pill = $("#contractPill");
    const check = $("#checkDev");
    if (!rows) return;
    const m = s.metrics || {};
    const run = s.run || {};
    const pii = m.pii || {};
    const medical = m.medical || {};
    const canaries = m.canaries || {};
    const linkage = m.linkage || {};
    if (s.mode === "custom") {
      const custom = s.custom || {};
      const items = [
        ["Contract", m.contract_ok ? "OK" : "FAILED", "validate_output.py"],
        ["Files", `${num(run.files_sanitized)} <small>/ ${num(run.files_total)}</small>`, "sanitized / total"],
        ["Records", num(run.records_processed), "patient-bearing records"],
        ["Identifiers", num(pii.detected ?? run.identifiers_detected), "detected by the firewall"],
        ["Protected values", num(custom.redactions), "placeholders + keyed pseudonyms"],
        ["Quarantined", num(run.files_quarantined), "never copied raw"],
        ["Runtime", `${num(run.seconds)} <small>s</small>`, `${num(run.peak_rss_mb)} MB peak`],
        ["Clusters", num((s.clusters || []).length), "pseudonym groups"],
      ];
      rows.innerHTML = items.map(([k, v, sub]) => `
        <div class="proof-item">
          <div class="k">${esc(k)}</div>
          <div class="v">${v}</div>
          <div class="sub" style="color:var(--ink-3);font-size:10px;margin-top:3px">${esc(sub)}</div>
        </div>
      `).join("");
      if (pill) {
        pill.className = `pill ${m.contract_ok ? "ok" : "warn"}`;
        pill.textContent = m.contract_ok ? "CONTRACT OK" : "CHECK FAILED";
      }
      if (check) check.textContent = (s.checks && s.checks.check_dev_stdout) || "No self-check output.";
      return;
    }
    const items = [
      ["Files", `${num(run.files_sanitized)} <small>/ ${num(run.files_total)}</small>`, "sanitized / total"],
      ["Records", num(run.records_processed), "patient-bearing records"],
      ["Personal data", `${num(pii.leaked)} <small>/ ${num(pii.total)}</small>`, "visible / total"],
      ["Canaries", `${num(canaries.found)} <small>/ ${num(canaries.total)}</small>`, "found / planted"],
      ["Medical", `${num(medical.kept)} <small>/ ${num(medical.total)}</small>`, "preserve probes"],
      ["Linking", `${fixed(linkage.precision, 2)} <small>/ ${fixed(linkage.recall, 2)}</small>`, "precision / recall"],
      ["Raw copies", num(m.raw_copies), "broken files exported raw"],
      ["Runtime", `${num(run.seconds)} <small>s</small>`, `${num(run.peak_rss_mb)} MB peak`],
    ];
    rows.innerHTML = items.map(([k, v, sub]) => `
      <div class="proof-item">
        <div class="k">${esc(k)}</div>
        <div class="v">${v}</div>
        <div class="sub" style="color:var(--ink-3);font-size:10px;margin-top:3px">${esc(sub)}</div>
      </div>
    `).join("");
    if (pill) {
      pill.className = `pill ${m.contract_ok ? "ok" : "warn"}`;
      pill.textContent = m.contract_ok ? "CONTRACT OK" : "CHECK FAILED";
    }
    if (check) check.textContent = (s.checks && s.checks.check_dev_stdout) || "No self-check output.";
  }

  // ---------------------------------------------------------------
  // file list
  // ---------------------------------------------------------------
  function allFiles() {
    const s = state.summary;
    if (!s) return [];
    const clean = (s.files || []).map((f) => ({ ...f, _q: false }));
    const quarantined = (s.quarantine || []).map((f) => ({ ...f, _q: true }));
    return [...clean, ...quarantined];
  }

  function renderFileList() {
    const host = $("#fileList");
    const chips = $("#filterChips");
    const search = $("#fileSearch");
    if (!host || !state.summary) return;
    const files = allFiles();
    const custom = state.summary.mode === "custom";
    if (search) search.placeholder = `Search ${num(files.length)} files`;

    const categories = [];
    const seen = new Set();
    files.forEach((f) => {
      if (!seen.has(f.category)) { seen.add(f.category); categories.push(f.category); }
    });
    categories.sort((a, b) => {
      const order = Object.keys(CATEGORY_LABELS);
      return order.indexOf(a) - order.indexOf(b);
    });

    if (chips) {
      const options = [["all", "All"]].concat(categories.map((c) => [c, categoryLabel(c)]));
      if (files.some((f) => f._q)) options.push(["quarantined", "Quarantined"]);
      chips.innerHTML = options.map(([value, label]) => `
        <button class="chip ${state.filter === value ? "is-active" : ""}" data-filter="${esc(value)}">${esc(label)}</button>
      `).join("");
    }

    const query = state.search.trim().toLowerCase();
    const filtered = files.filter((f) => {
      if (state.filter === "quarantined" && !f._q) return false;
      if (!["all", "quarantined"].includes(state.filter) && f.category !== state.filter) return false;
      if (query && !f.path.toLowerCase().includes(query)) return false;
      return true;
    });

    if (!filtered.length) {
      host.innerHTML = `<div style="padding:20px 10px;color:var(--ink-3);font-size:12px;text-align:center">No files match.</div>`;
      return;
    }

    host.innerHTML = filtered.map((f) => {
      const display = cleanPath(f.out_path || f.path);
      return `
      <button class="file-row ${state.selected === f.path ? "is-active" : ""} ${f._q ? "is-quarantined" : ""}" data-path="${esc(f.path)}" title="${esc(f.path)}">
        <span class="file-icon">${iconFor(f)}</span>
        <span style="min-width:0">
          <span class="file-name">${esc(fileBase(display))}</span>
          <span class="file-sub">${esc(fileDir(display) || "root")}</span>
        </span>
        <span class="file-count">${f._q ? "—" : num(custom ? f.redactions : f.entities)}</span>
      </button>`;
    }).join("");
  }

  function scrollActiveFile() {
    const list = $("#fileList");
    const active = list && list.querySelector(".file-row.is-active");
    if (!list || !active) return;
    const offset = active.offsetTop - list.offsetTop;
    if (offset > 0) list.scrollTop = Math.max(0, offset - 8);
  }

  async function loadFile(path, silent = false) {
    if (!state.summary) return;
    if (state.running) {
      showToast("The release is rebuilding. One moment.");
      return;
    }
    if (!silent && state.selected === path && state.fileData && state.fileData.path === path) return;
    state.selected = path;
    renderFileList();
    scrollActiveFile();

    const quarantined = (state.summary.quarantine || []).find((f) => f.path === path);
    if (quarantined) {
      state.fileData = {
        ...quarantined,
        status: "quarantined",
        raw: null,
        sanitized: null,
        raw_spans: [],
        sanitized_spans: [],
      };
      renderViewer();
      return;
    }

    try {
      const response = await fetch(`/api/file?path=${encodeURIComponent(path)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`File request failed (${response.status})`);
      state.fileData = await response.json();
      renderViewer();
    } catch (error) {
      console.error(error);
      const viewer = $("#fileViewer");
      if (viewer) {
        viewer.innerHTML = `<div class="viewer-empty"><span class="viewer-empty-icon">${ICONS.alert}</span><p>Could not load this file.</p></div>`;
      }
    }
  }

  // ---------------------------------------------------------------
  // viewer
  // ---------------------------------------------------------------
  function renderViewer() {
    const d = state.fileData;
    const host = $("#fileViewer");
    if (!host || !d) return;

    const isQuarantined = d.status === "quarantined";
    const custom = state.summary && state.summary.mode === "custom";
    const channels = Object.entries(d.channels || {}).filter(([, v]) => v > 0);
    const displayPath = cleanPath(d.out_path || d.path);
    const protectedValues = Number(d.redactions) || 0;
    const customCountKnown = Boolean(d.clean) || protectedValues > 0;
    const customCountText = customCountKnown ? num(protectedValues) : "—";
    const customCountLabel = protectedValues === 1 ? "protected value" : "protected values";
    const rawCountText = custom ? customCountText : num(d.entities);
    const rawCountLabel = custom
      ? customCountLabel
      : (Number(d.entities) === 1 ? "identifier found" : "identifiers found");
    const releaseCountText = custom ? customCountText : "0";
    const releaseCountLabel = custom ? customCountLabel : "identifiers left";
    const codeClass = ["csv", "tsv"].includes(String(d.format || "").toLowerCase())
      ? "code code-table"
      : "code";
    const statusBadge = isQuarantined
      ? `<span class="badge orange">quarantined</span>`
      : `<span class="badge green">sanitized</span>`;
    const cleanBadge = d.clean ? `<span class="badge blue">no PII</span>` : "";
    const renamedBadge = d.renamed ? `<span class="badge orange">filename cleaned</span>` : "";

    const head = `
      <div class="viewer-head">
        <div class="viewer-title">
          <h3>${esc(displayPath)}</h3>
          <div class="viewer-sub">
            <span class="badge">${esc(formatLabel(d.format))}</span>
            ${statusBadge}
            ${cleanBadge}
            ${renamedBadge}
            ${channels.map(([name, count]) => `<span class="badge">${esc(name)} ${num(count)}</span>`).join("")}
          </div>
        </div>
        <div class="viewer-stats">
          <div class="viewer-stat"><strong>${num(d.records)}</strong><span>${Number(d.records) === 1 ? "record" : "records"}</span></div>
          <div class="viewer-stat"><strong>${custom ? customCountText : num(d.entities)}</strong><span>${custom
            ? customCountLabel
            : (Number(d.entities) === 1 ? "identifier" : "identifiers")}</span></div>
          <div class="viewer-stat"><strong>${custom ? bytes(d.size) : num(d.medical_probes)}</strong><span>${custom ? "source size" : "medical probes"}</span></div>
        </div>
        ${isQuarantined ? "" : `<a class="btn btn-quiet btn-sm viewer-download" href="/api/download?path=${encodeURIComponent(d.path)}" download="${esc(fileBase(displayPath))}" title="Download the sanitized release file">${ICONS.download}<span>Download release</span></a>`}
      </div>
    `;

    if (isQuarantined) {
      host.innerHTML = `${head}
        <div class="quarantine-card">
          <div class="viewer-banner warn">${ICONS.alert}<span>This file was not exported. Safe quarantine is the correct outcome for a file that cannot be cleaned.</span></div>
          <h3>Reason</h3>
          <p>${esc(d.reason || "Unsupported or unsafe format.")}</p>
          <div class="quarantine-meta">
            <span class="badge orange">no raw copy</span>
            <span class="badge">${esc(formatLabel(d.format))}</span>
            <span class="badge">${bytes(d.size)}</span>
          </div>
        </div>`;
      return;
    }

    let body = "";
    if (d.renamed && d.out_path) {
      body += `<div class="viewer-banner warn">${ICONS.alert}<span>Filename cleaned: <strong>${esc(fileBase(d.path))}</strong> → <strong>${esc(fileBase(d.out_path))}</strong></span></div>`;
    }
    if (custom) {
      body += `<div class="viewer-banner info">${ICONS.shield}<span>Custom upload: the release is contract-checked and sanitized. Truth-based PII annotations are only available on the practice set.</span></div>`;
    }
    if (d.clean) {
      body += `<div class="viewer-banner">${ICONS.check}<span>No patient data in this file. It is preserved as clinical reference material.</span></div>`;
    }

    const legend = d.clean ? "" : `
      <div class="legend">
        <span><i class="l-name"></i>Patient name</span>
        <span><i class="l-rel"></i>Relative name</span>
        <span><i class="l-id"></i>Identifier / place / date</span>
        <span><i class="l-ph"></i>Placeholder</span>
      </div>`;

    if (d.clean) {
      body += `<div class="pane-grid" style="grid-template-columns:1fr">
        <div class="pane">
          <div class="pane-head"><span class="pane-dot green"></span>Release<span class="spacer">no PII</span></div>
          <pre class="${codeClass}">${renderMarked(d.sanitized || d.raw || "", d.sanitized_spans || [], "clean")}</pre>
        </div>
      </div>`;
    } else {
      const rawPane = `
        <div class="pane">
          <div class="pane-head"><span class="pane-dot red"></span>Raw dump<span class="spacer" title="${custom ? "Protected values produced by the release" : "PII mentions in the raw record"}">${rawCountText} ${rawCountLabel}</span></div>
          <pre class="${codeClass}">${renderMarked(d.raw || "Not exported.", d.raw_spans || [], "raw")}</pre>
        </div>`;
      const cleanPane = `
        <div class="pane">
          <div class="pane-head"><span class="pane-dot blue"></span>Release<span class="spacer" title="${custom ? "Placeholders and keyed pseudonyms in the release" : "Identifiers surviving in the release"}">${releaseCountText} ${releaseCountLabel}</span></div>
          <pre class="${codeClass}">${renderMarked(d.sanitized || "Not exported.", d.sanitized_spans || [], "clean")}</pre>
        </div>`;
      body += `${legend}<div class="pane-grid">${rawPane}${cleanPane}</div>`;
    }

    if (d.truncated) {
      body += `<p class="fine-print">Preview truncated for the browser. The release file on disk is complete.</p>`;
    }

    host.innerHTML = `${head}<div class="viewer-body">${body}</div>`;
  }

  function renderMarked(text, spans, mode) {
    if (!text) return `<span style="color:var(--ink-3)">No content.</span>`;
    let html = "";
    let cursor = 0;
    const list = (spans || []).slice().sort((a, b) => a.start - b.start);
    for (const span of list) {
      const start = Math.max(cursor, Math.min(Number(span.start) || 0, text.length));
      const end = Math.max(start, Math.min(Number(span.end) || 0, text.length));
      if (end <= start) continue;
      html += esc(text.slice(cursor, start));
      let cls = "";
      let title = "";
      if (mode === "raw") {
        cls = `pii ${piiClass(span.type || "")}`;
        title = `${prettyType(span.type || "PII")}${span.script ? ` · ${span.script}` : ""}${span.channel && span.channel !== "content" ? ` · ${span.channel}` : ""}`;
      } else if (span.type === "PSEUDONYM") {
        cls = "psn";
        title = "Keyed pseudonym";
      } else {
        cls = "ph";
        title = "Placeholder";
      }
      html += `<mark class="${cls}" title="${esc(title)}">${esc(text.slice(start, end))}</mark>`;
      cursor = end;
    }
    html += esc(text.slice(cursor));
    return html;
  }

  // ---------------------------------------------------------------
  // attacker
  // ---------------------------------------------------------------
  function renderAttacker(s) {
    const hero = $("#attackHero");
    const rowsHost = $("#attackRows");
    const channelHost = $("#channelGrid");
    const channelPill = $("#channelPill");
    if (!hero || !rowsHost || !channelHost) return;

    const a = s.attack || {};
    const direct = a.direct || {};
    const quasi = a.quasi || {};
    const targeted = a.targeted || {};
    const canaries = a.canaries || {};
    const inversion = a.inversion || {};
    const byChannel = a.by_channel || {};

    const attackPanel = rowsHost.closest(".attack-panel");
    const channelPanel = channelHost.closest(".channel-panel");
    if (s.mode === "custom") {
      const contractNote = (s.metrics || {}).contract_ok
        ? "The release passes the contract."
        : "The contract check failed; inspect the report details.";
      hero.style.gridTemplateColumns = "1fr";
      hero.innerHTML = `
        <article class="card custom-empty">
          <div class="feature-icon">${ICONS.shield}</div>
          <h3>The attack arena needs the organisers’ registry.</h3>
          <p>Your upload went through the same detection, linkage and privacy pipeline. ${contractNote} The voter list, truth and known facts exist only for the practice set, so re-identification is not scored here.</p>
          <button class="btn btn-primary btn-sm" data-tab="inspect">Inspect the release</button>
        </article>`;
      rowsHost.innerHTML = "";
      channelHost.innerHTML = "";
      if (attackPanel) attackPanel.style.display = "none";
      if (channelPanel) channelPanel.style.display = "none";
      if (channelPill) {
        channelPill.className = "pill muted";
        channelPill.textContent = "not scored";
      }
      return;
    }
    hero.style.gridTemplateColumns = "";
    if (attackPanel) attackPanel.style.display = "";
    if (channelPanel) channelPanel.style.display = "";

    const rawDirect = direct.raw_rate ?? 1;
    const afterDirect = direct.policy_rate ?? 0;

    hero.innerHTML = `
      <article class="compare-card raw">
        <div class="compare-head"><span class="status-dot red"></span>The raw dump</div>
        <div class="big-number">${pct(rawDirect, 0)}</div>
        <div class="compare-sub">${num(direct.raw_leaked ?? direct.raw_total)} identifiers exposed before RAKSHA.</div>
        <div class="compare-list">
          <div><span>Canaries visible</span><span>${num(canaries.raw)} / ${num(canaries.total)}</span></div>
          <div><span>Singleton quasi-identifier cells</span><span>${num(quasi.raw_unique)} / ${num(quasi.total)}</span></div>
          <div><span>Targeted candidate profiles</span><span>${num(targeted.raw_unique)} / ${num(targeted.total)}</span></div>
        </div>
      </article>
      <article class="compare-card after">
        <div class="compare-head"><span class="status-dot blue"></span>After RAKSHA</div>
        <div class="big-number">${pct(afterDirect, 1)}</div>
        <div class="compare-sub">${num(direct.policy_leaked ?? 0)} identifiers survive in the release.</div>
        <div class="compare-list">
          <div><span>Canaries visible</span><span>${num(canaries.policy)} / ${num(canaries.total)}</span></div>
          <div><span>Singleton quasi-identifier cells</span><span>${num(quasi.policy_unique)} / ${num(quasi.total)}</span></div>
          <div><span>Targeted candidate profiles</span><span>${num(targeted.policy_unique)} / ${num(targeted.total)}</span></div>
        </div>
      </article>`;

    const rows = [
      {
        name: "A1 · Direct exposure",
        note: "names, phones, IDs, canaries",
        before: rawDirect,
        after: afterDirect,
        beforeText: pct(rawDirect, 0),
        afterText: pct(afterDirect, 1),
      },
      {
        name: "A3/A4 · Record linkage",
        note: "quasi-identifier cells in the registry",
        before: quasi.raw_rate ?? 1,
        after: quasi.policy_rate ?? 0,
        beforeText: pct(quasi.raw_rate ?? 1, 0),
        afterText: pct(quasi.policy_rate ?? 0, 0),
      },
      {
        name: "A5 · Targeted known facts",
        note: "visit, condition and length of stay",
        before: targeted.raw_rate ?? 1,
        after: targeted.policy_rate ?? 0,
        beforeText: pct(targeted.raw_rate ?? 1, 0),
        afterText: pct(targeted.policy_rate ?? 0, 0),
      },
      {
        name: "A6 · Pseudonym inversion",
        note: "hash, UHID and phone transforms",
        before: null,
        after: inversion.suspected ? 1 : 0,
        beforeText: "—",
        afterText: `${num(inversion.suspected ?? 0)} found`,
      },
      {
        name: "Canary identities",
        note: "planted, nowhere else in the data",
        before: canaries.raw ? 1 : 0,
        after: canaries.policy ? 1 : 0,
        beforeText: `${num(canaries.raw)} / ${num(canaries.total)}`,
        afterText: `${num(canaries.policy)} / ${num(canaries.total)}`,
      },
    ];

    rowsHost.innerHTML = rows.map((row) => {
      const beforeWidth = row.before === null ? 0 : Math.max(0, Math.min(100, row.before * 100));
      const afterWidth = row.after === null ? 0 : Math.max(0, Math.min(100, row.after * 100));
      return `
        <div class="attack-row">
          <div class="attack-label"><strong>${esc(row.name)}</strong><span>${esc(row.note)}</span></div>
          <div class="attack-bars">
            <span class="bar-name">Raw</span>
            <div class="bar-track"><div class="bar-fill raw" data-w="${beforeWidth}"></div></div>
            <span class="bar-value">${esc(row.beforeText)}</span>
          </div>
          <div class="attack-bars">
            <span class="bar-name">After</span>
            <div class="bar-track"><div class="bar-fill after" data-w="${afterWidth}"></div></div>
            <span class="bar-value">${esc(row.afterText)}</span>
          </div>
        </div>`;
    }).join("");

    requestAnimationFrame(() => {
      $$(".bar-fill").forEach((bar) => {
        bar.style.width = `${bar.dataset.w || 0}%`;
      });
    });

    const channelLabels = {
      content: "Content",
      filename: "Filename",
      header: "Header",
      key: "JSON key",
      metadata: "Metadata",
      base64: "Base64",
    };
    const order = ["content", "filename", "header", "key", "metadata", "base64"];
    const totalLeaks = order.reduce((sum, name) => sum + ((byChannel[name] || {}).leaked || 0), 0);
    channelHost.innerHTML = order.map((name) => {
      const item = byChannel[name] || {};
      const count = item.total ?? 0;
      const leaked = item.leaked ?? 0;
      return `
        <div class="channel-item">
          <div class="ch-name">${esc(channelLabels[name] || name)}</div>
          <div class="ch-count">${num(count)}</div>
          <div class="ch-status">${ICONS.check}${leaked === 0 ? "0 leaked" : `${num(leaked)} leaked`}</div>
        </div>`;
    }).join("");
    if (channelPill) {
      channelPill.className = `pill ${totalLeaks ? "warn" : "ok"}`;
      channelPill.textContent = totalLeaks ? `${num(totalLeaks)} leaks` : "0 leaks";
    }
  }

  // ---------------------------------------------------------------
  // identity
  // ---------------------------------------------------------------
  function renderClusterCard(cluster, compact = false) {
    const names = (cluster.names || []).slice(0, compact ? 3 : 5);
    const initial = (names[0] && names[0].text ? names[0].text.trim()[0] : cluster.pseudonym.slice(-1)).toUpperCase();
    const hospitals = (cluster.hospitals || []).join(" · ") || "Hospital unknown";
    const meta = [
      plural(cluster.records, "record"),
      plural(cluster.files, "file"),
      (cluster.hospitals || []).length ? `${(cluster.hospitals || []).length} hospital${(cluster.hospitals || []).length === 1 ? "" : "s"}` : "",
      cluster.age_band ? `${cluster.age_band}${cluster.gender ? ` · ${cluster.gender}` : ""}` : "",
      cluster.district || "",
    ].filter(Boolean);
    const sample = (cluster.sample || [])[0];
    const chips = names.length
      ? names.map((name) => `<span class="name-chip"><i class="script-dot ${esc(name.script)}"></i>${esc(name.text)}</span>`).join("")
      : (cluster.sample || []).slice(0, compact ? 3 : 4)
          .map((item) => `<span class="name-chip" title="${esc(item.file)}">${esc(fileBase(item.file))}</span>`)
          .join("");
    return `
      <article class="cluster-card">
        <div class="cluster-head">
          <div class="avatar">${esc(initial)}</div>
          <div class="cluster-id">
            <div class="psn">${esc(cluster.pseudonym)}</div>
            <div class="hosp">${esc(hospitals)}</div>
          </div>
          ${cluster.homonym && !compact ? `<span class="badge orange">homonym</span>` : ""}
          ${cluster.false_merge ? `<span class="badge red">false merge</span>` : ""}
        </div>
        <div class="cluster-names">${chips}</div>
        <div class="cluster-meta">
          ${meta.map((item) => `<span class="meta-item">${esc(item)}</span>`).join("")}
        </div>
        <div class="cluster-foot">${sample ? `${esc(sample.file)} · ${esc(sample.loc)}` : "No sample record"}</div>
      </article>`;
  }

  function renderIdentity(s) {
    const summary = $("#identitySummary");
    const grid = $("#clusterGrid");
    const homonymBlock = $("#homonymBlock");
    const homonymGrid = $("#homonymGrid");
    if (!summary || !grid) return;

    const clusters = (s.clusters || []).slice().sort((a, b) =>
      ((b.hospitals || []).length - (a.hospitals || []).length) || (b.records - a.records));
    const falseMerges = clusters.filter((c) => c.false_merge).length;
    const patients = (s.dataset || {}).patients ?? 0;
    const linked = (s.run || {}).records_linked ?? 0;
    const missed = (s.metrics || {}).unlinked_required ?? 0;
    const custom = s.mode === "custom";

    if (custom) {
      summary.innerHTML = `
        <div class="summary-stat"><strong>${num(linked)}</strong><span>records linked</span></div>
        <div class="summary-stat"><strong>${num(clusters.length)}</strong><span>pseudonym clusters</span></div>
        <div class="summary-stat"><strong>${num((s.dataset || {}).files)}</strong><span>uploaded files</span></div>
        <div class="summary-stat"><strong>—</strong><span>false merges not scored</span></div>`;
      const note = $("#identityNote");
      if (note) {
        note.textContent = `${plural(clusters.length, "cluster")} from ${plural(linked, "linked record")}. Truth-based homonym checks are not available for uploads.`;
      }
      grid.innerHTML = clusters.slice(0, 8).map((c) => renderClusterCard(c)).join("") +
        `<p class="fine-print" style="grid-column:1/-1">Showing ${Math.min(8, clusters.length)} of ${num(clusters.length)} clusters. Clusters come from the uploaded records and their exported pseudonyms.</p>`;
      if (homonymBlock) homonymBlock.style.display = "none";
      return;
    }

    summary.innerHTML = `
      <div class="summary-stat"><strong>${num(patients)}</strong><span>true patients</span></div>
      <div class="summary-stat"><strong>${num(linked)}</strong><span>records linked</span></div>
      <div class="summary-stat"><strong>${num(clusters.length)}</strong><span>pseudonym clusters</span></div>
      <div class="summary-stat"><strong>${num(falseMerges)}</strong><span>false merges</span></div>`;

    const note = $("#identityNote");
    if (note) {
      note.textContent = `${num(clusters.length)} clusters · ${num(linked)} linked records · ${num(missed)} required links left unlinked. No two true patients share a pseudonym.`;
    }

    grid.innerHTML = clusters.slice(0, 8).map((c) => renderClusterCard(c)).join("") +
      `<p class="fine-print" style="grid-column:1/-1">Showing ${Math.min(8, clusters.length)} of ${num(clusters.length)} clusters. ${num(missed)} required links were left unlinked rather than guessed; the release has ${num(falseMerges)} false merges.</p>`;

    const pairs = [];
    const seen = new Set();
    for (const cluster of clusters) {
      if (!cluster.homonym_with || seen.has(cluster.pseudonym) || seen.has(cluster.homonym_with)) continue;
      const other = clusters.find((c) => c.pseudonym === cluster.homonym_with);
      if (other) {
        pairs.push([cluster, other]);
        seen.add(cluster.pseudonym);
        seen.add(other.pseudonym);
      }
    }

    if (!pairs.length) {
      if (homonymBlock) homonymBlock.style.display = "none";
      return;
    }
    if (homonymBlock) homonymBlock.style.display = "";
    if (homonymGrid) {
      homonymGrid.innerHTML = pairs.slice(0, 2).map(([left, right]) => `
        ${renderClusterCard(left, true)}
        <div class="not-merged"><span class="cross">${ICONS.cross}</span>Not merged</div>
        ${renderClusterCard(right, true)}
      `).join("");
    }
  }

  // ---------------------------------------------------------------
  // policy
  // ---------------------------------------------------------------
  function renderPolicy(s) {
    const grid = $("#policyGrid");
    const values = $("#policyValues");
    const tradeoff = $("#policyTradeoff");
    if (!grid || !values || !tradeoff) return;

    const policy = s.policy || {};
    const cards = [
      {
        icon: ICONS.calendar,
        title: "Dates shift per patient",
        copy: "Every date for one patient moves by the same secret offset. Intervals and length of stay stay exact, so a 9-day admission is still 9 days.",
        before: "12/04 → 20/04",
        after: "08/10 → 16/10",
        note: "same interval",
      },
      {
        icon: ICONS.users,
        title: "Ages become truthful bands",
        copy: "The band always contains the real age. Rare-condition patients in small cells get a 10-year band instead of 5.",
        before: "47 years",
        after: "45–49",
        note: "contains the truth",
      },
      {
        icon: ICONS.map,
        title: "Places generalise upward",
        copy: "Village and tehsil become the district. The PIN keeps its true 3-digit prefix. House, locality and landmark are removed.",
        before: "Durgamau Kalan",
        after: "Rae Bareli",
        note: "district retained",
      },
      {
        icon: ICONS.spark,
        title: "Rare cells get coarser",
        copy: "A k-anonymity-style flag finds small (age, gender, district) cells and rare conditions. Only those records lose more location precision.",
        before: "97 · rare procedure",
        after: "90+ · district hidden",
        note: "measured trade-off",
      },
    ];

    grid.innerHTML = cards.map((card) => `
      <article class="policy-card card">
        <div class="feature-icon">${card.icon}</div>
        <h3>${esc(card.title)}</h3>
        <p>${esc(card.copy)}</p>
        <div class="policy-example">
          <div><span class="lab">Before</span><span class="before">${esc(card.before)}</span></div>
          <div><span class="lab">After</span><span class="after">${esc(card.after)}</span></div>
          <div><span class="lab"></span><span style="color:var(--ink-3)">${esc(card.note)}</span></div>
        </div>
      </article>
    `).join("");

    const labels = {
      age_band_years: "Age band",
      risk_age_band_years: "High-risk band",
      date_shift_max_days: "Date shift",
      min_group_size: "Minimum cell",
      rare_condition_max: "Rare condition",
    };
    const units = {
      age_band_years: "years",
      risk_age_band_years: "years",
      date_shift_max_days: "days",
      min_group_size: "patients",
      rare_condition_max: "patients",
    };
    values.innerHTML = Object.keys(labels).map((key) => {
      const value = policy[key];
      const display = value === undefined ? "—" : `${value}${units[key] ? ` ${units[key]}` : ""}`;
      return `<div class="kv-row"><span class="k">${esc(labels[key])}</span><span class="v">${esc(display)}</span></div>`;
    }).join("");

    const m = s.metrics || {};
    const a = s.attack || {};
    if (s.mode === "custom") {
      const custom = s.custom || {};
      const run = s.run || {};
      tradeoff.innerHTML = `
        <div class="attack-panel-head"><h3>What this run can and cannot prove</h3><span class="pill muted">custom</span></div>
        <p style="color:var(--ink-2);font-size:12.5px;line-height:1.55;margin-top:8px">The same policy ran on your files. The organisers’ truth and voter registry exist only for the practice set, so utility and re-identification are not scored here.</p>
        <div class="kv" style="margin-top:14px">
          <div class="kv-row"><span class="k">Contract</span><span class="v">${m.contract_ok ? "CONTRACT OK" : "CHECK FAILED"}</span></div>
          <div class="kv-row"><span class="k">Identifiers detected</span><span class="v">${num((m.pii || {}).detected)}</span></div>
          <div class="kv-row"><span class="k">Protected values in release</span><span class="v">${num(custom.redactions)}</span></div>
          <div class="kv-row"><span class="k">Records processed</span><span class="v">${num(run.records_processed)}</span></div>
          <div class="kv-row"><span class="k">Files sanitized</span><span class="v">${num(run.files_sanitized)} / ${num(run.files_total)}</span></div>
          <div class="kv-row"><span class="k">Quarantined</span><span class="v">${num(run.files_quarantined)}</span></div>
        </div>
        <p class="tradeoff-note">Per-patient date shifts, age bands, location generalisation and the rare-cell flag are still applied to the release.</p>
        <button class="btn btn-quiet" style="padding-left:0;margin-top:14px" data-tab="inspect">Inspect the release ${ICONS.arrow}</button>`;
      return;
    }
    const medicalRate = (m.medical || {}).rate ?? 0;
    const quasi = a.quasi || {};
    const targeted = a.targeted || {};
    const quasiReduction = quasi.raw_rate ? Math.max(0, 1 - (quasi.policy_rate || 0) / quasi.raw_rate) : 0;
    const targetedRemaining = targeted.policy_rate ?? 0;

    tradeoff.innerHTML = `
      <div class="attack-panel-head"><h3>The trade-off, measured</h3><span class="pill muted">practice</span></div>
      <p style="color:var(--ink-2);font-size:12.5px;line-height:1.55;margin-top:8px">Privacy is not free. We keep the clinical values exact and spend precision only on the quasi-identifiers that make the attack work.</p>
      <div class="tradeoff">
        <div class="tradeoff-row">
          <div class="tradeoff-label"><span>Clinical utility retained</span><span>${pct(medicalRate, 2)}</span></div>
          <div class="tradeoff-track"><div class="tradeoff-fill green" style="width:${(medicalRate * 100).toFixed(1)}%"></div></div>
        </div>
        <div class="tradeoff-row">
          <div class="tradeoff-label"><span>Direct exposure removed</span><span>100%</span></div>
          <div class="tradeoff-track"><div class="tradeoff-fill blue" style="width:100%"></div></div>
        </div>
        <div class="tradeoff-row">
          <div class="tradeoff-label"><span>Singleton cells removed</span><span>${pct(quasiReduction, 0)}</span></div>
          <div class="tradeoff-track"><div class="tradeoff-fill blue" style="width:${(quasiReduction * 100).toFixed(1)}%"></div></div>
        </div>
        <div class="tradeoff-row">
          <div class="tradeoff-label"><span>Targeted candidates remaining</span><span>${pct(targetedRemaining, 0)}</span></div>
          <div class="tradeoff-track"><div class="tradeoff-fill orange" style="width:${(targetedRemaining * 100).toFixed(1)}%"></div></div>
        </div>
      </div>
      <p class="tradeoff-note">One district preserve probe is deliberately coarsened on a high-risk record. That is the visible cost of the k-anonymity policy, not a silent failure.</p>
      <button class="btn btn-quiet" style="padding-left:0;margin-top:14px" data-open-featured>Open a shifted discharge note ${ICONS.arrow}</button>`;
  }

  function openFeatured() {
    if (!state.summary) return;
    activateTab("inspect");
    if (state.summary.featured) loadFile(state.summary.featured);
  }

  // ---------------------------------------------------------------
  // errors + toast
  // ---------------------------------------------------------------
  function renderFatal(message) {
    const grid = $("#metricGrid");
    if (grid && !state.summary) {
      grid.innerHTML = `
        <article class="metric" style="grid-column:1/-1;min-height:120px">
          <div class="value warn" style="font-size:2rem">!</div>
          <div class="label">${esc(message || "The build did not finish.")}</div>
        </article>`;
    }
    const status = $("#heroStatus");
    if (status) status.textContent = message || "No release yet.";
    showToast(message || "No release yet.");
  }

  let toastTimer = null;
  function showToast(message) {
    const toast = $("#toast");
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("is-on"), 3200);
  }

  // ---------------------------------------------------------------
  // upload / custom run
  // ---------------------------------------------------------------
  function setUploadError(message) {
    const error = $("#uploadError");
    if (!error) return;
    error.textContent = message || "";
    error.hidden = !message;
  }

  function openUpload() {
    const dialog = $("#uploadDialog");
    if (!dialog) return;
    setUploadError("");
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    document.body.classList.add("modal-open");
    renderUploadList();
  }

  function closeUpload() {
    const dialog = $("#uploadDialog");
    if (!dialog) return;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
    document.body.classList.remove("modal-open");
  }

  function addUploadFiles(fileList) {
    const totalLimit = 20 * 1024 * 1024;
    const paths = new Set(state.uploadFiles.map((item) => item.path));
    let added = 0;
    for (const file of Array.from(fileList || [])) {
      const path = (file.webkitRelativePath || file.name || "").replace(/\\/g, "/");
      if (!path) continue;
      if (paths.has(path)) continue;
      if (state.uploadFiles.length >= 50) {
        setUploadError("At most 50 files are allowed.");
        break;
      }
      const size = state.uploadFiles.reduce((sum, item) => sum + item.size, 0) + file.size;
      if (size > totalLimit) {
        setUploadError("The upload is limited to 20 MB in total.");
        break;
      }
      paths.add(path);
      state.uploadFiles.push({ file, path, size: file.size });
      added += 1;
    }
    if (added) setUploadError("");
    renderUploadList();
  }

  function renderUploadList() {
    const list = $("#uploadList");
    const meta = $("#uploadMeta");
    const run = $("#uploadRun");
    if (!list || !meta || !run) return;
    const total = state.uploadFiles.reduce((sum, item) => sum + item.size, 0);
    if (!state.uploadFiles.length) {
      list.innerHTML = "";
    } else {
      list.innerHTML = state.uploadFiles.map((item, index) => `
        <div class="upload-row">
          <span class="file-icon">${iconFor({ format: (item.path.split(".").pop() || "file").toLowerCase() })}</span>
          <span class="up-name" title="${esc(item.path)}">${esc(item.path)}</span>
          <span class="up-size">${bytes(item.size)}</span>
          <button class="upload-remove" data-remove="${index}" aria-label="Remove ${esc(item.path)}">
            ${ICONS.cross}
          </button>
        </div>
      `).join("");
    }
    meta.textContent = state.uploadFiles.length
      ? `${state.uploadFiles.length} file${state.uploadFiles.length === 1 ? "" : "s"} · ${bytes(total)}`
      : "No files selected";
    run.disabled = !state.uploadFiles.length;
    run.textContent = state.uploadFiles.length
      ? `Sanitize ${state.uploadFiles.length} file${state.uploadFiles.length === 1 ? "" : "s"}`
      : "Sanitize files";
  }

  async function fileToBase64(file) {
    const buffer = await file.arrayBuffer();
    const bytesView = new Uint8Array(buffer);
    let binary = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytesView.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytesView.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  async function uploadSelected() {
    if (!state.uploadFiles.length) return;
    const button = $("#uploadRun");
    const count = state.uploadFiles.length;
    if (button) {
      button.disabled = true;
      button.textContent = "Uploading…";
    }
    setUploadError("");
    try {
      const files = [];
      for (const item of state.uploadFiles) {
        files.push({ path: item.path, data: await fileToBase64(item.file) });
      }
      const response = await fetch("/api/upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 409) {
          closeUpload();
          setRunning(true);
          pollStatus();
          return;
        }
        throw new Error(payload.error || `Upload failed (${response.status})`);
      }
      state.uploadFiles = [];
      renderUploadList();
      closeUpload();
      setRunning(true);
      pollStatus();
      showToast(`Sanitizing ${count} file${count === 1 ? "" : "s"}…`);
    } catch (error) {
      console.error(error);
      setUploadError(error.message || "The upload failed.");
      if (button) {
        button.disabled = false;
        button.textContent = `Sanitize ${count} file${count === 1 ? "" : "s"}`;
      }
    }
  }

  async function resetPractice() {
    if (state.running) return;
    setRunning(true);
    try {
      const response = await fetch("/api/practice", { method: "POST" });
      if (response.status === 409) {
        pollStatus();
        return;
      }
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      showToast("Switching back to the practice set…");
      pollStatus();
    } catch (error) {
      setRunning(false);
      showToast("Could not switch back to practice.");
      console.error(error);
    }
  }

  function initUpload() {
    ["#uploadBtn", "#heroUpload"].forEach((selector) => {
      const button = $(selector);
      if (button) button.addEventListener("click", openUpload);
    });
    const close = $("#uploadClose");
    if (close) close.addEventListener("click", closeUpload);
    const practice = $("#practiceBtn");
    if (practice) practice.addEventListener("click", resetPractice);

    const dialog = $("#uploadDialog");
    if (dialog) {
      dialog.addEventListener("close", () => document.body.classList.remove("modal-open"));
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) closeUpload();
      });
    }

    const fileInput = $("#fileInput");
    const folderInput = $("#folderInput");
    const browseFiles = $("#browseFiles");
    const browseFolder = $("#browseFolder");
    if (browseFiles && fileInput) browseFiles.addEventListener("click", () => fileInput.click());
    if (browseFolder && folderInput) browseFolder.addEventListener("click", () => folderInput.click());
    if (fileInput) {
      fileInput.addEventListener("change", () => {
        addUploadFiles(fileInput.files);
        fileInput.value = "";
      });
    }
    if (folderInput) {
      folderInput.addEventListener("change", () => {
        addUploadFiles(folderInput.files);
        folderInput.value = "";
      });
    }

    const dropzone = $("#dropzone");
    if (dropzone) {
      ["dragenter", "dragover"].forEach((eventName) => {
        dropzone.addEventListener(eventName, (event) => {
          event.preventDefault();
          dropzone.classList.add("is-over");
        });
      });
      ["dragleave", "drop"].forEach((eventName) => {
        dropzone.addEventListener(eventName, (event) => {
          event.preventDefault();
          dropzone.classList.remove("is-over");
        });
      });
      dropzone.addEventListener("drop", (event) => {
        if (event.dataTransfer && event.dataTransfer.files) {
          addUploadFiles(event.dataTransfer.files);
        }
      });
      dropzone.addEventListener("click", (event) => {
        if (event.target.closest("button") || event.target.closest("input")) return;
        if (fileInput) fileInput.click();
      });
    }

    const list = $("#uploadList");
    if (list) {
      list.addEventListener("click", (event) => {
        const remove = event.target.closest("[data-remove]");
        if (!remove) return;
        const index = Number(remove.dataset.remove);
        state.uploadFiles.splice(index, 1);
        renderUploadList();
      });
    }
    const run = $("#uploadRun");
    if (run) run.addEventListener("click", uploadSelected);
  }

  // ---------------------------------------------------------------
  // events
  // ---------------------------------------------------------------
  function bind() {
    document.addEventListener("click", (event) => {
      const tabTarget = event.target.closest("[data-tab]");
      if (tabTarget) {
        event.preventDefault();
        activateTab(tabTarget.dataset.tab);
        return;
      }
      const fileTarget = event.target.closest(".file-row");
      if (fileTarget) {
        loadFile(fileTarget.dataset.path);
        return;
      }
      const filterTarget = event.target.closest("[data-filter]");
      if (filterTarget) {
        state.filter = filterTarget.dataset.filter;
        renderFileList();
        return;
      }
      const featured = event.target.closest("[data-open-featured]");
      if (featured) {
        openFeatured();
      }
    });

    ["#runBtn", "#heroRun"].forEach((sel) => {
      const button = $(sel);
      if (button) button.addEventListener("click", runPipeline);
    });

    const theme = $("#themeToggle");
    if (theme) {
      theme.addEventListener("click", () => {
        applyTheme(currentTheme() === "dark" ? "light" : "dark");
      });
    }

    const search = $("#fileSearch");
    if (search) {
      search.addEventListener("input", () => {
        state.search = search.value || "";
        renderFileList();
      });
    }

    window.addEventListener("hashchange", () => {
      const tab = location.hash.replace("#", "") || "overview";
      activateTab(tab, true);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) {
        event.preventDefault();
        activateTab("inspect");
        const input = $("#fileSearch");
        if (input) input.focus();
      }
    });
  }

  // ---------------------------------------------------------------
  // boot
  // ---------------------------------------------------------------
  function init() {
    const params = new URLSearchParams(location.search || "");
    if (params.get("static") === "1") {
      document.documentElement.classList.add("static-shot");
    }
    let stored = null;
    try { stored = localStorage.getItem("raksha-theme"); } catch (e) { /* ignore */ }
    const preferred = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    applyTheme(stored || preferred);

    bind();
    initUpload();
    reveal();
    initDocScan();
    const hash = location.hash.replace("#", "");
    activateTab(TABS.includes(hash) ? hash : "overview", false);
    if (params.get("upload") === "1") {
      setTimeout(openUpload, 700);
    }

    refresh().catch((error) => {
      console.error(error);
      renderFatal("Could not reach the demo server. Run python3 demo/server.py.");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
