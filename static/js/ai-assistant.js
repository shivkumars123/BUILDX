/* ai-assistant.js — ConstructAI Pro 5-Key Balanced Engineering AI Assistant */
(function () {
  'use strict';

  const chatLog = document.getElementById('ai-chat-log');
  const chatForm = document.getElementById('ai-chat-form');
  const promptInput = document.getElementById('ai-prompt-input');
  const imageInput = document.getElementById('ai-image-input');
  const ctxSelect = document.getElementById('ai-attach-context');
  const balancerStrip = document.getElementById('ai-balancer-strip');

  const history = [];
  let activeCloudSessionId = null;
  let activeCloudSessionTitle = '';

  const sessionSelect = document.getElementById('ai-session-select');
  const newChatBtn = document.getElementById('ai-new-chat-btn');
  const delChatBtn = document.getElementById('ai-del-chat-btn');

  function populateSessionSelect() {
    if (!sessionSelect) return;
    const chats = window.buildxCloud?.getState?.().chats || [];
    sessionSelect.innerHTML = '<option value="">— Current Chat Session —</option>';
    chats.forEach((c) => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = `💬 ${c.title} (${c.messageCount || 2})`;
      sessionSelect.appendChild(opt);
    });
    if (activeCloudSessionId && chats.some((c) => c.id === activeCloudSessionId)) {
      sessionSelect.value = activeCloudSessionId;
    }
  }

  function resetChatToBlank() {
    activeCloudSessionId = null;
    activeCloudSessionTitle = '';
    history.length = 0;
    if (sessionSelect) sessionSelect.value = '';
    if (chatLog) {
      chatLog.innerHTML = `
        <div class="ai-chat-welcome">
          <strong>🤖 Civil Engineering Copilot Ready.</strong> Ask any civil engineering question, attach your active <strong>CAD / 3D BIM / FEA / Estimate / Schedule</strong> context, or upload a blueprint/site photo for AI inspection.
          <div style="font-size:0.76rem;color:var(--muted);margin-top:6px">Note: AI outputs are preliminary engineering guidance and must be verified by a licensed Civil/Structural Engineer before construction.</div>
        </div>`;
    }
  }

  async function loadCloudSession(sessionId) {
    if (!sessionId) { resetChatToBlank(); return; }
    if (!window.buildxCloud?.loadChatMessages) return;
    try {
      const msgs = await window.buildxCloud.loadChatMessages(sessionId);
      const sess = window.buildxCloud.getState().chats.find((c) => c.id === sessionId);
      activeCloudSessionId = sessionId;
      activeCloudSessionTitle = sess?.title || '';
      history.length = 0;
      if (chatLog) chatLog.innerHTML = '';
      msgs.forEach((m) => {
        history.push({ role: m.role === 'model' ? 'model' : 'user', text: m.text || '' });
        if (m.role === 'user') {
          const att = m.attachmentName ? `<div style="margin-top:4px;font-size:0.78rem;opacity:0.85">📎 ${escapeHtml(m.attachmentName)}</div>` : '';
          const thumb = m.thumbDataUrl ? `<img src="${escapeHtml(m.thumbDataUrl)}" alt="${escapeHtml(m.attachmentName || 'Uploaded image')}" style="margin-top:6px;max-width:180px;max-height:130px;border-radius:6px;border:1px solid rgba(255,255,255,0.25);display:block"/>` : '';
          appendChatBubble('user', escapeHtml(m.text) + att + thumb);
        } else {
          const meta = [
            m.model ? `Model: ${m.model}` : '',
            m.keySlot ? `Key Slot ${m.keySlot}/5` : '',
            'Loaded from Cloud Firestore',
          ].filter(Boolean).join(' · ');
          appendChatBubble('model', formatMarkdownSafe(m.text), meta);
        }
      });
      if (sessionSelect) sessionSelect.value = sessionId;
    } catch (err) {
      console.warn('Could not load saved chat session:', err);
    }
  }

  window.addEventListener('buildx:cloud-updated', populateSessionSelect);
  window.addEventListener('buildx:load-chat-session', (e) => {
    if (e.detail?.sessionId) loadCloudSession(e.detail.sessionId);
  });
  sessionSelect?.addEventListener('change', () => loadCloudSession(sessionSelect.value));
  newChatBtn?.addEventListener('click', resetChatToBlank);
  delChatBtn?.addEventListener('click', async () => {
    const sid = activeCloudSessionId || sessionSelect?.value;
    if (!sid || !window.buildxCloud?.deleteChatSession) return;
    if (!window.confirm('Delete this saved AI chat conversation from Cloud Firestore?')) return;
    const ok = await window.buildxCloud.deleteChatSession(sid);
    if (ok) resetChatToBlank();
  });

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async function parseJsonSafe(res) {
    const raw = await res.text();
    try {
      return JSON.parse(raw);
    } catch (_) {
      throw new Error(`HTTP ${res.status}: Server returned non-JSON response (${raw.slice(0, 80).replace(/\s+/g, ' ')})`);
    }
  }

  function formatMarkdownSafe(raw) {
    let s = escapeHtml(raw);
    s = s.replace(/^### (.+)$/gm, '<h4 style="margin:10px 0 4px;color:#0f2942">$1</h4>');
    s = s.replace(/^## (.+)$/gm, '<h3 style="margin:12px 0 6px;color:#0f2942">$1</h3>');
    s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/`([^`]+)`/g, '<code style="background:#e2e8f0;padding:1px 5px;border-radius:4px;font-size:0.85em">$1</code>');
    s = s.replace(/^\* (.+)$/gm, '<li style="margin-left:18px">$1</li>');
    s = s.replace(/^- (.+)$/gm, '<li style="margin-left:18px">$1</li>');
    s = s.replace(/\n/g, '<br>');
    return s;
  }

  async function refreshBalancerStatus() {
    if (!balancerStrip) return;
    try {
      const res = await fetch('/api/ai/status');
      const data = await parseJsonSafe(res);
      if (data.status !== 'success') return;
      const ai = data.ai;
      const slotsHtml = (ai.slots || []).map((s) => {
        const isNext = s.slot === ai.next_slot;
        const badgeCls = s.cooldown_sec > 0 ? 'status-warn' : (isNext ? 'status-info' : 'status-pass');
        return `<span class="status-pill ${badgeCls}" title="Masked: ${s.masked} | Status: ${s.last_status}">Key ${s.slot} (${s.successes} ok)${isNext ? ' · Next' : ''}</span>`;
      }).join(' ');
      balancerStrip.innerHTML = `
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px">
          <span><strong>5-Key Round-Robin Balancer:</strong> ${ai.configured_keys} keys · Model <code>${escapeHtml(ai.model)}</code></span>
          <div style="display:flex;flex-wrap:wrap;gap:6px">${slotsHtml}</div>
        </div>`;
    } catch (e) {
      console.warn('AI status check failed', e);
    }
  }

  function gatherSelectedContext(key) {
    if (!key || key === 'none') return null;
    if (key === 'all') {
      return {
        estimation: window.__lastQuickEstimate || null,
        drawing: window.getCADContext ? window.getCADContext(120) : null,
        modeling: window.getModelingAnalysis ? window.getModelingAnalysis() : null,
        structural: { fea: window.getFEAContext?.(), etabs: window.getETABSContext?.() },
        planning: window.getPlanningSchedule ? window.getPlanningSchedule() : null,
        site: window.getSiteAIContext ? window.getSiteAIContext() : null,
        survey: window.getSurveyAIContext ? window.getSurveyAIContext() : null,
        specialized: window.getSpecializedAIContext ? window.getSpecializedAIContext() : null,
        indian: window.getIndianCodesAIContext ? window.getIndianCodesAIContext() : null,
      };
    }
    if (key === 'estimation') return window.__lastQuickEstimate || null;
    if (key === 'drawing') return window.getCADContext ? window.getCADContext() : null;
    if (key === 'modeling') return window.getModelingAnalysis ? window.getModelingAnalysis() : null;
    if (key === 'structural') return { fea: window.getFEAContext?.(), etabs: window.getETABSContext?.() };
    if (key === 'planning') return window.getPlanningSchedule ? window.getPlanningSchedule() : null;
    if (key === 'site') return window.getSiteAIContext ? window.getSiteAIContext() : null;
    if (key === 'survey') return window.getSurveyAIContext ? window.getSurveyAIContext() : null;
    if (key === 'specialized') return window.getSpecializedAIContext ? window.getSpecializedAIContext() : null;
    if (key === 'indian') return window.getIndianCodesAIContext ? window.getIndianCodesAIContext() : null;
    return null;
  }

  function appendChatBubble(role, htmlBody, meta = '') {
    if (!chatLog) return;
    const wrap = document.createElement('div');
    const isUser = role === 'user';
    wrap.style.cssText = isUser
      ? 'align-self:flex-end;background:var(--invert-bg);color:var(--invert-fg);padding:12px 15px;border-radius:10px;max-width:84%;font-size:0.88rem;'
      : 'align-self:flex-start;background:var(--bg-raised);border:1px solid var(--line);color:var(--ink);padding:14px 16px;border-radius:10px;max-width:92%;font-size:0.88rem;line-height:1.55;';
    wrap.innerHTML = meta
      ? `${htmlBody}<div style="margin-top:8px;font-size:0.74rem;color:var(--muted);border-top:1px solid var(--line);padding-top:6px">${escapeHtml(meta)}</div>`
      : htmlBody;
    chatLog.appendChild(wrap);
    chatLog.scrollTop = chatLog.scrollHeight;
    return wrap;
  }

  if (chatForm) {
    chatForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const prompt = (promptInput?.value || '').trim();
      const imgFile = imageInput?.files?.[0] || null;
      if (!prompt && !imgFile) return;

      const userLabel = escapeHtml(prompt || 'Inspect uploaded drawing/photo') +
        (imgFile ? `<div style="margin-top:4px;font-size:0.78rem;opacity:0.85">📎 ${escapeHtml(imgFile.name)}</div>` : '');
      appendChatBubble('user', userLabel);
      if (promptInput) promptInput.value = '';

      const thinking = appendChatBubble('model', '<em>🤖 Analyzing with Gemini Engineering AI (rotating key pool)…</em>');
      const ctxKey = ctxSelect?.value || 'none';
      const ctxData = gatherSelectedContext(ctxKey);
      let thumbDataUrl = '';
      if (imgFile && window.buildxCloud?.isSignedIn?.()) {
        try {
          thumbDataUrl = await window.buildxCloud.compressImageThumb(imgFile);
          window.buildxCloud.recordUpload({
            module: 'ai',
            fileName: imgFile.name,
            fileType: imgFile.type || 'image/png',
            sizeBytes: imgFile.size || 0,
            summary: `AI Copilot Inspection${prompt ? `: ${prompt.slice(0, 120)}` : ''}`,
            fileOrUrl: imgFile,
          });
        } catch (_) {}
      }

      try {
        let res;
        if (imgFile) {
          const fd = new FormData();
          fd.append('prompt', prompt);
          fd.append('history', JSON.stringify(history));
          if (ctxData) fd.append('context', JSON.stringify(ctxData));
          fd.append('image', imgFile);
          res = await fetch('/api/ai/ask', { method: 'POST', body: fd });
          if (imageInput) imageInput.value = '';
          const lbl = document.getElementById('ai-img-label');
          if (lbl) lbl.textContent = '';
        } else {
          res = await fetch('/api/ai/ask', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt, history, context: ctxData }),
          });
        }
        const data = await parseJsonSafe(res);
        if (data.status !== 'success') throw new Error(data.error || 'AI request failed');

        const userText = prompt || '[Image Inspection]';
        history.push({ role: 'user', text: userText });
        history.push({ role: 'model', text: data.text });

        thinking.innerHTML = `${formatMarkdownSafe(data.text)}
          <div style="margin-top:8px;font-size:0.74rem;color:var(--muted);border-top:1px solid var(--line);padding-top:6px">
            Model: ${escapeHtml(data.model)} · Key Slot ${data.key_slot}/${data.pool_size} · Verify outputs with a licensed Civil/Structural Engineer
          </div>`;

        if (window.buildxCloud?.saveChatTurn) {
          const saved = await window.buildxCloud.saveChatTurn({
            sessionId: activeCloudSessionId,
            title: activeCloudSessionTitle || userText,
            contextModule: ctxKey,
            userText,
            modelText: data.text,
            model: data.model,
            keySlot: data.key_slot,
            attachmentName: imgFile?.name || '',
            thumbDataUrl,
            prevMessageCount: history.length - 2,
            prevHasAttachment: Boolean(imgFile),
          });
          if (saved?.id) {
            activeCloudSessionId = saved.id;
            activeCloudSessionTitle = saved.title;
            populateSessionSelect();
          }
        }
        refreshBalancerStatus();
      } catch (err) {
        thinking.innerHTML = `<span style="color:#dc2626"><strong>AI Error:</strong> ${escapeHtml(err.message)}</span>`;
      }
    });
  }

  document.querySelectorAll('[data-ai-chip]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (promptInput) {
        promptInput.value = btn.dataset.aiChip;
        promptInput.focus();
      }
    });
  });

  imageInput?.addEventListener('change', () => {
    const lbl = document.getElementById('ai-img-label');
    if (lbl && imageInput.files[0]) {
      lbl.textContent = '📎 ' + imageInput.files[0].name;
    }
  });

  // ── Shared In-Module AI Review Dialog ──────────────────────────────────────
  window.runModuleAIAnalysis = async function (moduleName, payloadData, titleText) {
    const dlg = document.getElementById('ai-review-dialog');
    const titleEl = document.getElementById('ai-review-title');
    const bodyEl = document.getElementById('ai-review-body');
    if (!dlg || !bodyEl) return;

    if (titleEl) titleEl.textContent = '✨ ' + (titleText || 'AI Engineering Analysis');
    if (!payloadData) {
      bodyEl.innerHTML = '<div class="alert alert-info">Run a calculation in this module first so AI has real engineering outputs to audit.</div>';
      dlg.showModal();
      return;
    }

    bodyEl.innerHTML = '<div class="alert alert-info">🤖 Running Gemini Engineering Review across balanced 5-key pool…</div>';
    dlg.showModal();

    try {
      const res = await fetch('/api/ai/analyze-context', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ module: moduleName, data: payloadData }),
      });
      const data = await parseJsonSafe(res);
      if (data.status !== 'success') throw new Error(data.error || 'AI review failed');
      const slotLabel = data.key_slot > 0
        ? `Balanced Key Slot ${data.key_slot}/${data.pool_size}`
        : 'Verified Deterministic Checks';
      const checksHtml = Array.isArray(data.grounded_checks) && data.grounded_checks.length
        ? `<div class="alert alert-info" style="margin-bottom:12px">
            <strong>Verified BUILDX Checks:</strong>
            <ul style="margin:6px 0 0 18px;font-size:0.83rem">${data.grounded_checks.map((c) => `<li>${escapeHtml(c)}</li>`).join('')}</ul>
          </div>`
        : '';
      bodyEl.innerHTML = `
        <div style="margin-bottom:10px;display:flex;gap:8px;flex-wrap:wrap">
          <span class="status-pill status-info">${escapeHtml(data.model)}</span>
          <span class="status-pill status-pass">${escapeHtml(slotLabel)}</span>
        </div>
        ${checksHtml}
        <div style="font-size:0.9rem;line-height:1.6">${formatMarkdownSafe(data.text)}</div>
        <div class="alert alert-info" style="margin-top:14px;margin-bottom:0">
          ⚠️ AI provides preliminary engineering assistance only. Final structural safety, BOQ procurement, and site sign-off require review by a licensed Civil/Structural Engineer.
        </div>`;
      if (window.buildxCloud?.logHistory) {
        window.buildxCloud.logHistory({
          module: moduleName || 'ai',
          action: 'AI Engineering Audit',
          title: titleText || 'AI Module Review',
          summary: String(data.text || '').slice(0, 1200),
          metrics: { model: data.model, key_slot: data.key_slot },
        });
      }
      refreshBalancerStatus();
    } catch (err) {
      bodyEl.innerHTML = `<div class="alert" style="background:#fee2e2;border-inline-start:4px solid #dc2626">${escapeHtml(err.message)}</div>`;
    }
  };

  window.runAIDraftGenerator = function (defaultType = 'dpr', payloadData = null, titleText = '') {
    const dlg = document.getElementById('ai-review-dialog');
    const titleEl = document.getElementById('ai-review-title');
    const bodyEl = document.getElementById('ai-review-body');
    if (!dlg || !bodyEl) return;

    if (titleEl) titleEl.textContent = '✍️ ' + (titleText || 'AI Grounded Site & Recovery Drafter');
    bodyEl.innerHTML = `
      <form id="ai-draft-form" style="display:flex;flex-direction:column;gap:12px">
        <div class="form-grid" style="margin-bottom:0">
          <div class="form-group">
            <label for="ai-draft-type">Document Template</label>
            <select id="ai-draft-type">
              <option value="dpr" ${defaultType === 'dpr' ? 'selected' : ''}>📋 Daily Progress Report (DPR)</option>
              <option value="rfi" ${defaultType === 'rfi' ? 'selected' : ''}>📝 Request for Information (RFI)</option>
              <option value="ncr" ${defaultType === 'ncr' ? 'selected' : ''}>⚠️ Non-Conformance Report (NCR)</option>
              <option value="hira" ${defaultType === 'hira' ? 'selected' : ''}>🦺 HIRA Safety Method Statement</option>
              <option value="recovery" ${defaultType === 'recovery' ? 'selected' : ''}>📅 CPM Delay Recovery Plan</option>
            </select>
          </div>
          <div class="form-group" style="flex:2 1 260px">
            <label for="ai-draft-notes">Field Observations / Issue Notes</label>
            <input type="text" id="ai-draft-notes" placeholder="e.g. Slab pour 2nd floor delayed 3h by pump, 18mm slump verified, Grid B-3 beam cover check"/>
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          <button type="submit" class="btn btn-primary btn-sm" id="ai-draft-go">✨ Generate Grounded Draft</button>
          <span class="hint">Attaches active workspace records automatically.</span>
        </div>
      </form>
      <div id="ai-draft-out" style="margin-top:14px"></div>`;
    dlg.showModal();

    document.getElementById('ai-draft-form')?.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const dtype = document.getElementById('ai-draft-type')?.value || 'dpr';
      const notes = document.getElementById('ai-draft-notes')?.value || '';
      const out = document.getElementById('ai-draft-out');
      const goBtn = document.getElementById('ai-draft-go');
      const ctx = payloadData || (dtype === 'recovery' ? window.getPlanningSchedule?.() : window.getSiteAIContext?.()) || {};
      if (goBtn) { goBtn.disabled = true; goBtn.textContent = '⏳ Drafting…'; }
      if (out) out.innerHTML = '<div class="alert alert-info">Drafting grounded site engineering report…</div>';
      try {
        const res = await fetch('/api/ai/site-draft', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ draft_type: dtype, context: ctx, notes }),
        });
        const data = await parseJsonSafe(res);
        if (data.status !== 'success') throw new Error(data.error || 'Draft failed');
        if (out) {
          out.innerHTML = `
            <div style="margin-bottom:8px;display:flex;gap:8px;flex-wrap:wrap">
              <span class="status-pill status-info">${escapeHtml(data.model)}</span>
              <button type="button" class="btn btn-outline btn-sm" id="ai-draft-copy-btn">📋 Copy Draft</button>
            </div>
            <div style="background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:14px;font-size:0.88rem;line-height:1.58">${formatMarkdownSafe(data.text)}</div>`;
          document.getElementById('ai-draft-copy-btn')?.addEventListener('click', () => {
            navigator.clipboard?.writeText(data.text || '');
          });
        }
      } catch (err) {
        if (out) out.innerHTML = `<div class="alert" style="background:#fee2e2">${escapeHtml(err.message)}</div>`;
      } finally {
        if (goBtn) { goBtn.disabled = false; goBtn.textContent = '✨ Generate Grounded Draft'; }
      }
    });
  };

  // ── AI Text-to-2D-CAD Generator & Prompt-Based Drawing Editor ───────────────
  const cadAiBtn = document.getElementById('cad-ai-gen-btn');
  const cadModeSel = document.getElementById('cad-ai-mode');
  if (cadModeSel) {
    cadModeSel.addEventListener('change', () => {
      const inp = document.getElementById('cad-ai-prompt');
      if (!inp) return;
      inp.placeholder = cadModeSel.value === 'new'
        ? 'e.g. 3BHK simple Indian house 12m x 10m with living room, kitchen, 3 bedrooms'
        : 'e.g. Add a 3.5m x 2m balcony on the right, widen Kitchen to 4m, add columns at corners';
    });
  }
  if (cadAiBtn) {
    const defaultLabel = cadAiBtn.textContent;
    cadAiBtn.addEventListener('click', async () => {
      const inp = document.getElementById('cad-ai-prompt');
      const statusEl = document.getElementById('cad-ai-status');
      const mode = cadModeSel?.value || 'edit';
      const desc = (inp?.value || '').trim();
      if (!desc) return;

      const ctx = window.getCADContext ? window.getCADContext(5000) : null;
      const sendExisting = mode !== 'new' && ctx && Array.isArray(ctx.entities) && ctx.entities.length > 0;
      const payload = {
        description: desc,
        mode: sendExisting ? 'edit' : 'new',
        project_name: ctx?.project_name || undefined,
        existing_entities: sendExisting ? ctx.entities : undefined,
      };

      cadAiBtn.disabled = true;
      cadAiBtn.textContent = sendExisting ? '⏳ Applying Edit…' : '⏳ Generating…';
      if (statusEl) {
        statusEl.textContent = sendExisting
          ? `Editing ${ctx.entities.length} existing entities via Gemini…`
          : 'Calling Gemini CAD generator…';
      }
      try {
        const res = await fetch('/api/ai/generate-cad', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await parseJsonSafe(res);
        if (data.status !== 'success') throw new Error(data.error || 'CAD operation failed');
        if (window.loadCADEntities) {
          window.loadCADEntities(data.plan.entities, data.plan.project_name);
        }
        if (statusEl) {
          const verb = data.plan.edited ? 'Edited' : 'Generated';
          const summary = data.plan.summary ? ` — ${data.plan.summary}` : '';
          statusEl.textContent = `✅ ${verb}: ${data.plan.entities.length} entities (Key ${data.key_slot}/${data.pool_size})${summary}`;
        }
        if (window.buildxCloud?.logHistory) {
          window.buildxCloud.logHistory({
            module: 'drawing',
            action: sendExisting ? 'AI CAD Edit' : 'AI Text-to-CAD',
            title: desc.slice(0, 140),
            summary: data.plan.summary || `${data.plan.entities.length} CAD entities generated`,
            metrics: { entities_count: data.plan.entities.length, model: data.model },
          });
        }
        refreshBalancerStatus();
      } catch (err) {
        if (statusEl) statusEl.textContent = '❌ ' + err.message;
      } finally {
        cadAiBtn.disabled = false;
        cadAiBtn.textContent = defaultLabel;
      }
    });
  }

  refreshBalancerStatus();
})();
