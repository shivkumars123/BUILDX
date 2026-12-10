/* site-ops.js — Construction Site Management, QA/QC, Concrete Cubes & HIRA UI */
(function () {
  'use strict';

  const panel = document.getElementById('panel-site');
  if (!panel) return;

  let records = [];
  let qaFilter = 'all';
  let checklists = {};
  let uploadedPhoto = '';

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));

  function todayIso() {
    return new Date().toISOString().slice(0, 10);
  }

  ['dpr-date', 'qa-date', 'pour-date'].forEach((id) => {
    const el = document.getElementById(id);
    if (el && !el.value) el.value = todayIso();
  });

  function showStatus(msg, isError = false) {
    const banner = document.getElementById('site-status-banner');
    if (!banner) return;
    banner.textContent = msg;
    banner.hidden = !msg;
    banner.style.borderInlineStartColor = isError ? 'var(--red)' : 'var(--green)';
    banner.style.background = isError ? '#fef2f2' : '';
    banner.style.color = isError ? '#991b1b' : '';
  }

  async function safeJson(res) {
    const txt = await res.text();
    try { return JSON.parse(txt); }
    catch (_) { throw new Error(`HTTP ${res.status}: non-JSON response`); }
  }

  // ── Sub-view Switching ─────────────────────────────────────────────────────
  const subBtns = panel.querySelectorAll('[data-site-sub]');
  const subIds = ['dpr', 'qalog', 'pour', 'hira'];
  subBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.siteSub;
      subBtns.forEach((b) => {
        const on = b === btn;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', String(on));
      });
      subIds.forEach((id) => {
        const el = document.getElementById(`site-sub-${id}`);
        if (el) el.hidden = id !== target;
      });
    });
  });

  // ── Checklist Templates ────────────────────────────────────────────────────
  async function loadChecklists() {
    try {
      const res = await fetch('/api/site/checklists');
      const data = await safeJson(res);
      if (data.status === 'success') {
        checklists = data.templates || {};
        const sel = document.getElementById('chk-template');
        if (sel) {
          sel.innerHTML = Object.entries(checklists)
            .map(([k, v]) => `<option value="${esc(k)}">${esc(v.label)}</option>`)
            .join('');
          renderChecklistItems();
        }
      }
    } catch (e) {
      console.warn('Checklist load failed', e);
    }
  }

  function renderChecklistItems() {
    const sel = document.getElementById('chk-template');
    const wrap = document.getElementById('chk-items-list');
    if (!sel || !wrap) return;
    const tpl = checklists[sel.value];
    if (!tpl) { wrap.innerHTML = ''; return; }
    wrap.innerHTML = tpl.items.map((txt, idx) => `
      <label style="display:flex;align-items:flex-start;gap:8px;font-weight:500;font-size:0.83rem;cursor:pointer">
        <input type="checkbox" class="site-chk-item" data-idx="${idx}" checked style="width:auto;margin-top:2px"/>
        <span>${esc(txt)}</span>
      </label>
    `).join('');
  }
  document.getElementById('chk-template')?.addEventListener('change', renderChecklistItems);

  // ── Records Fetch & Render ─────────────────────────────────────────────────
  async function refreshRecords() {
    try {
      const pid = window.__activeProjectId || '';
      const q = pid ? `?project_id=${encodeURIComponent(pid)}` : '';
      const res = await fetch(`/api/site/records${q}`);
      const data = await safeJson(res);
      if (data.status === 'success') {
        records = data.records || [];
        renderAllSiteTables();
      }
    } catch (e) {
      console.warn('Site records load error', e);
    }
  }

  function renderKPIs() {
    const total = records.length;
    const openIssues = records.filter(
      (r) => (r.category === 'rfi' || r.category === 'ncr') && !['Closed', 'Verified & Closed', 'Resolved'].includes(r.status),
    ).length;
    const pours = records.filter((r) => r.category === 'pour').length;
    const latestDpr = records.find((r) => r.category === 'dpr');
    const crew = latestDpr?.payload?.total_workers
      ?? ((Number(latestDpr?.payload?.skilled_workers || 0) + Number(latestDpr?.payload?.unskilled_workers || 0)) || 0);

    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v); };
    set('site-kpi-total', total);
    set('site-kpi-open', openIssues);
    set('site-kpi-pours', pours);
    set('site-kpi-crew', `${crew} Workers`);
  }

  function statusBadge(st) {
    const s = String(st || 'Open');
    const low = s.toLowerCase();
    let bg = '#e2e8f0', fg = '#0f172a';
    if (low.includes('pass') || low.includes('approv') || low.includes('closed') || low.includes('mitigat') || low.includes('control')) {
      bg = '#dcfce7'; fg = '#166534';
    } else if (low.includes('fail') || low.includes('invalid') || low.includes('reject') || low.includes('ptw') || low.includes('critical')) {
      bg = '#fee2e2'; fg = '#991b1b';
    } else if (low.includes('open') || low.includes('warn') || low.includes('submit')) {
      bg = '#fef3c7'; fg = '#92400e';
    }
    return `<span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:0.74rem;font-weight:700;background:${bg};color:${fg}">${esc(s)}</span>`;
  }

  function renderAllSiteTables() {
    renderKPIs();

    // 1. DPR Table
    const dprBody = document.getElementById('site-dpr-body');
    if (dprBody) {
      const dprs = records.filter((r) => r.category === 'dpr');
      dprBody.innerHTML = dprs.length ? dprs.map((r) => {
        const p = r.payload || {};
        const workers = p.total_workers ?? ((Number(p.skilled_workers || 0) + Number(p.unskilled_workers || 0)));
        const photoCell = r.photo_filename
          ? `<a href="/api/site/photo/${esc(r.photo_filename)}" target="_blank"><img src="/api/site/photo/${esc(r.photo_filename)}" alt="Site progress photo for ${esc(r.ref_no)}" style="width:44px;height:32px;object-fit:cover;border-radius:4px;border:1px solid var(--border)"/></a>`
          : '—';
        return `<tr>
          <td><strong>${esc(r.ref_no)}</strong></td>
          <td>${esc(r.record_date)}</td>
          <td><strong>${esc(r.title)}</strong><div style="font-size:0.74rem;color:var(--muted)">${esc(p.materials || p.remarks || '')}</div></td>
          <td>${esc(p.weather || 'Clear')}</td>
          <td>${workers} (${esc(p.total_manhours ?? (workers * 8))}h)</td>
          <td>${esc(p.actual_qty ?? 0)} / ${esc(p.planned_qty ?? 0)} ${esc(p.qty_unit || '')}</td>
          <td>${esc(p.productivity_per_worker ?? '—')} ${esc(p.qty_unit || '')}/man</td>
          <td>${photoCell}</td>
          <td><button type="button" class="cad-btn" data-site-del="${r.id}" aria-label="Delete ${esc(r.ref_no)}">✕</button></td>
        </tr>`;
      }).join('') : '<tr><td colspan="9" style="text-align:center;color:var(--muted)">No DPR entries yet. Add a DPR above or click "Load Sample Site Logs".</td></tr>';
    }

    // 2. WIR / RFI / NCR / MAS Table
    const qaBody = document.getElementById('site-qa-body');
    if (qaBody) {
      const qas = records.filter((r) => ['wir', 'rfi', 'ncr', 'material'].includes(r.category))
        .filter((r) => qaFilter === 'all' || r.category === qaFilter);
      qaBody.innerHTML = qas.length ? qas.map((r) => {
        const p = r.payload || {};
        const nextStatus = r.category === 'wir' ? 'Approved' : 'Closed';
        const btnTxt = r.category === 'wir' ? 'Approve' : 'Close';
        const showClose = !['Approved', 'Closed', 'Verified & Closed'].includes(r.status);
        return `<tr>
          <td><strong>${esc(r.ref_no)}</strong></td>
          <td>${esc(r.category.toUpperCase())}</td>
          <td>${esc(r.record_date)}</td>
          <td>${esc(p.location || '—')}</td>
          <td><strong>${esc(r.title)}</strong><div style="font-size:0.74rem;color:var(--muted)">${esc(p.details || p.question || p.corrective_action || p.remarks || '')}</div></td>
          <td>${esc(p.severity || p.discipline || 'Standard')}</td>
          <td>${statusBadge(r.status)}</td>
          <td style="white-space:nowrap">
            ${showClose ? `<button type="button" class="cad-btn green" data-site-status="${r.id}" data-next="${nextStatus}">${btnTxt}</button>` : ''}
            <button type="button" class="cad-btn" data-site-del="${r.id}" aria-label="Delete ${esc(r.ref_no)}">✕</button>
          </td>
        </tr>`;
      }).join('') : '<tr><td colspan="8" style="text-align:center;color:var(--muted)">No QA entries in this filter.</td></tr>';
    }

    // 3. Pour Cards Table
    const pourBody = document.getElementById('site-pour-body');
    if (pourBody) {
      const pours = records.filter((r) => r.category === 'pour');
      pourBody.innerHTML = pours.length ? pours.map((r) => {
        const p = r.payload || {};
        const cubes = Array.isArray(p.cubes_mpa) && p.cubes_mpa.length ? p.cubes_mpa.join(' / ') : 'Pending';
        const meanTxt = p.mean_mpa ? `${p.mean_mpa} MPa (±${p.max_variation_pct ?? 0}%)` : '—';
        return `<tr>
          <td><strong>${esc(r.ref_no)}</strong></td>
          <td>${esc(r.record_date)}</td>
          <td><strong>${esc(r.title)}</strong></td>
          <td>${esc(p.grade || 'M25')} · ${esc(p.volume_m3 ?? 0)} m³</td>
          <td>${esc(p.slump_mm ?? 100)} mm · w/c ${esc(p.wc_ratio ?? 0.45)}</td>
          <td>${esc(cubes)} (${esc(p.age_days ?? 28)}d)</td>
          <td>${esc(meanTxt)}</td>
          <td>${statusBadge(r.status)}</td>
          <td><button type="button" class="cad-btn" data-site-del="${r.id}" aria-label="Delete ${esc(r.ref_no)}">✕</button></td>
        </tr>`;
      }).join('') : '<tr><td colspan="9" style="text-align:center;color:var(--muted)">No Concrete Pour Cards logged yet.</td></tr>';
    }

    // 4. QA Checklists & HIRA Register
    const hiraBody = document.getElementById('site-hira-body');
    if (hiraBody) {
      const safety = records.filter((r) => r.category === 'hira' || r.category === 'checklist');
      hiraBody.innerHTML = safety.length ? safety.map((r) => {
        const p = r.payload || {};
        const scoreCell = r.category === 'hira'
          ? `Init <strong>${esc(p.initial_score ?? '-')}</strong> (${esc(p.initial_band || '')}) → Res <strong>${esc(p.residual_score ?? '-')}</strong>`
          : `${esc(p.checked_count ?? 0)} / ${esc(p.total_items ?? 0)} Checked`;
        const summary = r.category === 'hira' ? (p.controls || '') : (p.location || '');
        return `<tr>
          <td><strong>${esc(r.ref_no)}</strong></td>
          <td>${esc(r.category.toUpperCase())}</td>
          <td>${esc(r.record_date)}</td>
          <td><strong>${esc(r.title)}</strong></td>
          <td>${scoreCell}</td>
          <td>${esc(summary)}</td>
          <td>${statusBadge(r.status)}</td>
          <td><button type="button" class="cad-btn" data-site-del="${r.id}" aria-label="Delete ${esc(r.ref_no)}">✕</button></td>
        </tr>`;
      }).join('') : '<tr><td colspan="8" style="text-align:center;color:var(--muted)">No Checklists or HIRA records logged yet.</td></tr>';
    }
  }

  // Row Actions (Update status / Delete)
  panel.addEventListener('click', async (e) => {
    const delBtn = e.target.closest('[data-site-del]');
    if (delBtn) {
      const id = delBtn.dataset.siteDel;
      try {
        const res = await fetch(`/api/site/records/${id}`, { method: 'DELETE' });
        const data = await safeJson(res);
        if (data.status === 'success') {
          records = records.filter((r) => String(r.id) !== String(id));
          renderAllSiteTables();
          showStatus('Deleted site record.');
        }
      } catch (err) {
        showStatus(err.message, true);
      }
      return;
    }

    const stBtn = e.target.closest('[data-site-status]');
    if (stBtn) {
      const id = stBtn.dataset.siteStatus;
      const next = stBtn.dataset.next || 'Closed';
      try {
        const res = await fetch(`/api/site/records/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status: next }),
        });
        const data = await safeJson(res);
        if (data.status === 'success' && data.record) {
          const idx = records.findIndex((r) => r.id === data.record.id);
          if (idx >= 0) records[idx] = data.record;
          renderAllSiteTables();
          showStatus(`Updated ${data.record.ref_no} to "${next}".`);
        }
      } catch (err) {
        showStatus(err.message, true);
      }
    }
  });

  // QA Filter Buttons
  panel.querySelectorAll('[data-qafilter]').forEach((btn) => {
    btn.addEventListener('click', () => {
      qaFilter = btn.dataset.qafilter || 'all';
      panel.querySelectorAll('[data-qafilter]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      renderAllSiteTables();
    });
  });

  // Photo Upload Handler
  document.getElementById('dpr-photo')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('photo', file);
    try {
      const res = await fetch('/api/site/upload-photo', { method: 'POST', body: fd });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Upload failed');
      uploadedPhoto = data.filename;
      const prev = document.getElementById('dpr-photo-preview');
      if (prev) {
        prev.innerHTML = `<div style="display:flex;align-items:center;gap:10px;font-size:0.8rem">
          <img src="${esc(data.url)}" alt="Preview of uploaded site progress photo" style="width:72px;height:54px;object-fit:cover;border-radius:6px;border:1px solid var(--border)"/>
          <span>Photo attached cleanly (${esc(file.name)})</span>
        </div>`;
      }
      window.buildxCloud?.recordUpload?.({
        module: 'site',
        fileName: file.name,
        fileType: file.type || 'image/jpeg',
        sizeBytes: file.size || 0,
        summary: 'Construction Site DPR Progress Photo',
        fileOrUrl: file,
        payloadObj: { kind: 'site_photo', filename: data.filename, url: data.url },
      });
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  // Form Submits
  document.getElementById('site-dpr-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      category: 'dpr',
      project_id: window.__activeProjectId || null,
      record_date: document.getElementById('dpr-date')?.value || todayIso(),
      title: document.getElementById('dpr-title')?.value?.trim() || 'Daily Site Progress',
      status: 'Submitted',
      photo_filename: uploadedPhoto,
      payload: {
        weather: document.getElementById('dpr-weather')?.value || 'Clear',
        skilled_workers: Number(document.getElementById('dpr-skilled')?.value || 0),
        unskilled_workers: Number(document.getElementById('dpr-unskilled')?.value || 0),
        shift_hours: Number(document.getElementById('dpr-shift')?.value || 8),
        machine_hrs: Number(document.getElementById('dpr-machinery')?.value || 0),
        hindrance_hrs: Number(document.getElementById('dpr-hindrance')?.value || 0),
        planned_qty: Number(document.getElementById('dpr-planned')?.value || 0),
        actual_qty: Number(document.getElementById('dpr-actual')?.value || 0),
        qty_unit: document.getElementById('dpr-unit')?.value || 'm³',
        materials: document.getElementById('dpr-materials')?.value || '',
        remarks: document.getElementById('dpr-remarks')?.value || '',
      },
    };
    await createRecord(payload, () => {
      uploadedPhoto = '';
      const prev = document.getElementById('dpr-photo-preview');
      if (prev) prev.innerHTML = '';
      const fInp = document.getElementById('dpr-photo');
      if (fInp) fInp.value = '';
    });
  });

  document.getElementById('site-qa-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const cat = document.getElementById('qa-cat')?.value || 'wir';
    const payload = {
      category: cat,
      project_id: window.__activeProjectId || null,
      record_date: document.getElementById('qa-date')?.value || todayIso(),
      title: document.getElementById('qa-title')?.value?.trim() || 'Inspection / Query',
      status: cat === 'wir' ? 'Submitted' : 'Open',
      payload: {
        location: document.getElementById('qa-location')?.value || '',
        severity: document.getElementById('qa-severity')?.value || 'Structural',
        details: document.getElementById('qa-details')?.value || '',
      },
    };
    await createRecord(payload);
  });

  function collectPourPayload() {
    const mode = document.getElementById('pour-unit-mode')?.value || 'mpa';
    const vals = ['pour-c1', 'pour-c2', 'pour-c3']
      .map((id) => document.getElementById(id)?.value)
      .filter((v) => v !== '' && v !== undefined)
      .map(Number);
    return {
      grade: document.getElementById('pour-grade')?.value || 'M25',
      volume_m3: Number(document.getElementById('pour-vol')?.value || 0),
      slump_mm: Number(document.getElementById('pour-slump')?.value || 100),
      wc_ratio: Number(document.getElementById('pour-wc')?.value || 0.45),
      test_age_days: Number(document.getElementById('pour-age')?.value || 28),
      cubes_mpa: mode === 'mpa' ? vals : [],
      cubes_kn: mode === 'kn' ? vals : [],
      checklist: {
        shutter_oil: !!document.getElementById('pour-chk-oil')?.checked,
        cover_blocks: !!document.getElementById('pour-chk-cover')?.checked,
        rebar_ok: !!document.getElementById('pour-chk-rebar')?.checked,
        vibrator_ready: !!document.getElementById('pour-chk-vib')?.checked,
      },
    };
  }

  document.getElementById('pour-eval-btn')?.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/site/evaluate-pour', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(collectPourPayload()),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Evaluation failed');
      const ev = data.evaluation;
      const box = document.getElementById('pour-eval-result');
      if (box) {
        box.hidden = false;
        const warnHtml = (ev.warnings || []).length
          ? `<div style="margin-top:6px;color:#b45309"><strong>Notes:</strong> ${ev.warnings.map(esc).join(' · ')}</div>`
          : '';
        box.innerHTML = `<strong>${esc(ev.verdict)}</strong> (${esc(ev.reference)})<br>
          Cubes: [${ev.cubes_mpa.join(', ')}] MPa | Mean: <strong>${ev.mean_mpa ?? '—'} MPa</strong> (Target ≥ ${ev.required_mean_mpa} MPa) | Max Variation: <strong>${ev.max_variation_pct ?? '—'}%</strong> (Limit ±15%)${warnHtml}`;
      }
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  document.getElementById('site-pour-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await createRecord({
      category: 'pour',
      project_id: window.__activeProjectId || null,
      record_date: document.getElementById('pour-date')?.value || todayIso(),
      title: document.getElementById('pour-title')?.value?.trim() || 'Concrete Pour',
      status: '',
      payload: collectPourPayload(),
    });
  });

  document.getElementById('chk-save-btn')?.addEventListener('click', async () => {
    const sel = document.getElementById('chk-template');
    const tpl = checklists[sel?.value];
    if (!tpl) return;
    const boxes = Array.from(document.querySelectorAll('.site-chk-item'));
    const checkedCount = boxes.filter((b) => b.checked).length;
    await createRecord({
      category: 'checklist',
      project_id: window.__activeProjectId || null,
      record_date: todayIso(),
      title: tpl.label,
      status: checkedCount === boxes.length ? 'Approved' : 'Partial Hold',
      payload: {
        location: document.getElementById('chk-location')?.value || 'Site Wide',
        checked_count: checkedCount,
        total_items: boxes.length,
      },
    });
  });

  function updateHiraPreview() {
    const l = Number(document.getElementById('hira-like')?.value || 1);
    const s = Number(document.getElementById('hira-sev')?.value || 1);
    const rl = Number(document.getElementById('hira-res-like')?.value || 1);
    const rs = Number(document.getElementById('hira-res-sev')?.value || 1);
    const init = l * s;
    const res = rl * rs;
    const band = init >= 16 ? 'Critical (PTW)' : init >= 10 ? 'High (PTW)' : init >= 5 ? 'Medium' : 'Low';
    const badge = document.getElementById('hira-preview-badge');
    if (badge) badge.textContent = `Init Score: ${init} (${band}) → Residual: ${res}`;
  }
  ['hira-like', 'hira-sev', 'hira-res-like', 'hira-res-sev'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', updateHiraPreview);
  });
  updateHiraPreview();

  document.getElementById('site-hira-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await createRecord({
      category: 'hira',
      project_id: window.__activeProjectId || null,
      record_date: todayIso(),
      title: document.getElementById('hira-title')?.value?.trim() || 'Safety Hazard Assessment',
      status: '',
      payload: {
        likelihood: Number(document.getElementById('hira-like')?.value || 3),
        severity: Number(document.getElementById('hira-sev')?.value || 4),
        residual_likelihood: Number(document.getElementById('hira-res-like')?.value || 1),
        residual_severity: Number(document.getElementById('hira-res-sev')?.value || 3),
        controls: document.getElementById('hira-controls')?.value || '',
      },
    });
  });

  async function createRecord(payload, onOk) {
    try {
      const res = await fetch('/api/site/records', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Save failed');
      records.unshift(data.record);
      renderAllSiteTables();
      showStatus(`Saved ${data.record.ref_no} (${data.record.status}).`);
      if (typeof onOk === 'function') onOk();
    } catch (err) {
      showStatus(err.message, true);
    }
  }

  document.getElementById('site-seed-btn')?.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/site/seed-samples', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_id: window.__activeProjectId || null }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Seed failed');
      await refreshRecords();
      showStatus(`Loaded ${data.created?.length || 0} starter site engineering logs.`);
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  document.getElementById('site-pdf-btn')?.addEventListener('click', async () => {
    try {
      const name = document.getElementById('ws-project-name')?.value || 'ConstructAI_Site';
      const res = await fetch('/api/site/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_name: name, records }),
      });
      if (!res.ok) throw new Error('Site PDF export failed');
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${name.replace(/\s+/g, '_')}_SiteReport.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  window.refreshSiteRecords = refreshRecords;
  window.getSiteOpsState = () => ({ recordsCount: records.length, qaFilter });
  window.getSiteAIContext = () => {
    const openQA = records.filter((r) => ['rfi', 'ncr', 'wir'].includes(r.record_type) && String(r.status || '').toLowerCase() !== 'closed');
    const pours = records.filter((r) => r.record_type === 'pour');
    const dprs = records.filter((r) => r.record_type === 'dpr');
    const hiras = records.filter((r) => r.record_type === 'hira');
    return {
      recordsCount: records.length,
      openIssues: openQA.length,
      pourCount: pours.length,
      latestCrew: Number(dprs[0]?.data?.total_crew || 0),
      records: records.slice(0, 20).map((r) => ({
        id: r.id,
        record_type: r.record_type,
        title: r.title,
        status: r.status,
        record_date: r.record_date,
        data: r.data,
      })),
      summary: {
        dpr_count: dprs.length,
        open_qa_titles: openQA.slice(0, 8).map((r) => `${r.record_type.toUpperCase()}: ${r.title}`),
        hira_count: hiras.length,
      },
    };
  };
  window.loadSiteOpsState = () => { refreshRecords(); };

  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail?.tabId === 'tab-site') refreshRecords();
  });

  loadChecklists();
  refreshRecords();
})();
