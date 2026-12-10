/* surveying.js — Total Station, Traverse Adjustment, Levelling RL, Contours & Cut/Fill UI */
(function () {
  'use strict';

  const panel = document.getElementById('panel-survey');
  if (!panel) return;

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));

  function defaultTraverseLegs() {
    return [
      { from_pt: 'A', to_pt: 'B', distance_m: 100.0, bearing: "000°00'00\"", angle: "90°00'00\"" },
      { from_pt: 'B', to_pt: 'C', distance_m: 80.2, bearing: "090°10'00\"", angle: "89°55'00\"" },
      { from_pt: 'C', to_pt: 'D', distance_m: 99.8, bearing: "180°05'00\"", angle: "90°05'00\"" },
      { from_pt: 'D', to_pt: 'A', distance_m: 80.0, bearing: "270°00'00\"", angle: "90°00'00\"" },
    ];
  }

  function defaultLevelRows() {
    return [
      { station: 'BM-1', chainage_m: 0, bs: '1.425', is_reading: '', fs: '', remarks: 'Permanent Bench Mark' },
      { station: 'Ch 20', chainage_m: 20, bs: '', is_reading: '1.180', fs: '', remarks: 'Road Centreline' },
      { station: 'TP-1', chainage_m: 45, bs: '1.685', is_reading: '', fs: '2.040', remarks: 'Turning Point 1' },
      { station: 'Ch 70', chainage_m: 70, bs: '', is_reading: '1.310', fs: '', remarks: 'Culvert Invert' },
      { station: 'BM-2', chainage_m: 100, bs: '', is_reading: '', fs: '1.520', remarks: 'Closing Peg' },
    ];
  }

  function defaultSpotPoints() {
    const pts = [];
    let k = 1;
    for (let ny = 0; ny <= 4; ny++) {
      for (let nx = 0; nx <= 4; nx++) {
        const e = 1000 + nx * 10;
        const n = 1000 + ny * 10;
        const z = Number((100.0 + 0.08 * nx * nx - 0.14 * ny + 0.45 * Math.sin(nx * 0.9 + ny * 0.6)).toFixed(3));
        pts.push({ id: `P${k++}`, e, n, z, code: 'TOPO' });
      }
    }
    return pts;
  }

  let traverseLegs = defaultTraverseLegs();
  let levelRows = defaultLevelRows();
  let spotPoints = defaultSpotPoints();

  let traverseResult = null;
  let levelResult = null;
  let surfaceResult = null;

  function showStatus(msg, isError = false) {
    const b = document.getElementById('surv-status-banner');
    if (!b) return;
    b.textContent = msg;
    b.hidden = !msg;
    b.style.borderInlineStartColor = isError ? 'var(--red)' : 'var(--secondary)';
    b.style.background = isError ? '#fef2f2' : '';
    b.style.color = isError ? '#991b1b' : '';
  }

  async function safeJson(res) {
    const txt = await res.text();
    try { return JSON.parse(txt); }
    catch (_) { throw new Error(`HTTP ${res.status}: non-JSON response`); }
  }

  // ── Sub-module switching ───────────────────────────────────────────────────
  const subBtns = panel.querySelectorAll('[data-surv-sub]');
  const subIds = ['traverse', 'levelling', 'earthwork', 'cogo'];
  function switchSub(target) {
    subBtns.forEach((b) => {
      const on = b.dataset.survSub === target;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', String(on));
    });
    subIds.forEach((id) => {
      const el = document.getElementById(`surv-sub-${id}`);
      if (el) el.hidden = id !== target;
    });
    requestAnimationFrame(() => {
      drawTraverseCanvas();
      drawLevelCanvas();
      drawEarthworkCanvas();
    });
  }
  subBtns.forEach((b) => b.addEventListener('click', () => switchSub(b.dataset.survSub)));

  // ── 1. Traverse Adjustment ─────────────────────────────────────────────────
  function renderTraverseTable() {
    const tbody = document.getElementById('trav-legs-body');
    if (!tbody) return;
    const mode = document.getElementById('trav-ang-mode')?.value || 'bearings';
    const computedLegs = traverseResult?.legs || [];
    tbody.innerHTML = traverseLegs.map((lg, i) => {
      const cl = computedLegs[i] || {};
      const valField = mode === 'bearings' ? 'bearing' : 'angle';
      return `<tr>
        <td><input type="text" value="${esc(lg.from_pt)}" data-tf="from_pt" data-ti="${i}" style="width:36px"/>→<input type="text" value="${esc(lg.to_pt)}" data-tf="to_pt" data-ti="${i}" style="width:36px"/></td>
        <td><input type="number" step="0.01" value="${esc(lg.distance_m)}" data-tf="distance_m" data-ti="${i}" style="width:62px"/></td>
        <td><input type="text" value="${esc(lg[valField] ?? '')}" data-tf="${valField}" data-ti="${i}" style="width:88px"/></td>
        <td>${cl.easting !== undefined ? Number(cl.easting).toFixed(2) : '—'}</td>
        <td>${cl.northing !== undefined ? Number(cl.northing).toFixed(2) : '—'}</td>
        <td><button type="button" class="cad-btn" data-tdel="${i}" aria-label="Remove leg ${i + 1}">✕</button></td>
      </tr>`;
    }).join('');
  }

  document.getElementById('trav-legs-body')?.addEventListener('input', (e) => {
    const inp = e.target;
    const i = Number(inp.dataset.ti);
    const f = inp.dataset.tf;
    if (!Number.isInteger(i) || !f || !traverseLegs[i]) return;
    traverseLegs[i][f] = f === 'distance_m' ? Number(inp.value || 0) : inp.value;
  });

  document.getElementById('trav-legs-body')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-tdel]');
    if (!btn || traverseLegs.length <= 2) return;
    traverseLegs.splice(Number(btn.dataset.tdel), 1);
    runTraverse();
  });

  document.getElementById('trav-add-leg')?.addEventListener('click', () => {
    const last = traverseLegs[traverseLegs.length - 1];
    traverseLegs.push({
      from_pt: last ? last.to_pt : 'S1',
      to_pt: `S${traverseLegs.length + 2}`,
      distance_m: 50.0,
      bearing: "090°00'00\"",
      angle: "90°00'00\"",
    });
    renderTraverseTable();
  });

  document.getElementById('trav-sample-btn')?.addEventListener('click', () => {
    traverseLegs = defaultTraverseLegs();
    runTraverse();
  });

  document.getElementById('trav-ang-mode')?.addEventListener('change', renderTraverseTable);

  async function runTraverse() {
    try {
      const payload = {
        legs: traverseLegs,
        start_e: Number(document.getElementById('trav-start-e')?.value || 1000),
        start_n: Number(document.getElementById('trav-start-n')?.value || 1000),
        method: document.getElementById('trav-method')?.value || 'bowditch',
        angle_mode: document.getElementById('trav-ang-mode')?.value || 'bearings',
        opening_bearing: document.getElementById('trav-open-bearing')?.value || "045°00'00\"",
        closed_loop: !!document.getElementById('trav-closed')?.checked,
      };
      const res = await fetch('/api/survey/traverse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Traverse computation failed');
      traverseResult = data.traverse;
      const set = (id, t) => { const el = document.getElementById(id); if (el) el.textContent = t; };
      set('trav-kpi-err', `${traverseResult.linear_misclosure_m.toFixed(3)} m`);
      set('trav-kpi-prec', traverseResult.relative_precision);
      const a = traverseResult.polygon || {};
      set('trav-kpi-area', `${Number(a.area_sqm || 0).toLocaleString()} m² (${a.area_acres || 0} ac)`);
      set('trav-kpi-perim', `${Number(a.perimeter_m || traverseResult.total_length_m || 0).toFixed(2)} m`);
      const notes = document.getElementById('trav-summary-notes');
      if (notes) {
        notes.textContent = `Method: ${traverseResult.method.toUpperCase()} | ΔE err: ${traverseResult.misclosure_e_m}m, ΔN err: ${traverseResult.misclosure_n_m}m | Post-closure: ${traverseResult.post_adjust_closure_m}m`;
      }
      renderTraverseTable();
      drawTraverseCanvas();
    } catch (err) {
      showStatus(err.message, true);
    }
  }
  document.getElementById('trav-run-btn')?.addEventListener('click', runTraverse);

  function drawTraverseCanvas() {
    const canvas = document.getElementById('trav-canvas');
    if (!canvas || !traverseResult?.legs?.length) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.clientWidth || 700;
    const h = canvas.clientHeight || 390;
    canvas.width = w * (window.devicePixelRatio || 1);
    canvas.height = h * (window.devicePixelRatio || 1);
    ctx.setTransform(window.devicePixelRatio || 1, 0, 0, window.devicePixelRatio || 1, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);

    const s0 = traverseResult.start_coord;
    const pts = [{ label: traverseResult.legs[0].from_pt, e: s0.easting, n: s0.northing }];
    const unadj = [{ e: s0.easting, n: s0.northing }];
    traverseResult.legs.forEach((lg) => {
      pts.push({ label: lg.to_pt, e: lg.easting, n: lg.northing });
      unadj.push({ e: lg.unadj_e, n: lg.unadj_n });
    });

    const allE = pts.map((p) => p.e).concat(unadj.map((p) => p.e));
    const allN = pts.map((p) => p.n).concat(unadj.map((p) => p.n));
    const minE = Math.min(...allE), maxE = Math.max(...allE);
    const minN = Math.min(...allN), maxN = Math.max(...allN);
    const span = Math.max(maxE - minE, maxN - minN, 1);
    const pad = 48;
    const scale = Math.min(w - 2 * pad, h - 2 * pad) / span;
    const cx = w * 0.5 - ((minE + maxE) * 0.5) * scale;
    const cy = h * 0.5 + ((minN + maxN) * 0.5) * scale;
    const tx = (e) => e * scale + cx;
    const ty = (n) => cy - n * scale;

    // Grid
    ctx.strokeStyle = 'rgba(148,163,184,0.12)';
    ctx.lineWidth = 1;
    for (let gx = 40; gx < w; gx += 60) {
      ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke();
    }
    for (let gy = 40; gy < h; gy += 60) {
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke();
    }

    // Polygon fill
    if (traverseResult.closed_loop) {
      ctx.beginPath();
      pts.forEach((p, idx) => idx === 0 ? ctx.moveTo(tx(p.e), ty(p.n)) : ctx.lineTo(tx(p.e), ty(p.n)));
      ctx.closePath();
      ctx.fillStyle = 'rgba(34, 197, 94, 0.12)';
      ctx.fill();
    }

    // Unadjusted dashed line
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = '#f59e0b';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    unadj.forEach((p, idx) => idx === 0 ? ctx.moveTo(tx(p.e), ty(p.n)) : ctx.lineTo(tx(p.e), ty(p.n)));
    ctx.stroke();
    ctx.restore();

    // Adjusted traverse lines
    ctx.strokeStyle = '#22c55e';
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    pts.forEach((p, idx) => idx === 0 ? ctx.moveTo(tx(p.e), ty(p.n)) : ctx.lineTo(tx(p.e), ty(p.n)));
    ctx.stroke();

    // Station markers & labels
    pts.forEach((p, idx) => {
      if (idx === pts.length - 1 && traverseResult.closed_loop) return;
      const x = tx(p.e), y = ty(p.n);
      ctx.fillStyle = '#38bdf8';
      ctx.beginPath();
      ctx.arc(x, y, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#f8fafc';
      ctx.font = 'bold 11px Segoe UI, sans-serif';
      ctx.fillText(`${p.label} (${p.e.toFixed(1)}, ${p.n.toFixed(1)})`, x + 8, y - 6);
    });

    // North arrow
    ctx.fillStyle = '#e2e8f0';
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(w - 32, 52); ctx.lineTo(w - 32, 18);
    ctx.lineTo(w - 38, 28); ctx.moveTo(w - 32, 18); ctx.lineTo(w - 26, 28);
    ctx.stroke();
    ctx.font = 'bold 12px Segoe UI, sans-serif';
    ctx.fillText('N', w - 36, 66);
  }

  // ── 2. Levelling & RL Sheet ────────────────────────────────────────────────
  function renderLevelTable() {
    const tbody = document.getElementById('lvl-rows-body');
    if (!tbody) return;
    const computed = levelResult?.rows || [];
    tbody.innerHTML = levelRows.map((r, i) => {
      const cr = computed[i] || {};
      return `<tr>
        <td><input type="text" value="${esc(r.station)}" data-lf="station" data-li="${i}" style="width:52px"/></td>
        <td><input type="number" step="1" value="${esc(r.chainage_m)}" data-lf="chainage_m" data-li="${i}" style="width:46px"/></td>
        <td><input type="number" step="0.001" value="${esc(r.bs)}" data-lf="bs" data-li="${i}" style="width:56px"/></td>
        <td><input type="number" step="0.001" value="${esc(r.is_reading)}" data-lf="is_reading" data-li="${i}" style="width:56px"/></td>
        <td><input type="number" step="0.001" value="${esc(r.fs)}" data-lf="fs" data-li="${i}" style="width:56px"/></td>
        <td><strong>${cr.adj_rl !== undefined ? Number(cr.adj_rl).toFixed(3) : '—'}</strong></td>
        <td><button type="button" class="cad-btn" data-ldel="${i}" aria-label="Remove station ${i + 1}">✕</button></td>
      </tr>`;
    }).join('');
  }

  document.getElementById('lvl-rows-body')?.addEventListener('input', (e) => {
    const inp = e.target;
    const i = Number(inp.dataset.li);
    const f = inp.dataset.lf;
    if (!Number.isInteger(i) || !f || !levelRows[i]) return;
    levelRows[i][f] = inp.value;
  });

  document.getElementById('lvl-rows-body')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-ldel]');
    if (!btn || levelRows.length <= 2) return;
    levelRows.splice(Number(btn.dataset.ldel), 1);
    runLevelling();
  });

  document.getElementById('lvl-add-row')?.addEventListener('click', () => {
    const lastCh = Number(levelRows[levelRows.length - 1]?.chainage_m || 0);
    levelRows.push({ station: `Pt-${levelRows.length}`, chainage_m: lastCh + 25, bs: '', is_reading: '1.400', fs: '', remarks: '' });
    renderLevelTable();
  });

  async function runLevelling() {
    try {
      const cbm = document.getElementById('lvl-closing-bm')?.value;
      const res = await fetch('/api/survey/levelling', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rows: levelRows,
          benchmark_rl: Number(document.getElementById('lvl-bm')?.value || 100),
          closing_bm: cbm !== '' && cbm !== undefined ? Number(cbm) : null,
          route_km: Number(document.getElementById('lvl-km')?.value || 0.5),
          method: document.getElementById('lvl-method')?.value || 'hi',
        }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Levelling failed');
      levelResult = data.levelling;
      const chk = document.getElementById('lvl-check-banner');
      if (chk) {
        const ok = levelResult.arithmetic_check_passed;
        chk.innerHTML = `<strong>Arithmetic Check (${ok ? 'PASSED ✅' : 'FAILED ❌'}):</strong> ΣBS − ΣFS = <strong>${levelResult.sum_bs_minus_fs.toFixed(4)} m</strong> &nbsp;|&nbsp; ΣRise − ΣFall = <strong>${levelResult.sum_rise_minus_fall.toFixed(4)} m</strong> &nbsp;|&nbsp; Last − First RL = <strong>${levelResult.last_minus_first_rl.toFixed(4)} m</strong> &nbsp;|&nbsp; Misclosure: <strong>${levelResult.misclosure_mm} mm</strong> (Allowable: ${levelResult.allowable_mm} mm)`;
      }
      renderLevelTable();
      drawLevelCanvas();
    } catch (err) {
      showStatus(err.message, true);
    }
  }
  document.getElementById('lvl-run-btn')?.addEventListener('click', runLevelling);

  function drawLevelCanvas() {
    const canvas = document.getElementById('lvl-canvas');
    if (!canvas || !levelResult?.rows?.length) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.clientWidth || 700;
    const h = canvas.clientHeight || 330;
    canvas.width = w * (window.devicePixelRatio || 1);
    canvas.height = h * (window.devicePixelRatio || 1);
    ctx.setTransform(window.devicePixelRatio || 1, 0, 0, window.devicePixelRatio || 1, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);

    const pts = levelResult.rows.map((r, i) => ({
      ch: r.chainage_m !== '' ? Number(r.chainage_m) : i * 25,
      rl: Number(r.adj_rl),
      stn: r.station,
    }));
    const minCh = Math.min(...pts.map((p) => p.ch));
    const maxCh = Math.max(...pts.map((p) => p.ch), minCh + 1);
    const minRl = Math.min(...pts.map((p) => p.rl)) - 0.5;
    const maxRl = Math.max(...pts.map((p) => p.rl)) + 0.5;

    const padL = 58, padR = 30, padT = 30, padB = 42;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const px = (ch) => padL + ((ch - minCh) / (maxCh - minCh)) * plotW;
    const py = (rl) => padT + plotH - ((rl - minRl) / (maxRl - minRl)) * plotH;

    // Datum & Elevation Grid
    ctx.strokeStyle = 'rgba(148,163,184,0.16)';
    ctx.fillStyle = '#94a3b8';
    ctx.font = '11px Segoe UI, sans-serif';
    for (let k = 0; k <= 4; k++) {
      const z = minRl + (k / 4) * (maxRl - minRl);
      const y = py(z);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      ctx.fillText(`${z.toFixed(2)}m`, 8, y + 4);
    }

    // Ground fill polygon
    ctx.beginPath();
    pts.forEach((p, idx) => idx === 0 ? ctx.moveTo(px(p.ch), py(p.rl)) : ctx.lineTo(px(p.ch), py(p.rl)));
    ctx.lineTo(px(pts[pts.length - 1].ch), padT + plotH);
    ctx.lineTo(px(pts[0].ch), padT + plotH);
    ctx.closePath();
    ctx.fillStyle = 'rgba(14, 165, 233, 0.16)';
    ctx.fill();

    // Profile Line
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    pts.forEach((p, idx) => idx === 0 ? ctx.moveTo(px(p.ch), py(p.rl)) : ctx.lineTo(px(p.ch), py(p.rl)));
    ctx.stroke();

    pts.forEach((p) => {
      const x = px(p.ch), y = py(p.rl);
      ctx.strokeStyle = 'rgba(148,163,184,0.35)';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, padT + plotH); ctx.stroke();
      ctx.fillStyle = '#f59e0b';
      ctx.beginPath(); ctx.arc(x, y, 4.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(`${p.rl.toFixed(3)}`, x - 16, y - 8);
      ctx.fillStyle = '#94a3b8';
      ctx.fillText(`${p.stn}`, x - 14, padT + plotH + 16);
    });
  }

  // ── 3. Contours & Cut/Fill Earthwork ───────────────────────────────────────
  function renderSpotPointsTable() {
    const tbody = document.getElementById('ew-pts-body');
    const cnt = document.getElementById('ew-pts-count');
    if (cnt) cnt.textContent = String(spotPoints.length);
    if (!tbody) return;
    tbody.innerHTML = spotPoints.slice(0, 120).map((p, i) => `<tr>
      <td><input type="text" value="${esc(p.id)}" data-ef="id" data-ei="${i}" style="width:48px"/></td>
      <td><input type="number" step="0.1" value="${p.e}" data-ef="e" data-ei="${i}" style="width:64px"/></td>
      <td><input type="number" step="0.1" value="${p.n}" data-ef="n" data-ei="${i}" style="width:64px"/></td>
      <td><input type="number" step="0.01" value="${p.z}" data-ef="z" data-ei="${i}" style="width:62px"/></td>
      <td><button type="button" class="cad-btn" data-edel="${i}" aria-label="Delete point ${esc(p.id)}">✕</button></td>
    </tr>`).join('');
  }

  document.getElementById('ew-pts-body')?.addEventListener('input', (e) => {
    const inp = e.target;
    const i = Number(inp.dataset.ei);
    const f = inp.dataset.ef;
    if (!Number.isInteger(i) || !f || !spotPoints[i]) return;
    spotPoints[i][f] = f === 'id' ? inp.value : Number(inp.value || 0);
  });

  document.getElementById('ew-pts-body')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-edel]');
    if (!btn || spotPoints.length <= 3) return;
    spotPoints.splice(Number(btn.dataset.edel), 1);
    runEarthwork();
  });

  document.getElementById('ew-add-pt')?.addEventListener('click', () => {
    const base = spotPoints[spotPoints.length - 1] || { e: 1000, n: 1000, z: 100 };
    spotPoints.push({ id: `P${spotPoints.length + 1}`, e: base.e + 5, n: base.n, z: base.z, code: 'SPOT' });
    renderSpotPointsTable();
  });

  document.getElementById('ew-sample-btn')?.addEventListener('click', () => {
    spotPoints = defaultSpotPoints();
    runEarthwork();
  });

  async function runEarthwork() {
    try {
      const drlRaw = document.getElementById('ew-design-rl')?.value;
      const res = await fetch('/api/survey/contours-earthwork', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          points: spotPoints,
          contour_interval: Number(document.getElementById('ew-ci')?.value || 0.5),
          design_rl: drlRaw !== '' && drlRaw !== undefined ? Number(drlRaw) : null,
          slope_x: Number(document.getElementById('ew-sx')?.value || 0),
          slope_y: Number(document.getElementById('ew-sy')?.value || 0),
          swell_factor: Number(document.getElementById('ew-swell')?.value || 1.15),
          shrinkage_factor: Number(document.getElementById('ew-shrink')?.value || 0.90),
          grid_n: 26,
        }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Surface error');
      surfaceResult = data.surface;
      const ew = surfaceResult.earthwork || {};
      const st = surfaceResult.elevation_stats || {};
      const set = (id, t) => { const el = document.getElementById(id); if (el) el.textContent = t; };
      set('ew-kpi-cut', `${Number(ew.cut_bank_m3 || 0).toLocaleString()} m³`);
      set('ew-kpi-fill', `${Number(ew.fill_compacted_m3 || 0).toLocaleString()} m³`);
      set('ew-kpi-net', `${Number(ew.net_balance_m3 || 0) >= 0 ? '+' : ''}${Number(ew.net_balance_m3 || 0).toLocaleString()} m³`);
      set('ew-kpi-range', `${st.min_rl}–${st.max_rl}m (${surfaceResult.plan_area_sqm} m²)`);
      renderSpotPointsTable();
      drawEarthworkCanvas();
    } catch (err) {
      showStatus(err.message, true);
    }
  }
  document.getElementById('ew-run-btn')?.addEventListener('click', runEarthwork);

  function drawEarthworkCanvas() {
    const canvas = document.getElementById('ew-canvas');
    if (!canvas || !surfaceResult?.grid) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.clientWidth || 700;
    const h = canvas.clientHeight || 400;
    canvas.width = w * (window.devicePixelRatio || 1);
    canvas.height = h * (window.devicePixelRatio || 1);
    ctx.setTransform(window.devicePixelRatio || 1, 0, 0, window.devicePixelRatio || 1, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);

    const b = surfaceResult.bounds;
    const g = surfaceResult.grid;
    const spanE = Math.max(1e-3, b.max_e - b.min_e);
    const spanN = Math.max(1e-3, b.max_n - b.min_n);
    const pad = 42;
    const scale = Math.min((w - 2 * pad) / spanE, (h - 2 * pad) / spanN);
    const ox = (w - spanE * scale) * 0.5;
    const oy = (h + spanN * scale) * 0.5;
    const tx = (e) => ox + (e - b.min_e) * scale;
    const ty = (n) => oy - (n - b.min_n) * scale;

    // Cut/Fill Heatmap Cells
    const cw = spanE * scale / Math.max(1, g.nx - 1);
    const ch = spanN * scale / Math.max(1, g.ny - 1);
    const maxAbs = Math.max(0.25, ...g.diff_z.flat().map((v) => Math.abs(v)));

    for (let j = 0; j < g.ny - 1; j++) {
      for (let i = 0; i < g.nx - 1; i++) {
        const dz = g.diff_z[j][i];
        const alpha = Math.min(0.65, 0.12 + 0.55 * (Math.abs(dz) / maxAbs));
        ctx.fillStyle = dz >= 0 ? `rgba(239, 68, 68, ${alpha.toFixed(2)})` : `rgba(56, 189, 248, ${alpha.toFixed(2)})`;
        ctx.fillRect(tx(g.xs[i]), ty(g.ys[j + 1]), cw + 0.6, ch + 0.6);
      }
    }

    // Contour Lines
    (surfaceResult.contours || []).forEach((c) => {
      ctx.strokeStyle = c.major ? '#facc15' : 'rgba(226, 232, 240, 0.55)';
      ctx.lineWidth = c.major ? 2.0 : 1.0;
      ctx.beginPath();
      c.segments.forEach((seg) => {
        ctx.moveTo(tx(seg[0][0]), ty(seg[0][1]));
        ctx.lineTo(tx(seg[1][0]), ty(seg[1][1]));
      });
      ctx.stroke();
      if (c.major && c.segments.length) {
        const s0 = c.segments[Math.floor(c.segments.length / 2)][0];
        ctx.fillStyle = '#fef08a';
        ctx.font = 'bold 10px Segoe UI, sans-serif';
        ctx.fillText(`${c.elevation}m`, tx(s0[0]) + 3, ty(s0[1]) - 3);
      }
    });

    // Spot level dots
    (surfaceResult.points || []).slice(0, 120).forEach((p) => {
      const x = tx(p.e), y = ty(p.n);
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
      if ((surfaceResult.points || []).length <= 45) {
        ctx.fillStyle = '#e2e8f0';
        ctx.font = '10px Segoe UI, sans-serif';
        ctx.fillText(`${p.z.toFixed(2)}`, x + 3, y - 2);
      }
    });

    // Legend
    ctx.fillStyle = '#ef4444'; ctx.fillRect(14, h - 22, 12, 10);
    ctx.fillStyle = '#e2e8f0'; ctx.font = '11px Segoe UI, sans-serif'; ctx.fillText('Cut Zone', 30, h - 13);
    ctx.fillStyle = '#38bdf8'; ctx.fillRect(96, h - 22, 12, 10);
    ctx.fillStyle = '#e2e8f0'; ctx.fillText('Fill Zone', 112, h - 13);
    ctx.fillStyle = '#facc15'; ctx.fillRect(178, h - 18, 16, 2);
    ctx.fillStyle = '#e2e8f0'; ctx.fillText(`Major Contour (CI=${surfaceResult.contour_interval_m}m)`, 200, h - 13);
  }

  // ── 4. Total Station Import + DXF & PDF Exports ────────────────────────────
  document.getElementById('surv-file-input')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await fetch('/api/survey/import', { method: 'POST', body: fd });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Survey import failed');
      spotPoints = data.points || [];
      switchSub('earthwork');
      await runEarthwork();
      showStatus(`Imported ${data.count} survey points (${data.format}) from ${file.name}.`);
      window.buildxCloud?.recordUpload?.({
        module: 'survey',
        fileName: file.name,
        fileType: file.type || 'text/plain',
        sizeBytes: file.size || 0,
        summary: `Imported ${data.count} survey points (${data.format})`,
        payloadObj: { kind: 'survey_points', project_name: file.name, points: data.points },
      });
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  document.getElementById('surv-export-dxf')?.addEventListener('click', async () => {
    try {
      const name = document.getElementById('trav-project-name')?.value || 'ConstructAI_Survey';
      const payload = {
        project_name: name,
        points: surfaceResult?.points || spotPoints,
        contours: surfaceResult?.contours || [],
        traverse_points: traverseResult?.points || [],
      };
      const res = await fetch('/api/survey/export-dxf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Survey DXF export failed');
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${name.replace(/\s+/g, '_')}_Survey.dxf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  document.getElementById('surv-export-pdf')?.addEventListener('click', async () => {
    try {
      const name = document.getElementById('trav-project-name')?.value || 'ConstructAI_Survey';
      const payload = {
        project_name: name,
        traverse: traverseResult || {},
        levelling: levelResult || {},
        earthwork: surfaceResult?.earthwork || {},
        elevation_stats: surfaceResult?.elevation_stats || {},
        plan_area_sqm: surfaceResult?.plan_area_sqm || 0,
      };
      const res = await fetch('/api/survey/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Survey PDF export failed');
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${name.replace(/\s+/g, '_')}_SurveyReport.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  // ── 5. COGO Inverse & Polar Stadia Forms ───────────────────────────────────
  document.getElementById('cogo-inv-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const res = await fetch('/api/survey/cogo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: 'inverse',
          e1: Number(document.getElementById('inv-e1')?.value || 0),
          n1: Number(document.getElementById('inv-n1')?.value || 0),
          rl1: Number(document.getElementById('inv-z1')?.value || 0),
          e2: Number(document.getElementById('inv-e2')?.value || 0),
          n2: Number(document.getElementById('inv-n2')?.value || 0),
          rl2: Number(document.getElementById('inv-z2')?.value || 0),
        }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'COGO error');
      const c = data.cogo;
      const out = document.getElementById('cogo-inv-out');
      if (out) {
        out.hidden = false;
        out.innerHTML = `<strong>Horizontal Dist:</strong> ${c.horizontal_dist_m} m | <strong>Slope Dist:</strong> ${c.slope_dist_m} m | <strong>Grade:</strong> ${c.grade_pct}%<br>
          <strong>WCB:</strong> ${esc(c.wcb_dms)} (${c.wcb_deg.toFixed(4)}°) | <strong>Quadrant:</strong> ${esc(c.quadrant_bearing)}`;
      }
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  document.getElementById('cogo-polar-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const res = await fetch('/api/survey/cogo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: 'polar',
          station_e: Number(document.getElementById('pol-e')?.value || 0),
          station_n: Number(document.getElementById('pol-n')?.value || 0),
          station_rl: Number(document.getElementById('pol-rl')?.value || 0),
          hi: Number(document.getElementById('pol-hi')?.value || 1.5),
          ht: Number(document.getElementById('pol-ht')?.value || 1.5),
          slope_dist: Number(document.getElementById('pol-sd')?.value || 50),
          bearing: document.getElementById('pol-brg')?.value || '045',
          vert_angle: document.getElementById('pol-va')?.value || '0',
          angle_type: document.getElementById('pol-vmode')?.value || 'vertical',
          curvature_refraction: !!document.getElementById('pol-ccr')?.checked,
        }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') throw new Error(data.error || 'Polar reduction error');
      const c = data.cogo;
      const out = document.getElementById('cogo-polar-out');
      if (out) {
        out.hidden = false;
        out.innerHTML = `<strong>Target Coordinates:</strong> Easting <strong>${c.easting} m</strong> · Northing <strong>${c.northing} m</strong> · <strong>RL ${c.rl} m</strong><br>
          Horizontal Dist: ${c.horizontal_dist_m} m | ΔZ Stadia: ${c.vertical_comp_m} m | Curvature/Refraction: ${c.curvature_refraction_m} m`;
      }
    } catch (err) {
      showStatus(err.message, true);
    }
  });

  window.getSurveyState = () => ({
    project_name: document.getElementById('trav-project-name')?.value || 'ConstructAI Site Survey',
    traverseLegs,
    levelRows,
    spotPoints,
  });

  window.getSurveyAIContext = () => ({
    project_name: document.getElementById('trav-project-name')?.value || 'ConstructAI Site Survey',
    traverse: traverseResult || {},
    levelling: levelResult || {},
    earthwork: surfaceResult || {},
    counts: {
      traverse_legs: traverseLegs.length,
      level_stations: levelRows.length,
      spot_levels: spotPoints.length,
    },
  });

  window.loadSurveyState = (st) => {
    if (!st || typeof st !== 'object') return;
    if (Array.isArray(st.traverseLegs) && st.traverseLegs.length) traverseLegs = st.traverseLegs;
    if (Array.isArray(st.levelRows) && st.levelRows.length) levelRows = st.levelRows;
    if (Array.isArray(st.spotPoints) && st.spotPoints.length) spotPoints = st.spotPoints;
    const pInp = document.getElementById('trav-project-name');
    if (pInp && st.project_name) pInp.value = st.project_name;
    runTraverse();
    runLevelling();
    runEarthwork();
  };

  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail?.tabId === 'tab-survey') {
      requestAnimationFrame(() => {
        drawTraverseCanvas();
        drawLevelCanvas();
        drawEarthworkCanvas();
      });
    }
  });

  runTraverse();
  runLevelling();
  runEarthwork();
})();
