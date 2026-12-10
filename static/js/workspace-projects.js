/* workspace-projects.js — Light/Dark Theme, Free User Auth & Unified Project Save/Restore */
(function () {
  'use strict';

  const themeBtn = document.getElementById('theme-toggle-btn');
  const projSelect = document.getElementById('ws-project-select');
  const projNameInp = document.getElementById('ws-project-name');
  const saveBtn = document.getElementById('ws-save-btn');
  const newBtn = document.getElementById('ws-new-btn');
  const delBtn = document.getElementById('ws-del-btn');
  const statusEl = document.getElementById('ws-status');

  const authBtn = document.getElementById('auth-open-btn');
  const authDialog = document.getElementById('auth-dialog');
  const authForm = document.getElementById('auth-form');
  const authMsg = document.getElementById('auth-msg');
  const logoutBtn = document.getElementById('auth-logout-btn');

  let activeProjectId = null;
  window.__activeProjectId = null;

  async function safeJson(res) {
    const raw = await res.text();
    try { return JSON.parse(raw); }
    catch (_) { throw new Error(`HTTP ${res.status}: non-JSON response`); }
  }

  // ── 1. Light / Dark Theme Toggle (respects OS prefers-color-scheme) ──────
  function applyTheme(theme, persist = false) {
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme;
    if (persist) {
      try { localStorage.setItem('constructai_theme', theme); } catch (_) {}
    }
    if (themeBtn) {
      themeBtn.textContent = theme === 'dark' ? '☀️ Light' : '🌙 Dark';
    }
    window.dispatchEvent(new CustomEvent('buildx:theme-changed', { detail: { theme } }));
  }

  let storedTheme = null;
  try { storedTheme = localStorage.getItem('constructai_theme'); } catch (_) {}
  const darkMql = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  applyTheme(storedTheme || (darkMql?.matches ? 'dark' : 'light'), false);

  darkMql?.addEventListener?.('change', (e) => {
    try {
      if (!localStorage.getItem('constructai_theme')) {
        applyTheme(e.matches ? 'dark' : 'light', false);
      }
    } catch (_) {}
  });

  themeBtn?.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme') || 'light';
    applyTheme(cur === 'dark' ? 'light' : 'dark', true);
  });

  // ── 2. Project Save / Restore ─────────────────────────────────────────────
  function setStatus(txt, isErr = false) {
    if (!statusEl) return;
    statusEl.textContent = txt;
    statusEl.style.color = isErr ? '#dc2626' : 'var(--green)';
    if (txt) setTimeout(() => { if (statusEl.textContent === txt) statusEl.textContent = ''; }, 4000);
  }

  function applyLoadedProject(p, selectedVal) {
    if (!p) return;
    if (projNameInp) projNameInp.value = p.name || 'Untitled Project';
    const regEl = document.getElementById('region');
    if (regEl && p.region) regEl.value = p.region;
    const specEl = document.getElementById('spec');
    if (specEl && p.spec) specEl.value = p.spec;
    if (p.drawing?.entities && window.loadCADEntities) {
      window.loadCADEntities(p.drawing.entities, p.name);
    }
    if (p.modeling && window.loadModelingState) {
      window.loadModelingState(p.modeling);
    }
    if (p.structural && window.loadStructuralState) {
      window.loadStructuralState(p.structural);
    }
    if (p.planning && window.loadPlanningState) {
      window.loadPlanningState(p.planning);
    }
    if (p.site && window.loadSiteOpsState) {
      window.loadSiteOpsState(p.site);
    }
    if (p.survey && window.loadSurveyState) {
      window.loadSurveyState(p.survey);
    }
    if (selectedVal && projSelect) projSelect.value = selectedVal;
    setStatus(`Loaded "${p.name || 'Project'}"`);
  }

  window.__applyWorkspaceProjectData = (p, selectedVal) => {
    if (selectedVal && String(selectedVal).startsWith('cloud:')) {
      activeCloudProjectId = String(selectedVal).slice(6);
    }
    applyLoadedProject(p, selectedVal);
  };

  let activeCloudProjectId = null;

  async function refreshProjectList(selectId = null) {
    if (!projSelect) return;
    try {
      const res = await fetch('/api/projects');
      const data = await safeJson(res);
      if (data.status !== 'success') return;
      const list = data.projects || [];
      projSelect.innerHTML = '<option value="">— Unsaved Workspace —</option>';
      list.forEach((p) => {
        const opt = document.createElement('option');
        opt.value = String(p.id);
        opt.textContent = `${p.name} (${p.region})`;
        projSelect.appendChild(opt);
      });
      const cloudList = window.buildxCloud?.getState?.().projects || [];
      cloudList.forEach((cp) => {
        const opt = document.createElement('option');
        opt.value = `cloud:${cp.id}`;
        opt.textContent = `☁️ ${cp.name} (${cp.region})`;
        projSelect.appendChild(opt);
      });
      if (selectId) {
        projSelect.value = String(selectId);
      } else if (activeCloudProjectId) {
        projSelect.value = `cloud:${activeCloudProjectId}`;
      } else if (activeProjectId) {
        projSelect.value = String(activeProjectId);
      }
    } catch (e) {
      console.warn('Project list error', e);
    }
  }

  window.addEventListener('buildx:cloud-updated', () => {
    refreshProjectList();
  });

  saveBtn?.addEventListener('click', async () => {
    const name = (projNameInp?.value || '').trim() || 'Untitled Civil Project';
    const payload = {
      id: activeProjectId,
      name,
      region: document.getElementById('region')?.value || 'bangalore',
      spec: document.getElementById('spec')?.value || 'standard',
      drawing: window.getCADContext ? window.getCADContext() : {},
      modeling: window.getModelingState ? window.getModelingState() : {},
      structural: window.getStructuralState ? window.getStructuralState() : {},
      planning: window.getPlanningSchedule ? window.getPlanningSchedule() : {},
      estimation: window.__lastQuickEstimate || {},
      site: window.getSiteOpsState ? window.getSiteOpsState() : {},
      survey: window.getSurveyState ? window.getSurveyState() : {},
    };
    try {
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Save failed');
      activeProjectId = data.project.id;
      window.__activeProjectId = activeProjectId;
      if (projNameInp) projNameInp.value = data.project.name;

      let cloudSaved = null;
      if (window.buildxCloud?.saveCloudProject) {
        cloudSaved = await window.buildxCloud.saveCloudProject(payload, activeCloudProjectId);
        if (cloudSaved?.id) activeCloudProjectId = cloudSaved.id;
      }

      await refreshProjectList(cloudSaved ? `cloud:${cloudSaved.id}` : activeProjectId);
      setStatus(cloudSaved ? `Saved "${data.project.name}" (Local + Cloud)` : `Saved "${data.project.name}"`);
    } catch (err) {
      setStatus(err.message, true);
    }
  });

  projSelect?.addEventListener('change', async () => {
    const id = projSelect.value;
    if (!id) {
      activeProjectId = null;
      activeCloudProjectId = null;
      window.__activeProjectId = null;
      if (window.refreshSiteRecords) window.refreshSiteRecords();
      return;
    }
    try {
      if (id.startsWith('cloud:')) {
        const cid = id.slice(6);
        const cloudProj = await window.buildxCloud?.loadCloudProject?.(cid);
        if (!cloudProj) throw new Error('Cloud project not found');
        activeCloudProjectId = cid;
        activeProjectId = null;
        window.__activeProjectId = null;
        applyLoadedProject(cloudProj, id);
        return;
      }
      const res = await fetch(`/api/projects/${id}`);
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Load failed');
      const p = data.project;
      activeProjectId = p.id;
      activeCloudProjectId = null;
      window.__activeProjectId = activeProjectId;
      applyLoadedProject(p, String(p.id));
    } catch (err) {
      setStatus(err.message, true);
    }
  });

  newBtn?.addEventListener('click', () => {
    activeProjectId = null;
    activeCloudProjectId = null;
    window.__activeProjectId = null;
    if (projSelect) projSelect.value = '';
    if (projNameInp) {
      projNameInp.value = 'New Civil Project';
      projNameInp.focus();
    }
    if (window.refreshSiteRecords) window.refreshSiteRecords();
    setStatus('Started fresh workspace');
  });

  delBtn?.addEventListener('click', async () => {
    if (!activeProjectId && !activeCloudProjectId) return;
    if (!window.confirm('Delete this saved project?')) return;
    try {
      if (activeCloudProjectId && projSelect?.value?.startsWith('cloud:')) {
        await window.buildxCloud?.deleteCloudProject?.(activeCloudProjectId);
        activeCloudProjectId = null;
      } else if (activeProjectId) {
        const res = await fetch(`/api/projects/${activeProjectId}`, { method: 'DELETE' });
        const data = await safeJson(res);
        if (data.status !== 'success') throw new Error(data.error || 'Delete failed');
        activeProjectId = null;
      }
      window.__activeProjectId = activeProjectId;
      if (projNameInp) projNameInp.value = 'Untitled Civil Project';
      await refreshProjectList();
      if (window.refreshSiteRecords) window.refreshSiteRecords();
      setStatus('Project deleted');
    } catch (err) {
      setStatus(err.message, true);
    }
  });

  // ── 3. Free Optional User Auth ────────────────────────────────────────────
  async function syncAuthUI() {
    try {
      const res = await fetch('/api/auth/me');
      const data = await safeJson(res);
      const user = data.user;
      if (authBtn) {
        if (user) {
          authBtn.textContent = `👤 ${user.name}`;
        } else if (window.__fbCurrentUser) {
          authBtn.textContent = `👤 ${window.__fbCurrentUser.displayName}`;
        } else {
          authBtn.textContent = '👤 Free Sign In';
        }
      }
      if (logoutBtn) logoutBtn.hidden = !user;
    } catch (_) {}
  }

  window.addEventListener('buildx:firebase-auth', () => {
    syncAuthUI();
  });

  authBtn?.addEventListener('click', () => {
    if (authMsg) authMsg.textContent = '';
    authDialog?.showModal();
  });

  document.querySelectorAll('[data-auth-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const mode = btn.dataset.authMode;
      const modeInput = document.getElementById('auth-mode');
      const nameWrap = document.getElementById('auth-name-wrap');
      if (modeInput) modeInput.value = mode;
      if (nameWrap) nameWrap.hidden = mode !== 'register';
      document.querySelectorAll('[data-auth-mode]').forEach((b) => b.classList.toggle('active', b === btn));
    });
  });

  authForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const mode = document.getElementById('auth-mode')?.value || 'login';
    const endpoint = mode === 'register' ? '/api/auth/register' : '/api/auth/login';
    const payload = {
      email: document.getElementById('auth-email')?.value || '',
      password: document.getElementById('auth-password')?.value || '',
      name: document.getElementById('auth-name')?.value || '',
    };
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Authentication failed');
      authDialog?.close();
      await syncAuthUI();
      await refreshProjectList();
      setStatus(`Signed in as ${data.user.name}`);
    } catch (err) {
      if (authMsg) authMsg.textContent = err.message;
    }
  });

  logoutBtn?.addEventListener('click', async () => {
    await fetch('/api/auth/logout', { method: 'POST' });
    authDialog?.close();
    activeProjectId = null;
    await syncAuthUI();
    await refreshProjectList();
    setStatus('Signed out (Guest mode active)');
  });

  syncAuthUI();
  refreshProjectList();
})();
