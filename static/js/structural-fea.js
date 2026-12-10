/* structural-fea.js — Independent STAAD.Pro 2D/3D FEA & ETABS Seismic/Modal Studio */
(function () {
  'use strict';

  const feaCanvas = document.getElementById('fea-canvas');
  const fea3dCanvas = document.getElementById('fea3d-canvas');
  const driftCanvas = document.getElementById('etabs-drift-canvas');
  const modesCanvas = document.getElementById('etabs-modes-canvas');
  if (!feaCanvas) return;

  const STEEL_PROFILES = [
    '', 'ISMB-150', 'ISMB-200', 'ISMB-250', 'ISMB-300',
    'ISMB-350', 'ISMB-400', 'ISMB-450', 'ISMB-500', 'ISMC-200', 'ISA-100x100x10',
  ];

  const FRAME_PRESETS = {
    g2_frame: {
      nodes: [
        { id: 'N1', x: 0, y: 0, restraint: 'fixed' },
        { id: 'N2', x: 5, y: 0, restraint: 'fixed' },
        { id: 'N3', x: 10, y: 0, restraint: 'fixed' },
        { id: 'N4', x: 0, y: 3.2, restraint: 'free' },
        { id: 'N5', x: 5, y: 3.2, restraint: 'free' },
        { id: 'N6', x: 10, y: 3.2, restraint: 'free' },
        { id: 'N7', x: 0, y: 6.4, restraint: 'free' },
        { id: 'N8', x: 5, y: 6.4, restraint: 'free' },
        { id: 'N9', x: 10, y: 6.4, restraint: 'free' },
      ],
      members: [
        { id: 'C1', n1: 'N1', n2: 'N4', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C2', n1: 'N2', n2: 'N5', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C3', n1: 'N3', n2: 'N6', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C4', n1: 'N4', n2: 'N7', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C5', n1: 'N5', n2: 'N8', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C6', n1: 'N6', n2: 'N9', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'B1', n1: 'N4', n2: 'N5', b_mm: 250, d_mm: 450, material: 'M25', udl_kn_m: 28 },
        { id: 'B2', n1: 'N5', n2: 'N6', b_mm: 250, d_mm: 450, material: 'M25', udl_kn_m: 28 },
        { id: 'B3', n1: 'N7', n2: 'N8', b_mm: 250, d_mm: 400, material: 'M25', udl_kn_m: 20 },
        { id: 'B4', n1: 'N8', n2: 'N9', b_mm: 250, d_mm: 400, material: 'M25', udl_kn_m: 20 },
      ],
      nodal_loads: [
        { node_id: 'N4', fx: 18, fy: 0, mz: 0 },
        { node_id: 'N7', fx: 32, fy: 0, mz: 0 },
      ],
    },
    cont_beam: {
      nodes: [
        { id: 'N1', x: 0, y: 0, restraint: 'pinned' },
        { id: 'N2', x: 5, y: 0, restraint: 'roller' },
        { id: 'N3', x: 11, y: 0, restraint: 'roller' },
        { id: 'N4', x: 15.5, y: 0, restraint: 'roller' },
      ],
      members: [
        { id: 'B1', n1: 'N1', n2: 'N2', b_mm: 250, d_mm: 450, material: 'M25', udl_kn_m: 26 },
        { id: 'B2', n1: 'N2', n2: 'N3', b_mm: 250, d_mm: 500, material: 'M25', udl_kn_m: 34, point_load_kn: 40, point_load_ratio: 0.5 },
        { id: 'B3', n1: 'N3', n2: 'N4', b_mm: 250, d_mm: 450, material: 'M25', udl_kn_m: 22 },
      ],
      nodal_loads: [],
    },
    portal_gable: {
      nodes: [
        { id: 'N1', x: 0, y: 0, restraint: 'pinned' },
        { id: 'N2', x: 14, y: 0, restraint: 'pinned' },
        { id: 'N3', x: 0, y: 5.5, restraint: 'free' },
        { id: 'N4', x: 7, y: 7.5, restraint: 'free' },
        { id: 'N5', x: 14, y: 5.5, restraint: 'free' },
      ],
      members: [
        { id: 'C1', n1: 'N1', n2: 'N3', b_mm: 140, d_mm: 350, profile: 'ISMB-350', material: 'STEEL', udl_kn_m: 0 },
        { id: 'C2', n1: 'N2', n2: 'N5', b_mm: 140, d_mm: 350, profile: 'ISMB-350', material: 'STEEL', udl_kn_m: 0 },
        { id: 'R1', n1: 'N3', n2: 'N4', b_mm: 140, d_mm: 300, profile: 'ISMB-300', material: 'STEEL', udl_kn_m: 14 },
        { id: 'R2', n1: 'N4', n2: 'N5', b_mm: 140, d_mm: 300, profile: 'ISMB-300', material: 'STEEL', udl_kn_m: 14 },
      ],
      nodal_loads: [
        { node_id: 'N3', fx: 22, fy: 0, mz: 0 },
      ],
    },
    cantilever_frame: {
      nodes: [
        { id: 'N1', x: 0, y: 0, restraint: 'fixed' },
        { id: 'N2', x: 6, y: 0, restraint: 'fixed' },
        { id: 'N3', x: 0, y: 3.5, restraint: 'free' },
        { id: 'N4', x: 6, y: 3.5, restraint: 'free' },
        { id: 'N5', x: 8.5, y: 3.5, restraint: 'free' },
      ],
      members: [
        { id: 'C1', n1: 'N1', n2: 'N3', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'C2', n1: 'N2', n2: 'N4', b_mm: 300, d_mm: 350, material: 'M25', udl_kn_m: 0 },
        { id: 'B1', n1: 'N3', n2: 'N4', b_mm: 250, d_mm: 450, material: 'M25', udl_kn_m: 30 },
        { id: 'B2', n1: 'N4', n2: 'N5', b_mm: 250, d_mm: 400, material: 'M25', udl_kn_m: 25 },
      ],
      nodal_loads: [
        { node_id: 'N3', fx: 16, fy: 0, mz: 0 },
        { node_id: 'N5', fx: 0, fy: -15, mz: 0 },
      ],
    },
    pratt_truss: {
      nodes: [
        { id: 'B0', x: 0, y: 0, restraint: 'pinned' },
        { id: 'B1', x: 3, y: 0, restraint: 'free' },
        { id: 'B2', x: 6, y: 0, restraint: 'free' },
        { id: 'B3', x: 9, y: 0, restraint: 'free' },
        { id: 'B4', x: 12, y: 0, restraint: 'roller' },
        { id: 'T1', x: 3, y: 2.2, restraint: 'free' },
        { id: 'T2', x: 6, y: 2.8, restraint: 'free' },
        { id: 'T3', x: 9, y: 2.2, restraint: 'free' },
      ],
      members: [
        { id: 'BC1', n1: 'B0', n2: 'B1', b_mm: 100, d_mm: 200, profile: 'ISMB-200', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'BC2', n1: 'B1', n2: 'B2', b_mm: 100, d_mm: 200, profile: 'ISMB-200', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'BC3', n1: 'B2', n2: 'B3', b_mm: 100, d_mm: 200, profile: 'ISMB-200', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'BC4', n1: 'B3', n2: 'B4', b_mm: 100, d_mm: 200, profile: 'ISMB-200', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'TC1', n1: 'B0', n2: 'T1', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'TC2', n1: 'T1', n2: 'T2', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'TC3', n1: 'T2', n2: 'T3', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'TC4', n1: 'T3', n2: 'B4', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'V1', n1: 'B1', n2: 'T1', b_mm: 100, d_mm: 100, profile: 'ISA-100x100x10', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'V2', n1: 'B2', n2: 'T2', b_mm: 100, d_mm: 100, profile: 'ISA-100x100x10', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'V3', n1: 'B3', n2: 'T3', b_mm: 100, d_mm: 100, profile: 'ISA-100x100x10', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'D1', n1: 'T1', n2: 'B2', b_mm: 100, d_mm: 100, profile: 'ISA-100x100x10', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'D2', n1: 'B2', n2: 'T3', b_mm: 100, d_mm: 100, profile: 'ISA-100x100x10', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
      ],
      nodal_loads: [
        { node_id: 'T1', fx: 0, fy: -35, mz: 0 },
        { node_id: 'T2', fx: 0, fy: -45, mz: 0 },
        { node_id: 'T3', fx: 0, fy: -35, mz: 0 },
      ],
    },
    warren_truss: {
      nodes: [
        { id: 'B0', x: 0, y: 0, restraint: 'pinned' },
        { id: 'B1', x: 4, y: 0, restraint: 'free' },
        { id: 'B2', x: 8, y: 0, restraint: 'free' },
        { id: 'B3', x: 12, y: 0, restraint: 'free' },
        { id: 'B4', x: 16, y: 0, restraint: 'roller' },
        { id: 'T1', x: 2, y: 2.5, restraint: 'free' },
        { id: 'T2', x: 6, y: 2.5, restraint: 'free' },
        { id: 'T3', x: 10, y: 2.5, restraint: 'free' },
        { id: 'T4', x: 14, y: 2.5, restraint: 'free' },
      ],
      members: [
        { id: 'B01', n1: 'B0', n2: 'B1', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'B12', n1: 'B1', n2: 'B2', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'B23', n1: 'B2', n2: 'B3', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'B34', n1: 'B3', n2: 'B4', b_mm: 125, d_mm: 250, profile: 'ISMB-250', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'T12', n1: 'T1', n2: 'T2', b_mm: 140, d_mm: 300, profile: 'ISMB-300', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'T23', n1: 'T2', n2: 'T3', b_mm: 140, d_mm: 300, profile: 'ISMB-300', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'T34', n1: 'T3', n2: 'T4', b_mm: 140, d_mm: 300, profile: 'ISMB-300', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W1', n1: 'B0', n2: 'T1', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W2', n1: 'T1', n2: 'B1', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W3', n1: 'B1', n2: 'T2', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W4', n1: 'T2', n2: 'B2', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W5', n1: 'B2', n2: 'T3', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W6', n1: 'T3', n2: 'B3', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W7', n1: 'B3', n2: 'T4', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
        { id: 'W8', n1: 'T4', n2: 'B4', b_mm: 100, d_mm: 150, profile: 'ISMB-150', material: 'STEEL', udl_kn_m: 0, release_start: 'moment', release_end: 'moment' },
      ],
      nodal_loads: [
        { node_id: 'B1', fx: 0, fy: -40, mz: 0 },
        { node_id: 'B2', fx: 0, fy: -50, mz: 0 },
        { node_id: 'B3', fx: 0, fy: -40, mz: 0 },
      ],
    },
  };

  const state = {
    presetKey: 'g2_frame',
    frame: JSON.parse(JSON.stringify(FRAME_PRESETS.g2_frame)),
    diagram: 'bmd', // 'bmd' | 'sfd' | 'afd' | 'deflection' | 'util'
    feaResult: null,
    fea3dResult: null,
    fea3dMode: 'util',
    f3dYaw: 0.65,
    f3dPitch: 0.42,
    f3dZoom: 1.0,
    f3dDrag: false,
    f3dLast: null,
    etabsResult: null,
  };

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  // Sub-mode switcher (STAAD 2D vs STAAD 3D vs ETABS)
  document.querySelectorAll('[data-str-sub]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.strSub;
      document.querySelectorAll('[data-str-sub]').forEach((b) => {
        const active = b === btn;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', String(active));
      });
      document.querySelectorAll('[data-str-view]').forEach((v) => {
        const show = v.dataset.strView === target;
        v.hidden = !show;
        if (show) v.removeAttribute('hidden');
      });
      requestAnimationFrame(() => {
        if (target === 'fea') renderFEACanvas();
        else if (target === 'fea3d') renderFEA3DCanvas();
        else renderETABSCharts();
      });
    });
  });

  async function downloadPDFReport(payload, filename) {
    try {
      const res = await fetch('/api/structural/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('PDF generation failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('PDF export failed: ' + err.message);
    }
  }

  // ── 1. STAAD.Pro 2D Frame & Truss FEA ─────────────────────────────────────
  async function solveFEA() {
    const combo = document.getElementById('fea-combo')?.value || '1.5(DL+LL)';
    const latMult = Number(document.getElementById('fea-lat-scale')?.value ?? 1);
    const payload = {
      load_combo: combo,
      nodes: state.frame.nodes,
      members: state.frame.members,
      nodal_loads: (state.frame.nodal_loads || []).map((l) => ({
        ...l,
        fx: (l.fx || 0) * latMult,
      })),
    };
    try {
      const res = await fetch('/api/structural/frame-fea', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'FEA failed');
      state.feaResult = data.fea;
      renderFEASummary();
      renderFEACanvas();
    } catch (err) {
      console.error(err);
    }
  }

  function renderFEASummary() {
    const r = state.feaResult;
    if (!r) return;
    const s = r.summary;
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('fea-kpi-moment', `${s.max_moment_knm} kN·m`);
    set('fea-kpi-shear', `${s.max_shear_kn} kN`);
    set('fea-kpi-disp', `${s.max_displacement_mm} mm`);
    set('fea-kpi-react', `${s.total_vertical_reaction_kn} kN`);

    const memBody = document.getElementById('fea-members-body');
    if (memBody) {
      memBody.innerHTML = r.members.map((m, i) => {
        const raw = state.frame.members[i] || {};
        const relVal = (raw.release_start === 'moment' && raw.release_end === 'moment')
          ? 'both'
          : (raw.release_start === 'moment' ? 'start' : (raw.release_end === 'moment' ? 'end' : 'none'));
        const profOpts = STEEL_PROFILES.map((p) =>
          `<option value="${p}" ${(raw.profile || '') === p ? 'selected' : ''}>${p || 'Custom b×d'}</option>`
        ).join('');
        return `
          <tr>
            <td><strong>${esc(m.id)}</strong> (${esc(m.n1)}→${esc(m.n2)})</td>
            <td>${m.length_m} m</td>
            <td><select data-m-idx="${i}" data-m-f="profile" style="width:118px">${profOpts}</select></td>
            <td>
              <input type="number" value="${raw.b_mm || 250}" min="80" max="900" step="25" data-m-idx="${i}" data-m-f="b_mm" style="width:58px" ${raw.profile ? 'disabled' : ''}/>×
              <input type="number" value="${raw.d_mm || 450}" min="80" max="1200" step="25" data-m-idx="${i}" data-m-f="d_mm" style="width:58px" ${raw.profile ? 'disabled' : ''}/>
            </td>
            <td><input type="number" value="${raw.udl_kn_m || 0}" min="0" max="200" step="2" data-m-idx="${i}" data-m-f="udl_kn_m" style="width:60px"/></td>
            <td><input type="number" value="${raw.point_load_kn || 0}" min="0" max="500" step="5" data-m-idx="${i}" data-m-f="point_load_kn" style="width:60px" title="Midspan vertical point load"/></td>
            <td>
              <select data-m-idx="${i}" data-m-f="rel" style="width:94px">
                <option value="none" ${relVal === 'none' ? 'selected' : ''}>Rigid Fixed</option>
                <option value="start" ${relVal === 'start' ? 'selected' : ''}>Pin Start</option>
                <option value="end" ${relVal === 'end' ? 'selected' : ''}>Pin End</option>
                <option value="both" ${relVal === 'both' ? 'selected' : ''}>Truss (Both)</option>
              </select>
            </td>
            <td style="white-space:nowrap">${m.moment_max_knm} / ${m.shear_max_kn} / ${m.axial_max_kn}</td>
            <td><span class="status-pill ${m.status === 'PASS' ? 'status-pass' : 'status-crit'}">${m.utilization}× (${esc(m.status)})</span></td>
          </tr>`;
      }).join('');

      memBody.querySelectorAll('input, select').forEach((inp) => {
        inp.addEventListener('change', () => {
          const idx = Number(inp.dataset.mIdx);
          const f = inp.dataset.mF;
          const m = state.frame.members[idx];
          if (!m) return;
          if (f === 'profile') {
            m.profile = inp.value;
            m.material = inp.value ? 'STEEL' : 'M25';
          } else if (f === 'rel') {
            m.release_start = (inp.value === 'start' || inp.value === 'both') ? 'moment' : 'none';
            m.release_end = (inp.value === 'end' || inp.value === 'both') ? 'moment' : 'none';
          } else {
            m[f] = Number(inp.value || 0);
          }
          solveFEA();
        });
      });
    }

    const reactBody = document.getElementById('fea-reactions-body');
    if (reactBody) {
      reactBody.innerHTML = r.nodes.filter((n) => n.restraint !== 'free').map((n) => `
        <tr>
          <td><strong>${esc(n.id)}</strong> (${esc(n.restraint)})</td>
          <td>${n.rx_kn} kN</td>
          <td>${n.ry_kn} kN</td>
          <td>${n.mz_knm} kN·m</td>
          <td>dx=${n.ux_mm}mm, dy=${n.uy_mm}mm</td>
        </tr>`).join('');
    }
  }

  function renderFEACanvas() {
    const wrap = feaCanvas.parentElement;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = window.devicePixelRatio || 1;
    const w = rect.width;
    const h = rect.height;
    feaCanvas.width = Math.floor(w * dpr);
    feaCanvas.height = Math.floor(h * dpr);
    const ctx = feaCanvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = '#081019';
    ctx.fillRect(0, 0, w, h);

    const nodes = state.feaResult?.nodes || state.frame.nodes;
    const members = state.feaResult?.members || [];
    if (!nodes.length) return;

    const xs = nodes.map((n) => n.x);
    const ys = nodes.map((n) => n.y);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const spanX = Math.max(2, maxX - minX);
    const spanY = Math.max(2, maxY - minY);
    const pad = 70;
    const scale = Math.min((w - 2 * pad) / spanX, (h - 2 * pad) / spanY);
    const ox = (w - spanX * scale) / 2 - minX * scale;
    const oy = h - (h - spanY * scale) / 2 + minY * scale;
    const toPx = (x, y) => ({ x: ox + x * scale, y: oy - y * scale });

    ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
    ctx.lineWidth = 1;
    for (let gx = Math.floor(minX) - 2; gx <= Math.ceil(maxX) + 2; gx++) {
      const p1 = toPx(gx, minY - 2), p2 = toPx(gx, maxY + 2);
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
    }

    let maxVal = 1e-6;
    if (state.diagram === 'bmd') members.forEach((m) => m.samples.forEach((s) => { maxVal = Math.max(maxVal, Math.abs(s.moment_knm)); }));
    else if (state.diagram === 'sfd') members.forEach((m) => m.samples.forEach((s) => { maxVal = Math.max(maxVal, Math.abs(s.shear_kn)); }));
    else if (state.diagram === 'afd') members.forEach((m) => m.samples.forEach((s) => { maxVal = Math.max(maxVal, Math.abs(s.axial_kn)); }));
    else if (state.diagram === 'deflection') members.forEach((m) => m.samples.forEach((s) => { maxVal = Math.max(maxVal, Math.hypot(s.dx_mm, s.dy_mm)); }));

    const diagPxMax = 46;

    members.forEach((m) => {
      const p1 = toPx(m.x1, m.y1);
      const p2 = toPx(m.x2, m.y2);

      if (state.diagram === 'util') {
        const u = m.utilization || 0;
        ctx.strokeStyle = u <= 0.70 ? '#22c55e' : (u <= 1.0 ? '#f59e0b' : '#ef4444');
        ctx.lineWidth = 5;
      } else {
        ctx.strokeStyle = '#94a3b8';
        ctx.lineWidth = 3;
      }
      ctx.beginPath();
      ctx.moveTo(p1.x, p1.y);
      ctx.lineTo(p2.x, p2.y);
      ctx.stroke();

      // End release pin markers
      const drawReleaseCircle = (pa, pb) => {
        const dx = pb.x - pa.x, dy = pb.y - pa.y;
        const len = Math.hypot(dx, dy) || 1;
        const hx = pa.x + (dx / len) * 10;
        const hy = pa.y + (dy / len) * 10;
        ctx.fillStyle = '#081019';
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 1.6;
        ctx.beginPath(); ctx.arc(hx, hy, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      };
      if (m.release_start === 'moment') drawReleaseCircle(p1, p2);
      if (m.release_end === 'moment') drawReleaseCircle(p2, p1);

      if (state.diagram === 'util') {
        const mx = (p1.x + p2.x) / 2, my = (p1.y + p2.y) / 2;
        ctx.fillStyle = '#f8fafc';
        ctx.font = '700 10px monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`${(m.utilization || 0).toFixed(2)}×`, mx, my - 6);
        return;
      }

      const L = Math.max(0.01, m.length_m);
      const cx = (m.x2 - m.x1) / L, cy = (m.y2 - m.y1) / L;
      const nx = -cy, ny = cx;

      if (state.diagram === 'deflection') {
        const dispScale = 34 / Math.max(0.5, maxVal);
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        m.samples.forEach((s, idx) => {
          const base = toPx(m.x1 + cx * s.s, m.y1 + cy * s.s);
          const px = base.x + s.dx_mm * dispScale;
          const py = base.y - s.dy_mm * dispScale;
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();
      } else {
        const key = state.diagram === 'bmd' ? 'moment_knm' : (state.diagram === 'sfd' ? 'shear_kn' : 'axial_kn');
        const fillCol = state.diagram === 'bmd' ? 'rgba(245, 158, 11, 0.35)' :
          (state.diagram === 'sfd' ? 'rgba(34, 197, 94, 0.35)' : 'rgba(168, 85, 247, 0.35)');
        const strokeCol = state.diagram === 'bmd' ? '#fbbf24' :
          (state.diagram === 'sfd' ? '#4ade80' : '#c084fc');

        const pts = m.samples.map((s) => {
          const val = s[key];
          const sign = state.diagram === 'bmd' ? -1 : 1;
          const offset = (val / maxVal) * diagPxMax * sign;
          const base = toPx(m.x1 + cx * s.s, m.y1 + cy * s.s);
          return { x: base.x + nx * offset, y: base.y - ny * offset, val };
        });

        ctx.fillStyle = fillCol;
        ctx.strokeStyle = strokeCol;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        pts.forEach((p) => ctx.lineTo(p.x, p.y));
        ctx.lineTo(p2.x, p2.y);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();

        let best = pts[0];
        pts.forEach((p) => { if (Math.abs(p.val) > Math.abs(best.val)) best = p; });
        if (Math.abs(best.val) > 0.2) {
          ctx.fillStyle = '#f8fafc';
          ctx.font = '700 10px monospace';
          ctx.textAlign = 'center';
          ctx.fillText(best.val.toFixed(1), best.x, best.y - 4);
        }
      }
    });

    nodes.forEach((n) => {
      const p = toPx(n.x, n.y);
      if (n.restraint === 'fixed') {
        ctx.fillStyle = '#ef4444';
        ctx.fillRect(p.x - 10, p.y, 20, 6);
      } else if (n.restraint === 'pinned' || n.restraint === 'roller') {
        ctx.fillStyle = n.restraint === 'pinned' ? '#22c55e' : '#38bdf8';
        ctx.beginPath();
        ctx.moveTo(p.x, p.y); ctx.lineTo(p.x - 9, p.y + 12); ctx.lineTo(p.x + 9, p.y + 12);
        ctx.closePath(); ctx.fill();
      }
      ctx.fillStyle = '#f8fafc';
      ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#94a3b8';
      ctx.font = '10px monospace';
      ctx.textAlign = 'left';
      ctx.fillText(n.id, p.x + 6, p.y - 6);
    });

    const hud = document.getElementById('fea-hud');
    if (hud) {
      const labels = {
        bmd: 'Bending Moment Diagram (kN·m)',
        sfd: 'Shear Force Diagram (kN)',
        afd: 'Axial Force Diagram (kN)',
        deflection: 'Exaggerated Elastic Deflected Shape (mm)',
        util: 'IS-456 / IS-800 Utilization Ratio (<0.70 Green · 0.70–1.0 Amber · >1.0 Red)',
      };
      hud.textContent = `STAAD 2D FEA: ${labels[state.diagram]} | Combo: ${state.feaResult?.load_combo || ''}`;
    }
  }

  document.querySelectorAll('[data-fea-diag]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.diagram = btn.dataset.feaDiag;
      document.querySelectorAll('[data-fea-diag]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      renderFEACanvas();
    });
  });

  document.getElementById('fea-preset')?.addEventListener('change', (e) => {
    const k = e.target.value;
    if (FRAME_PRESETS[k]) {
      state.presetKey = k;
      state.frame = JSON.parse(JSON.stringify(FRAME_PRESETS[k]));
      solveFEA();
    }
  });

  document.getElementById('fea-combo')?.addEventListener('change', solveFEA);
  document.getElementById('fea-lat-scale')?.addEventListener('change', solveFEA);
  document.getElementById('fea-solve-btn')?.addEventListener('click', solveFEA);

  document.getElementById('fea-export-json')?.addEventListener('click', () => {
    if (!state.feaResult) return;
    const blob = new Blob([JSON.stringify(state.feaResult, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ConstructAI_STAAD_FEA_Report.json';
    a.click();
    URL.revokeObjectURL(url);
  });

  document.getElementById('fea-export-pdf')?.addEventListener('click', () => {
    if (!state.feaResult) return;
    downloadPDFReport({
      title: 'STAAD 2D Frame FEA Calculation Sheet',
      mode: '2D Frame & Truss Direct Stiffness (IS-456 / IS-800)',
      ...state.feaResult,
    }, 'ConstructAI_STAAD_2D_Report.pdf');
  });

  // ── 2. STAAD 3D Space Frame (6 DOFs/node) ─────────────────────────────────
  function get3DWizardParams() {
    const v = (id, def) => document.getElementById(id)?.value ?? def;
    return {
      bays_x: Number(v('f3d-bx', 2)),
      bays_z: Number(v('f3d-bz', 2)),
      floors: Number(v('f3d-floors', 2)),
      floor_height_m: Number(v('f3d-h', 3.2)),
      bay_x_m: Number(v('f3d-spanx', 5.0)),
      bay_z_m: Number(v('f3d-spanz', 4.5)),
      beam_udl_kn_m: Number(v('f3d-udl', 24)),
      lat_fx_kn: Number(v('f3d-fx', 24)),
      lat_fz_kn: Number(v('f3d-fz', 14)),
      material: String(v('f3d-mat', 'M25')),
      load_combo: String(v('f3d-combo', '1.2(DL+LL+EQX)')),
    };
  }

  async function solveFEA3D() {
    try {
      const res = await fetch('/api/structural/frame-3d', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(get3DWizardParams()),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || '3D FEA failed');
      state.fea3dResult = data.fea3d;
      renderFEA3DSummary();
      renderFEA3DCanvas();
    } catch (err) {
      console.error(err);
    }
  }

  function renderFEA3DSummary() {
    const r = state.fea3dResult;
    if (!r) return;
    const s = r.summary;
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('f3d-kpi-dofs', `${s.total_dofs} (${s.num_nodes} nodes)`);
    set('f3d-kpi-disp', `${s.max_displacement_mm} mm`);
    set('f3d-kpi-mz', `${s.max_mz_knm} kN·m`);
    set('f3d-kpi-my', `${s.max_my_knm} kN·m`);
    set('f3d-kpi-ry', `${s.total_vertical_reaction_kn} kN`);

    const mBody = document.getElementById('f3d-members-body');
    if (mBody) {
      mBody.innerHTML = r.members.slice(0, 60).map((m) => `
        <tr>
          <td><strong>${esc(m.id)}</strong></td>
          <td>${esc(m.n1)}→${esc(m.n2)}</td>
          <td>${esc(m.section)}</td>
          <td>${m.fx_kn}</td>
          <td>${m.mz_knm}</td>
          <td>${m.my_knm}</td>
          <td>${m.mx_torsion_knm}</td>
          <td><span class="status-pill ${m.status === 'PASS' ? 'status-pass' : 'status-crit'}">${m.utilization}× (${esc(m.status)})</span></td>
        </tr>`).join('');
    }
    const rBody = document.getElementById('f3d-reactions-body');
    if (rBody) {
      rBody.innerHTML = r.nodes.filter((n) => n.restraint !== 'free').map((n) => `
        <tr>
          <td><strong>${esc(n.id)}</strong></td>
          <td>${n.rx_kn}</td>
          <td>${n.ry_kn}</td>
          <td>${n.rz_kn}</td>
          <td>${n.mx_knm}</td>
          <td>${n.mz_knm}</td>
        </tr>`).join('');
    }
  }

  function renderFEA3DCanvas() {
    if (!fea3dCanvas) return;
    const wrap = fea3dCanvas.parentElement;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = window.devicePixelRatio || 1;
    const w = rect.width, h = rect.height;
    fea3dCanvas.width = Math.floor(w * dpr);
    fea3dCanvas.height = Math.floor(h * dpr);
    const ctx = fea3dCanvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#07111c';
    ctx.fillRect(0, 0, w, h);

    const r = state.fea3dResult;
    if (!r || !r.nodes?.length) return;

    const xs = r.nodes.map((n) => n.x), ys = r.nodes.map((n) => n.y), zs = r.nodes.map((n) => n.z);
    const midX = (Math.min(...xs) + Math.max(...xs)) / 2;
    const midY = (Math.min(...ys) + Math.max(...ys)) / 2;
    const midZ = (Math.min(...zs) + Math.max(...zs)) / 2;
    const maxSpan = Math.max(4, Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), Math.max(...zs) - Math.min(...zs));
    const scale = (Math.min(w, h) * 0.56 / maxSpan) * state.f3dZoom;

    const proj = (x, y, z) => {
      const px = x - midX, py = y - midY, pz = z - midZ;
      const cosY = Math.cos(state.f3dYaw), sinY = Math.sin(state.f3dYaw);
      const cosP = Math.cos(state.f3dPitch), sinP = Math.sin(state.f3dPitch);
      const rx = px * cosY - pz * sinY;
      const rz = px * sinY + pz * cosY;
      const ry = py * cosP - rz * sinP;
      const depth = py * sinP + rz * cosP;
      const p = 52 / Math.max(8, 52 + depth);
      return { x: w / 2 + rx * scale * p, y: h / 2 - ry * scale * p, depth };
    };

    const nodeMap = {};
    r.nodes.forEach((n) => { nodeMap[n.id] = n; });
    const dispExag = 0.035; // 1mm -> 0.035m visual deflection
    const maxMz = Math.max(1, r.summary.max_mz_knm || 1);

    // Draw members
    r.members.forEach((m) => {
      const a = proj(m.p1[0], m.p1[1], m.p1[2]);
      const b = proj(m.p2[0], m.p2[1], m.p2[2]);

      if (state.fea3dMode === 'deflection') {
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
        ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();

        const n1 = nodeMap[m.n1], n2 = nodeMap[m.n2];
        const da = proj(n1.x + n1.ux_mm * dispExag, n1.y + n1.uy_mm * dispExag, n1.z + n1.uz_mm * dispExag);
        const db = proj(n2.x + n2.ux_mm * dispExag, n2.y + n2.uy_mm * dispExag, n2.z + n2.uz_mm * dispExag);
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.moveTo(da.x, da.y); ctx.lineTo(db.x, db.y); ctx.stroke();
      } else {
        let col = '#22c55e';
        if (state.fea3dMode === 'mz') {
          const ratio = m.mz_knm / maxMz;
          col = ratio > 0.75 ? '#ef4444' : (ratio > 0.35 ? '#f59e0b' : '#38bdf8');
        } else {
          col = m.utilization <= 0.7 ? '#22c55e' : (m.utilization <= 1.0 ? '#f59e0b' : '#ef4444');
        }
        ctx.strokeStyle = col;
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
    });

    // Supports
    r.nodes.forEach((n) => {
      const p = proj(n.x, n.y, n.z);
      if (n.restraint === 'fixed') {
        ctx.fillStyle = '#ef4444';
        ctx.fillRect(p.x - 5, p.y - 5, 10, 10);
      } else {
        ctx.fillStyle = '#cbd5e1';
        ctx.beginPath(); ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2); ctx.fill();
      }
    });

    const hud3d = document.getElementById('fea3d-hud');
    if (hud3d) {
      hud3d.textContent = `STAAD 3D 6-DOF Solver | ${r.summary.total_dofs} DOFs | Max Disp: ${r.summary.max_displacement_mm}mm | Max Mz: ${r.summary.max_mz_knm} kN·m | Drag Orbit`;
    }
  }

  if (fea3dCanvas) {
    fea3dCanvas.addEventListener('pointerdown', (e) => {
      if (e.isPrimary === false) return;
      try { fea3dCanvas.setPointerCapture?.(e.pointerId); } catch (_) {}
      state.f3dDrag = true;
      state.f3dLast = { x: e.clientX, y: e.clientY };
    });
    window.addEventListener('pointermove', (e) => {
      if (e.isPrimary === false || !state.f3dDrag || !state.f3dLast) return;
      state.f3dYaw += (e.clientX - state.f3dLast.x) * 0.01;
      state.f3dPitch = Math.max(0.05, Math.min(1.48, state.f3dPitch + (e.clientY - state.f3dLast.y) * 0.01));
      state.f3dLast = { x: e.clientX, y: e.clientY };
      renderFEA3DCanvas();
    });
    const endFea3dDrag = () => { state.f3dDrag = false; state.f3dLast = null; };
    window.addEventListener('pointerup', endFea3dDrag);
    window.addEventListener('pointercancel', endFea3dDrag);
    fea3dCanvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      state.f3dZoom = Math.max(0.5, Math.min(2.6, state.f3dZoom * (e.deltaY < 0 ? 1.08 : 0.92)));
      renderFEA3DCanvas();
    }, { passive: false });
  }

  document.querySelectorAll('[data-f3d-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.fea3dMode = btn.dataset.f3dMode;
      document.querySelectorAll('[data-f3d-mode]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      renderFEA3DCanvas();
    });
  });

  document.getElementById('f3d-cam-iso')?.addEventListener('click', () => { state.f3dYaw = 0.65; state.f3dPitch = 0.42; state.f3dZoom = 1; renderFEA3DCanvas(); });
  document.getElementById('f3d-cam-plan')?.addEventListener('click', () => { state.f3dYaw = 0.0; state.f3dPitch = 1.46; state.f3dZoom = 1; renderFEA3DCanvas(); });
  document.getElementById('f3d-solve-btn')?.addEventListener('click', solveFEA3D);
  document.querySelectorAll('.f3d-inp').forEach((inp) => inp.addEventListener('change', solveFEA3D));

  document.getElementById('f3d-import-bim')?.addEventListener('click', () => {
    const bim = window.getModelingState ? window.getModelingState() : null;
    if (!bim) return;
    const set = (id, v) => { const el = document.getElementById(id); if (el && v) el.value = v; };
    const nx = Math.max(1, Math.min(5, Math.round((bim.length_m || 12) / (bim.bay_x_m || 4.5))));
    const nz = Math.max(1, Math.min(5, Math.round((bim.width_m || 10) / (bim.bay_y_m || 4.0))));
    set('f3d-bx', nx);
    set('f3d-bz', nz);
    set('f3d-floors', Math.min(6, bim.floors || 3));
    set('f3d-h', bim.floor_height_m || 3.1);
    set('f3d-spanx', Number(((bim.length_m || 12) / nx).toFixed(1)));
    set('f3d-spanz', Number(((bim.width_m || 10) / nz).toFixed(1)));
    set('f3d-mat', bim.concrete_grade === 'M30' ? 'M30' : 'M25');
    solveFEA3D();
  });

  document.getElementById('f3d-export-pdf')?.addEventListener('click', () => {
    if (!state.fea3dResult) return;
    downloadPDFReport({
      title: 'STAAD 3D Space Frame (6-DOF/Node) Calculation Report',
      mode: '3D Space Frame Matrix FEA (IS-456 / IS-800)',
      ...state.fea3dResult,
    }, 'ConstructAI_STAAD_3D_Report.pdf');
  });

  // ── 3. ETABS Multi-Storey Seismic, Wind & Modal Analysis ──────────────────
  async function runETABS() {
    const val = (id, def) => document.getElementById(id)?.value ?? def;
    const payload = {
      floors: Number(val('et-floors', 6)),
      floor_height_m: Number(val('et-height', 3.2)),
      bay_x_m: Number(val('et-bay', 4.5)),
      bays_x: Number(val('et-bays', 3)),
      width_m: Number(val('et-width', 12)),
      col_size_mm: Number(val('et-col', 350)),
      concrete_grade: String(val('et-conc', 'M25')),
      seismic_zone: String(val('et-zone', 'III')),
      soil_type: String(val('et-soil', 'II')),
      wind_speed_ms: Number(val('et-wind', 39)),
    };
    try {
      const res = await fetch('/api/structural/etabs-seismic', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'ETABS failed');
      state.etabsResult = data.etabs;
      renderETABSSummary();
      renderETABSCharts();
    } catch (err) {
      console.error(err);
    }
  }

  function renderETABSSummary() {
    const e = state.etabsResult;
    if (!e) return;
    const s = e.summary;
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('et-kpi-t1', `${s.modal_period_t1_s}s (Ta=${s.code_period_ta_s}s)`);
    set('et-kpi-vb', `${s.base_shear_eq_kn} kN`);
    set('et-kpi-wind', `${s.base_shear_wind_kn} kN`);
    set('et-kpi-drift', `${s.max_drift_ratio} (${s.drift_status})`);

    const tbody = document.getElementById('et-storeys-body');
    if (tbody) {
      tbody.innerHTML = [...e.storeys].reverse().map((r) => `
        <tr>
          <th>${esc(r.storey)}</th>
          <td>${r.elevation_m} m</td>
          <td>${r.weight_kn} kN</td>
          <td>${r.force_eq_kn} kN</td>
          <td>${r.shear_eq_kn} kN</td>
          <td>${r.shear_wind_kn} kN</td>
          <td>${r.overturning_knm} kN·m</td>
          <td>${r.drift_mm} mm (${r.drift_ratio})</td>
          <td><span class="status-pill ${r.status === 'PASS' ? 'status-pass' : 'status-crit'}">${esc(r.status)}</span></td>
        </tr>`).join('');
    }
  }

  function renderETABSCharts() {
    if (!state.etabsResult) return;
    const e = state.etabsResult;

    if (driftCanvas) {
      const w = driftCanvas.parentElement?.clientWidth || 500;
      const h = 280;
      const dpr = window.devicePixelRatio || 1;
      driftCanvas.width = Math.floor(w * dpr);
      driftCanvas.height = Math.floor(h * dpr);
      driftCanvas.style.width = w + 'px';
      driftCanvas.style.height = h + 'px';
      const ctx = driftCanvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = '#08121d';
      ctx.fillRect(0, 0, w, h);

      const storeys = e.storeys;
      const padL = 70, padR = 24, padT = 28, padB = 28;
      const pw = w - padL - padR, ph = h - padT - padB;
      const maxDrift = Math.max(0.0045, ...storeys.map((s) => s.drift_ratio));

      const limX = padL + (0.004 / maxDrift) * pw;
      ctx.strokeStyle = '#ef4444';
      ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(limX, padT); ctx.lineTo(limX, h - padB); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#fca5a5';
      ctx.font = '10px monospace';
      ctx.fillText('IS-1893 Limit 0.004', limX - 42, padT - 6);

      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      storeys.forEach((s, idx) => {
        const y = h - padB - ((idx + 1) / storeys.length) * ph;
        const x = padL + (s.drift_ratio / maxDrift) * pw;
        if (idx === 0) ctx.moveTo(padL, h - padB);
        ctx.lineTo(x, y);
        ctx.fillStyle = '#94a3b8';
        ctx.font = '10px sans-serif';
        ctx.fillText(`S${idx + 1}`, 12, y + 3);
      });
      ctx.stroke();

      ctx.fillStyle = '#e2e8f0';
      ctx.font = '700 11px Segoe UI, sans-serif';
      ctx.fillText('Inter-Storey Drift Ratio Profile', padL, 16);
    }

    if (modesCanvas) {
      const w = modesCanvas.parentElement?.clientWidth || 500;
      const h = 280;
      const dpr = window.devicePixelRatio || 1;
      modesCanvas.width = Math.floor(w * dpr);
      modesCanvas.height = Math.floor(h * dpr);
      modesCanvas.style.width = w + 'px';
      modesCanvas.style.height = h + 'px';
      const ctx = modesCanvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = '#08121d';
      ctx.fillRect(0, 0, w, h);

      const padT = 32, padB = 24;
      const ph = h - padT - padB;
      const cx = w / 2;
      const amp = Math.min(120, w * 0.34);

      ctx.strokeStyle = 'rgba(148,163,184,0.3)';
      ctx.beginPath(); ctx.moveTo(cx, padT); ctx.lineTo(cx, h - padB); ctx.stroke();

      const colors = ['#22c55e', '#f59e0b', '#c084fc'];
      e.modes.forEach((m, mi) => {
        ctx.strokeStyle = colors[mi % colors.length];
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        const nPts = m.shape.length;
        m.shape.forEach((v, si) => {
          const x = cx + v * amp;
          const y = h - padB - (si / (nPts - 1)) * ph;
          if (si === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
        ctx.fillStyle = colors[mi % colors.length];
        ctx.font = '700 10px monospace';
        ctx.fillText(`M${m.mode}: T=${m.period_s}s`, 12 + mi * 115, 18);
      });
    }
  }

  document.getElementById('et-run-btn')?.addEventListener('click', runETABS);
  document.querySelectorAll('.et-input').forEach((inp) => inp.addEventListener('change', runETABS));
  document.getElementById('et-export-pdf')?.addEventListener('click', () => {
    if (!state.etabsResult) return;
    downloadPDFReport({
      title: 'ETABS Multi-Storey Modal, Seismic & Wind Report',
      mode: 'IS-1893 Seismic / IS-875 Wind / Eigenvalue Modal',
      load_combo: 'EQ + Wind Envelope',
      ...state.etabsResult,
    }, 'ConstructAI_ETABS_Report.pdf');
  });

  window.getFEAContext = function () {
    const r = state.feaResult;
    if (!r) return null;
    return {
      type: 'STAAD_FEA_2D',
      load_combo: r.load_combo,
      summary: r.summary,
      nodes: r.nodes,
      members: r.members.map(({ samples, ...rest }) => rest),
    };
  };

  window.getFEA3DContext = function () {
    return state.fea3dResult ? { type: 'STAAD_FEA_3D_6DOF', ...state.fea3dResult } : null;
  };

  window.getETABSContext = function () {
    return state.etabsResult ? { type: 'ETABS_Seismic', ...state.etabsResult } : null;
  };

  window.getStructuralState = function () {
    return {
      presetKey: state.presetKey,
      frame: state.frame,
      combo: document.getElementById('fea-combo')?.value || '1.5(DL+LL)',
      latScale: document.getElementById('fea-lat-scale')?.value || '1.0',
      fea3d: get3DWizardParams(),
    };
  };

  window.loadStructuralState = function (s) {
    if (!s || !s.frame) return;
    state.presetKey = s.presetKey || 'g2_frame';
    state.frame = JSON.parse(JSON.stringify(s.frame));
    if (s.combo && document.getElementById('fea-combo')) document.getElementById('fea-combo').value = s.combo;
    if (s.latScale && document.getElementById('fea-lat-scale')) document.getElementById('fea-lat-scale').value = s.latScale;
    solveFEA();
    solveFEA3D();
    runETABS();
  };

  solveFEA();
  solveFEA3D();
  runETABS();

  window.addEventListener('resize', () => {
    if (!feaCanvas.closest('[hidden]')) renderFEACanvas();
    if (fea3dCanvas && !fea3dCanvas.closest('[hidden]')) renderFEA3DCanvas();
    if (driftCanvas && !driftCanvas.closest('[hidden]')) renderETABSCharts();
  });
  if (typeof ResizeObserver !== 'undefined' && feaCanvas.parentElement) {
    new ResizeObserver(() => {
      if (!feaCanvas.closest('[hidden]')) renderFEACanvas();
    }).observe(feaCanvas.parentElement);
  }
  if (typeof ResizeObserver !== 'undefined' && fea3dCanvas?.parentElement) {
    new ResizeObserver(() => {
      if (!fea3dCanvas.closest('[hidden]')) renderFEA3DCanvas();
    }).observe(fea3dCanvas.parentElement);
  }
  if (typeof ResizeObserver !== 'undefined' && driftCanvas?.parentElement) {
    new ResizeObserver(() => {
      if (!driftCanvas.closest('[hidden]')) renderETABSCharts();
    }).observe(driftCanvas.parentElement);
  }
  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail.tabId === 'tab-structural') {
      requestAnimationFrame(() => {
        renderFEACanvas();
        renderFEA3DCanvas();
        renderETABSCharts();
      });
      setTimeout(() => {
        renderFEACanvas();
        renderFEA3DCanvas();
        renderETABSCharts();
      }, 60);
    }
  });
})();
