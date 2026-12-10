/* firebase-cloud.js — BUILDX Per-User Cloud Firestore Datastore (AI Chats, Uploads, History & Workspaces) */
import {
  collection,
  doc,
  getDoc,
  getDocs,
  addDoc,
  updateDoc,
  deleteDoc,
  query,
  orderBy,
  limit,
  writeBatch,
  serverTimestamp,
} from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-firestore.js';

const encoder = new TextEncoder();

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

function clampStr(val, maxChars, maxBytes = maxChars) {
  let s = String(val ?? '');
  if (s.length > maxChars) s = s.slice(0, maxChars);
  while (s.length > 0 && encoder.encode(s).length > maxBytes) {
    s = s.slice(0, Math.max(0, Math.floor(s.length * 0.9)));
  }
  return s;
}

function clampInt(val, minVal = 0, maxVal = 1000000) {
  const n = Math.round(Number(val) || 0);
  return Math.max(minVal, Math.min(maxVal, n));
}

function fmtBytes(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function fmtTime(ts) {
  try {
    if (ts?.toDate) return ts.toDate().toLocaleString([], { dateStyle: 'short', timeStyle: 'short' });
    if (typeof ts === 'string' && ts) return new Date(ts).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' });
  } catch (_) {}
  return 'Just now';
}

export function createCloudDatastore() {
  let db = null;
  let user = null;
  let activeTab = 'chats';
  let searchFilter = '';

  const state = {
    chats: [],
    uploads: [],
    history: [],
    projects: [],
  };

  const VALID_UPLOAD_MODULES = new Set(['ai', 'drawing', 'modeling', 'site', 'survey', 'estimation']);

  const dialog = document.getElementById('cloud-history-dialog');
  const syncPill = document.getElementById('ch-sync-pill');
  const authBanner = document.getElementById('ch-auth-banner');
  const listBody = document.getElementById('ch-list-body');
  const searchInput = document.getElementById('ch-search-input');
  const aiSyncPill = document.getElementById('ai-cloud-sync-pill');

  function isSignedIn() {
    return Boolean(db && user?.uid);
  }

  function updateStatusBadges() {
    const uid = user?.uid;
    if (syncPill) {
      syncPill.textContent = uid ? `Synced · ${user.displayName || user.email || user.phoneNumber || 'Member'}` : 'Signed Out';
    }
    if (authBanner) authBanner.hidden = Boolean(uid);
    if (aiSyncPill) {
      aiSyncPill.textContent = uid ? '☁️ Cloud Firestore Synced' : 'Guest Session (Sign in to save)';
      aiSyncPill.className = `status-pill ${uid ? 'status-pass' : 'status-info'}`;
    }
    const setKpi = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v); };
    setKpi('ch-kpi-chats', state.chats.length);
    setKpi('ch-kpi-uploads', state.uploads.length);
    setKpi('ch-kpi-history', state.history.length);
    setKpi('ch-kpi-projects', state.projects.length);
  }

  async function compressImageThumb(fileOrUrl, maxDim = 460, quality = 0.7) {
    if (!fileOrUrl) return '';
    try {
      let srcUrl = '';
      let revoke = false;
      if (typeof fileOrUrl === 'string') {
        if (fileOrUrl.startsWith('data:image/') && fileOrUrl.length <= 85000) return fileOrUrl;
        srcUrl = fileOrUrl;
      } else if (fileOrUrl instanceof Blob && fileOrUrl.type?.startsWith('image/')) {
        srcUrl = URL.createObjectURL(fileOrUrl);
        revoke = true;
      } else {
        return '';
      }

      const img = await new Promise((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = reject;
        el.src = srcUrl;
      });
      if (revoke) URL.revokeObjectURL(srcUrl);

      const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(img, 0, 0, w, h);

      let out = canvas.toDataURL('image/webp', quality);
      if (!out.startsWith('data:image/webp')) out = canvas.toDataURL('image/jpeg', quality);
      if (out.length > 85000) {
        const s2 = Math.min(1, 300 / Math.max(img.width || 1, img.height || 1));
        canvas.width = Math.max(1, Math.round(img.width * s2));
        canvas.height = Math.max(1, Math.round(img.height * s2));
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        out = canvas.toDataURL('image/jpeg', 0.55);
      }
      return out.length <= 88000 ? out : '';
    } catch (_) {
      return '';
    }
  }

  async function refreshAll() {
    if (!isSignedIn()) {
      state.chats = [];
      state.uploads = [];
      state.history = [];
      state.projects = [];
      updateStatusBadges();
      renderDialogList();
      window.dispatchEvent(new CustomEvent('buildx:cloud-updated', { detail: { state } }));
      return state;
    }

    const uid = user.uid;
    try {
      const [cSnap, uSnap, hSnap, pSnap] = await Promise.all([
        getDocs(query(collection(db, 'users', uid, 'chat_sessions'), orderBy('updatedAt', 'desc'), limit(40))),
        getDocs(query(collection(db, 'users', uid, 'uploads'), orderBy('createdAt', 'desc'), limit(50))),
        getDocs(query(collection(db, 'users', uid, 'history'), orderBy('createdAt', 'desc'), limit(60))),
        getDocs(query(collection(db, 'users', uid, 'projects'), orderBy('updatedAt', 'desc'), limit(40))),
      ]);
      state.chats = cSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
      state.uploads = uSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
      state.history = hSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
      state.projects = pSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
    } catch (err) {
      console.warn('Cloud Firestore refresh error:', err);
    }
    updateStatusBadges();
    renderDialogList();
    window.dispatchEvent(new CustomEvent('buildx:cloud-updated', { detail: { state } }));
    return state;
  }

  async function saveChatTurn({
    sessionId = null,
    title = '',
    contextModule = 'none',
    userText = '',
    modelText = '',
    model = '',
    keySlot = 0,
    attachmentName = '',
    thumbDataUrl = '',
    prevMessageCount = 0,
    prevHasAttachment = false,
  }) {
    if (!isSignedIn()) return null;
    const uid = user.uid;
    const cleanUser = clampStr(userText || '[Attachment]', 11800, 11800) || '[Attachment]';
    const cleanModel = clampStr(modelText || 'Done', 11800, 11800) || 'Done';
    const cleanCtx = clampStr(contextModule || 'none', 30, 30) || 'none';
    const cleanAtt = clampStr(attachmentName || '', 140, 140);
    const cleanThumb = clampStr(thumbDataUrl || '', 89000, 89000);
    const cleanTitle = clampStr((title || cleanUser).replace(/\s+/g, ' ').trim(), 120, 120) || 'BUILDX AI Chat';

    try {
      const batch = writeBatch(db);
      let sRef;
      let isNew = !sessionId;
      let curCount = clampInt(prevMessageCount, 0, 998);

      if (sessionId) {
        const existing = state.chats.find((c) => c.id === sessionId);
        if (existing) curCount = clampInt(existing.messageCount, 0, 998);
        sRef = doc(db, 'users', uid, 'chat_sessions', sessionId);
        batch.update(sRef, {
          lastPrompt: clampStr(cleanUser, 290, 290),
          lastReply: clampStr(cleanModel, 390, 390),
          messageCount: clampInt(curCount + 2, 0, 1000),
          hasAttachment: Boolean(prevHasAttachment || existing?.hasAttachment || cleanAtt),
          contextModule: cleanCtx,
          updatedAt: serverTimestamp(),
        });
      } else {
        sRef = doc(collection(db, 'users', uid, 'chat_sessions'));
        batch.set(sRef, {
          uid,
          title: cleanTitle,
          contextModule: cleanCtx,
          lastPrompt: clampStr(cleanUser, 290, 290),
          lastReply: clampStr(cleanModel, 390, 390),
          messageCount: 2,
          hasAttachment: Boolean(cleanAtt),
          createdAt: serverTimestamp(),
          updatedAt: serverTimestamp(),
        });
      }

      const uMsgRef = doc(collection(db, 'users', uid, 'chat_sessions', sRef.id, 'messages'));
      batch.set(uMsgRef, {
        uid,
        role: 'user',
        text: cleanUser,
        contextModule: cleanCtx,
        model: '',
        keySlot: 0,
        attachmentName: cleanAtt,
        thumbDataUrl: cleanThumb,
        createdAt: serverTimestamp(),
      });

      const mMsgRef = doc(collection(db, 'users', uid, 'chat_sessions', sRef.id, 'messages'));
      batch.set(mMsgRef, {
        uid,
        role: 'model',
        text: cleanModel,
        contextModule: cleanCtx,
        model: clampStr(model || '', 60, 60),
        keySlot: clampInt(keySlot, 0, 20),
        attachmentName: '',
        thumbDataUrl: '',
        createdAt: serverTimestamp(),
      });

      await batch.commit();
      await refreshAll();
      return { id: sRef.id, title: cleanTitle, isNew };
    } catch (err) {
      console.warn('Firestore saveChatTurn error:', err);
      return null;
    }
  }

  async function loadChatMessages(sessionId) {
    if (!isSignedIn() || !sessionId) return [];
    const uid = user.uid;
    const snap = await getDocs(
      query(collection(db, 'users', uid, 'chat_sessions', sessionId, 'messages'), orderBy('createdAt', 'asc'), limit(120)),
    );
    return snap.docs.map((d) => ({ id: d.id, ...d.data() }));
  }

  async function deleteChatSession(sessionId) {
    if (!isSignedIn() || !sessionId) return false;
    const uid = user.uid;
    try {
      const msgsSnap = await getDocs(collection(db, 'users', uid, 'chat_sessions', sessionId, 'messages'));
      const refs = msgsSnap.docs.map((d) => d.ref);
      for (let i = 0; i < refs.length; i += 400) {
        const batch = writeBatch(db);
        refs.slice(i, i + 400).forEach((r) => batch.delete(r));
        await batch.commit();
      }
      await deleteDoc(doc(db, 'users', uid, 'chat_sessions', sessionId));
      await refreshAll();
      return true;
    } catch (err) {
      console.warn('Firestore deleteChatSession error:', err);
      return false;
    }
  }

  async function recordUpload({
    module = 'drawing',
    fileName = 'upload.dat',
    fileType = 'application/octet-stream',
    sizeBytes = 0,
    summary = '',
    fileOrUrl = null,
    payloadObj = null,
  }) {
    if (!isSignedIn()) return null;
    const uid = user.uid;
    const mod = VALID_UPLOAD_MODULES.has(module) ? module : 'drawing';
    const previewThumb = fileOrUrl ? await compressImageThumb(fileOrUrl) : '';
    let payloadSnippet = '';
    if (payloadObj != null) {
      try {
        const raw = typeof payloadObj === 'string' ? payloadObj : JSON.stringify(payloadObj);
        if (encoder.encode(raw).length <= 175000 && raw.length <= 175000) {
          payloadSnippet = raw;
        } else if (typeof payloadObj === 'object' && Array.isArray(payloadObj.entities)) {
          const compact = JSON.stringify({
            ...payloadObj,
            entities: payloadObj.entities.slice(0, 600),
            truncated: true,
          });
          payloadSnippet = clampStr(compact, 175000, 175000);
        }
      } catch (_) {}
    }

    try {
      const ref = await addDoc(collection(db, 'users', uid, 'uploads'), {
        uid,
        module: mod,
        fileName: clampStr(fileName || 'upload.dat', 140, 140) || 'upload.dat',
        fileType: clampStr(fileType || 'application/octet-stream', 80, 80) || 'application/octet-stream',
        sizeBytes: clampInt(sizeBytes, 0, 104857600),
        summary: clampStr(summary || '', 490, 490),
        previewThumb: clampStr(previewThumb, 89000, 89000),
        payloadSnippet,
        createdAt: serverTimestamp(),
      });
      await refreshAll();
      return ref.id;
    } catch (err) {
      console.warn('Firestore recordUpload error:', err);
      return null;
    }
  }

  async function deleteUpload(id) {
    if (!isSignedIn() || !id) return false;
    try {
      await deleteDoc(doc(db, 'users', user.uid, 'uploads', id));
      await refreshAll();
      return true;
    } catch (err) {
      console.warn('Firestore deleteUpload error:', err);
      return false;
    }
  }

  async function logHistory({
    module = 'general',
    action = 'Calculation',
    title = 'Engineering Run',
    summary = '',
    metrics = null,
  }) {
    if (!isSignedIn()) return null;
    const uid = user.uid;
    let metricsJson = '';
    if (metrics != null) {
      try {
        const raw = typeof metrics === 'string' ? metrics : JSON.stringify(metrics);
        if (encoder.encode(raw).length <= 39000 && raw.length <= 39000) {
          metricsJson = raw;
        }
      } catch (_) {}
    }
    try {
      const ref = await addDoc(collection(db, 'users', uid, 'history'), {
        uid,
        module: clampStr(module || 'general', 40, 40) || 'general',
        action: clampStr(action || 'Run', 80, 80) || 'Run',
        title: clampStr(title || 'Engineering Entry', 160, 160) || 'Engineering Entry',
        summary: clampStr(summary || '', 1480, 1480),
        metricsJson,
        createdAt: serverTimestamp(),
      });
      await refreshAll();
      return ref.id;
    } catch (err) {
      console.warn('Firestore logHistory error:', err);
      return null;
    }
  }

  async function deleteHistory(id) {
    if (!isSignedIn() || !id) return false;
    try {
      await deleteDoc(doc(db, 'users', user.uid, 'history', id));
      await refreshAll();
      return true;
    } catch (err) {
      console.warn('Firestore deleteHistory error:', err);
      return false;
    }
  }

  async function saveCloudProject(payload, cloudDocId = null) {
    if (!isSignedIn()) return null;
    const uid = user.uid;
    const name = clampStr(payload?.name || 'Untitled Project', 120, 120) || 'Untitled Project';
    const region = clampStr(payload?.region || 'bangalore', 40, 40) || 'bangalore';
    const spec = clampStr(payload?.spec || 'standard', 40, 40) || 'standard';

    const compactPayload = { ...payload };
    let snapshotJson = JSON.stringify(compactPayload);
    if (encoder.encode(snapshotJson).length > 680000) {
      if (Array.isArray(compactPayload.drawing?.entities)) {
        compactPayload.drawing = {
          ...compactPayload.drawing,
          entities: compactPayload.drawing.entities.slice(0, 1500),
          truncated: true,
        };
      }
      snapshotJson = clampStr(JSON.stringify(compactPayload), 680000, 680000);
    }

    const summary = clampStr(
      `CAD ${payload?.drawing?.entities?.length || 0} ents · Floors ${payload?.modeling?.floors || '-'} · Area ${payload?.estimation?.builtup_area_sqft || '-'} sqft`,
      380,
      380,
    );

    try {
      let targetId = cloudDocId;
      if (targetId && state.projects.some((p) => p.id === targetId)) {
        await updateDoc(doc(db, 'users', uid, 'projects', targetId), {
          name,
          region,
          spec,
          summary,
          snapshotJson,
          updatedAt: serverTimestamp(),
        });
      } else {
        const ref = await addDoc(collection(db, 'users', uid, 'projects'), {
          uid,
          name,
          region,
          spec,
          summary,
          snapshotJson,
          createdAt: serverTimestamp(),
          updatedAt: serverTimestamp(),
        });
        targetId = ref.id;
      }
      await refreshAll();
      return { id: targetId, name, region, spec };
    } catch (err) {
      console.warn('Firestore saveCloudProject error:', err);
      return null;
    }
  }

  async function loadCloudProject(id) {
    if (!isSignedIn() || !id) return null;
    const snap = await getDoc(doc(db, 'users', user.uid, 'projects', id));
    if (!snap.exists()) return null;
    const data = snap.data();
    let parsed = {};
    try { parsed = JSON.parse(data.snapshotJson || '{}'); } catch (_) {}
    return {
      ...parsed,
      cloudId: snap.id,
      name: data.name || parsed.name,
      region: data.region || parsed.region,
      spec: data.spec || parsed.spec,
    };
  }

  async function deleteCloudProject(id) {
    if (!isSignedIn() || !id) return false;
    try {
      await deleteDoc(doc(db, 'users', user.uid, 'projects', id));
      await refreshAll();
      return true;
    } catch (err) {
      console.warn('Firestore deleteCloudProject error:', err);
      return false;
    }
  }

  function matchesFilter(textParts) {
    if (!searchFilter) return true;
    const hay = textParts.join(' ').toLowerCase();
    return hay.includes(searchFilter);
  }

  function renderDialogList() {
    if (!listBody) return;
    if (!isSignedIn()) {
      listBody.innerHTML = '<div class="alert alert-info">Sign in with your BUILDX Firebase account to browse your cloud AI chats, uploads, activity history, and cross-device projects.</div>';
      return;
    }

    if (activeTab === 'chats') {
      const rows = state.chats.filter((c) => matchesFilter([c.title, c.lastPrompt, c.lastReply, c.contextModule]));
      if (!rows.length) {
        listBody.innerHTML = '<div class="alert alert-info">No saved AI chat conversations match yet. Ask any engineering question in the <strong>AI Assistant</strong> tab!</div>';
        return;
      }
      listBody.innerHTML = rows.map((c) => `
        <article class="cloud-item-card">
          <div class="cloud-item-head">
            <div>
              <strong>${esc(c.title)}</strong>
              <div style="font-size:0.74rem;color:var(--muted)">
                ${c.messageCount || 2} msgs · ${esc(c.contextModule || 'general')} ${c.hasAttachment ? '· 📎 Attachment' : ''} · ${esc(fmtTime(c.updatedAt))}
              </div>
            </div>
            <div class="cloud-item-actions">
              <button type="button" class="btn btn-primary btn-sm" data-ch-open-chat="${esc(c.id)}">💬 Open Chat</button>
              <button type="button" class="btn btn-danger-soft btn-sm" data-ch-del-chat="${esc(c.id)}" aria-label="Delete chat">🗑️</button>
            </div>
          </div>
          ${c.lastPrompt ? `<div style="font-size:0.8rem;color:var(--ink)"><strong>You:</strong> ${esc(c.lastPrompt)}</div>` : ''}
          ${c.lastReply ? `<div style="font-size:0.78rem;color:var(--muted)"><strong>AI:</strong> ${esc(c.lastReply)}</div>` : ''}
        </article>`).join('');
      return;
    }

    if (activeTab === 'uploads') {
      const rows = state.uploads.filter((u) => matchesFilter([u.fileName, u.module, u.summary, u.fileType]));
      if (!rows.length) {
        listBody.innerHTML = '<div class="alert alert-info">No user uploads recorded yet. Upload a <code>.DXF</code>, <code>.IFC</code>, Total Station file, Site Photo, or AI Blueprint while signed in!</div>';
        return;
      }
      listBody.innerHTML = rows.map((u) => {
        let parsed = null;
        try { if (u.payloadSnippet) parsed = JSON.parse(u.payloadSnippet); } catch (_) {}
        const restoreBtn = parsed?.kind === 'cad_dxf'
          ? `<button type="button" class="btn btn-outline btn-sm" data-ch-restore-upload="${esc(u.id)}">📐 Load in 2D CAD</button>`
          : (parsed?.kind === 'survey_points'
            ? `<button type="button" class="btn btn-outline btn-sm" data-ch-restore-upload="${esc(u.id)}">🧭 Load in Survey</button>`
            : (parsed?.url ? `<a class="btn btn-outline btn-sm" href="${esc(parsed.url)}" target="_blank" rel="noopener">🖼️ View Full</a>` : ''));
        return `
          <article class="cloud-item-card">
            <div class="cloud-item-head">
              <div style="display:flex;align-items:center;gap:10px;min-width:0">
                ${u.previewThumb ? `<img src="${esc(u.previewThumb)}" alt="${esc(u.fileName)}" style="width:64px;height:48px;object-fit:cover;border-radius:6px;border:1px solid var(--line);flex-shrink:0"/>` : ''}
                <div style="min-width:0">
                  <strong>${esc(u.fileName)}</strong>
                  <div style="font-size:0.74rem;color:var(--muted)">
                    <span class="status-pill status-info">${esc(u.module)}</span>
                    · ${esc(fmtBytes(u.sizeBytes))} · ${esc(fmtTime(u.createdAt))}
                  </div>
                </div>
              </div>
              <div class="cloud-item-actions">
                ${restoreBtn}
                <button type="button" class="btn btn-danger-soft btn-sm" data-ch-del-upload="${esc(u.id)}" aria-label="Delete upload record">🗑️</button>
              </div>
            </div>
            ${u.summary ? `<div style="font-size:0.8rem;color:var(--ink)">${esc(u.summary)}</div>` : ''}
          </article>`;
      }).join('');
      return;
    }

    if (activeTab === 'history') {
      const rows = state.history.filter((h) => matchesFilter([h.module, h.action, h.title, h.summary]));
      if (!rows.length) {
        listBody.innerHTML = '<div class="alert alert-info">No calculation or AI review activity recorded yet.</div>';
        return;
      }
      listBody.innerHTML = rows.map((h) => `
        <article class="cloud-item-card">
          <div class="cloud-item-head">
            <div>
              <span class="status-pill status-info">${esc(h.module)}</span>
              <strong style="margin-inline-start:6px">${esc(h.title)}</strong>
              <div style="font-size:0.74rem;color:var(--muted)">${esc(h.action)} · ${esc(fmtTime(h.createdAt))}</div>
            </div>
            <button type="button" class="btn btn-danger-soft btn-sm" data-ch-del-history="${esc(h.id)}" aria-label="Delete history entry">🗑️</button>
          </div>
          ${h.summary ? `<div style="font-size:0.8rem;white-space:pre-wrap">${esc(h.summary)}</div>` : ''}
          ${h.metricsJson ? `<details style="font-size:0.75rem"><summary style="cursor:pointer;color:var(--accent-ink)">View Parameters / Snapshot JSON</summary><pre style="margin-top:6px;padding:8px;background:var(--bg-sunken);border-radius:6px;overflow:auto;max-block-size:180px">${esc(h.metricsJson)}</pre></details>` : ''}
        </article>`).join('');
      return;
    }

    const rows = state.projects.filter((p) => matchesFilter([p.name, p.region, p.spec, p.summary]));
    if (!rows.length) {
      listBody.innerHTML = '<div class="alert alert-info">No Cloud Firestore projects saved yet. Click <strong>💾 Save</strong> in the workspace bar while signed in!</div>';
      return;
    }
    listBody.innerHTML = rows.map((p) => `
      <article class="cloud-item-card">
        <div class="cloud-item-head">
          <div>
            <strong>${esc(p.name)}</strong>
            <div style="font-size:0.74rem;color:var(--muted)">${esc(p.region)} · ${esc(p.spec)} · Updated ${esc(fmtTime(p.updatedAt))}</div>
          </div>
          <div class="cloud-item-actions">
            <button type="button" class="btn btn-primary btn-sm" data-ch-load-proj="${esc(p.id)}">📂 Load Workspace</button>
            <button type="button" class="btn btn-danger-soft btn-sm" data-ch-del-proj="${esc(p.id)}" aria-label="Delete cloud project">🗑️</button>
          </div>
        </div>
        ${p.summary ? `<div style="font-size:0.79rem;color:var(--muted)">${esc(p.summary)}</div>` : ''}
      </article>`).join('');
  }

  function switchTab(tab) {
    activeTab = tab || 'chats';
    dialog?.querySelectorAll('[data-ch-tab]').forEach((btn) => {
      const on = btn.dataset.chTab === activeTab;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', String(on));
    });
    renderDialogList();
  }

  function openDialog(tab = 'chats') {
    switchTab(tab);
    dialog?.showModal();
    if (isSignedIn()) refreshAll();
  }

  document.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-open-cloud-history]');
    if (trigger) {
      openDialog(trigger.dataset.openCloudHistory || 'chats');
    }
  });

  dialog?.querySelectorAll('[data-ch-tab]').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.chTab));
  });

  document.getElementById('ch-refresh-btn')?.addEventListener('click', refreshAll);

  searchInput?.addEventListener('input', () => {
    searchFilter = (searchInput.value || '').trim().toLowerCase();
    renderDialogList();
  });

  listBody?.addEventListener('click', async (e) => {
    const openChatBtn = e.target.closest('[data-ch-open-chat]');
    if (openChatBtn) {
      const sid = openChatBtn.dataset.chOpenChat;
      dialog?.close();
      window.selectSuiteTab?.('tab-ai');
      window.dispatchEvent(new CustomEvent('buildx:load-chat-session', { detail: { sessionId: sid } }));
      return;
    }

    const delChatBtn = e.target.closest('[data-ch-del-chat]');
    if (delChatBtn && window.confirm('Delete this saved AI chat conversation from Firestore?')) {
      await deleteChatSession(delChatBtn.dataset.chDelChat);
      return;
    }

    const restoreUploadBtn = e.target.closest('[data-ch-restore-upload]');
    if (restoreUploadBtn) {
      const u = state.uploads.find((x) => x.id === restoreUploadBtn.dataset.chRestoreUpload);
      if (!u?.payloadSnippet) return;
      try {
        const parsed = JSON.parse(u.payloadSnippet);
        if (parsed.kind === 'cad_dxf' && Array.isArray(parsed.entities) && window.loadCADEntities) {
          window.loadCADEntities(parsed.entities, parsed.project_name || u.fileName);
          dialog?.close();
          window.selectSuiteTab?.('tab-drawing');
        } else if (parsed.kind === 'survey_points' && Array.isArray(parsed.points) && window.loadSurveyState) {
          window.loadSurveyState({ spotPoints: parsed.points, project_name: parsed.project_name || u.fileName });
          dialog?.close();
          window.selectSuiteTab?.('tab-survey');
        }
      } catch (err) {
        console.warn('Upload restore failed:', err);
      }
      return;
    }

    const delUploadBtn = e.target.closest('[data-ch-del-upload]');
    if (delUploadBtn && window.confirm('Delete this upload record from Firestore?')) {
      await deleteUpload(delUploadBtn.dataset.chDelUpload);
      return;
    }

    const delHistBtn = e.target.closest('[data-ch-del-history]');
    if (delHistBtn) {
      await deleteHistory(delHistBtn.dataset.chDelHistory);
      return;
    }

    const loadProjBtn = e.target.closest('[data-ch-load-proj]');
    if (loadProjBtn) {
      const data = await loadCloudProject(loadProjBtn.dataset.chLoadProj);
      if (data && window.__applyWorkspaceProjectData) {
        window.__applyWorkspaceProjectData(data, `cloud:${data.cloudId}`);
        dialog?.close();
      }
      return;
    }

    const delProjBtn = e.target.closest('[data-ch-del-proj]');
    if (delProjBtn && window.confirm('Delete this cloud workspace project from Firestore?')) {
      await deleteCloudProject(delProjBtn.dataset.chDelProj);
    }
  });

  const api = {
    isSignedIn,
    setContext(nextDb, nextUser) {
      db = nextDb || db;
      user = nextUser || null;
      return refreshAll();
    },
    getState: () => state,
    compressImageThumb,
    refreshAll,
    saveChatTurn,
    loadChatMessages,
    deleteChatSession,
    recordUpload,
    deleteUpload,
    logHistory,
    deleteHistory,
    saveCloudProject,
    loadCloudProject,
    deleteCloudProject,
    openDialog,
  };

  window.buildxCloud = api;
  updateStatusBadges();
  return api;
}
