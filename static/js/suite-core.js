/* suite-core.js — Tab management, toolbars, dialogs, and Estimation Hub tools */
(function () {
  'use strict';

  // ── 1. Primary Workspace Tabs (roving tabindex + direct click delegation) ──
  const tablist = document.getElementById('suite-tablist');
  const tabs = Array.from(tablist.querySelectorAll('.suite-tab'));
  const panels = new Map();
  const panelList = [];
  tabs.forEach((tab) => {
    const panel = document.querySelector(`[role="tabpanel"][aria-labelledby="${tab.id}"]`);
    if (panel) {
      panels.set(tab.id, panel);
      panelList.push({ tab, panel });
    }
  });

  const SUBVIEW_SELECTOR = '.subview, [data-bim-panel], [id^="site-sub-"], [id^="surv-sub-"], [id^="spec-sub-"], [id^="ind-sub-"]';
  const LAYOUT_STORAGE_KEY = 'constructai_layout_mode_v2';
  const tabsBar = document.querySelector('.suite-tabs-bar');
  const layoutModeBtn = document.getElementById('layout-mode-btn');
  const floatNav = document.getElementById('scroll-float-nav');
  const scrollDeptPill = document.getElementById('scroll-dept-pill');
  let layoutMode = 'tabs';
  let activeTabId = tabs[0]?.id || 'tab-estimation';
  let scrollRafPending = false;
  const wokenScrollPanels = new Set();

  const DEPT_LABELS = {
    'tab-estimation': '01 · Estimation',
    'tab-drawing': '02 · 2D CAD',
    'tab-modeling': '03 · 3D BIM',
    'tab-planning': '04 · Planning',
    'tab-structural': '05 · Structural',
    'tab-site': '06 · Site Ops',
    'tab-survey': '07 · Surveying',
    'tab-specialized': '08 · Specialized',
    'tab-indian-codes': '09 · Indian Codes',
    'tab-ai': '10 · AI Copilot',
    'tab-about': '11 · About & Cloud',
  };

  function syncDeptThemeAccent(targetTab, triggerMotion = false) {
    const panel = panels.get(targetTab.id);
    panelList.forEach(({ panel: p }) => {
      const isCurrent = p === panel;
      p.classList.toggle('dept-active', isCurrent);
      if (!isCurrent) p.classList.remove('dept-just-entered');
    });
    if (panel) {
      const accent = getComputedStyle(panel).getPropertyValue('--dept-accent').trim();
      if (accent) {
        document.documentElement.style.setProperty('--active-dept-accent', accent);
      }
      if (triggerMotion && layoutMode === 'scroll') {
        panel.classList.remove('dept-just-entered');
        void panel.offsetWidth;
        panel.classList.add('dept-just-entered');
      }
    }
    if (scrollDeptPill) {
      scrollDeptPill.textContent = DEPT_LABELS[targetTab.id] || targetTab.textContent.trim();
    }
  }

  function setTabIndicators(targetTab, { scrollTabStrip = false, triggerMotion = false } = {}) {
    activeTabId = targetTab.id;
    tabs.forEach((tab) => {
      const active = tab === targetTab;
      tab.setAttribute('aria-selected', String(active));
      tab.classList.toggle('active', active);
      tab.tabIndex = active ? 0 : -1;
    });
    document.querySelectorAll('[data-mobile-tab]').forEach((btn) => {
      const isMatch = btn.dataset.mobileTab === targetTab.id;
      btn.classList.toggle('active', isMatch);
      btn.setAttribute('aria-current', isMatch ? 'page' : 'false');
    });
    syncDeptThemeAccent(targetTab, triggerMotion);
    if (scrollTabStrip && typeof targetTab.scrollIntoView === 'function') {
      try { targetTab.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (_) {}
    }
  }

  function wakeCanvasForPanel(tabId) {
    const fire = () => window.dispatchEvent(new CustomEvent('suite:tabchange', { detail: { tabId } }));
    requestAnimationFrame(() => {
      fire();
      setTimeout(fire, 50);
    });
  }

  function resolveSubTarget(btn) {
    if (btn.dataset.estSub) return document.querySelector(`[data-est-view="${btn.dataset.estSub}"]`);
    if (btn.dataset.bimSub) return document.querySelector(`[data-bim-panel="${btn.dataset.bimSub}"]`);
    if (btn.dataset.strSub) return document.querySelector(`[data-str-view="${btn.dataset.strSub}"]`);
    if (btn.dataset.siteSub) return document.getElementById(`site-sub-${btn.dataset.siteSub}`);
    if (btn.dataset.survSub) return document.getElementById(`surv-sub-${btn.dataset.survSub}`);
    if (btn.dataset.specSub) return document.getElementById(`spec-sub-${btn.dataset.specSub}`);
    if (btn.dataset.indSub) return document.getElementById(`ind-sub-${btn.dataset.indSub}`);
    return null;
  }

  function restoreSubviewHiddenStates() {
    document.querySelectorAll('[data-est-sub], [data-bim-sub], [data-str-sub], [data-site-sub], [data-surv-sub], [data-spec-sub], [data-ind-sub]').forEach((btn) => {
      const target = resolveSubTarget(btn);
      if (!target) return;
      const isActive = btn.classList.contains('active') || btn.getAttribute('aria-pressed') === 'true';
      target.hidden = !isActive;
    });
  }

  function updateFloatNavVisibility() {
    if (!floatNav) return;
    floatNav.hidden = !(layoutMode === 'scroll' && window.scrollY > 240);
  }

  function updateScrollspyFromViewport() {
    if (layoutMode !== 'scroll' || !panelList.length) return;
    const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    const pct = Math.max(0, Math.min(1, window.scrollY / maxScroll));
    document.documentElement.style.setProperty('--scroll-progress', pct.toFixed(4));

    const barBottom = tabsBar ? tabsBar.getBoundingClientRect().bottom : 56;
    const triggerY = Math.max(48, barBottom + 28);

    // Order visually top-to-bottom regardless of DOM ordering
    const ordered = panelList
      .map((item) => ({ ...item, top: item.panel.getBoundingClientRect().top }))
      .sort((a, b) => a.top - b.top);

    let current = ordered[0];
    for (const item of ordered) {
      if (item.top <= triggerY) {
        current = item;
      }
    }
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 24) {
      current = ordered[ordered.length - 1];
    }

    if (current) {
      if (!wokenScrollPanels.has(current.tab.id)) {
        wokenScrollPanels.add(current.tab.id);
        wakeCanvasForPanel(current.tab.id);
      }
      if (current.tab.id !== activeTabId) {
        setTabIndicators(current.tab, { scrollTabStrip: true, triggerMotion: true });
      }
    }
  }

  function handleViewportScroll() {
    updateFloatNavVisibility();
    if (layoutMode !== 'scroll' || scrollRafPending) return;
    scrollRafPending = true;
    requestAnimationFrame(() => {
      scrollRafPending = false;
      updateScrollspyFromViewport();
    });
  }

  function setLayoutMode(nextMode, { persist = true } = {}) {
    layoutMode = nextMode === 'tabs' ? 'tabs' : 'scroll';
    const isScroll = layoutMode === 'scroll';
    document.body.classList.toggle('vertical-scroll-mode', isScroll);
    if (layoutModeBtn) {
      layoutModeBtn.setAttribute('aria-pressed', String(isScroll));
      layoutModeBtn.classList.toggle('meta-chip-accent', isScroll);
      layoutModeBtn.textContent = isScroll ? 'Switch to single studio' : 'Show all studios';
    }
    if (persist) {
      try { localStorage.setItem(LAYOUT_STORAGE_KEY, layoutMode); } catch (_) {}
    }

    if (isScroll) {
      wokenScrollPanels.clear();
      panels.forEach((panel) => {
        panel.hidden = false;
        panel.removeAttribute('hidden');
        panel.tabIndex = 0;
      });
      document.querySelectorAll(SUBVIEW_SELECTOR).forEach((el) => {
        el.hidden = false;
        el.removeAttribute('hidden');
      });
      panelList.forEach(({ tab }, i) => setTimeout(() => wakeCanvasForPanel(tab.id), i * 35));
      requestAnimationFrame(updateScrollspyFromViewport);
    } else {
      restoreSubviewHiddenStates();
      selectSuiteTab(activeTabId, { updateHash: false });
    }
    updateFloatNavVisibility();
  }

  function selectSuiteTab(tabId, { focusTab = false, updateHash = true } = {}) {
    const targetTab = tabs.find((t) => t.id === tabId) || tabs[0];
    if (updateHash) document.body.classList.remove('directory-open');
    setTabIndicators(targetTab);

    if (layoutMode === 'scroll') {
      const panel = panels.get(targetTab.id);
      if (panel) {
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
        wakeCanvasForPanel(targetTab.id);
      }
    } else {
      tabs.forEach((tab) => {
        const active = tab === targetTab;
        const panel = panels.get(tab.id);
        if (panel) {
          if (active) {
            panel.hidden = false;
            panel.removeAttribute('hidden');
            panel.tabIndex = 0;
          } else {
            panel.hidden = true;
            panel.setAttribute('hidden', '');
            panel.removeAttribute('tabindex');
          }
        }
      });
      wakeCanvasForPanel(targetTab.id);
    }

    if (typeof targetTab.scrollIntoView === 'function') {
      try { targetTab.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (_) {}
    }
    if (focusTab) targetTab.focus();
    if (updateHash && layoutMode === 'tabs') {
      panels.get(targetTab.id)?.scrollIntoView({ block: 'start' });
    }
    if (updateHash && targetTab.dataset.hash) {
      try { history.replaceState(null, '', '#' + targetTab.dataset.hash); } catch (_) {}
    }
  }

  window.selectSuiteTab = selectSuiteTab;
  window.setSuiteLayoutMode = setLayoutMode;

  layoutModeBtn?.addEventListener('click', () => {
    setLayoutMode(layoutMode === 'scroll' ? 'tabs' : 'scroll');
    selectSuiteTab(activeTabId);
  });

  document.getElementById('scroll-top-btn')?.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  document.getElementById('scroll-exit-tabs-btn')?.addEventListener('click', () => {
    setLayoutMode('tabs');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  window.addEventListener('scroll', handleViewportScroll, { passive: true });
  window.addEventListener('resize', handleViewportScroll, { passive: true });
  window.addEventListener('DOMContentLoaded', () => {
    if (layoutMode === 'scroll') {
      panelList.forEach(({ tab }, i) => setTimeout(() => wakeCanvasForPanel(tab.id), i * 35));
      updateScrollspyFromViewport();
    }
  });
  window.addEventListener('buildx:theme-changed', () => {
    const cur = tabs.find((t) => t.id === activeTabId);
    if (cur) syncDeptThemeAccent(cur, false);
  });

  document.addEventListener('click', (e) => {
    const subBtn = e.target.closest('[data-est-sub], [data-bim-sub], [data-str-sub], [data-site-sub], [data-surv-sub], [data-spec-sub], [data-ind-sub]');
    if (subBtn && layoutMode === 'scroll') {
      const target = resolveSubTarget(subBtn);
      requestAnimationFrame(() => {
        if (layoutMode !== 'scroll') return;
        document.querySelectorAll(SUBVIEW_SELECTOR).forEach((el) => {
          el.hidden = false;
          el.removeAttribute('hidden');
        });
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      return;
    }

    const mobBtn = e.target.closest('[data-mobile-tab]');
    if (!mobBtn) return;
    const tid = mobBtn.dataset.mobileTab;
    if (tid) {
      selectSuiteTab(tid);
      if (layoutMode !== 'scroll') window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  });

  tablist.addEventListener('click', (e) => {
    const btn = e.target.closest('.suite-tab');
    if (btn && tablist.contains(btn)) {
      selectSuiteTab(btn.id);
    }
  });

  tabs.forEach((t, i) => { t.tabIndex = i === 0 ? 0 : -1; });
  tablist.addEventListener('keydown', (e) => {
    const idx = tabs.indexOf(document.activeElement);
    if (idx === -1) return;
    let nextIdx = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = tabs.length - 1;
    if (nextIdx !== null) {
      e.preventDefault();
      selectSuiteTab(tabs[nextIdx].id, { focusTab: true });
    }
  });

  // Load initial tab from URL hash or server initialTab data attribute
  const hash = (location.hash || '').replace('#', '').toLowerCase();
  const initialHash = (document.body.dataset.initialTab || '').toLowerCase();
  const hashMatch = tabs.find((t) => t.dataset.hash === (hash || initialHash));
  if (hashMatch) {
    selectSuiteTab(hashMatch.id, { updateHash: false });
  } else {
    selectSuiteTab(tabs[0].id, { updateHash: false });
  }

  let savedLayoutMode = 'tabs';
  try { savedLayoutMode = localStorage.getItem(LAYOUT_STORAGE_KEY) || 'tabs'; } catch (_) {}
  setLayoutMode(savedLayoutMode, { persist: false });
  if (savedLayoutMode === 'scroll' && hashMatch && hashMatch !== tabs[0]) {
    const scrollTarget = panels.get(hashMatch.id);
    if (scrollTarget) {
      setTimeout(() => {
        scrollTarget.scrollIntoView({ behavior: 'auto', block: 'start' });
        updateScrollspyFromViewport();
      }, 80);
    }
  }

  // ── 2. Accessible Toolbar Roving Tabindex Fallback ─────────────────────────
  document.querySelectorAll('[role="toolbar"]').forEach((bar) => {
    if ('focusGroup' in HTMLElement.prototype) return;
    const items = Array.from(bar.querySelectorAll('button:not([disabled])'));
    if (!items.length) return;
    items.forEach((b, i) => { b.tabIndex = i === 0 ? 0 : -1; });
    bar.addEventListener('focusin', (e) => {
      if (items.includes(e.target)) {
        items.forEach((b) => { b.tabIndex = b === e.target ? 0 : -1; });
      }
    });
    bar.addEventListener('keydown', (e) => {
      const idx = items.indexOf(document.activeElement);
      if (idx === -1) return;
      let next = null;
      if (e.key === 'ArrowRight') next = (idx + 1) % items.length;
      else if (e.key === 'ArrowLeft') next = (idx - 1 + items.length) % items.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = items.length - 1;
      if (next !== null) {
        e.preventDefault();
        items[next].focus();
      }
    });
  });

  // ── 3. Native <dialog> light-dismiss fallback ──────────────────────────────
  document.querySelectorAll('dialog.suite-dialog').forEach((dlg) => {
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      dlg.addEventListener('click', (event) => {
        if (event.target !== dlg) return;
        const rect = dlg.getBoundingClientRect();
        const inside = (
          rect.top <= event.clientY && event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX && event.clientX <= rect.left + rect.width
        );
        if (!inside) dlg.close();
      });
    }
  });

  window.openSuiteDialog = function (dialogId, iframeId, iframeUrl) {
    const dlg = document.getElementById(dialogId);
    if (!dlg) return;
    if (iframeId && iframeUrl) {
      const fr = document.getElementById(iframeId);
      if (fr && !fr.src) fr.src = iframeUrl;
    }
    dlg.showModal();
  };

  // ── 4. Estimation Sub-tool Switcher ────────────────────────────────────────
  const estSubBtns = Array.from(document.querySelectorAll('[data-est-sub]'));
  const estSubViews = Array.from(document.querySelectorAll('[data-est-view]'));
  estSubBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.estSub;
      estSubBtns.forEach((b) => {
        const active = b.dataset.estSub === target;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', String(active));
      });
      estSubViews.forEach((v) => {
        v.hidden = layoutMode !== 'scroll' && v.dataset.estView !== target;
      });
    });
  });

  // ── 5. DXF Upload Drag & Drop + Progress ──────────────────────────────────
  const dz = document.getElementById('drop-zone');
  const fi = document.getElementById('file-input');
  const fl = document.getElementById('file-label');
  const uf = document.getElementById('upload-form');

  if (dz && fi && fl) {
    fi.addEventListener('change', () => {
      if (fi.files[0]) {
        fl.textContent = '✅ ' + fi.files[0].name + ' (' + Math.round(fi.files[0].size / 1024) + ' KB)';
        fl.style.display = 'block';
      }
    });
    dz.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('drag'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('drag'));
    dz.addEventListener('drop', (e) => {
      e.preventDefault();
      dz.classList.remove('drag');
      if (e.dataTransfer.files[0]) {
        fi.files = e.dataTransfer.files;
        fl.textContent = '✅ ' + e.dataTransfer.files[0].name;
        fl.style.display = 'block';
      }
    });
  }

  if (uf) {
    let progTimer = null;
    const resetUploadUi = () => {
      if (progTimer) { clearInterval(progTimer); progTimer = null; }
      const pb = document.getElementById('progress-bar');
      const sb = document.getElementById('submit-btn');
      const pf = document.getElementById('progress-fill');
      if (pb) pb.style.display = 'none';
      if (pf) pf.style.width = '0%';
      if (sb) { sb.disabled = false; sb.textContent = '🚀 Open in DXF Viewer & Estimate'; }
    };
    window.addEventListener('pageshow', resetUploadUi);

    uf.addEventListener('submit', (e) => {
      if (!fi || !fi.files || !fi.files.length) {
        e.preventDefault();
        if (fl) {
          fl.textContent = '⚠️ Please choose a .DXF file first (or create one in the Drawing tab).';
          fl.style.display = 'block';
        }
        if (dz) {
          dz.classList.add('drag');
          setTimeout(() => dz.classList.remove('drag'), 1200);
        }
        return;
      }
      const pb = document.getElementById('progress-bar');
      const sb = document.getElementById('submit-btn');
      const pf = document.getElementById('progress-fill');
      if (pb) pb.style.display = 'block';
      if (sb) { sb.disabled = true; sb.textContent = '⏳ Processing…'; }
      let w = 0;
      if (progTimer) clearInterval(progTimer);
      progTimer = setInterval(() => {
        w = Math.min(w + Math.random() * 12, 90);
        if (pf) pf.style.width = w + '%';
      }, 400);
      const upFile = fi.files[0];
      if (upFile && window.buildxCloud?.recordUpload) {
        window.buildxCloud.recordUpload({
          module: 'estimation',
          fileName: upFile.name,
          fileType: 'application/dxf',
          sizeBytes: upFile.size || 0,
          summary: `Full DXF BOQ & Cost Estimation upload (${Math.round((upFile.size || 0) / 1024)} KB)`,
        });
      }
    });
  }

  // ── 6. Inline Quick Estimate (calls /api/quick-estimate) ──────────────────
  const qeForm = document.getElementById('inline-qe-form');
  if (qeForm) {
    qeForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const out = document.getElementById('inline-qe-result');
      out.innerHTML = '<div class="alert alert-info">Calculating IS-456 + ML estimate…</div>';
      const payload = {
        area_sqft: Number(document.getElementById('qe-area').value || 1500),
        floors: Number(document.getElementById('qe-floors').value || 2),
        plan_type: document.getElementById('qe-type').value,
        region: document.getElementById('qe-region').value,
        spec: document.getElementById('qe-spec').value,
        include_gst: document.getElementById('qe-gst').checked,
      };
      try {
        const res = await fetch('/api/quick-estimate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (data.status !== 'success') throw new Error(data.error || 'Estimate failed');
        const est = data.estimate;
        window.__lastQuickEstimate = est;
        const fmtINR = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
        const carbonKg = Number(est.carbon_footprint?.total_kg_co2e || 0);
        const treesEq = est.carbon_footprint?.trees_equivalent || 0;
        const includeGst = payload.include_gst;
        const boqHtml = (est.boq_rows || []).slice(0, 12).map((r) => `
          <tr>
            <td>${r.sl}</td>
            <td>${r.description}</td>
            <td>${r.quantity} ${r.unit}</td>
            <td>${fmtINR(r.rate)}</td>
            <td><strong>${fmtINR(r.amount)}</strong></td>
          </tr>`).join('');
        out.innerHTML = `
          <div style="display:flex;justify-content:flex-end;margin-bottom:12px">
            <button type="button" class="btn btn-sm btn-primary" onclick="window.runModuleAIAnalysis('estimation', window.__lastQuickEstimate, 'AI Cost & Value Engineering Audit')">✨ AI Cost &amp; Value Audit</button>
          </div>
          <div class="kpi-grid">
            <div class="kpi-card green">
              <div class="kpi-label">Total Cost (${includeGst ? 'Incl. GST' : 'Excl. GST'})</div>
              <div class="kpi-val">${fmtINR(includeGst ? (est.total_with_gst || est.total_cost) : est.total_cost)}</div>
              <div class="kpi-sub">${fmtINR(est.cost_per_sqft)} / sqft · ${est.estimation_method || 'Rule + ML'}</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Material Cost</div>
              <div class="kpi-val">${fmtINR(est.material_total)}</div>
              <div class="kpi-sub">${est.builtup_area_sqft} sqft BUA</div>
            </div>
            <div class="kpi-card orange">
              <div class="kpi-label">Labour Cost</div>
              <div class="kpi-val">${fmtINR(est.labour_total)}</div>
              <div class="kpi-sub">CPWD DSR norms</div>
            </div>
            <div class="kpi-card purple">
              <div class="kpi-label">Embodied Carbon</div>
              <div class="kpi-val">${(carbonKg / 1000).toFixed(1)} t CO₂e</div>
              <div class="kpi-sub">${treesEq} trees eq.</div>
            </div>
          </div>
          <div class="table-wrapper" tabindex="0" role="region" aria-label="Quick Estimate BOQ">
            <table class="suite-table">
              <thead><tr><th>#</th><th>Item</th><th>Qty</th><th>Rate</th><th>Amount</th></tr></thead>
              <tbody>${boqHtml}</tbody>
            </table>
          </div>`;
        window.buildxCloud?.logHistory?.({
          module: 'estimation',
          action: 'Quick Estimate',
          title: `${payload.area_sqft} sqft · G+${payload.floors} (${payload.region})`,
          summary: `Total ${fmtINR(includeGst ? (est.total_with_gst || est.total_cost) : est.total_cost)} (${fmtINR(est.cost_per_sqft)}/sqft)`,
          metrics: { ...payload, total_cost: est.total_cost, total_with_gst: est.total_with_gst, carbon_kg: carbonKg },
        });
      } catch (err) {
        out.innerHTML = `<div class="alert" style="background:#fee2e2;border-inline-start:4px solid #dc2626">Error: ${err.message}</div>`;
      }
    });
  }

  // ── 7. Inline Carbon & Value Engineering Calculators ──────────────────────
  const carbonForm = document.getElementById('inline-carbon-form');
  if (carbonForm) {
    carbonForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const out = document.getElementById('inline-carbon-result');
      const payload = {
        cement_bags: Number(document.getElementById('cb-cement').value || 0),
        steel_kg: Number(document.getElementById('cb-steel').value || 0),
        aggregate_m3: Number(document.getElementById('cb-agg').value || 0),
        sand_m3: Number(document.getElementById('cb-sand').value || 0),
        bricks: Number(document.getElementById('cb-bricks').value || 0),
        tiles_sqft: Number(document.getElementById('cb-tiles').value || 0),
      };
      try {
        const res = await fetch('/api/carbon', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        const totalKg = Number(data.total_co2e_kg || 0);
        const trees = data.trees_equivalent || 0;
        const itemCount = Object.keys(data.breakdown || {}).length;
        out.innerHTML = `
          <div class="kpi-grid">
            <div class="kpi-card green"><div class="kpi-label">Total CO₂e</div><div class="kpi-val">${(totalKg / 1000).toFixed(2)} tonnes</div></div>
            <div class="kpi-card"><div class="kpi-label">Kg CO₂e</div><div class="kpi-val">${totalKg.toLocaleString()} kg</div></div>
            <div class="kpi-card orange"><div class="kpi-label">Trees to Offset</div><div class="kpi-val">${trees} trees</div></div>
            <div class="kpi-card purple"><div class="kpi-label">Materials Audited</div><div class="kpi-val">${itemCount} items</div></div>
          </div>`;
        window.buildxCloud?.logHistory?.({
          module: 'estimation',
          action: 'Carbon Audit',
          title: `Embodied Carbon (${(totalKg / 1000).toFixed(2)} t CO2e)`,
          summary: `${totalKg.toLocaleString()} kg CO2e · ${trees} offset trees`,
          metrics: payload,
        });
      } catch (err) {
        out.textContent = err.message;
      }
    });
  }

  const veBtn = document.getElementById('run-ve-btn');
  if (veBtn) {
    veBtn.addEventListener('click', async () => {
      const out = document.getElementById('inline-ve-result');
      const payload = {
        area_sqft: Number(document.getElementById('ve-area').value || 2000),
        spec: document.getElementById('ve-spec').value,
      };
      try {
        const res = await fetch('/api/value-engineering', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        const tips = data.tips || [];
        out.innerHTML = tips.map((t) => `
          <div style="padding:10px;border-block-end:1px solid #e2e8f0;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">
            <div><strong>${t.category || 'Optimization'}:</strong> ${t.tip || t.recommendation || ''}</div>
            <span class="status-pill status-pass">${t.savings_inr ? 'Save ₹' + Number(t.savings_inr).toLocaleString('en-IN') : 'Lifecycle Benefit'}</span>
          </div>`).join('') || '<div class="alert alert-info">No suggestions returned.</div>';
      } catch (err) {
        out.textContent = err.message;
      }
    });
  }

  // ── 8. Platform Integrations API info helper ──────────────────────────────
  const apiInfos = {
    revit: 'POST /api/export/revit-csv — Returns Revit-compatible quantities schedule as CSV. Use in Revit → Insert → Import CAD, or via Dynamo script.',
    'ms-project': 'POST /api/export/ms-project — Returns MS Project XML with construction phases. Also available with full CPM scheduling in the Planning tab!',
    carbon: 'POST /api/carbon — Body: {cement_bags, steel_kg, aggregate_m3, sand_m3, bricks, tiles_sqft}. Returns total CO₂e + ICE Database v3.0 breakdown.',
  };
  window.showApiInfo = function (key) {
    const box = document.getElementById('api-info-box');
    if (!box) return;
    box.textContent = apiInfos[key] || '';
    box.style.display = 'block';
  };
})();
