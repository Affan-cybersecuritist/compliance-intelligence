/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — dashboard.js
   Page 3 Cyber Command Center Workspace Engine
───────────────────────────────────────────────────────────── */

let currentAnalysisResult = null;
let currentAnalysisFilename = '';
let selectedFileList = [];
let evidenceFilter = 'all';

const FRAMEWORK_LABELS = { iso27001: 'ISO 27001:2022', dpdp: 'DPDP Act 2023' };

function initDashboardPage() {
  setupSidebarNavigation();
  setupDropzone();
  setupAnalyzeButton();
  setupResultsTabs();
  setupExportButton();
  setupClearHistoryButton();
}

function setupSidebarNavigation() {
  const navItems = document.querySelectorAll('#sidebar .nav-item');
  navItems.forEach(item => {
    item.addEventListener('click', () => {
      const view = item.dataset.view;
      if (!view) return;

      navItems.forEach(i => i.classList.remove('active'));
      item.classList.add('active');

      if (window.showRoom) {
        window.showRoom(view);
      } else {
        showView(view);
      }

      if (view === 'history') loadHistory();
      if (view === 'results' && !currentAnalysisResult) renderResults(getDefaultDemoAnalysisResult(), 'Sample Report (no analysis run yet)');
    });
  });

  const newBtn = $('new-analysis-btn');
  if (newBtn) {
    newBtn.addEventListener('click', () => {
      selectedFileList = [];
      handleFilesSelected([]);
      if (window.showRoom) window.showRoom('upload');
      else showView('upload');
    });
  }

  const avatarBtn = $('nav-avatar-btn');
  if (avatarBtn) {
    avatarBtn.addEventListener('click', () => {
      window.AuthManager.logout();
      resetDashboardState();
      toast('Signed out of Enterprise Command Center', 'info');
      if (window.showRoom) window.showRoom('auth');
      else window.location.href = 'pages/login.html';
    });
  }
}

// Logging out only cleared AuthManager's own (localStorage-backed) state —
// these module-level variables kept whatever the previous account had
// loaded. Sign in as a different user in the same tab afterward, click
// "Dashboard" before running a fresh analysis, and you'd see the PREVIOUS
// account's real report and file selection. Wiping it all here means a
// fresh login always starts from a truly clean slate.
function resetDashboardState() {
  currentAnalysisResult = null;
  currentAnalysisFilename = '';
  selectedFileList = [];
  evidenceFilter = 'all';
  handleFilesSelected([]);

  const loginForm = $('login-form');
  const registerForm = $('register-form');
  if (loginForm) loginForm.reset();
  if (registerForm) registerForm.reset();

  ['metric-grid', 'theme-list', 'control-list', 'tab-gaps', 'tab-dpdp', 'tab-review', 'res-tags', 'analysis-info-body', 'history-grid'].forEach(id => {
    const el = $(id);
    if (el) el.innerHTML = '';
  });
  const fnEl = $('res-filename');
  if (fnEl) fnEl.textContent = 'Analysis Complete';
}

function showView(viewId) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  const target = $(`view-${viewId}`);
  if (target) target.classList.add('active');
}

function setupDropzone() {
  const dropzone = $('dropzone');
  const fileInput = $('file-input');
  if (!dropzone || !fileInput) return;

  dropzone.addEventListener('click', (e) => {
    if (e.target.closest('.file-chip-remove')) return;
    fileInput.click();
  });

  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files.length > 0) {
      selectedFileList = Array.from(fileInput.files);
      handleFilesSelected(selectedFileList);
    }
  });

  ['dragenter', 'dragover'].forEach(evt => {
    dropzone.addEventListener(evt, e => { e.preventDefault(); dropzone.classList.add('drag-over'); });
  });

  ['dragleave', 'drop'].forEach(evt => {
    dropzone.addEventListener(evt, e => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
      if (evt === 'drop' && e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
        selectedFileList = Array.from(e.dataTransfer.files);
        handleFilesSelected(selectedFileList);
      }
    });
  });
}

function handleFilesSelected(files) {
  const listEl = $('file-list');
  const btn = $('analyze-btn');
  if (!listEl || !btn) return;

  listEl.innerHTML = '';
  if (!files || files.length === 0) {
    btn.classList.remove('ready');
    btn.innerHTML = '<span>Select policy document to start</span>';
    return;
  }

  files.forEach((f, idx) => {
    const chip = document.createElement('div');
    chip.className = 'file-chip';
    chip.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
      <span>${escapeHtml(f.name)} (${(f.size/1024).toFixed(1)} KB)</span>
      <button type="button" class="file-chip-remove" onclick="removeSelectedFile(${idx});event.stopPropagation();" style="color:var(--danger);font-weight:bold;margin-left:auto;cursor:pointer;background:none;border:none;">×</button>
    `;
    listEl.appendChild(chip);
  });

  btn.classList.add('ready');
  btn.innerHTML = `<span>Analyze ${files.length} Document${files.length > 1 ? 's' : ''} Now</span>`;
}

function removeSelectedFile(index) {
  selectedFileList.splice(index, 1);
  handleFilesSelected(selectedFileList);
}

function setupAnalyzeButton() {
  const btn = $('analyze-btn');
  if (!btn) return;

  btn.addEventListener('click', async () => {
    if (selectedFileList.length === 0) {
      toast('Please select or drop at least one policy file (.pdf, .docx, .txt, .md)', 'warning');
      return;
    }

    if (window.showRoom) window.showRoom('analyzing');
    else showView('analyzing');

    const filenameEl = $('analyzing-filename');
    const combinedName = selectedFileList.map(f => f.name).join(', ');
    if (filenameEl) filenameEl.textContent = `Evaluating ${combinedName}...`;

    // Reset from whatever state the last run left this in — otherwise a
    // second analysis starts with the previous run's finished (100%) bar.
    const initialCounterEl = $('analyzing-counter');
    const initialBarEl = document.querySelector('#view-analyzing .pwd-meter-fill');
    if (initialCounterEl) initialCounterEl.textContent = 'Starting evaluation...';
    if (initialBarEl) initialBarEl.style.width = '4%';

    let progressTimer = null;

    try {
      const formData = new FormData();
      selectedFileList.forEach(f => formData.append('files', f, f.name));

      const isoChecked = $('fw-iso')?.checked;
      const dpdpChecked = $('fw-dpdp')?.checked;
      const fws = [];
      if (isoChecked) fws.push('iso27001');
      if (dpdpChecked) fws.push('dpdp'); // Match app/main.py FRAMEWORKS key 'dpdp'
      if (fws.length === 0) fws.push('iso27001');

      const providerVal = document.querySelector('input[name="provider"]:checked')?.value || 'ollama';
      const retrievalRaw = document.querySelector('input[name="retrieval"]:checked')?.value || 'hybrid';
      // The UI's "TF-IDF Keyword" option is the backend's 'tfidf'; the others pass through.
      const retrievalVal = retrievalRaw === 'keyword' ? 'tfidf' : retrievalRaw;
      const scanDepth = document.querySelector('input[name="scan-depth"]:checked')?.value || 'full';

      // frameworks/provider/retrieval_method are plain query params on the FastAPI
      // side (app/main.py), not multipart form fields — only `files` belongs in
      // the FormData body. Sending them as form fields silently gets ignored by
      // FastAPI and the endpoint falls back to its defaults, so real user
      // selections here (framework checkboxes, provider, retrieval method) never
      // actually reached the backend before.
      const jobId = (window.crypto?.randomUUID ? crypto.randomUUID() : `job-${Date.now()}-${Math.random().toString(36).slice(2)}`);
      const qsParams = {
        frameworks: fws.join(','),
        provider: providerVal,
        retrieval_method: retrievalVal,
        job_id: jobId,
      };
      // Quick scan trades coverage for speed via the backend's existing
      // `limit` param (evaluates only the first N controls per framework) —
      // a full run over every control is genuinely ~4-5 minutes of real LLM
      // inference time; this gives an honest under-a-minute option instead
      // of faking speed.
      if (scanDepth === 'quick') qsParams.limit = '15';
      const qs = new URLSearchParams(qsParams);

      // The backend has no way to push updates during the request, so this
      // polls a lightweight progress endpoint on the side while the main
      // /analyze call is still in flight — the old static 65%-forever bar
      // and unchanging "Evaluating controls..." text is exactly why a slow
      // (but working) analysis looked indistinguishable from a hung one.
      const counterEl = $('analyzing-counter');
      const barEl = document.querySelector('#view-analyzing .pwd-meter-fill');
      progressTimer = setInterval(async () => {
        try {
          const pr = await fetch(`${API}/analyze/progress/${jobId}`);
          if (!pr.ok) return;
          const p = await pr.json();
          if (!p.found || !p.total) return;
          const pct = Math.min(100, Math.round((p.completed / p.total) * 100));
          if (counterEl) counterEl.textContent = `${p.completed} of ${p.total} controls evaluated (${pct}%)`;
          if (barEl) barEl.style.width = `${Math.max(6, pct)}%`;
        } catch (e) { /* transient poll failure — try again next tick */ }
      }, 1200);

      const token = window.AuthManager.getToken();
      const res = await fetch(`${API}/analyze?${qs.toString()}`, {
        method: 'POST',
        headers: token ? { 'Authorization': `Bearer ${token}` } : {},
        body: formData
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || 'Analysis request failed');
      }

      // A fast run (small/sparse document, most controls short-circuiting
      // on zero retrieved chunks) can finish between two polling ticks,
      // leaving the bar stuck mid-way right as the view switches away.
      // Snap it to "done" the moment we actually have a result.
      if (counterEl) counterEl.textContent = 'Analysis complete!';
      if (barEl) barEl.style.width = '100%';

      currentAnalysisResult = data;
      currentAnalysisFilename = combinedName;
      renderResults(data, combinedName);

      if (window.showRoom) window.showRoom('results');
      else showView('results');

      if (data.document_relevance_warning) {
        toast(data.document_relevance_warning, 'warning');
      }
      toast(`Compliance evaluation completed via ${data.llm_provider_used || providerVal}!`, 'success');

    } catch (err) {
      toast(`Analysis failed: ${err.message}`, 'error');
      if (window.showRoom) window.showRoom('upload');
      else showView('upload');
    } finally {
      if (progressTimer) clearInterval(progressTimer);
    }
  });
}

/* ── Result shape from the real backend (app/main.py POST /analyze) ──
{
  reports: {
    iso27001: { total_controls, compliance_score_percent, verdict_breakdown,
                theme_breakdown, top_gaps, flagged_for_human_review, full_results },
    dpdp: { ...same shape... }
  },
  llm_provider_used, history_id,
  dpdp_gap_analysis?: { dpdp_specific_requirements_total, covered_by_this_document, gaps_not_covered_by_iso_alone },
  document_relevance_warning?: string
}
*/

function verdictBadgeClass(verdict) {
  if (verdict === 'Met') return 'verdict-met';
  if (verdict === 'Partially Met') return 'verdict-partial';
  return 'verdict-missing';
}

function combinedFullResults(data) {
  const reports = data.reports || {};
  let all = [];
  for (const fw of Object.keys(reports)) {
    const rep = reports[fw];
    if (rep && Array.isArray(rep.full_results)) {
      all = all.concat(rep.full_results.map(r => ({ ...r, _framework: fw })));
    }
  }
  return all;
}

function combinedTopGaps(data) {
  const reports = data.reports || {};
  let all = [];
  for (const fw of Object.keys(reports)) {
    const rep = reports[fw];
    if (rep && Array.isArray(rep.top_gaps)) {
      all = all.concat(rep.top_gaps.map(g => ({ ...g, _framework: fw })));
    }
  }
  return all;
}

function combinedReviewFlags(data) {
  const reports = data.reports || {};
  let all = [];
  for (const fw of Object.keys(reports)) {
    const rep = reports[fw];
    if (rep && Array.isArray(rep.flagged_for_human_review)) {
      all = all.concat(rep.flagged_for_human_review.map(r => ({ ...r, _framework: fw })));
    }
  }
  return all;
}

function renderResults(data, filename) {
  if (!data) return;
  const isDemo = !data.reports;
  const reports = data.reports || {};
  const iso = reports.iso27001;
  const dpdp = reports.dpdp;

  const fnEl = $('res-filename');
  if (fnEl) fnEl.textContent = filename || currentAnalysisFilename || 'Security Policy Evaluation';

  const tagsEl = $('res-tags');
  if (tagsEl) {
    const tags = [];
    if (iso) tags.push(FRAMEWORK_LABELS.iso27001);
    if (dpdp) tags.push(FRAMEWORK_LABELS.dpdp);
    if (data.llm_provider_used) tags.push(`Provider: ${data.llm_provider_used}`);
    if (data.history_id) tags.push(`Run #${data.history_id}`);
    if (isDemo) tags.push('Demo data');
    tagsEl.innerHTML = tags.map(t => `<span class="trust-chip">${escapeHtml(t)}</span>`).join('');
  }

  const totalControls = (iso?.total_controls || 0) + (dpdp?.total_controls || 0);
  const isoMet = iso?.verdict_breakdown?.Met || 0;
  const dpdpMet = dpdp?.verdict_breakdown?.Met || 0;
  const criticalGaps = combinedTopGaps(data).length;

  const gridEl = $('metric-grid');
  if (gridEl) {
    gridEl.innerHTML = `
      <div class="metric-card z-depth-card">
        <div class="metric-lbl">ISO 27001 Compliance</div>
        <div class="metric-val" style="color:var(--gold)">${iso ? iso.compliance_score_percent : '—'}${iso ? '%' : ''}</div>
        <div class="metric-sub">${iso ? `${isoMet} of ${iso.total_controls} Controls Met` : 'Not evaluated'}</div>
      </div>
      <div class="metric-card z-depth-card">
        <div class="metric-lbl">DPDP Act Readiness</div>
        <div class="metric-val" style="color:var(--warning)">${dpdp ? dpdp.compliance_score_percent : '—'}${dpdp ? '%' : ''}</div>
        <div class="metric-sub">${dpdp ? `${dpdpMet} of ${dpdp.total_controls} Obligations` : 'Not evaluated'}</div>
      </div>
      <div class="metric-card z-depth-card">
        <div class="metric-lbl">Controls Evaluated</div>
        <div class="metric-val">${totalControls}</div>
        <div class="metric-sub">Quote-backed verdicts</div>
      </div>
      <div class="metric-card z-depth-card">
        <div class="metric-lbl">Critical Gaps</div>
        <div class="metric-val" style="color:var(--danger)">${criticalGaps}</div>
        <div class="metric-sub">Requires remediation</div>
      </div>
    `;
    if (window.animateNumberCounters) window.animateNumberCounters();
    if (window.attachTiltEffect) window.attachTiltEffect();
  }

  renderAnalysisInfo(data, isDemo);
  renderThemesTab(data);
  renderEvidenceTab(data);
  renderGapsTab(data);
  renderDpdpTab(data);
  renderReviewTab(data);
}

const RETRIEVAL_EXPLAINERS = {
  hybrid: 'Embeddings plus TF-IDF, fused by rank — catches both paraphrase and exact terms. Found the supporting sentence most often in our labelled test (see docs/EVAL_ollama.md).',
  embeddings: 'Semantic search via a local sentence-transformer (all-MiniLM-L6-v2) — matches meaning, not just shared words.',
  tfidf: 'Keyword-based TF-IDF + cosine similarity (scikit-learn) — fast, fully local, matches shared vocabulary.',
};
const PROVIDER_EXPLAINERS = {
  ollama: 'Local LLM via Ollama, running on this machine. Free, no data leaves your network.',
  anthropic: "Anthropic's Claude API — used only when explicitly selected.",
  groq: 'Groq-hosted open model (needs GROQ_API_KEY on the server). Your policy excerpts are sent to Groq.',
};

function renderAnalysisInfo(data, isDemo) {
  const body = $('analysis-info-body');
  if (!body) return;

  if (isDemo) {
    body.innerHTML = `<div class="analysis-info-row" style="border-top:none;margin-top:10px">
      <div class="analysis-info-val">This is sample data — run a real analysis to see exactly what happened for your document.</div>
    </div>`;
    return;
  }

  const totalControls = (data.reports?.iso27001?.total_controls || 0) + (data.reports?.dpdp?.total_controls || 0);
  const provider = data.llm_provider_used || 'ollama';
  const retrieval = data.retrieval_method_used || 'hybrid';

  const rows = [
    ['Model', `${escapeHtml(provider)} — ${escapeHtml(PROVIDER_EXPLAINERS[provider] || '')}`],
    ['Retrieval', `${escapeHtml(retrieval)} — ${escapeHtml(RETRIEVAL_EXPLAINERS[retrieval] || '')}`],
    ['Document processing', `Your document was split into ${data.chunks_indexed ?? '?'} chunks; the top ${data.top_k ?? '?'} most relevant chunk(s) per control were retrieved and shown to the model.`],
    ['Controls evaluated', `${totalControls} controls, each judged individually against only its own retrieved excerpt (not one giant prompt).`],
    ['Anti-hallucination guardrail', 'A "Met"/"Partially Met" verdict is only allowed if the model\'s quoted evidence appears verbatim in the retrieved text. If it can\'t be verified against your actual document, the verdict is force-downgraded to "Missing" — code-level, not the model\'s word taken on faith.'],
  ];

  body.innerHTML = rows.map(([label, val]) => `
    <div class="analysis-info-row">
      <div class="analysis-info-label">${escapeHtml(label)}</div>
      <div class="analysis-info-val">${val}</div>
    </div>
  `).join('');
}

function renderThemesTab(data) {
  const container = $('theme-list');
  if (!container) return;
  const reports = data.reports || {};

  if (data.themes) {
    // Demo/legacy shape fallback
    container.innerHTML = data.themes.map(t => `
      <div class="control-card theme-row z-depth-card">
        <div class="ctrl-top">
          <div class="ctrl-title">${escapeHtml(t.title)}</div>
          <div style="font-weight:700;color:var(--gold)">${t.score}%</div>
        </div>
        <div class="pwd-meter" style="height:6px"><div class="pwd-meter-fill" style="width:${t.score}%;background:var(--gold-grad)"></div></div>
      </div>
    `).join('');
    return;
  }

  const rows = [];
  for (const fw of Object.keys(reports)) {
    const themeBreakdown = reports[fw]?.theme_breakdown || {};
    for (const [theme, stats] of Object.entries(themeBreakdown)) {
      const score = stats.total ? Math.round(((stats.Met + stats['Partially Met'] * 0.5) / stats.total) * 100) : 0;
      rows.push({
        title: `${FRAMEWORK_LABELS[fw] || fw} · ${theme}`,
        score,
        met: stats.Met,
        total: stats.total,
      });
    }
  }

  if (rows.length === 0) {
    container.innerHTML = '<div style="color:var(--text-4)">No theme data available for this run.</div>';
    return;
  }

  container.innerHTML = rows.map(t => `
    <div class="control-card theme-row z-depth-card">
      <div class="ctrl-top">
        <div class="ctrl-title">${escapeHtml(t.title)}</div>
        <div style="font-weight:700;color:var(--gold)">${t.score}%</div>
      </div>
      <div class="pwd-meter" style="height:6px"><div class="pwd-meter-fill" style="width:${t.score}%;background:var(--gold-grad)"></div></div>
      <div class="ctrl-reason" style="margin-top:6px">${t.met} of ${t.total} controls met</div>
    </div>
  `).join('');
}

function setupEvidenceFilters(allResults) {
  const container = $('evidence-filters');
  if (!container) return;

  const counts = { all: allResults.length, Met: 0, 'Partially Met': 0, Missing: 0 };
  allResults.forEach(r => { counts[r.verdict] = (counts[r.verdict] || 0) + 1; });

  const filters = [
    { key: 'all', label: `All (${counts.all})` },
    { key: 'Met', label: `Met (${counts.Met})` },
    { key: 'Partially Met', label: `Partially Met (${counts['Partially Met']})` },
    { key: 'Missing', label: `Missing (${counts.Missing})` },
  ];

  container.innerHTML = filters.map(f => `
    <button type="button" class="btn-ghost evidence-filter-btn${evidenceFilter === f.key ? ' active' : ''}"
      data-filter="${f.key}" style="margin:0 6px 12px 0;padding:6px 14px;font-size:12px;${evidenceFilter === f.key ? 'background:var(--gold-grad);color:#fff;' : ''}">
      ${escapeHtml(f.label)}
    </button>
  `).join('');

  container.querySelectorAll('.evidence-filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      evidenceFilter = btn.dataset.filter;
      renderEvidenceTab(currentAnalysisResult || getDefaultDemoAnalysisResult());
    });
  });
}

function renderEvidenceTab(data) {
  const container = $('control-list');
  if (!container) return;

  if (data.controls) {
    // Demo/legacy shape fallback
    container.innerHTML = data.controls.map(c => `
      <div class="control-card z-depth-card">
        <div class="ctrl-top">
          <div class="ctrl-id">${escapeHtml(c.id)}</div>
          <div class="ctrl-title">${escapeHtml(c.title)}</div>
          <div class="verdict-badge ${verdictBadgeClass(c.status)}">${escapeHtml(c.status)}</div>
        </div>
        ${c.quote ? `<div class="ctrl-quote">"${escapeHtml(c.quote)}"</div>` : ''}
        <div class="ctrl-reason">${escapeHtml(c.reason)}</div>
      </div>
    `).join('');
    return;
  }

  const allResults = combinedFullResults(data);
  setupEvidenceFilters(allResults);

  const filtered = evidenceFilter === 'all' ? allResults : allResults.filter(r => r.verdict === evidenceFilter);

  if (filtered.length === 0) {
    container.innerHTML = '<div style="color:var(--text-4)">No controls match this filter.</div>';
    return;
  }

  container.innerHTML = filtered.map(r => `
    <div class="control-card z-depth-card">
      <div class="ctrl-top">
        <div class="ctrl-id">${escapeHtml(r.control_id)}</div>
        <div class="ctrl-title">${escapeHtml(r.control_name)} <span style="color:var(--text-4);font-weight:400">(${escapeHtml(r._framework || r.framework)})</span></div>
        <div class="verdict-badge ${verdictBadgeClass(r.verdict)}">${escapeHtml(r.verdict)}</div>
      </div>
      ${r.quoted_evidence ? `<div class="ctrl-quote">"${escapeHtml(r.quoted_evidence)}"</div>` : ''}
      <div class="ctrl-reason">${escapeHtml(r.reasoning)} <span style="color:var(--text-4)">· confidence ${Math.round((r.confidence || 0) * 100)}%</span></div>
    </div>
  `).join('');
}

function renderGapsTab(data) {
  const container = $('tab-gaps');
  if (!container) return;

  if (data.top_gaps) {
    // Demo/legacy shape fallback
    container.innerHTML = data.top_gaps.map(g => `
      <div class="control-card z-depth-card" style="border-left:4px solid var(--danger)">
        <div class="ctrl-top">
          <div class="ctrl-title" style="color:var(--danger)">${escapeHtml(g.title)}</div>
          <div class="verdict-badge verdict-missing">${escapeHtml(g.impact)} Impact</div>
        </div>
        <div class="ctrl-reason">${escapeHtml(g.recommendation)}</div>
      </div>
    `).join('');
    return;
  }

  const gaps = combinedTopGaps(data);
  if (gaps.length === 0) {
    container.innerHTML = '<div style="color:var(--text-4)">No missing controls — nothing to flag.</div>';
    return;
  }

  container.innerHTML = gaps.map(g => `
    <div class="control-card z-depth-card" style="border-left:4px solid var(--danger)">
      <div class="ctrl-top">
        <div class="ctrl-id">${escapeHtml(g.control_id)}</div>
        <div class="ctrl-title" style="color:var(--danger)">${escapeHtml(g.control_name)}</div>
        <div class="verdict-badge verdict-missing">${escapeHtml(FRAMEWORK_LABELS[g._framework] || g._framework)}</div>
      </div>
      <div class="ctrl-reason">${escapeHtml(g.reasoning)}</div>
    </div>
  `).join('');
}

function renderDpdpTab(data) {
  const container = $('tab-dpdp');
  if (!container) return;

  const gap = data.dpdp_gap_analysis;
  if (!gap) {
    container.innerHTML = '<div style="color:var(--text-4)">Select the DPDP Act framework before analyzing to see this breakdown.</div>';
    return;
  }

  const header = `
    <div class="control-card z-depth-card" style="margin-bottom:16px">
      <div class="ctrl-top">
        <div class="ctrl-title">DPDP-specific requirements (no ISO 27001 equivalent)</div>
      </div>
      <div class="ctrl-reason">${gap.covered_by_this_document} of ${gap.dpdp_specific_requirements_total} covered by this document. These are obligations an ISO-27001-only program would miss.</div>
    </div>
  `;

  if (!gap.gaps_not_covered_by_iso_alone || gap.gaps_not_covered_by_iso_alone.length === 0) {
    container.innerHTML = header + '<div style="color:var(--text-4)">No DPDP-specific gaps found — nice.</div>';
    return;
  }

  container.innerHTML = header + gap.gaps_not_covered_by_iso_alone.map(g => `
    <div class="control-card z-depth-card">
      <div class="ctrl-top">
        <div class="ctrl-id">${escapeHtml(g.control_id)}</div>
        <div class="ctrl-title">${escapeHtml(g.control_name)}</div>
        <div class="verdict-badge ${verdictBadgeClass(g.verdict)}">${escapeHtml(g.verdict)}</div>
      </div>
      <div class="ctrl-reason">${escapeHtml(g.reasoning)}</div>
    </div>
  `).join('');
}

function renderReviewTab(data) {
  const container = $('tab-review');
  if (!container) return;

  const flagged = combinedReviewFlags(data);
  if (flagged.length === 0) {
    container.innerHTML = '<div style="color:var(--text-4)">No low-confidence verdicts — nothing flagged for review.</div>';
    return;
  }

  container.innerHTML = flagged.map(r => `
    <div class="control-card z-depth-card">
      <div class="ctrl-top">
        <div class="ctrl-id">${escapeHtml(r.control_id)}</div>
        <div class="ctrl-title">${escapeHtml(r.control_name)}</div>
        <div class="verdict-badge ${verdictBadgeClass(r.verdict)}">Review Needed</div>
      </div>
      <div class="ctrl-reason">${escapeHtml(r.reasoning)} <span style="color:var(--text-4)">· confidence ${Math.round((r.confidence || 0) * 100)}%</span></div>
    </div>
  `).join('');
}

function setupResultsTabs() {
  const tabs = document.querySelectorAll('.tab-nav .tab-btn');
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const activeTab = document.querySelector('.tab-nav .tab-btn.active');
      const oldTabId = activeTab ? activeTab.dataset.tab : null;
      const newTabId = tab.dataset.tab;

      tabs.forEach(t => t.classList.remove('active'));
      tab.classList.add('active');

      if (window.switchTab3D && oldTabId && newTabId) {
        window.switchTab3D(oldTabId, newTabId);
      } else {
        document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
        const pane = $(`tab-${newTabId}`);
        if (pane) pane.classList.add('active');
      }
    });
  });
}

function setupExportButton() {
  const btn = $('export-btn');
  if (!btn) return;
  btn.addEventListener('click', () => {
    const data = currentAnalysisResult || getDefaultDemoAnalysisResult();
    const str = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(data, null, 2));
    const a = document.createElement('a');
    a.setAttribute("href", str);
    a.setAttribute("download", `compliance_report_${Date.now()}.json`);
    document.body.appendChild(a);
    a.click();
    a.remove();
    toast('Compliance JSON report exported!', 'success');
  });
}

function setupClearHistoryButton() {
  const btn = $('clear-history-btn');
  if (!btn) return;
  btn.addEventListener('click', async () => {
    if (!confirm('Delete all stored analysis history? This cannot be undone.')) return;
    try {
      const token = window.AuthManager.getToken();
      const res = await fetch(`${API}/history`, {
        method: 'DELETE',
        headers: token ? { 'Authorization': `Bearer ${token}` } : {}
      });
      if (!res.ok) throw new Error('Failed to clear history');
      const result = await res.json();
      toast(`Deleted ${result.deleted_count} history record(s).`, 'success');
      loadHistory();
    } catch (err) {
      toast(err.message, 'error');
    }
  });
}

async function loadHistory() {
  const grid = $('history-grid');
  if (!grid) return;
  grid.innerHTML = '<div style="color:var(--text-3)">Loading analysis history...</div>';

  try {
    const token = window.AuthManager.getToken();
    const res = await fetch(`${API}/history`, {
      headers: token ? { 'Authorization': `Bearer ${token}` } : {}
    });

    if (!res.ok) throw new Error('Failed to load history');
    const data = await res.json();
    const items = data.runs || [];

    if (items.length === 0) {
      grid.innerHTML = '<div style="color:var(--text-4)">No past analysis sessions found.</div>';
      return;
    }

    grid.innerHTML = items.map(item => `
      <div class="history-card z-depth-card" onclick="inspectHistoryItem(${item.id})">
        <div class="hcard-top">
          <div class="hcard-filename">${escapeHtml(item.filename || 'Security Policy')}</div>
          <div class="hcard-score" style="color:var(--gold)">${item.iso_compliance_score != null ? Math.round(item.iso_compliance_score) + '%' : '—'}</div>
        </div>
        <div class="hcard-date">${fmtDate(item.created_at)} · ${escapeHtml(item.llm_provider || '')}</div>
      </div>
    `).join('');

    if (window.attachTiltEffect) window.attachTiltEffect();

  } catch (err) {
    grid.innerHTML = '<div style="color:var(--text-4)">No history records found.</div>';
  }
}

async function inspectHistoryItem(id) {
  toast(`Opening past compliance report #${id}...`, 'info');
  try {
    const token = window.AuthManager.getToken();
    const res = await fetch(`${API}/history/${id}`, {
      headers: token ? { 'Authorization': `Bearer ${token}` } : {}
    });
    if (!res.ok) throw new Error('That report could not be found.');
    const run = await res.json();

    currentAnalysisResult = run.report_json;
    currentAnalysisFilename = run.filename;
    renderResults(run.report_json, run.filename);

    if (window.showRoom) window.showRoom('results');
    else showView('results');
  } catch (err) {
    toast(err.message, 'error');
  }
}

function getDefaultDemoAnalysisResult() {
  return {
    filename: "Enterprise_Cybersecurity_Policy_2026.pdf",
    iso27001_score: 86,
    dpdp_score: 78,
    iso_met_count: 19,
    iso_total_count: 22,
    dpdp_met_count: 13,
    dpdp_total_count: 16,
    total_controls: 38,
    themes: [
      { title: "A.5 Organizational Controls", score: 92, met: 9, total: 10 },
      { title: "A.8 Technological Controls", score: 85, met: 8, total: 9 },
      { title: "A.7 Human Resource Security", score: 78, met: 4, total: 5 }
    ],
    controls: [
      { id: "A.5.15", title: "Access Control Policy", status: "Met", quote: "Access rights are granted strictly based on least-privilege role matrix.", reason: "Explicit role-based access matrix policy verified in section 4.2." },
      { id: "A.8.7", title: "Protection Against Malware", status: "Partially Met", quote: "Endpoint antivirus software must be installed on corporate laptops.", reason: "Automated EDR real-time updates and centralized logging not explicitly mandated." },
      { id: "A.8.12", title: "Data Leakage Prevention", status: "Missing", quote: "", reason: "No DLP controls or network egress monitoring policy documented." }
    ],
    top_gaps: [
      { title: "Missing Data Loss Prevention (DLP)", impact: "High", recommendation: "Implement automated DLP monitoring on all outbound endpoints and email gateways." }
    ]
  };
}

window.initDashboardPage = initDashboardPage;
window.inspectHistoryItem = inspectHistoryItem;
window.removeSelectedFile = removeSelectedFile;
