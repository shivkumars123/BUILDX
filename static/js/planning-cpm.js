/* planning-cpm.js — Independent MS Project & Asta Powerproject Planning Studio */
(function () {
  'use strict';

  const ganttCanvas = document.getElementById('gantt-canvas');
  const scurveCanvas = document.getElementById('scurve-canvas');
  if (!ganttCanvas) return;

  const PRESETS = {
    residential: [
      { id: '1', name: 'Site Clearing & Excavation', phase: 'Substructure', line_group: 'Substructure', duration_days: 14, opt_days: 10, pess_days: 20, predecessors: [], crew_size: 8, cost: 240000, actual_cost: 255000, progress: 100 },
      { id: '2', name: 'PCC & Isolated Footings', phase: 'Substructure', line_group: 'Substructure', duration_days: 21, opt_days: 16, pess_days: 28, predecessors: ['1FS'], crew_size: 12, cost: 680000, actual_cost: 710000, progress: 100 },
      { id: '3', name: 'Plinth Beam & Backfill', phase: 'Substructure', line_group: 'Substructure', duration_days: 15, opt_days: 12, pess_days: 20, predecessors: ['2SS+12'], crew_size: 10, cost: 420000, actual_cost: 350000, progress: 85 },
      { id: '4', name: 'GF Columns & Slab Formwork', phase: 'Superstructure', line_group: 'Ground Floor', duration_days: 24, opt_days: 18, pess_days: 32, predecessors: ['3FS'], crew_size: 14, cost: 1150000, actual_cost: 620000, progress: 55 },
      { id: '5', name: 'GF Concrete Pour & Deshutter', phase: 'Superstructure', line_group: 'Ground Floor', duration_days: 10, opt_days: 8, pess_days: 14, predecessors: ['4SS+16'], crew_size: 10, cost: 340000, actual_cost: 0, progress: 0 },
      { id: '6', name: 'FF Columns & Roof Slab', phase: 'Superstructure', line_group: 'First Floor', duration_days: 28, opt_days: 22, pess_days: 36, predecessors: ['5FS+3'], crew_size: 14, cost: 1200000, actual_cost: 0, progress: 0 },
      { id: '7', name: 'GF/FF Brick & AAC Masonry', phase: 'Masonry', line_group: 'Ground Floor', duration_days: 28, opt_days: 22, pess_days: 38, predecessors: ['5FS'], crew_size: 10, cost: 650000, actual_cost: 0, progress: 0 },
      { id: '8', name: 'MEP Plumbing & Electrical Rough', phase: 'MEP', line_group: 'First Floor', duration_days: 24, opt_days: 18, pess_days: 32, predecessors: ['7SS+7'], crew_size: 8, cost: 520000, actual_cost: 0, progress: 0 },
      { id: '9', name: 'Internal & External Plaster', phase: 'Finishing', line_group: 'Finishing', duration_days: 24, opt_days: 20, pess_days: 32, predecessors: ['8FF-4'], crew_size: 12, cost: 480000, actual_cost: 0, progress: 0 },
      { id: '10', name: 'Flooring, Tiles & Waterproofing', phase: 'Finishing', line_group: 'Finishing', duration_days: 22, opt_days: 18, pess_days: 28, predecessors: ['9FS'], crew_size: 10, cost: 740000, actual_cost: 0, progress: 0 },
      { id: '11', name: 'Paint, Doors & Handover QA', phase: 'Commissioning', line_group: 'Handover', duration_days: 14, opt_days: 10, pess_days: 20, predecessors: ['10SS+10'], crew_size: 8, cost: 320000, actual_cost: 0, progress: 0 },
    ],
    commercial: [
      { id: '1', name: 'Geotech, Shoring & Bulk Excavation', phase: 'Substructure', line_group: 'Basement', duration_days: 30, opt_days: 24, pess_days: 42, predecessors: [], crew_size: 16, cost: 1800000, actual_cost: 1920000, progress: 100 },
      { id: '2', name: 'Raft Foundation & Basement Slab', phase: 'Substructure', line_group: 'Basement', duration_days: 42, opt_days: 34, pess_days: 54, predecessors: ['1SS+15'], crew_size: 20, cost: 4200000, actual_cost: 2700000, progress: 65 },
      { id: '3', name: 'RCC Core & Columns (G to +2)', phase: 'Superstructure', line_group: 'Podium G-+2', duration_days: 55, opt_days: 45, pess_days: 70, predecessors: ['2FS'], crew_size: 22, cost: 5400000, actual_cost: 1100000, progress: 20 },
      { id: '4', name: 'RCC Core & Slabs (+3 to Terrace)', phase: 'Superstructure', line_group: 'Tower +3-+4', duration_days: 55, opt_days: 45, pess_days: 72, predecessors: ['3SS+25'], crew_size: 22, cost: 5600000, actual_cost: 0, progress: 0 },
      { id: '5', name: 'Facade Glazing & Blockwork', phase: 'Envelope', line_group: 'Podium G-+2', duration_days: 50, opt_days: 40, pess_days: 65, predecessors: ['3FF-5'], crew_size: 14, cost: 3800000, actual_cost: 0, progress: 0 },
      { id: '6', name: 'HVAC, Fire & Lift Shafts', phase: 'MEP', line_group: 'Tower +3-+4', duration_days: 60, opt_days: 50, pess_days: 78, predecessors: ['4SS+15'], crew_size: 16, cost: 4500000, actual_cost: 0, progress: 0 },
      { id: '7', name: 'Interior Fit-Out & Testing', phase: 'Finishing', line_group: 'Handover', duration_days: 40, opt_days: 32, pess_days: 52, predecessors: ['5FS', '6FS'], crew_size: 18, cost: 3200000, actual_cost: 0, progress: 0 },
    ],
    infra: [
      { id: '1', name: 'Topographic Survey & Setting Out', phase: 'Survey', line_group: 'Chainage 0–2km', duration_days: 10, opt_days: 8, pess_days: 14, predecessors: [], crew_size: 6, cost: 180000, actual_cost: 180000, progress: 100 },
      { id: '2', name: 'Earthwork Cut & Fill Embankment', phase: 'Earthwork', line_group: 'Chainage 0–2km', duration_days: 28, opt_days: 22, pess_days: 38, predecessors: ['1FS'], crew_size: 14, cost: 1450000, actual_cost: 760000, progress: 50 },
      { id: '3', name: 'Box Culvert & Wing Walls RCC', phase: 'Structures', line_group: 'Structure KM 1.2', duration_days: 34, opt_days: 28, pess_days: 44, predecessors: ['1FS'], crew_size: 12, cost: 2100000, actual_cost: 650000, progress: 30 },
      { id: '4', name: 'GSB & WMM Sub-base Compaction', phase: 'Pavement', line_group: 'Chainage 0–2km', duration_days: 22, opt_days: 18, pess_days: 30, predecessors: ['2SS+14', '3FS'], crew_size: 12, cost: 1650000, actual_cost: 0, progress: 0 },
      { id: '5', name: 'DBM & Bituminous Wearing Course', phase: 'Pavement', line_group: 'Chainage 2–5km', duration_days: 16, opt_days: 13, pess_days: 22, predecessors: ['4SS+8'], crew_size: 10, cost: 2300000, actual_cost: 0, progress: 0 },
      { id: '6', name: 'Road Furniture, Markings & QA', phase: 'Safety', line_group: 'Chainage 2–5km', duration_days: 10, opt_days: 8, pess_days: 14, predecessors: ['5FS'], crew_size: 6, cost: 420000, actual_cost: 0, progress: 0 },
    ],
  };

  const TRADE_COLORS = ['#38bdf8', '#22c55e', '#f59e0b', '#c084fc', '#fb7185', '#2dd4bf', '#a3e635'];

  let tasks = JSON.parse(JSON.stringify(PRESETS.residential));
  let baselineMap = null;
  let levelResources = false;
  let cpmResult = null;
  let zoomMode = 'week'; // 'day' | 'week' | 'month'
  let viewMode = 'gantt'; // 'gantt' | 'asta' | 'lob' | 'histogram'

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function getStartDate() {
    const inp = document.getElementById('plan-start-date');
    if (inp && inp.value) return inp.value;
    const today = new Date().toISOString().slice(0, 10);
    if (inp) inp.value = today;
    return today;
  }

  function getSchedulePayload() {
    const statusRaw = document.getElementById('plan-status-day')?.value;
    const pertRaw = document.getElementById('plan-pert-target')?.value;
    return {
      tasks,
      start_date: getStartDate(),
      project_name: document.getElementById('plan-project-name')?.value || 'ConstructAI_Schedule',
      work_days_per_week: Number(document.getElementById('plan-calendar')?.value || 6),
      status_day: statusRaw !== undefined && statusRaw !== '' ? Number(statusRaw) : null,
      max_workers: Number(document.getElementById('plan-max-workers')?.value || 0),
      level_resources: levelResources,
      baseline: baselineMap,
      pert_target_days: pertRaw !== undefined && pertRaw !== '' ? Number(pertRaw) : null,
    };
  }

  async function recalcCPM() {
    try {
      const res = await fetch('/api/planning/cpm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getSchedulePayload()),
      });
      const data = await res.json();
      if (data.status === 'success') {
        cpmResult = data.schedule;
        renderAll();
      }
    } catch (e) {
      console.warn('CPM API error', e);
    }
  }

  function renderTable() {
    const tbody = document.getElementById('plan-tasks-body');
    if (!tbody || !cpmResult) return;
    tbody.innerHTML = '';

    cpmResult.tasks.forEach((t, idx) => {
      const raw = tasks[idx] || {};
      const blText = t.bl_ef !== null && t.bl_ef !== undefined
        ? ` / <span style="color:${t.delay_days > 0 ? '#ef4444' : '#22c55e'}">${t.delay_days > 0 ? '+' : ''}${t.delay_days}d</span>`
        : '';
      const predDisplay = t.pred_expr !== undefined ? t.pred_expr : (t.predecessors || []).join(',');
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${esc(t.id)}</strong></td>
        <td><input type="text" value="${esc(t.name)}" data-field="name" data-idx="${idx}" style="min-width:170px;width:100%"/></td>
        <td><input type="text" value="${esc(raw.line_group || t.line_group || t.phase)}" data-field="line_group" data-idx="${idx}" style="width:110px"/></td>
        <td><input type="number" min="1" max="365" value="${t.duration_days}" data-field="duration_days" data-idx="${idx}" style="width:62px"/></td>
        <td style="white-space:nowrap">
          <input type="number" min="1" max="365" value="${raw.opt_days ?? t.opt_days}" data-field="opt_days" data-idx="${idx}" style="width:48px" title="Optimistic O"/>–
          <input type="number" min="1" max="500" value="${raw.pess_days ?? t.pess_days}" data-field="pess_days" data-idx="${idx}" style="width:48px" title="Pessimistic P"/>
        </td>
        <td><input type="text" value="${esc(predDisplay)}" placeholder="e.g. 1SS+3" data-field="predecessors" data-idx="${idx}" style="width:92px"/></td>
        <td><input type="number" min="0" max="200" value="${t.crew_size}" data-field="crew_size" data-idx="${idx}" style="width:52px"/></td>
        <td><input type="number" min="0" step="10000" value="${t.cost}" data-field="cost" data-idx="${idx}" style="width:92px"/></td>
        <td><input type="number" min="0" step="10000" value="${t.actual_cost}" data-field="actual_cost" data-idx="${idx}" style="width:92px"/></td>
        <td><input type="number" min="0" max="100" value="${t.progress}" data-field="progress" data-idx="${idx}" style="width:54px"/></td>
        <td style="white-space:nowrap">${t.es}–${t.ef}d</td>
        <td style="white-space:nowrap">${t.float_days}d${blText}</td>
        <td><span class="status-pill ${t.is_critical ? 'status-crit' : 'status-info'}">${t.is_critical ? 'CRIT' : 'OK'}</span></td>
        <td><button type="button" class="btn btn-sm" style="background:#fee2e2;color:#991b1b" data-del="${idx}" aria-label="Delete task ${esc(t.name)}">✕</button></td>`;
      tbody.appendChild(tr);
    });

    tbody.querySelectorAll('input').forEach((inp) => {
      inp.addEventListener('change', () => {
        const idx = Number(inp.dataset.idx);
        const field = inp.dataset.field;
        if (!tasks[idx]) return;
        if (field === 'predecessors') {
          tasks[idx].predecessors = inp.value.split(',').map((s) => s.trim()).filter(Boolean);
        } else if (['duration_days', 'cost', 'actual_cost', 'progress', 'crew_size', 'opt_days', 'pess_days'].includes(field)) {
          tasks[idx][field] = Number(inp.value || 0);
          if (field === 'progress' && (tasks[idx].actual_cost === undefined || tasks[idx].actual_cost === 0)) {
            tasks[idx].actual_cost = Math.round((tasks[idx].cost || 0) * (tasks[idx].progress / 100));
          }
        } else {
          tasks[idx][field] = inp.value;
          if (field === 'line_group') tasks[idx].phase = inp.value;
        }
        recalcCPM();
      });
    });

    tbody.querySelectorAll('[data-del]').forEach((btn) => {
      btn.addEventListener('click', () => {
        tasks.splice(Number(btn.dataset.del), 1);
        recalcCPM();
      });
    });
  }

  function renderKPIs() {
    if (!cpmResult) return;
    const totalDur = cpmResult.total_duration_days || 0;
    const critCount = (cpmResult.critical_path_ids || []).length;
    const totalCost = cpmResult.total_cost || 0;
    const weightedProg = cpmResult.tasks.reduce((a, t) => a + t.progress * t.duration_days, 0) /
      Math.max(1, cpmResult.tasks.reduce((a, t) => a + t.duration_days, 0));

    const bl = cpmResult.baseline_summary || {};
    const blVar = bl.has_baseline ? ` (${bl.variance_days >= 0 ? '+' : ''}${bl.variance_days}d BL)` : '';
    const evm = cpmResult.evm || {};
    const pert = cpmResult.pert || {};
    const res = cpmResult.resources || {};

    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('plan-kpi-dur', `${totalDur}d${blVar}`);
    set('plan-kpi-crit', `${critCount} / ${cpmResult.tasks.length}`);
    set('plan-kpi-cost', `₹${(totalCost / 100000).toFixed(2)}L · ${weightedProg.toFixed(0)}%`);
    set('plan-kpi-evm', `CPI ${evm.cpi?.toFixed(2) || '1.00'} · SPI ${evm.spi?.toFixed(2) || '1.00'}`);
    set('plan-kpi-pert', `P(≤${pert.target_days}d)=${pert.probability_pct}% (±${pert.std_dev_days}d)`);
    set('plan-kpi-crew', `${res.peak_workers || 0}${res.max_workers_limit > 0 ? ' / ' + res.max_workers_limit : ''} workers`);

    const strip = document.getElementById('plan-evm-strip');
    if (strip) {
      const fmtRs = (v) => '₹' + Math.round(v || 0).toLocaleString('en-IN');
      const levelNote = res.levelled ? ` · <strong>Levelled Peak:</strong> ${res.unlevelled_peak}→${res.peak_workers} workers` : '';
      strip.innerHTML =
        `<strong>Earned Value (Status Day ${evm.status_day}):</strong> ` +
        `PV=${fmtRs(evm.pv)} · EV=${fmtRs(evm.ev)} · AC=${fmtRs(evm.ac)} · ` +
        `CV=<span style="color:${evm.cv >= 0 ? '#15803d' : '#dc2626'}">${fmtRs(evm.cv)}</span> · ` +
        `SV=<span style="color:${evm.sv >= 0 ? '#15803d' : '#dc2626'}">${fmtRs(evm.sv)}</span> · ` +
        `Forecast EAC=${fmtRs(evm.eac)}${levelNote}`;
    }
  }

  function renderMainChart() {
    if (!cpmResult) return;
    const titleEl = document.getElementById('plan-chart-title');
    if (viewMode === 'gantt') {
      if (titleEl) titleEl.textContent = 'MS Project Gantt + Dependency Links (Red = Critical · Amber = Baseline BL0 · Yellow Line = Status Date)';
      renderGanttChart(false);
    } else if (viewMode === 'asta') {
      if (titleEl) titleEl.textContent = 'Asta Powerproject Multiple-Bars-Per-Row View (Grouped by Zone / Floor)';
      renderGanttChart(true);
    } else if (viewMode === 'lob') {
      if (titleEl) titleEl.textContent = 'Asta Line of Balance (Zones vs Time Flow Across Trades)';
      renderLineOfBalance();
    } else {
      if (titleEl) titleEl.textContent = 'Resource Crew Demand Histogram & Capacity Threshold';
      renderResourceHistogram();
    }
  }

  function renderGanttChart(astaGrouped) {
    const ctx = ganttCanvas.getContext('2d');
    const rowH = astaGrouped ? 36 : 30;
    const topH = 34;
    const labelW = 225;
    const totalDays = Math.max(30, cpmResult.total_duration_days + 8);
    const pxPerDay = zoomMode === 'day' ? 14 : (zoomMode === 'week' ? 6.5 : 3.2);

    let rows = [];
    if (astaGrouped) {
      const groupMap = new Map();
      cpmResult.tasks.forEach((t, i) => {
        const g = t.line_group || t.phase || 'General';
        if (!groupMap.has(g)) groupMap.set(g, []);
        groupMap.get(g).push({ ...t, colorIdx: i });
      });
      groupMap.forEach((items, gName) => rows.push({ label: gName, items }));
    } else {
      rows = cpmResult.tasks.map((t, i) => ({ label: `${t.id}. ${t.name}`, items: [{ ...t, colorIdx: i }] }));
    }

    const width = Math.max(ganttCanvas.parentElement?.clientWidth || 800, labelW + totalDays * pxPerDay + 40);
    const height = topH + rows.length * rowH + 20;
    const dpr = window.devicePixelRatio || 1;
    ganttCanvas.width = Math.floor(width * dpr);
    ganttCanvas.height = Math.floor(height * dpr);
    ganttCanvas.style.width = width + 'px';
    ganttCanvas.style.height = height + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, width, height);

    ctx.fillStyle = '#132234';
    ctx.fillRect(0, 0, width, topH);
    ctx.fillStyle = '#94a3b8';
    ctx.font = '700 11px Segoe UI, sans-serif';
    ctx.fillText(astaGrouped ? 'Asta Zone / Line Row' : 'WBS Activity', 12, 21);

    const step = zoomMode === 'day' ? 5 : (zoomMode === 'week' ? 7 : 30);
    for (let d = 0; d <= totalDays; d += step) {
      const x = labelW + d * pxPerDay;
      ctx.strokeStyle = 'rgba(148,163,184,0.16)';
      ctx.beginPath(); ctx.moveTo(x, topH); ctx.lineTo(x, height); ctx.stroke();
      ctx.fillStyle = '#7dd3fc';
      ctx.font = '10px monospace';
      ctx.fillText(zoomMode === 'month' ? `M${Math.floor(d / 30) + 1}` : `D${d}`, x + 3, 21);
    }

    // Track bar positions for dependency arrows (in flat Gantt view)
    const barPos = {};
    rows.forEach((row, rIdx) => {
      const y = topH + rIdx * rowH;
      if (rIdx % 2 === 1) {
        ctx.fillStyle = 'rgba(255,255,255,0.02)';
        ctx.fillRect(0, y, width, rowH);
      }

      ctx.fillStyle = '#e2e8f0';
      ctx.font = '12px Segoe UI, sans-serif';
      const lbl = row.label.length > 27 ? row.label.slice(0, 26) + '…' : row.label;
      ctx.fillText(lbl, 10, y + 20);

      row.items.forEach((t) => {
        const bx = labelW + t.es * pxPerDay;
        const bw = Math.max(8, t.duration_days * pxPerDay);
        barPos[t.id] = { x1: bx, x2: bx + bw, y: y + rowH / 2 };

        // Baseline BL0 shadow bar beneath active bar
        if (t.bl_es !== null && t.bl_es !== undefined) {
          const blX = labelW + t.bl_es * pxPerDay;
          const blW = Math.max(6, (t.bl_ef - t.bl_es) * pxPerDay);
          ctx.fillStyle = '#f59e0b';
          ctx.fillRect(blX, y + rowH - 6, blW, 3.5);
        }

        if (!astaGrouped && t.float_days > 0) {
          ctx.strokeStyle = '#64748b';
          ctx.setLineDash([3, 3]);
          ctx.beginPath();
          ctx.moveTo(bx + bw, y + 15);
          ctx.lineTo(bx + bw + t.float_days * pxPerDay, y + 15);
          ctx.stroke();
          ctx.setLineDash([]);
        }

        ctx.fillStyle = astaGrouped
          ? TRADE_COLORS[t.colorIdx % TRADE_COLORS.length]
          : (t.is_critical ? '#dc2626' : '#2563eb');
        ctx.beginPath();
        ctx.roundRect(bx, y + 6, bw, astaGrouped ? 20 : 17, 4);
        ctx.fill();

        if (t.progress > 0) {
          ctx.fillStyle = 'rgba(22, 163, 74, 0.72)';
          ctx.beginPath();
          ctx.roundRect(bx, y + (astaGrouped ? 18 : 6), bw * (t.progress / 100), astaGrouped ? 8 : 17, 3);
          ctx.fill();
        }

        ctx.fillStyle = astaGrouped ? '#08121d' : '#cbd5e1';
        ctx.font = '700 10px monospace';
        if (astaGrouped && bw > 32) {
          ctx.fillText(`#${t.id}`, bx + 4, y + 19);
        } else if (!astaGrouped) {
          ctx.fillText(`${t.duration_days}d`, bx + bw + 5, y + 18);
        }
      });
    });

    // Dependency link lines in MS Project Gantt view
    if (!astaGrouped) {
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)';
      ctx.lineWidth = 1.1;
      cpmResult.tasks.forEach((t) => {
        const dst = barPos[t.id];
        if (!dst) return;
        (t.pred_links || []).forEach((lk) => {
          const src = barPos[lk.id];
          if (!src) return;
          const sx = (lk.type === 'SS' || lk.type === 'SF') ? src.x1 : src.x2;
          const dx = (lk.type === 'FF' || lk.type === 'SF') ? dst.x2 : dst.x1;
          ctx.beginPath();
          ctx.moveTo(sx, src.y);
          ctx.lineTo(sx + 6, src.y);
          ctx.lineTo(dx - 6, dst.y);
          ctx.lineTo(dx, dst.y);
          ctx.stroke();
        });
      });
    }

    // Status Date (EVM Data Date) Drop Line
    const statusDay = cpmResult.evm?.status_day;
    if (typeof statusDay === 'number') {
      const sx = labelW + statusDay * pxPerDay;
      ctx.strokeStyle = '#facc15';
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(sx, topH); ctx.lineTo(sx, height); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#facc15';
      ctx.font = '700 10px monospace';
      ctx.fillText(`Status D${statusDay}`, sx + 4, topH + 12);
    }
  }

  function renderLineOfBalance() {
    const ctx = ganttCanvas.getContext('2d');
    const zones = [];
    cpmResult.tasks.forEach((t) => {
      const z = t.line_group || t.phase || 'General';
      if (!zones.includes(z)) zones.push(z);
    });
    const w = Math.max(ganttCanvas.parentElement?.clientWidth || 800, 760);
    const h = Math.max(280, zones.length * 46 + 70);
    const dpr = window.devicePixelRatio || 1;
    ganttCanvas.width = Math.floor(w * dpr);
    ganttCanvas.height = Math.floor(h * dpr);
    ganttCanvas.style.width = w + 'px';
    ganttCanvas.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);
    const padL = 135, padR = 30, padT = 30, padB = 34;
    const pw = w - padL - padR, ph = h - padT - padB;
    const maxDay = Math.max(10, cpmResult.total_duration_days);

    zones.forEach((z, zi) => {
      const y = h - padB - ((zi + 0.5) / Math.max(1, zones.length)) * ph;
      ctx.strokeStyle = 'rgba(148,163,184,0.18)';
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      ctx.fillStyle = '#cbd5e1';
      ctx.font = '600 11px Segoe UI, sans-serif';
      ctx.fillText(z.slice(0, 18), 10, y + 4);
    });

    // Draw slanted trade flow ribbons connecting tasks sequentially inside phases
    const phases = [];
    cpmResult.tasks.forEach((t) => {
      if (!phases.includes(t.phase)) phases.push(t.phase);
    });
    phases.forEach((phName, pi) => {
      const col = TRADE_COLORS[pi % TRADE_COLORS.length];
      const pTasks = cpmResult.tasks.filter((t) => t.phase === phName);
      pTasks.forEach((t) => {
        const zi = zones.indexOf(t.line_group || t.phase || 'General');
        const y = h - padB - ((zi + 0.5) / Math.max(1, zones.length)) * ph;
        const x1 = padL + (t.es / maxDay) * pw;
        const x2 = padL + (t.ef / maxDay) * pw;
        ctx.strokeStyle = col;
        ctx.lineWidth = 10;
        ctx.beginPath(); ctx.moveTo(x1, y + 6); ctx.lineTo(x2, y - 6); ctx.stroke();
        ctx.fillStyle = '#e2e8f0';
        ctx.font = '10px monospace';
        ctx.fillText(`#${t.id}`, x1, y - 10);
      });
    });

    ctx.fillStyle = '#7dd3fc';
    ctx.font = '700 11px Segoe UI, sans-serif';
    ctx.fillText('Asta Line of Balance — Zones/Floors vs Time (Slope = Crew Production Rate)', padL, 18);
  }

  function renderResourceHistogram() {
    const ctx = ganttCanvas.getContext('2d');
    const hist = cpmResult.resources?.histogram || [];
    const limit = cpmResult.resources?.max_workers_limit || 0;
    const w = Math.max(ganttCanvas.parentElement?.clientWidth || 800, 760);
    const h = 290;
    const dpr = window.devicePixelRatio || 1;
    ganttCanvas.width = Math.floor(w * dpr);
    ganttCanvas.height = Math.floor(h * dpr);
    ganttCanvas.style.width = w + 'px';
    ganttCanvas.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);
    if (!hist.length) return;

    const padL = 54, padR = 24, padT = 30, padB = 30;
    const pw = w - padL - padR, ph = h - padT - padB;
    const maxY = Math.max(10, limit * 1.25, ...hist.map((b) => b.workers));
    const bw = Math.max(3, pw / hist.length - 1);

    hist.forEach((b, i) => {
      const x = padL + (i / hist.length) * pw;
      const bh = (b.workers / maxY) * ph;
      ctx.fillStyle = b.over ? '#ef4444' : '#38bdf8';
      ctx.fillRect(x, h - padB - bh, bw, bh);
    });

    if (limit > 0) {
      const ly = h - padB - (limit / maxY) * ph;
      ctx.strokeStyle = '#facc15';
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(padL, ly); ctx.lineTo(w - padR, ly); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#fde047';
      ctx.font = '700 10px monospace';
      ctx.fillText(`Max Limit: ${limit} workers`, padL + 6, ly - 6);
    }

    ctx.fillStyle = '#cbd5e1';
    ctx.font = '700 11px Segoe UI, sans-serif';
    ctx.fillText(`Daily Crew Demand (Peak: ${cpmResult.resources.peak_workers} | Over-allocated days: ${cpmResult.resources.overallocated_days})`, padL, 18);
  }

  function renderSCurve() {
    if (!scurveCanvas || !cpmResult) return;
    const sc = cpmResult.scurve || [];
    const ctx = scurveCanvas.getContext('2d');
    const w = scurveCanvas.parentElement?.clientWidth || 600;
    const h = 210;
    const dpr = window.devicePixelRatio || 1;
    scurveCanvas.width = Math.floor(w * dpr);
    scurveCanvas.height = Math.floor(h * dpr);
    scurveCanvas.style.width = w + 'px';
    scurveCanvas.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = '#08121d';
    ctx.fillRect(0, 0, w, h);
    if (!sc.length) return;

    const padL = 56, padR = 24, padT = 22, padB = 30;
    const plotW = w - padL - padR, plotH = h - padT - padB;
    const maxCum = Math.max(...sc.map((s) => Math.max(s.cumulative_cost, s.actual_cum_cost || 0)), 1);
    const barW = Math.max(12, Math.min(38, plotW / sc.length * 0.55));

    sc.forEach((s, i) => {
      const cx = padL + ((i + 0.5) / sc.length) * plotW;
      const bh = (s.monthly_cost / maxCum) * plotH;
      ctx.fillStyle = 'rgba(56, 189, 248, 0.35)';
      ctx.fillRect(cx - barW / 2, padT + plotH - bh, barW, bh);
      ctx.fillStyle = '#94a3b8';
      ctx.font = '10px monospace';
      ctx.textAlign = 'center';
      ctx.fillText(s.month, cx, h - 10);
    });

    // Planned PV Cumulative S-curve
    ctx.strokeStyle = '#22c55e';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    sc.forEach((s, i) => {
      const cx = padL + ((i + 0.5) / sc.length) * plotW;
      const cy = padT + plotH - (s.cumulative_cost / maxCum) * plotH;
      if (i === 0) ctx.moveTo(cx, cy);
      else ctx.lineTo(cx, cy);
    });
    ctx.stroke();

    // Actual AC Cumulative S-curve
    ctx.strokeStyle = '#f59e0b';
    ctx.lineWidth = 2.2;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    sc.forEach((s, i) => {
      const cx = padL + ((i + 0.5) / sc.length) * plotW;
      const cy = padT + plotH - ((s.actual_cum_cost || 0) / maxCum) * plotH;
      if (i === 0) ctx.moveTo(cx, cy);
      else ctx.lineTo(cx, cy);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = '#22c55e';
    ctx.textAlign = 'left';
    ctx.font = '700 11px Segoe UI, sans-serif';
    ctx.fillText('Planned PV S-Curve (Green) · Actual AC (Amber Dashed) · Monthly Bars (Blue)', padL, 14);
  }

  function renderAll() {
    renderKPIs();
    renderTable();
    renderMainChart();
    renderSCurve();
  }

  // Controls
  document.getElementById('plan-preset')?.addEventListener('change', (e) => {
    const key = e.target.value;
    if (PRESETS[key]) {
      tasks = JSON.parse(JSON.stringify(PRESETS[key]));
      baselineMap = null;
      const clrBl = document.getElementById('plan-clear-baseline');
      if (clrBl) clrBl.hidden = true;
      recalcCPM();
    }
  });

  ['plan-start-date', 'plan-calendar', 'plan-status-day', 'plan-max-workers', 'plan-pert-target'].forEach((id) => {
    document.getElementById(id)?.addEventListener('change', recalcCPM);
  });

  document.getElementById('plan-add-task')?.addEventListener('click', () => {
    const nextId = String(tasks.reduce((m, t) => Math.max(m, parseInt(t.id, 10) || 0), 0) + 1);
    const lastId = tasks.length ? tasks[tasks.length - 1].id : '';
    tasks.push({
      id: nextId,
      name: `New Activity ${nextId}`,
      phase: 'Execution',
      line_group: 'Finishing',
      duration_days: 14,
      opt_days: 10,
      pess_days: 20,
      predecessors: lastId ? [lastId] : [],
      crew_size: 8,
      cost: 250000,
      actual_cost: 0,
      progress: 0,
    });
    recalcCPM();
  });

  document.getElementById('plan-set-baseline')?.addEventListener('click', () => {
    if (!cpmResult) return;
    baselineMap = {};
    cpmResult.tasks.forEach((t) => {
      baselineMap[t.id] = { es: t.es, ef: t.ef, duration_days: t.duration_days, cost: t.cost };
    });
    const clrBl = document.getElementById('plan-clear-baseline');
    if (clrBl) clrBl.hidden = false;
    recalcCPM();
  });

  document.getElementById('plan-clear-baseline')?.addEventListener('click', () => {
    baselineMap = null;
    const clrBl = document.getElementById('plan-clear-baseline');
    if (clrBl) clrBl.hidden = true;
    recalcCPM();
  });

  document.getElementById('plan-level-btn')?.addEventListener('click', (e) => {
    levelResources = !levelResources;
    e.currentTarget.classList.toggle('active', levelResources);
    e.currentTarget.setAttribute('aria-pressed', String(levelResources));
    recalcCPM();
  });

  document.querySelectorAll('[data-plan-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      viewMode = btn.dataset.planView;
      document.querySelectorAll('[data-plan-view]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      renderMainChart();
    });
  });

  document.querySelectorAll('[data-plan-zoom]').forEach((btn) => {
    btn.addEventListener('click', () => {
      zoomMode = btn.dataset.planZoom;
      document.querySelectorAll('[data-plan-zoom]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      renderMainChart();
    });
  });

  document.getElementById('plan-export-pdf')?.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/planning/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getSchedulePayload()),
      });
      if (!res.ok) throw new Error('Schedule PDF failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ConstructAI_Schedule_EVM_Report.pdf';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('Schedule PDF error: ' + err.message);
    }
  });

  document.getElementById('plan-export-xml')?.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/planning/export-xml', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getSchedulePayload()),
      });
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ConstructAI_MSProject_Schedule.xml';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('XML export error: ' + err.message);
    }
  });

  document.getElementById('plan-export-csv')?.addEventListener('click', () => {
    if (!cpmResult) return;
    const rows = ['ID,Activity,Line_Group,Duration_Days,Links,ES,EF,Float_Days,BL_Delay,Critical,Crew,Budget_INR,Actual_INR,Progress_Pct,Start,End'];
    cpmResult.tasks.forEach((t) => {
      rows.push(`${t.id},"${t.name}","${t.line_group || t.phase}",${t.duration_days},"${t.pred_expr || ''}",${t.es},${t.ef},${t.float_days},${t.delay_days || 0},${t.is_critical},${t.crew_size},${t.cost},${t.actual_cost},${t.progress},${t.start_date},${t.end_date}`);
    });
    const blob = new Blob([rows.join('\n')], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ConstructAI_WBS_Schedule.csv';
    a.click();
    URL.revokeObjectURL(url);
  });

  window.getPlanningSchedule = function () {
    return {
      project_name: document.getElementById('plan-project-name')?.value || 'Project',
      start_date: getStartDate(),
      tasks,
      baseline: baselineMap,
      schedule: cpmResult,
    };
  };

  window.loadPlanningState = function (p) {
    if (!p || !Array.isArray(p.tasks) || !p.tasks.length) return;
    tasks = JSON.parse(JSON.stringify(p.tasks));
    baselineMap = p.baseline || null;
    if (p.project_name && document.getElementById('plan-project-name')) {
      document.getElementById('plan-project-name').value = p.project_name;
    }
    if (p.start_date && document.getElementById('plan-start-date')) {
      document.getElementById('plan-start-date').value = p.start_date;
    }
    recalcCPM();
  };

  recalcCPM();
  window.addEventListener('resize', () => {
    if (!ganttCanvas.closest('[hidden]')) {
      renderMainChart();
      renderSCurve();
    }
  });
  if (typeof ResizeObserver !== 'undefined' && ganttCanvas.parentElement) {
    new ResizeObserver(() => {
      if (!ganttCanvas.closest('[hidden]')) {
        renderMainChart();
        renderSCurve();
      }
    }).observe(ganttCanvas.parentElement);
  }
  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail.tabId === 'tab-planning') {
      requestAnimationFrame(() => {
        renderMainChart();
        renderSCurve();
      });
      setTimeout(() => {
        renderMainChart();
        renderSCurve();
      }, 60);
    }
  });
})();
