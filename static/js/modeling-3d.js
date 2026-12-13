/* modeling-3d.js — Independent Revit-Style 3D BIM & IS-456/IS-2502 Structural Studio */
(function () {
  'use strict';

  const canvas = document.getElementById('bim-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const hud = document.getElementById('bim-hud');

  const state = {
    toolMode: 'orbit', // 'orbit' | 'pushpull'
    viewMode: 'bim', // 'bim' | 'structural' | 'exploded' | 'wireframe'
    yaw: 0.68,
    pitch: 0.48,
    zoom: 1.0,
    lastScale: 24,
    showFootings: true,
    showGrid: true,
    showWalls: true,
    showMep: true,
    levelFilter: 'all',
    sectionCutPct: 100,
    selectedMark: null,
    highlightClashBbox: null,
    cadWalls: null,
    cadOpenings: null,
    cadColumns: null,
    cadRooms: null,
    cadBuiltupZones: null,
    cadFloorPlans: null,
    cadGrid: null,
    levelHeightsM: null,
    cadSpan: null,
    cadMeta: null,
    importedIfcBounds: null,
    timeline4dPct: 100,
    measureMarks: [],
    revSnapshot: null,
    archSpecs: {
      wall_thickness_m: 0.23,
      int_wall_thickness_m: 0.115,
      slab_thickness_m: 0.15,
      plinth_height_m: 0.45,
      parapet_height_m: 0.90,
      door_height_m: 2.10,
      window_sill_m: 0.90,
      window_height_m: 1.20,
      roof_type: 'flat',
    },
    undoStack: [],
    pushPullDrag: null,
    dragging: false,
    dragMoved: 0,
    lastMouse: null,
    analysis: null,
    bbs: null,
    bim: null,
    clashes: null,
    projectedPolys: [], // front-to-back hit-testing cache
  };

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function pushUndo() {
    if (!state.bim?.elements) return;
    state.undoStack.push(JSON.stringify(state.bim.elements));
    if (state.undoStack.length > 40) state.undoStack.shift();
  }

  function getParams() {
    const val = (id, def) => document.getElementById(id)?.value ?? def;
    return {
      length_m: Number(val('mod-length', 15)),
      width_m: Number(val('mod-width', 12)),
      floors: Number(val('mod-floors', 3)),
      floor_height_m: Number(val('mod-height', 3.1)),
      bay_x_m: Number(val('mod-bayx', 4.5)),
      bay_y_m: Number(val('mod-bayy', 4.0)),
      concrete_grade: String(val('mod-conc', 'M25')),
      steel_grade: String(val('mod-steel', 'Fe500D')),
      sbc_kpa: Number(val('mod-sbc', 180)),
      live_load_kn_m2: Number(val('mod-ll', 3.0)),
      seismic_zone: String(val('mod-zone', 'III')),
      mep_clash_demo: Boolean(document.getElementById('mod-mep-clash')?.checked),
      cad_walls: Array.isArray(state.cadWalls) && state.cadWalls.length ? state.cadWalls : undefined,
      cad_openings: Array.isArray(state.cadOpenings) && state.cadOpenings.length ? state.cadOpenings : undefined,
      cad_columns: Array.isArray(state.cadColumns) && state.cadColumns.length ? state.cadColumns : undefined,
      cad_rooms: Array.isArray(state.cadRooms) && state.cadRooms.length ? state.cadRooms : undefined,
      builtup_zones: Array.isArray(state.cadBuiltupZones) && state.cadBuiltupZones.length ? state.cadBuiltupZones : undefined,
      floor_plans: Array.isArray(state.cadFloorPlans) && state.cadFloorPlans.length ? state.cadFloorPlans : undefined,
      cad_grid: state.cadGrid || undefined,
      level_heights_m: Array.isArray(state.levelHeightsM) && state.levelHeightsM.length ? state.levelHeightsM : undefined,
      cad_span_x: state.cadSpan?.x || undefined,
      cad_span_z: state.cadSpan?.z || undefined,
      ...state.archSpecs,
    };
  }

  function resize() {
    const wrap = canvas.parentElement;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(rect.width * dpr);
    canvas.height = Math.floor(rect.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    render3D();
  }

  function project(x, y, z, cx, cy, scale) {
    const cosY = Math.cos(state.yaw), sinY = Math.sin(state.yaw);
    const cosP = Math.cos(state.pitch), sinP = Math.sin(state.pitch);

    const rx = x * cosY - z * sinY;
    const rz = x * sinY + z * cosY;
    const ry = y * cosP - rz * sinP;
    const depth = y * sinP + rz * cosP;

    const camDist = 52;
    const persp = camDist / Math.max(8, camDist + depth);
    return {
      x: cx + rx * scale * persp,
      y: cy - ry * scale * persp,
      depth,
    };
  }

  function makeBoxFaces(x, y, z, dx, dy, dz, color, stroke, meta = {}) {
    const yaw = Number(meta.yawRad || 0);
    let verts;
    if (Math.abs(yaw) > 0.001) {
      const cx = x + dx * 0.5;
      const cz = z + dz * 0.5;
      const hx = dx * 0.5;
      const hz = dz * 0.5;
      const c = Math.cos(yaw);
      const s = Math.sin(yaw);
      const rotXZ = (lx, lz) => [cx + lx * c - lz * s, cz + lx * s + lz * c];
      const [x0, z0] = rotXZ(-hx, -hz);
      const [x1, z1] = rotXZ(hx, -hz);
      const [x2, z2] = rotXZ(hx, hz);
      const [x3, z3] = rotXZ(-hx, hz);
      verts = [
        [x0, y, z0], [x1, y, z1], [x2, y, z2], [x3, y, z3],
        [x0, y + dy, z0], [x1, y + dy, z1], [x2, y + dy, z2], [x3, y + dy, z3],
      ];
    } else {
      verts = [
        [x, y, z], [x + dx, y, z], [x + dx, y, z + dz], [x, y, z + dz],
        [x, y + dy, z], [x + dx, y + dy, z], [x + dx, y + dy, z + dz], [x, y + dy, z + dz],
      ];
    }
    const faces = [
      { idx: [4, 5, 6, 7], shade: 1.0 },
      { idx: [0, 1, 5, 4], shade: 0.85 },
      { idx: [1, 2, 6, 5], shade: 0.72 },
      { idx: [2, 3, 7, 6], shade: 0.65 },
      { idx: [3, 0, 4, 7], shade: 0.78 },
    ];
    return faces.map((f) => ({
      pts: f.idx.map((i) => verts[i]),
      color,
      stroke,
      shade: f.shade,
      alpha: meta.alpha,
      mark: meta.mark || null,
      ifcType: meta.ifcType || null,
      wireOnly: Boolean(meta.wireOnly),
    }));
  }

  function shadeHex(hex, factor) {
    const clean = hex.replace('#', '');
    const r = Math.min(255, Math.round(parseInt(clean.slice(0, 2), 16) * factor));
    const g = Math.min(255, Math.round(parseInt(clean.slice(2, 4), 16) * factor));
    const b = Math.min(255, Math.round(parseInt(clean.slice(4, 6), 16) * factor));
    return `rgb(${r},${g},${b})`;
  }

  function pointInPoly(px, py, pts) {
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const xi = pts[i].x, yi = pts[i].y;
      const xj = pts[j].x, yj = pts[j].y;
      const intersect = ((yi > py) !== (yj > py)) && (px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-9) + xi);
      if (intersect) inside = !inside;
    }
    return inside;
  }

  const TYPE_STYLES = {
    IfcFooting: { color: '#64748b', stroke: '#94a3b8', alpha: 1.0 },
    IfcColumn: { color: '#ef4444', stroke: '#fca5a5', alpha: 1.0 },
    IfcBeam: { color: '#f59e0b', stroke: '#fcd34d', alpha: 1.0 },
    IfcSlab: { color: '#cbd5e1', stroke: '#94a3b8', alpha: 0.86 },
    IfcWall: { color: '#2563eb', stroke: '#93c5fd', alpha: 0.62 },
    IfcDoor: { color: '#b45309', stroke: '#fde68a', alpha: 0.94 },
    IfcWindow: { color: '#38bdf8', stroke: '#e0f2fe', alpha: 0.68 },
    IfcRoof: { color: '#c2410c', stroke: '#fdba74', alpha: 0.94 },
    IfcStair: { color: '#14b8a6', stroke: '#5eead4', alpha: 0.92 },
    IfcDistributionFlowElement: { color: '#10b981', stroke: '#6ee7b7', alpha: 0.95 },
  };

  function render3D() {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width || 720;
    const h = rect.height || 500;
    ctx.fillStyle = '#07111c';
    ctx.fillRect(0, 0, w, h);

    const inp = state.analysis?.inputs || getParams();
    const ib = state.importedIfcBounds;
    const L = ib ? Math.max(4, ib.max_x - ib.min_x) : (inp.length_m || 15);
    const W = ib ? Math.max(4, ib.max_z - ib.min_z) : (inp.width_m || 12);
    const F = inp.floors || 3;
    const H = inp.floor_height_m || 3.1;
    const nx = inp.nx || Math.max(1, Math.round(L / (inp.bay_x_m || 4.5)));
    const ny = inp.ny || Math.max(1, Math.round(W / (inp.bay_y_m || 4.0)));
    const bx = L / nx;
    const by = W / ny;
    const totalH = ib ? Math.max(3, ib.max_y - ib.min_y) : (F * H);
    const maxDim = Math.max(L, W, totalH);
    const scale = (Math.min(w, h) * 0.54 / maxDim) * state.zoom;
    state.lastScale = scale;
    const cx = w / 2;
    const cy = h * 0.58 + (totalH * 0.16 * scale);
    const ox = -L / 2;
    const oz = -W / 2;

    // Ground grid & Structural Axis Bubbles (A, B, C... and 1, 2, 3...)
    if (state.showGrid) {
      ctx.strokeStyle = 'rgba(56, 189, 248, 0.14)';
      ctx.lineWidth = 1;
      const pad = 3.5;
      for (let gx = ox - pad; gx <= -ox + pad; gx += 2.5) {
        const a = project(gx, 0, oz - pad, cx, cy, scale);
        const b = project(gx, 0, -oz + pad, cx, cy, scale);
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
      for (let gz = oz - pad; gz <= -oz + pad; gz += 2.5) {
        const a = project(ox - pad, 0, gz, cx, cy, scale);
        const b = project(-ox + pad, 0, gz, cx, cy, scale);
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }

      // Named structural gridlines + bubbles
      const axes = state.bim?.grid_axes || {
        x_labels: Array.from({ length: nx + 1 }, (_, i) => String.fromCharCode(65 + i)),
        y_labels: Array.from({ length: ny + 1 }, (_, j) => String(j + 1)),
        x_coords: Array.from({ length: nx + 1 }, (_, i) => ox + i * bx),
        z_coords: Array.from({ length: ny + 1 }, (_, j) => oz + j * by),
      };

      ctx.font = '600 10px ui-monospace, monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      axes.x_coords.forEach((xc, i) => {
        const a = project(xc, 0, oz - 1.6, cx, cy, scale);
        const b = project(xc, 0, -oz + 1.6, cx, cy, scale);
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.35)';
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = '#0f172a';
        ctx.strokeStyle = '#facc15';
        ctx.beginPath(); ctx.arc(b.x, b.y, 9, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#fde047';
        ctx.fillText(axes.x_labels[i] || '', b.x, b.y);
      });
      axes.z_coords.forEach((zc, j) => {
        const a = project(ox - 1.6, 0, zc, cx, cy, scale);
        const b = project(-ox + 1.6, 0, zc, cx, cy, scale);
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.35)';
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = '#0f172a';
        ctx.strokeStyle = '#38bdf8';
        ctx.beginPath(); ctx.arc(a.x, a.y, 9, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#7dd3fc';
        ctx.fillText(axes.y_labels[j] || '', a.x, a.y);
      });

      // Storey Level Datum Tags
      const explodeGap = state.viewMode === 'exploded' ? 1.4 : 0;
      for (let fl = 0; fl <= F; fl++) {
        const dyLvl = fl * (H + explodeGap);
        const lp = project(ox - 1.3, dyLvl, -oz + 0.3, cx, cy, scale);
        ctx.fillStyle = '#94a3b8';
        ctx.textAlign = 'right';
        ctx.fillText(`L${fl} (+${(fl * H).toFixed(1)}m)`, lp.x - 4, lp.y);
      }
      ctx.textAlign = 'left';
    }

    const explodeGap = state.viewMode === 'exploded' ? 1.4 : 0;
    const clipHeightY = (state.sectionCutPct / 100) * totalH + 0.05;
    const clashMarks = new Set();
    if (state.clashes?.clashes) {
      state.clashes.clashes.forEach((c) => {
        clashMarks.add(c.element_a);
        clashMarks.add(c.element_b);
      });
    }

    const elements = state.bim?.elements || [];
    const maxY4d = (state.timeline4dPct / 100) * (totalH + 0.5);
    const allFaces = [];

    elements.forEach((el) => {
      const t = el.ifc_type || el.type;
      if (t === 'IfcFooting' && !state.showFootings) return;
      if ((t === 'IfcWall' || t === 'IfcWallStandardCase' || t === 'IfcDoor' || t === 'IfcWindow' || t === 'IfcRoof') && (!state.showWalls || state.viewMode === 'structural')) return;
      if ((t === 'IfcStair' || t === 'IfcDistributionFlowElement') && !state.showMep) return;
      if (state.levelFilter !== 'all' && t !== 'IfcDistributionFlowElement') {
        if (String(el.level_idx) !== String(state.levelFilter)) return;
      }
      if (state.timeline4dPct < 100) {
        if (state.timeline4dPct === 0) return;
        if (t !== 'IfcFooting' && el.y > maxY4d) return;
      }

      // Section cut Z clipping
      const lvlIdx = Math.max(0, (el.level_idx || 1) - 1);
      const yOffset = el.ifc_type === 'IfcFooting' ? 0 : (el.ifc_type === 'IfcDistributionFlowElement' ? 0 : lvlIdx * explodeGap);
      let y0 = el.y + yOffset;
      let dy = el.dy;
      if (el.ifc_type !== 'IfcFooting' && el.y > clipHeightY) return;
      if (el.ifc_type !== 'IfcFooting' && el.y + el.dy > clipHeightY && explodeGap === 0) {
        dy = Math.max(0.05, clipHeightY - el.y);
      }

      const style = TYPE_STYLES[t] || { color: '#94a3b8', stroke: '#cbd5e1', alpha: 1.0 };
      const isSelected = state.selectedMark === el.mark;
      const isClashing = clashMarks.has(el.mark);
      const wallAlpha = t === 'IfcWall' ? (state.cadWalls ? 0.84 : 0.24) : style.alpha;
      const color = isSelected ? '#38bdf8' : (isClashing && t === 'IfcDistributionFlowElement' ? '#f43f5e' : style.color);
      const stroke = isSelected ? '#ffffff' : (isClashing && t === 'IfcDistributionFlowElement' ? '#fda4af' : style.stroke);
      const alpha = isSelected ? 0.95 : (state.viewMode === 'wireframe' ? 0.12 : (t === 'IfcSlab' && state.viewMode === 'structural' ? 0.45 : wallAlpha));

      allFaces.push(...makeBoxFaces(el.x, y0, el.z, el.dx, dy, el.dz, color, stroke, {
        alpha,
        yawRad: el.yaw_rad || 0,
        mark: el.mark,
        ifcType: t,
        wireOnly: state.viewMode === 'wireframe',
      }));
    });

    // Optional highlighted clash volume
    if (state.highlightClashBbox) {
      const b = state.highlightClashBbox;
      allFaces.push(...makeBoxFaces(b.x - 0.15, b.y - 0.15, b.z - 0.15, b.dx + 0.3, b.dy + 0.3, b.dz + 0.3, '#f43f5e', '#ffffff', {
        alpha: 0.55,
      }));
    }

    const projected = allFaces.map((face) => {
      const pts2d = face.pts.map((p) => project(p[0], p[1], p[2], cx, cy, scale));
      const avgDepth = pts2d.reduce((acc, p) => acc + p.depth, 0) / pts2d.length;
      return { ...face, pts2d, avgDepth };
    });
    projected.sort((a, b) => b.avgDepth - a.avgDepth);
    state.projectedPolys = projected;

    projected.forEach((face) => {
      ctx.save();
      if (face.alpha !== undefined) ctx.globalAlpha = face.alpha;
      ctx.beginPath();
      face.pts2d.forEach((p, idx) => {
        if (idx === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      ctx.closePath();
      if (!face.wireOnly || face.mark === state.selectedMark) {
        ctx.fillStyle = shadeHex(face.color, face.shade);
        ctx.fill();
      }
      ctx.strokeStyle = face.stroke;
      ctx.lineWidth = face.mark === state.selectedMark ? 1.8 : 0.75;
      ctx.stroke();
      ctx.restore();
    });

    if (state.measureMarks.length === 2) {
      const e1 = elements.find((x) => x.mark === state.measureMarks[0]);
      const e2 = elements.find((x) => x.mark === state.measureMarks[1]);
      if (e1 && e2) {
        const c1 = [e1.x + e1.dx * 0.5, e1.y + e1.dy * 0.5, e1.z + e1.dz * 0.5];
        const c2 = [e2.x + e2.dx * 0.5, e2.y + e2.dy * 0.5, e2.z + e2.dz * 0.5];
        const p1 = project(c1[0], c1[1], c1[2], cx, cy, scale);
        const p2 = project(c2[0], c2[1], c2[2], cx, cy, scale);
        const dist3d = Math.hypot(c2[0] - c1[0], c2[1] - c1[1], c2[2] - c1[2]);
        ctx.save();
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 2.4;
        ctx.setLineDash([6, 4]);
        ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
        ctx.setLineDash([]);
        [p1, p2].forEach((pt) => {
          ctx.fillStyle = '#facc15';
          ctx.beginPath(); ctx.arc(pt.x, pt.y, 4.5, 0, Math.PI * 2); ctx.fill();
        });
        const mx = (p1.x + p2.x) * 0.5, my = (p1.y + p2.y) * 0.5;
        ctx.fillStyle = '#0f172a';
        ctx.fillRect(mx - 42, my - 20, 84, 18);
        ctx.fillStyle = '#fde047';
        ctx.font = 'bold 11px ui-monospace, monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`${dist3d.toFixed(2)} m`, mx, my - 7);
        ctx.restore();
      }
    }

    if (hud) {
      if (state.pushPullDrag) {
        const el = state.bim?.elements?.find((x) => x.mark === state.pushPullDrag.mark);
        hud.textContent = `PUSH/PULL ${state.pushPullDrag.mark}: H = ${el?.dy?.toFixed(2) || 0}m · W = ${el?.dx?.toFixed(2) || 0}m (Release to apply)`;
      } else {
        const selTag = state.selectedMark ? ` | Selected: ${state.selectedMark}` : '';
        const modeHint = state.toolMode === 'pushpull'
          ? 'Mode: PUSH/PULL (Drag vertical/Shift+X to stretch)'
          : (state.toolMode === 'measure' ? 'Mode: 3D MEASURE (Click 2 BIM elements)' : 'Drag Orbit · Click Element');
        const seqTag = state.timeline4dPct < 100 ? ` | 4D: ${state.timeline4dPct}%` : '';
        hud.textContent = `3D BIM: ${state.viewMode.toUpperCase()} | ${L.toFixed(1)}m × ${W.toFixed(1)}m × ${F} Floors | Cut: ${state.sectionCutPct}%${seqTag}${selTag} | ${modeHint}`;
      }
    }
  }

  function hitElementAt(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    for (let i = state.projectedPolys.length - 1; i >= 0; i--) {
      const poly = state.projectedPolys[i];
      if (poly.mark && pointInPoly(px, py, poly.pts2d)) return poly.mark;
    }
    return null;
  }

  function inspectMark(mark) {
    state.selectedMark = mark || null;
    const box = document.getElementById('bim-prop-inspector');
    if (box) {
      const el = state.bim?.elements?.find((x) => x.mark === mark);
      if (!el) {
        box.innerHTML = '<span style="color:#94a3b8">Click any 3D element (or switch to <strong>Push / Pull</strong> tool and drag up/down) to resize walls, slabs, columns &amp; roofs live.</span>';
      } else {
        box.innerHTML = `
          <div class="metric-pair"><span>Mark</span><strong>${esc(el.mark)}</strong></div>
          <div class="metric-pair"><span>IFC Class</span><strong>${esc(el.ifc_type)}</strong></div>
          <div class="metric-pair"><span>Level</span><strong>${esc(el.level)}</strong></div>
          <div class="metric-pair"><span>Section</span><strong>${esc(el.section)}</strong></div>
          <div class="metric-pair"><span>Volume</span><strong>${el.volume_m3} m³</strong></div>
          <div class="form-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin-top:8px">
            <div class="form-group"><label>Height dy (m)</label><input type="number" step="0.05" min="0.05" id="bp-dy" value="${el.dy}"/></div>
            <div class="form-group"><label>Width dx (m)</label><input type="number" step="0.05" min="0.05" id="bp-dx" value="${el.dx}"/></div>
            <div class="form-group"><label>Depth dz (m)</label><input type="number" step="0.05" min="0.05" id="bp-dz" value="${el.dz}"/></div>
            <div class="form-group"><label>Base Y (m)</label><input type="number" step="0.05" id="bp-y" value="${el.y}"/></div>
          </div>
          <div style="display:flex;gap:6px;margin-top:8px">
            <button type="button" id="bp-push-up" class="btn btn-sm btn-primary" style="flex:1">⬆️ Push +0.3m</button>
            <button type="button" id="bp-pull-dn" class="btn btn-sm btn-outline" style="flex:1">⬇️ Pull -0.3m</button>
          </div>
          <div style="display:flex;gap:6px;margin-top:6px">
            <button type="button" id="bp-del-btn" class="btn btn-sm" style="flex:1;background:#fee2e2;color:#991b1b">🗑️ Delete</button>
            <button type="button" id="bim-deselect-btn" class="btn btn-sm btn-outline" style="flex:1">Deselect</button>
          </div>
        `;
        const updateElGeom = (fn) => {
          pushUndo();
          fn(el);
          el.volume_m3 = Number((el.dx * el.dy * el.dz).toFixed(3));
          renderElementSchedule();
          inspectMark(el.mark);
        };
        document.getElementById('bp-dy')?.addEventListener('change', (ev) => updateElGeom((o) => { o.dy = Math.max(0.05, Number(ev.target.value) || 0.5); }));
        document.getElementById('bp-dx')?.addEventListener('change', (ev) => updateElGeom((o) => { o.dx = Math.max(0.05, Number(ev.target.value) || 0.5); }));
        document.getElementById('bp-dz')?.addEventListener('change', (ev) => updateElGeom((o) => { o.dz = Math.max(0.05, Number(ev.target.value) || 0.5); }));
        document.getElementById('bp-y')?.addEventListener('change', (ev) => updateElGeom((o) => { o.y = Number(ev.target.value) || 0; }));
        document.getElementById('bp-push-up')?.addEventListener('click', () => updateElGeom((o) => { o.dy = Number((o.dy + 0.30).toFixed(3)); }));
        document.getElementById('bp-pull-dn')?.addEventListener('click', () => updateElGeom((o) => { o.dy = Math.max(0.10, Number((o.dy - 0.30).toFixed(3))); }));
        document.getElementById('bp-del-btn')?.addEventListener('click', () => {
          pushUndo();
          state.bim.elements = state.bim.elements.filter((x) => x.mark !== el.mark);
          renderElementSchedule();
          inspectMark(null);
        });
        document.getElementById('bim-deselect-btn')?.addEventListener('click', () => inspectMark(null));
      }
    }
    render3D();
  }

  // Pointer (Mouse + Touch) Orbit, Interactive Push/Pull Drag, Click-to-Select & Zoom
  canvas.addEventListener('pointerdown', (e) => {
    if (e.isPrimary === false) return;
    try { canvas.setPointerCapture?.(e.pointerId); } catch (_) {}
    if (state.toolMode === 'pushpull') {
      const hitMark = hitElementAt(e.clientX, e.clientY);
      const el = hitMark ? state.bim?.elements?.find((x) => x.mark === hitMark) : null;
      if (el) {
        pushUndo();
        state.selectedMark = el.mark;
        state.pushPullDrag = {
          mark: el.mark,
          startX: e.clientX,
          startY: e.clientY,
          origDx: el.dx,
          origDy: el.dy,
          origDz: el.dz,
        };
        render3D();
        return;
      }
    }
    state.dragging = true;
    state.dragMoved = 0;
    state.lastMouse = { x: e.clientX, y: e.clientY };
  });
  window.addEventListener('pointermove', (e) => {
    if (e.isPrimary === false) return;
    if (state.pushPullDrag) {
      const el = state.bim?.elements?.find((x) => x.mark === state.pushPullDrag.mark);
      if (el) {
        const dY = (state.pushPullDrag.startY - e.clientY) / Math.max(8, state.lastScale);
        const dX = (e.clientX - state.pushPullDrag.startX) / Math.max(8, state.lastScale);
        if (e.shiftKey) {
          el.dx = Number(Math.max(0.08, state.pushPullDrag.origDx + dX).toFixed(3));
        } else {
          el.dy = Number(Math.max(0.08, state.pushPullDrag.origDy + dY).toFixed(3));
        }
        el.volume_m3 = Number((el.dx * el.dy * el.dz).toFixed(3));
        render3D();
      }
      return;
    }
    if (!state.dragging || !state.lastMouse) return;
    const dx = e.clientX - state.lastMouse.x;
    const dy = e.clientY - state.lastMouse.y;
    state.dragMoved += Math.hypot(dx, dy);
    state.lastMouse = { x: e.clientX, y: e.clientY };
    state.yaw += dx * 0.01;
    state.pitch = Math.max(0.05, Math.min(1.48, state.pitch + dy * 0.01));
    render3D();
  });
  function finishBimPointer(e) {
    if (e?.isPrimary === false) return;
    if (state.pushPullDrag) {
      const m = state.pushPullDrag.mark;
      state.pushPullDrag = null;
      renderElementSchedule();
      inspectMark(m);
      return;
    }
    if (state.dragging && state.dragMoved <= 4 && e) {
      const hitMark = hitElementAt(e.clientX, e.clientY);
      if (state.toolMode === 'measure' && hitMark) {
        if (state.measureMarks.length >= 2) state.measureMarks = [];
        state.measureMarks.push(hitMark);
        if (state.measureMarks.length === 2) {
          const els = state.bim?.elements || [];
          const a = els.find((x) => x.mark === state.measureMarks[0]);
          const b = els.find((x) => x.mark === state.measureMarks[1]);
          const insp = document.getElementById('bim-prop-inspector');
          if (a && b && insp) {
            const dx = (b.x + b.dx * 0.5) - (a.x + a.dx * 0.5);
            const dy = (b.y + b.dy * 0.5) - (a.y + a.dy * 0.5);
            const dz = (b.z + b.dz * 0.5) - (a.z + a.dz * 0.5);
            const d3 = Math.hypot(dx, dy, dz);
            const dh = Math.hypot(dx, dz);
            insp.innerHTML = `<div class="metric-pair"><span>3D Measure</span><strong>${esc(a.mark)} ↔ ${esc(b.mark)}</strong></div>
              <div class="metric-pair"><span>3D Distance</span><strong>${d3.toFixed(3)} m</strong></div>
              <div class="metric-pair"><span>Plan Dist (XZ)</span><strong>${dh.toFixed(3)} m</strong></div>
              <div class="metric-pair"><span>Vertical ΔY</span><strong>${dy.toFixed(3)} m</strong></div>`;
          }
        }
        render3D();
      } else {
        inspectMark(hitMark);
      }
    }
    state.dragging = false;
    state.lastMouse = null;
  }
  window.addEventListener('pointerup', finishBimPointer);
  window.addEventListener('pointercancel', finishBimPointer);
  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    state.zoom = Math.max(0.45, Math.min(2.8, state.zoom * (e.deltaY < 0 ? 1.08 : 0.92)));
    render3D();
  }, { passive: false });

  async function runStructuralAnalysis() {
    const params = getParams();
    try {
      const res = await fetch('/api/modeling/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'Analysis failed');
      state.analysis = data.analysis;
      state.bbs = data.bbs;
      state.bim = data.bim;
      state.clashes = data.clashes;
      state.importedIfcBounds = null;
      state.highlightClashBbox = null;
      populateLevelBrowser();
      renderAnalysisResults();
      renderBBSResults();
      renderClashResults();
      renderElementSchedule();
      render5D4DSummary();
      render3D();
    } catch (err) {
      console.error(err);
    }
  }

  function populateLevelBrowser() {
    const sel = document.getElementById('bim-level-filter');
    if (!sel || !state.bim?.levels) return;
    const prev = sel.value;
    sel.innerHTML = '<option value="all">All Building Storeys (3D)</option>' +
      state.bim.levels.map((lv) => `<option value="${lv.index}">${esc(lv.name)} · RL +${lv.rl_m}m</option>`).join('');
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
    else state.levelFilter = 'all';
  }

  function renderAnalysisResults() {
    const a = state.analysis;
    if (!a) return;
    const d = a.design, t = a.takeoff, g = a.grid;
    const badge = (st) => `<span class="status-pill ${st === 'PASS' ? 'status-pass' : 'status-warn'}">${esc(st)}</span>`;

    const tbody = document.getElementById('mod-results-body');
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <th>${esc(d.slab.type)}</th>
          <td>${d.slab.thickness_mm} mm thk (Ly/Lx=${d.slab.aspect_ratio})</td>
          <td>Mu = ${d.slab.mu_knm_m} kN·m/m</td>
          <td>${esc(d.slab.rebar)}</td>
          <td>${badge(d.slab.status)}</td>
        </tr>
        <tr>
          <th>RCC Beams</th>
          <td>${esc(d.beam.size_mm)} mm</td>
          <td>Mu = ${d.beam.mu_knm} / ${d.beam.mu_lim_knm} kN·m · Vu = ${d.beam.vu_kn} kN</td>
          <td>${esc(d.beam.rebar)}</td>
          <td>${badge(d.beam.status)}</td>
        </tr>
        <tr>
          <th>RCC Columns (${g.total_columns} nos)</th>
          <td>${esc(d.column.size_mm)} mm</td>
          <td>Pu = ${d.column.pu_kn} kN (${d.column.steel_pct}% steel)</td>
          <td>${esc(d.column.rebar)}</td>
          <td>${badge(d.column.status)}</td>
        </tr>
        <tr>
          <th>Pad Footings (${g.columns_per_floor} nos)</th>
          <td>${esc(d.footing.size_m)} m</td>
          <td>q_net = ${d.footing.net_pressure_kpa} ≤ SBC ${d.footing.sbc_kpa} kPa</td>
          <td>12mm φ @ 150mm c/c both ways</td>
          <td>${badge(d.footing.status)}</td>
        </tr>
        <tr>
          <th>Seismic Check (IS-1893 Zone ${esc(d.seismic.zone)})</th>
          <td>W = ${d.seismic.seismic_weight_kn} kN</td>
          <td>Ah = ${d.seismic.ah} · Base Shear Vb = ${d.seismic.base_shear_kn} kN</td>
          <td>SMRF Ductile Detailing (IS-13920)</td>
          <td>${badge('PASS')}</td>
        </tr>`;
    }

    const assBox = document.getElementById('mod-assumptions-box');
    if (assBox && Array.isArray(a.assumptions)) {
      assBox.innerHTML = '<strong>Formulation &amp; Code Notes:</strong> ' + a.assumptions.map(esc).join(' · ');
    }

    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    const steelDisplay = state.bbs ? `${state.bbs.total_steel_mt} MT (${state.bbs.total_steel_kg.toLocaleString()} kg)` : `${t.steel_mt} MT`;
    set('mod-kpi-area', `${g.builtup_area_sqft.toLocaleString()} sqft`);
    set('mod-kpi-conc', `${t.concrete_m3} m³`);
    set('mod-kpi-steel', steelDisplay);
    set('mod-kpi-form', `${t.formwork_m2} m²`);
  }

  function renderBBSResults() {
    const bbs = state.bbs;
    if (!bbs) return;
    const sumEl = document.getElementById('mod-bbs-summary');
    if (sumEl) {
      const diaStr = Object.entries(bbs.summary_by_dia_kg || {}).map(([k, v]) => `${k}: ${v}kg`).join(' | ');
      sumEl.textContent = `Total: ${bbs.total_steel_kg.toLocaleString()} kg (${bbs.total_steel_mt} MT) · Ld/φ=${bbs.ld_phi_ratio} · ${diaStr}`;
    }
    const body = document.getElementById('mod-bbs-body');
    if (body) {
      body.innerHTML = (bbs.items || []).map((r) => `
        <tr>
          <td><strong>${esc(r.mark)}</strong></td>
          <td>${esc(r.member)}</td>
          <td>${r.dia_mm} mm</td>
          <td>${esc(r.shape)}</td>
          <td><code>${esc(r.formula)}</code></td>
          <td>${r.cut_len_m.toFixed(3)}</td>
          <td>${r.count}</td>
          <td>${r.total_len_m.toLocaleString()}</td>
          <td><strong>${r.weight_kg.toLocaleString()}</strong></td>
        </tr>`).join('');
    }
  }

  function renderClashResults() {
    const cl = state.clashes;
    if (!cl) return;
    const countBadge = document.getElementById('bim-clash-count');
    if (countBadge) countBadge.textContent = cl.total_clashes;
    const kpiClash = document.getElementById('mod-kpi-clash');
    if (kpiClash) {
      kpiClash.textContent = cl.total_clashes === 0 ? '0 Clashes ✅' : `${cl.total_clashes} (${cl.critical_count} Crit)`;
    }
    const pill = document.getElementById('mod-clash-summary');
    if (pill) {
      pill.className = `status-pill ${cl.total_clashes === 0 ? 'status-pass' : 'status-warn'}`;
      pill.textContent = cl.total_clashes === 0
        ? `CLEAR — 0 Geometric Clashes · Headroom ${cl.clear_headroom_m}m`
        : `${cl.critical_count} Critical · ${cl.warning_count} Warning · Headroom ${cl.clear_headroom_m}m`;
    }
    const body = document.getElementById('mod-clash-body');
    if (body) {
      if (!cl.clashes.length) {
        body.innerHTML = '<tr><td colspan="7" style="text-align:center;color:var(--green);font-weight:600">✅ Zero 3D geometric clashes detected between Footings, Columns, Beams, Stair Core, and MEP Risers.</td></tr>';
      } else {
        body.innerHTML = cl.clashes.map((c, idx) => `
          <tr>
            <td><strong>${esc(c.id)}</strong></td>
            <td><span class="status-pill ${c.severity === 'CRITICAL' ? 'status-warn' : 'status-info'}">${esc(c.severity)}</span></td>
            <td>${esc(c.category)}</td>
            <td><strong>${esc(c.element_a)}</strong> ↔ ${esc(c.element_b)}</td>
            <td>${esc(c.location)}</td>
            <td>${esc(c.resolution)}</td>
            <td><button type="button" class="btn btn-sm btn-primary bim-locate-clash" data-clash-idx="${idx}">👁️ Locate</button></td>
          </tr>`).join('');
        body.querySelectorAll('.bim-locate-clash').forEach((btn) => {
          btn.addEventListener('click', () => {
            const c = cl.clashes[Number(btn.dataset.clashIdx)];
            if (c?.bbox) {
              state.highlightClashBbox = c.bbox;
              state.selectedMark = c.element_a;
              render3D();
            }
          });
        });
      }
    }
  }

  function renderElementSchedule() {
    const body = document.getElementById('mod-sched-body');
    const filter = document.getElementById('bim-sched-filter')?.value || 'all';
    if (!body || !state.bim?.elements) return;
    const rows = state.bim.elements.filter((e) => filter === 'all' || e.ifc_type === filter).slice(0, 150);
    body.innerHTML = rows.map((e) => `
      <tr>
        <td><strong>${esc(e.mark)}</strong></td>
        <td><code>${esc(e.ifc_type)}</code></td>
        <td>${esc(e.level)}</td>
        <td>${esc(e.grid_ref)}</td>
        <td>${esc(e.section)}</td>
        <td>${esc(e.material)}</td>
        <td>${e.volume_m3}</td>
        <td><button type="button" class="btn btn-sm btn-outline bim-focus-el" data-mark="${esc(e.mark)}">👁️ Focus</button></td>
      </tr>`).join('');
    body.querySelectorAll('.bim-focus-el').forEach((btn) => {
      btn.addEventListener('click', () => inspectMark(btn.dataset.mark));
    });
  }

  function render5D4DSummary() {
    const box = document.getElementById('bim-5d4d-summary');
    if (!box || !state.analysis) return;
    const g = state.analysis.grid, t = state.analysis.takeoff, i = state.analysis.inputs;
    const bbsMt = state.bbs?.total_steel_mt ?? t.steel_mt;
    box.innerHTML = `Ready to sync: <strong>${g.builtup_area_sqft.toLocaleString()} sqft</strong> across <strong>${i.floors} storeys</strong> · Concrete <strong>${t.concrete_m3} m³</strong> · BBS Rebar <strong>${bbsMt} MT</strong> · Formwork <strong>${t.formwork_m2} m²</strong>.`;
  }

  // Toolbar bindings
  document.querySelectorAll('[data-bim-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.viewMode = btn.dataset.bimView;
      document.querySelectorAll('[data-bim-view]').forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      render3D();
    });
  });

  document.getElementById('bim-cam-iso')?.addEventListener('click', () => { state.yaw = 0.68; state.pitch = 0.48; state.zoom = 1; render3D(); });
  document.getElementById('bim-cam-top')?.addEventListener('click', () => { state.yaw = 0.0; state.pitch = 1.46; state.zoom = 1; render3D(); });
  document.getElementById('bim-cam-front')?.addEventListener('click', () => { state.yaw = 0.0; state.pitch = 0.08; state.zoom = 1; render3D(); });
  document.getElementById('bim-cam-east')?.addEventListener('click', () => { state.yaw = Math.PI / 2; state.pitch = 0.08; state.zoom = 1; render3D(); });

  const bindToggle = (id, key) => {
    document.getElementById(id)?.addEventListener('click', (e) => {
      state[key] = !state[key];
      e.currentTarget.classList.toggle('active', state[key]);
      render3D();
    });
  };
  bindToggle('bim-toggle-grid', 'showGrid');
  bindToggle('bim-toggle-footings', 'showFootings');
  bindToggle('bim-toggle-walls', 'showWalls');
  bindToggle('bim-toggle-mep', 'showMep');

  document.getElementById('bim-section-cut')?.addEventListener('input', (e) => {
    state.sectionCutPct = Number(e.target.value || 100);
    const valEl = document.getElementById('bim-section-val');
    if (valEl) valEl.textContent = `${state.sectionCutPct}%`;
    render3D();
  });

  document.getElementById('bim-level-filter')?.addEventListener('change', (e) => {
    state.levelFilter = e.target.value;
    render3D();
  });

  document.getElementById('bim-sched-filter')?.addEventListener('change', renderElementSchedule);

  // Sub-tabs under BIM card
  const subBtns = document.querySelectorAll('[data-bim-sub]');
  const subPanels = document.querySelectorAll('[data-bim-panel]');
  subBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.bimSub;
      subBtns.forEach((b) => {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', String(b === btn));
      });
      subPanels.forEach((p) => {
        const show = p.dataset.bimPanel === target;
        p.hidden = !show;
        if (show) p.removeAttribute('hidden');
      });
    });
  });

  // Tool Modes (Orbit vs Push/Pull vs Measure), Add 3D Block & Undo
  function setToolMode(m) {
    state.toolMode = m;
    if (m !== 'measure') state.measureMarks = [];
    const ob = document.getElementById('bim-tool-orbit');
    const pp = document.getElementById('bim-tool-pushpull');
    const ms = document.getElementById('bim-tool-measure');
    if (ob) { ob.classList.toggle('active', m === 'orbit'); ob.setAttribute('aria-pressed', String(m === 'orbit')); }
    if (pp) { pp.classList.toggle('active', m === 'pushpull'); pp.setAttribute('aria-pressed', String(m === 'pushpull')); }
    if (ms) { ms.classList.toggle('active', m === 'measure'); ms.setAttribute('aria-pressed', String(m === 'measure')); }
    canvas.style.cursor = m === 'pushpull' ? 'ns-resize' : (m === 'measure' ? 'crosshair' : 'grab');
    render3D();
  }
  document.getElementById('bim-tool-orbit')?.addEventListener('click', () => setToolMode('orbit'));
  document.getElementById('bim-tool-pushpull')?.addEventListener('click', () => setToolMode('pushpull'));
  document.getElementById('bim-tool-measure')?.addEventListener('click', () => setToolMode('measure'));

  document.getElementById('bim-add-box')?.addEventListener('click', () => {
    if (!state.bim?.elements) return;
    pushUndo();
    const inp = state.analysis?.inputs || getParams();
    const mark = `CUSTOM-${state.bim.elements.length + 1}`;
    const yTop = (inp.floors || 1) * (inp.floor_height_m || 3.1);
    state.bim.elements.push({
      mark,
      ifc_type: 'IfcSlab',
      discipline: 'Architectural',
      level_idx: inp.floors || 1,
      level: 'Custom Massing',
      x: -2.0,
      y: yTop,
      z: roundTo(inp.width_m / 2 - 0.1, 2),
      dx: 4.0,
      dy: 0.25,
      dz: 2.2,
      section: 'Custom Extruded 3D Block (Use Push/Pull)',
      material: inp.concrete_grade || 'M25',
      volume_m3: 2.2,
      grid_ref: 'Custom',
    });
    setToolMode('pushpull');
    renderElementSchedule();
    inspectMark(mark);
  });

  function roundTo(v, d) {
    return Number((v || 0).toFixed(d));
  }

  document.getElementById('bim-undo')?.addEventListener('click', () => {
    if (!state.undoStack.length || !state.bim) return;
    state.bim.elements = JSON.parse(state.undoStack.pop());
    renderElementSchedule();
    inspectMark(null);
  });

  // Shared helper to load 2D entities -> CAD walls/openings & optionally pop up Essential 3D Form
  async function ingest2DEntitiesIntoBIM(entities, label) {
    const res = await fetch('/api/modeling/sync-cad', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ entities }),
    });
    const data = await res.json();
    if (data.status !== 'success') throw new Error(data.error || 'CAD sync failed');
    const inf = data.inferred;
    const setVal = (id, v) => { const el = document.getElementById(id); if (el && v) el.value = v; };
    setVal('mod-length', inf.length_m);
    setVal('mod-width', inf.width_m);
    setVal('mod-bayx', inf.bay_x_m);
    setVal('mod-bayy', inf.bay_y_m);
    if (inf.suggested_floors > 1) setVal('mod-floors', inf.suggested_floors);
    const elev = inf.elevation_specs || {};
    if (elev.floor_height_m) setVal('mod-height', elev.floor_height_m);
    if (elev.plinth_height_m !== undefined) state.archSpecs.plinth_height_m = elev.plinth_height_m;
    if (elev.parapet_height_m !== undefined) state.archSpecs.parapet_height_m = elev.parapet_height_m;
    if (elev.slab_thickness_m) state.archSpecs.slab_thickness_m = elev.slab_thickness_m;
    if (elev.door_height_m) state.archSpecs.door_height_m = elev.door_height_m;
    if (elev.window_sill_m) state.archSpecs.window_sill_m = elev.window_sill_m;
    if (elev.roof_type) state.archSpecs.roof_type = elev.roof_type;

    state.cadWalls = inf.cad_walls || null;
    state.cadOpenings = inf.cad_openings || null;
    state.cadColumns = inf.cad_columns || null;
    state.cadRooms = inf.cad_rooms || null;
    state.cadBuiltupZones = inf.builtup_zones || null;
    state.cadFloorPlans = inf.floor_plans || null;
    state.cadGrid = inf.cad_grid || null;
    state.levelHeightsM = Array.isArray(elev.floor_heights_m) && elev.floor_heights_m.length ? elev.floor_heights_m : null;
    state.cadSpan = inf.cad_span_x ? { x: inf.cad_span_x, z: inf.cad_span_z } : null;
    state.cadMeta = inf;
    const stEl = document.getElementById('bim-cad-sync-status');
    const clrBtn = document.getElementById('bim-clear-cad');
    if (stEl && stEl.firstElementChild) {
      const views = inf.detected_views || [];
      const nElev = views.filter((v) => v.role === 'elevation').length;
      const nSec = views.filter((v) => v.role === 'section').length;
      const nPlan = inf.floor_plans?.length || 1;
      const gridNote = inf.grid_lines_filtered_count ? ` · ${inf.grid_lines_filtered_count} grid lines separated` : '';
      const areaTxt = inf.builtup_area_m2 ? ` · Built-up ${inf.builtup_area_m2} m²` : '';
      stEl.firstElementChild.textContent = `${label}: ${nPlan} plan(s), ${nElev} elev, ${nSec} sec${areaTxt}${gridNote}`;
    }
    if (clrBtn) clrBtn.hidden = false;
    return inf;
  }

  async function openEssentialSpecModal(promptText, has2d) {
    const dlg = document.getElementById('bim-ai-spec-dialog');
    const bannerEl = document.getElementById('bim-spec-banner');
    const notesEl = document.getElementById('bim-spec-notes');
    const statusEl = document.getElementById('bim-ai-status');
    if (!dlg) return;

    const cur = getParams();
    if (statusEl) statusEl.textContent = '✨ AI preparing essential 3D specs form…';

    let spec = {
      summary: has2d
        ? 'Separated CAD Plans, Elevations, Sections & Structural Grid. Confirm built-up heights before building 3D.'
        : 'Confirm essential 3D parameters to generate or modify your building model.',
      params: { ...cur, ...state.archSpecs, use_2d_drawing: Boolean(has2d) },
      essential_notes: [
        { field: 'Floor Height', advice: 'Controls column heights & extruded wall vertical height' },
        { field: 'Outer/Inner Wall Width', advice: 'Controls perimeter vs interior partition masonry thickness' },
      ],
    };

    const cadSummary = state.cadMeta ? {
      detected_views: state.cadMeta.detected_views || [],
      floor_plans: (state.cadMeta.floor_plans || []).map((fp) => ({
        level_idx: fp.level_idx,
        level_name: fp.level_name,
        builtup_area_m2: fp.builtup_area_m2,
        cad_walls: (fp.cad_walls || []).slice(0, 12),
        cad_columns: (fp.cad_columns || []).slice(0, 12),
      })),
      elevation_specs: state.cadMeta.elevation_specs || {},
      builtup_area_m2: state.cadMeta.builtup_area_m2,
      cad_grid: state.cadMeta.cad_grid || {},
      suggested_floors: state.cadMeta.suggested_floors,
      grid_lines_filtered_count: state.cadMeta.grid_lines_filtered_count || 0,
    } : undefined;

    try {
      const res = await fetch('/api/ai/bim-spec-form', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          description: promptText || '',
          has_2d: Boolean(has2d),
          current_params: cur,
          cad_summary: cadSummary,
        }),
      });
      const data = await res.json();
      if (res.ok && data.status === 'success' && data.spec) {
        spec = data.spec;
        if (statusEl) statusEl.textContent = `✅ Whole-sheet form pre-filled via Gemini (Key ${data.key_slot}/${data.pool_size})`;
      } else if (statusEl) {
        statusEl.textContent = 'Form ready with sheet-detected engineering defaults.';
      }
    } catch (_) {
      if (statusEl) statusEl.textContent = 'Form ready with sheet-detected engineering defaults.';
    }

    const p = spec.params || {};
    const setV = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = v; };
    setV('spec-prompt', promptText || '');
    setV('spec-floors', p.floors ?? cur.floors);
    setV('spec-floor-height', p.floor_height_m ?? cur.floor_height_m);
    const heightsArr = (Array.isArray(p.level_heights_m) && p.level_heights_m.length) ? p.level_heights_m : (state.levelHeightsM || []);
    setV('spec-floor-heights', heightsArr.length ? heightsArr.join(', ') : '');
    setV('spec-wall-thk', p.wall_thickness_m ?? state.archSpecs.wall_thickness_m);
    setV('spec-int-wall-thk', p.int_wall_thickness_m ?? state.archSpecs.int_wall_thickness_m);
    setV('spec-slab-thk', p.slab_thickness_m ?? state.archSpecs.slab_thickness_m);
    setV('spec-plinth', p.plinth_height_m ?? state.archSpecs.plinth_height_m);
    setV('spec-parapet', p.parapet_height_m ?? state.archSpecs.parapet_height_m);
    setV('spec-door-h', p.door_height_m ?? state.archSpecs.door_height_m);
    setV('spec-win-sill', p.window_sill_m ?? state.archSpecs.window_sill_m);
    setV('spec-win-h', p.window_height_m ?? state.archSpecs.window_height_m);
    setV('spec-roof', p.roof_type ?? state.archSpecs.roof_type);
    setV('spec-conc', p.concrete_grade ?? cur.concrete_grade);
    const use2dChk = document.getElementById('spec-use-2d');
    if (use2dChk) use2dChk.checked = Boolean(p.use_2d_drawing ?? has2d);

    let detectedMeta = '';
    if (state.cadMeta) {
      const views = state.cadMeta.detected_views || [];
      const viewBadges = views.map((v) => `${esc(v.label)} (${esc(v.role)})`).join(' · ');
      const fpSummary = (state.cadMeta.floor_plans || []).map((fp) => `${esc(fp.level_name)}: ${fp.builtup_area_m2} m²`).join(' | ');
      const gridStr = (state.cadMeta.cad_grid?.x?.length || state.cadMeta.cad_grid?.z?.length)
        ? ` | Grid ${state.cadMeta.cad_grid.x.length}×${state.cadMeta.cad_grid.z.length}`
        : '';
      detectedMeta = `<br/><strong>Detected Sheet Views:</strong> ${viewBadges || 'Floor Plan'}`
        + `<br/><strong>Separated Built-Up Zones:</strong> ${fpSummary || `${state.cadMeta.builtup_area_m2 || 0} m²`}${gridStr}`;
    }
    if (bannerEl) bannerEl.innerHTML = `<strong>🤖 AI Specification Check:</strong> ${esc(spec.summary)}${detectedMeta}`;
    if (notesEl) {
      const items = (spec.essential_notes || []).map((n) => `<li><strong>${esc(n.field)}:</strong> ${esc(n.advice)}</li>`).join('');
      notesEl.innerHTML = items ? `<ul style="padding-left:18px;margin:4px 0">${items}</ul>` : '';
    }
    dlg.showModal();
  }

  // Upload 2D .DXF directly in Modeling -> parse & popup Essential Form
  const bimDxfInp = document.getElementById('bim-dxf-inp');
  document.getElementById('bim-upload-dxf-btn')?.addEventListener('click', () => bimDxfInp?.click());
  bimDxfInp?.addEventListener('change', async () => {
    const file = bimDxfInp.files?.[0];
    if (!file) return;
    const statusEl = document.getElementById('bim-ai-status');
    if (statusEl) statusEl.textContent = `Parsing ${file.name} for 3D extrusion…`;
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('unit', 'auto');
      const impRes = await fetch('/api/drawing/import-dxf', { method: 'POST', body: fd });
      const imp = await impRes.json();
      if (imp.status !== 'success') throw new Error(imp.error || 'DXF parse failed');
      await ingest2DEntitiesIntoBIM(imp.entities, `DXF (${file.name})`);
      window.buildxCloud?.recordUpload?.({
        module: 'modeling',
        fileName: file.name,
        fileType: 'application/dxf',
        sizeBytes: file.size || 0,
        summary: `2D DXF → 3D BIM import (${imp.count || imp.entities?.length || 0} entities)`,
        payloadObj: {
          kind: 'cad_dxf',
          project_name: file.name,
          unit: imp.detected_unit || 'm',
          entities: imp.entities,
        },
      });
      await openEssentialSpecModal(`Convert uploaded 2D DXF drawing (${file.name}) into a 3D BIM model`, true);
    } catch (err) {
      if (statusEl) statusEl.textContent = '❌ ' + err.message;
    } finally {
      bimDxfInp.value = '';
    }
  });

  // Sync Active 2D CAD Tab Drawing -> 3D BIM (with Essential Specs Popup!)
  document.getElementById('bim-sync-cad')?.addEventListener('click', async () => {
    const cadCtx = window.getCADContext ? window.getCADContext(5000) : null;
    if (!cadCtx?.entities?.length) {
      alert('No entities found in the 2D Drawing tab. Draw, import a .DXF, or use Upload 2D .DXF→3D.');
      return;
    }
    try {
      await ingest2DEntitiesIntoBIM(cadCtx.entities, '2D CAD');
      const curPrompt = document.getElementById('bim-ai-prompt')?.value?.trim() || 'Convert active 2D CAD floor plan into a full parametric 3D BIM model';
      await openEssentialSpecModal(curPrompt, true);
    } catch (err) {
      alert('CAD-to-BIM sync error: ' + err.message);
    }
  });

  // AI Build / Edit 2D->3D Button -> Pops Up Essential Specs Form
  document.getElementById('bim-ai-open-btn')?.addEventListener('click', async () => {
    const promptTxt = (document.getElementById('bim-ai-prompt')?.value || '').trim();
    const cadCtx = window.getCADContext ? window.getCADContext(5000) : null;
    if (!state.cadWalls && cadCtx?.entities?.length) {
      try { await ingest2DEntitiesIntoBIM(cadCtx.entities, '2D CAD'); } catch (_) {}
    }
    const has2d = Boolean(state.cadWalls?.length || cadCtx?.entities?.length);
    await openEssentialSpecModal(promptTxt, has2d);
  });

  // Confirm Essential Specs Modal -> Build / Modify Full 3D Model
  document.getElementById('bim-spec-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const num = (id, def) => Number(document.getElementById(id)?.value ?? def);
    const str = (id, def) => String(document.getElementById(id)?.value ?? def);
    const use2d = Boolean(document.getElementById('spec-use-2d')?.checked);
    const promptTxt = str('spec-prompt', '').trim();

    if (use2d && !state.cadWalls) {
      const cadCtx = window.getCADContext ? window.getCADContext(5000) : null;
      if (cadCtx?.entities?.length) {
        try { await ingest2DEntitiesIntoBIM(cadCtx.entities, '2D CAD'); } catch (_) {}
      }
    }
    if (!use2d) {
      state.cadWalls = null;
      state.cadOpenings = null;
      state.cadColumns = null;
      state.cadRooms = null;
      state.cadBuiltupZones = null;
      state.cadFloorPlans = null;
      state.cadGrid = null;
      state.cadSpan = null;
    }

    const rawHeightsStr = str('spec-floor-heights', '').trim();
    const parsedHeights = rawHeightsStr
      ? rawHeightsStr.split(',').map((s) => Number(s.trim())).filter((n) => Number.isFinite(n) && n >= 2.4 && n <= 6.5)
      : [];
    state.levelHeightsM = parsedHeights.length ? parsedHeights : null;

    const setSide = (id, v) => { const el = document.getElementById(id); if (el) el.value = v; };
    setSide('mod-floors', num('spec-floors', 2));
    setSide('mod-height', num('spec-floor-height', 3.1));
    setSide('mod-conc', str('spec-conc', 'M25'));

    state.archSpecs = {
      wall_thickness_m: num('spec-wall-thk', 0.23),
      int_wall_thickness_m: num('spec-int-wall-thk', 0.115),
      slab_thickness_m: num('spec-slab-thk', 0.15),
      plinth_height_m: num('spec-plinth', 0.45),
      parapet_height_m: num('spec-parapet', 0.90),
      door_height_m: num('spec-door-h', 2.10),
      window_sill_m: num('spec-win-sill', 0.90),
      window_height_m: num('spec-win-h', 1.20),
      roof_type: str('spec-roof', 'flat'),
    };

    document.getElementById('bim-ai-spec-dialog')?.close();
    const statusEl = document.getElementById('bim-ai-status');
    if (statusEl) statusEl.textContent = '⏳ Building full 3D BIM model…';

    try {
      const payload = { ...getParams(), prompt: promptTxt };
      const res = await fetch('/api/ai/bim-build', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || '3D build failed');
      pushUndo();
      state.analysis = data.analysis;
      state.bbs = data.bbs;
      state.bim = data.bim;
      state.clashes = data.clashes;
      state.importedIfcBounds = null;
      state.highlightClashBbox = null;
      populateLevelBrowser();
      renderAnalysisResults();
      renderBBSResults();
      renderClashResults();
      renderElementSchedule();
      render5D4DSummary();
      render3D();
      if (statusEl) {
        statusEl.textContent = data.ai_summary
          ? `✅ 3D Model built (${data.bim.elements.length} elements) — ${data.ai_summary}`
          : `✅ Built ${data.bim.elements.length} parametric 3D BIM elements.`;
      }
    } catch (err) {
      if (statusEl) statusEl.textContent = '❌ ' + err.message;
    }
  });

  document.getElementById('bim-clear-cad')?.addEventListener('click', () => {
    state.cadWalls = null;
    state.cadOpenings = null;
    state.cadColumns = null;
    state.cadRooms = null;
    state.cadBuiltupZones = null;
    state.cadFloorPlans = null;
    state.cadGrid = null;
    state.levelHeightsM = null;
    state.cadSpan = null;
    state.cadMeta = null;
    const stEl = document.getElementById('bim-cad-sync-status');
    const clrBtn = document.getElementById('bim-clear-cad');
    if (stEl && stEl.firstElementChild) stEl.firstElementChild.textContent = 'Parametric Grid Active';
    if (clrBtn) clrBtn.hidden = true;
    runStructuralAnalysis();
  });

  // 5D Cost Estimation Sync
  document.getElementById('bim-sync-5d-btn')?.addEventListener('click', () => {
    if (!state.analysis) return;
    const areaSqft = Math.round(state.analysis.grid.builtup_area_sqft);
    const floors = state.analysis.inputs.floors;
    const qeArea = document.getElementById('qe-area');
    const qeFloors = document.getElementById('qe-floors');
    if (qeArea) qeArea.value = areaSqft;
    if (qeFloors) qeFloors.value = floors;
    window.selectSuiteTab?.('tab-estimation');
    document.querySelector('[data-est-sub="quick"]')?.click();
    document.getElementById('inline-qe-form')?.requestSubmit();
  });

  // 4D Construction Schedule Sync
  document.getElementById('bim-sync-4d-btn')?.addEventListener('click', () => {
    if (!state.analysis || !window.loadPlanningState) return;
    const F = state.analysis.inputs.floors;
    const colsPerFloor = state.analysis.grid.columns_per_floor;
    const steelCost = Math.round((state.bbs?.total_steel_kg || 5000) * 72);
    const tasks = [
      { id: '1', name: 'Site Excavation & Anti-Termite', phase: 'Substructure', duration_days: Math.max(7, Math.round(colsPerFloor * 0.6)), predecessors: [], cost: 180000, progress: 0 },
      { id: '2', name: `PCC & ${colsPerFloor} Pad Footings RCC`, phase: 'Substructure', duration_days: Math.max(10, Math.round(colsPerFloor * 1.1)), predecessors: ['1'], cost: 480000, progress: 0 },
    ];
    let prevId = '2';
    const perFloorConcCost = Math.round((state.analysis.takeoff.concrete_m3 * 6800) / F);
    for (let fl = 1; fl <= F; fl++) {
      const tid = String(tasks.length + 1);
      tasks.push({
        id: tid,
        name: `Level ${fl} Columns, Beams & Slab RCC`,
        phase: 'Superstructure',
        duration_days: Math.max(14, Math.round(14 + colsPerFloor * 0.45)),
        predecessors: [prevId],
        cost: perFloorConcCost + Math.round(steelCost / F),
        progress: 0,
      });
      prevId = tid;
    }
    const masId = String(tasks.length + 1);
    tasks.push({ id: masId, name: 'AAC/Brick Walls, Doors & MEP Risers', phase: 'Envelope & MEP', duration_days: 14 + F * 5, predecessors: [String(Math.min(3, tasks.length))], cost: 520000 * F, progress: 0 });
    const finId = String(tasks.length + 1);
    tasks.push({ id: finId, name: 'Plaster, Flooring, Waterproofing & QA', phase: 'Finishing', duration_days: 18 + F * 4, predecessors: [prevId, masId], cost: 640000 * F, progress: 0 });

    window.loadPlanningState({ project_name: `BIM_${F}Storey_4DSchedule`, tasks });
    window.selectSuiteTab?.('tab-planning');
  });

  document.getElementById('mod-analyze-btn')?.addEventListener('click', runStructuralAnalysis);
  document.querySelectorAll('.mod-input').forEach((inp) => {
    inp.addEventListener('change', runStructuralAnalysis);
  });

  // Exports & Open BIM IFC (.ifc STEP Import / Export, 4D Scrubber, 5D Ledger, Revision Diff)
  document.getElementById('bim-upload-ifc-btn')?.addEventListener('click', () => {
    document.getElementById('bim-ifc-inp')?.click();
  });

  document.getElementById('bim-ifc-inp')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await fetch('/api/modeling/import-ifc', { method: 'POST', body: fd });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'IFC import failed');
      const m = data.model;
      const b = m.bounds || { min_x: 0, max_x: 15, min_y: 0, max_y: 6, min_z: 0, max_z: 12 };
      const cx = 0.5 * (b.min_x + b.max_x);
      const cz = 0.5 * (b.min_z + b.max_z);
      const normEls = (m.elements || []).map((el) => ({
        ...el,
        x: Number((el.x - cx).toFixed(3)),
        y: Number((el.y - b.min_y).toFixed(3)),
        z: Number((el.z - cz).toFixed(3)),
      }));
      pushUndo();
      state.importedIfcBounds = b;
      state.bim = {
        levels: m.levels?.length ? m.levels.map((lv, i) => ({ index: i + 1, name: lv.level || `Level ${i + 1}`, rl_m: lv.rl_m || 0 })) : [{ index: 1, name: 'Imported IFC Model', rl_m: 0 }],
        grid_axes: null,
        element_counts: m.element_counts || {},
        elements: normEls,
      };
      populateLevelBrowser();
      renderElementSchedule();
      const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
      set('mod-kpi-conc', `${m.takeoff?.concrete_m3 || 0} m³`);
      set('mod-kpi-area', `${m.total_elements} IFC Elems`);
      const stEl = document.getElementById('bim-cad-sync-status');
      if (stEl && stEl.firstElementChild) stEl.firstElementChild.textContent = `IFC Loaded (${m.schema}): ${m.total_elements} elements`;
      render3D();
      window.buildxCloud?.recordUpload?.({
        module: 'modeling',
        fileName: file.name,
        fileType: file.name.toLowerCase().endsWith('.ifc') ? 'model/ifc' : 'application/json',
        sizeBytes: file.size || 0,
        summary: `Open BIM ${m.schema || 'IFC'} import (${m.total_elements || 0} elements, ${m.takeoff?.concrete_m3 || 0} m³ concrete)`,
        payloadObj: { kind: 'ifc_summary', schema: m.schema, elements: m.total_elements, takeoff: m.takeoff },
      });
    } catch (err) {
      alert('Open IFC import error: ' + err.message);
    } finally {
      e.target.value = '';
    }
  });

  document.getElementById('bim-export-ifc-step')?.addEventListener('click', async () => {
    try {
      const payload = {
        ...getParams(),
        project_name: document.getElementById('ws-project-name')?.value || 'ConstructAI_BIM',
        elements: state.bim?.elements || [],
      };
      const res = await fetch('/api/modeling/export-ifc-step', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('IFC STEP export failed');
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'ConstructAI_BIM_Model.ifc';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    } catch (err) {
      alert('IFC STEP export failed: ' + err.message);
    }
  });

  document.getElementById('bim-4d-slider')?.addEventListener('input', (e) => {
    state.timeline4dPct = Number(e.target.value ?? 100);
    const lbl = document.getElementById('bim-4d-val');
    if (lbl) lbl.textContent = `${state.timeline4dPct}%`;
    render3D();
  });

  document.getElementById('bim-ledger-5d-btn')?.addEventListener('click', async () => {
    const out = document.getElementById('bim-5d-ledger-box');
    try {
      const res = await fetch('/api/modeling/ledger-5d', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ elements: state.bim?.elements || [] }),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || '5D ledger error');
      const l = data.ledger;
      if (out) {
        out.hidden = false;
        out.innerHTML = `<strong>Total Live 5D BIM Element Cost: ₹ ${Number(l.total_cost_inr || 0).toLocaleString()}</strong><br>` +
          l.by_class.map((c) => `${esc(c.ifc_class)}: ${c.count} nos · ${c.volume_m3} m³ → <strong>₹ ${c.cost_inr.toLocaleString()}</strong>`).join(' | ');
      }
    } catch (err) {
      if (out) { out.hidden = false; out.textContent = err.message; }
    }
  });

  document.getElementById('bim-pin-reva-btn')?.addEventListener('click', () => {
    if (!state.bim?.elements) return;
    state.revSnapshot = JSON.parse(JSON.stringify(state.bim.elements));
    const box = document.getElementById('bim-rev-diff-box');
    if (box) {
      box.hidden = false;
      box.textContent = `Pinned Revision A baseline (${state.revSnapshot.length} elements). Modify parameters or Push/Pull elements, then click "Compare vs Rev A".`;
    }
  });

  document.getElementById('bim-compare-rev-btn')?.addEventListener('click', async () => {
    const box = document.getElementById('bim-rev-diff-box');
    if (!state.revSnapshot) {
      if (box) { box.hidden = false; box.textContent = 'Pin Revision A first before comparing.'; }
      return;
    }
    try {
      const res = await fetch('/api/modeling/rev-diff', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rev_a: state.revSnapshot, rev_b: state.bim?.elements || [] }),
      });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'Diff failed');
      const d = data.diff;
      if (box) {
        box.hidden = false;
        const details = d.modified.slice(0, 6).map((m) => `${esc(m.mark)}: ${esc(m.changes)} (${m.delta_vol_m3 >= 0 ? '+' : ''}${m.delta_vol_m3}m³)`).join('<br>');
        box.innerHTML = `<strong>Revision Diff (Rev A → Current Rev B):</strong> Added: <strong>+${d.added_count}</strong> | Removed: <strong>-${d.removed_count}</strong> | Modified: <strong>${d.modified_count}</strong> | Unchanged: ${d.unchanged_count} | Net ΔVol: <strong>${d.delta_volume_m3 >= 0 ? '+' : ''}${d.delta_volume_m3} m³</strong>${details ? '<div style="margin-top:6px;font-size:0.78rem">' + details + '</div>' : ''}`;
      }
    } catch (err) {
      if (box) { box.hidden = false; box.textContent = err.message; }
    }
  });

  document.getElementById('bim-export-ifc')?.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/modeling/export-ifc', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getParams()),
      });
      const ifc = await res.json();
      const blob = new Blob([JSON.stringify(ifc, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ConstructAI_BIM_Model_IFC4.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('IFC export failed: ' + err.message);
    }
  });

  document.getElementById('bim-export-obj')?.addEventListener('click', () => {
    const els = state.bim?.elements || [];
    const lines = ['# ConstructAI Pro 3D BIM Elements Wavefront OBJ'];
    let vOffset = 0;
    if (els.length) {
      els.forEach((e) => {
        lines.push(`o ${e.mark}`);
        const { x, y, z, dx, dy, dz } = e;
        lines.push(
          `v ${x} ${y} ${z}`, `v ${x + dx} ${y} ${z}`, `v ${x + dx} ${y} ${z + dz}`, `v ${x} ${y} ${z + dz}`,
          `v ${x} ${y + dy} ${z}`, `v ${x + dx} ${y + dy} ${z}`, `v ${x + dx} ${y + dy} ${z + dz}`, `v ${x} ${y + dy} ${z + dz}`
        );
        const o = vOffset;
        lines.push(
          `f ${o + 1} ${o + 2} ${o + 3} ${o + 4}`, `f ${o + 5} ${o + 6} ${o + 7} ${o + 8}`,
          `f ${o + 1} ${o + 2} ${o + 6} ${o + 5}`, `f ${o + 2} ${o + 3} ${o + 7} ${o + 6}`,
          `f ${o + 3} ${o + 4} ${o + 8} ${o + 7}`, `f ${o + 4} ${o + 1} ${o + 5} ${o + 8}`
        );
        vOffset += 8;
      });
    } else {
      const p = getParams();
      const L = p.length_m, W = p.width_m, H = p.floors * p.floor_height_m;
      lines.push(
        `v 0 0 0`, `v ${L} 0 0`, `v ${L} 0 ${W}`, `v 0 0 ${W}`,
        `v 0 ${H} 0`, `v ${L} ${H} 0`, `v ${L} ${H} ${W}`, `v 0 ${H} ${W}`,
        'f 1 2 3 4', 'f 5 6 7 8', 'f 1 2 6 5', 'f 2 3 7 6', 'f 3 4 8 7', 'f 4 1 5 8'
      );
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ConstructAI_3D_BIM_Model.obj';
    a.click();
    URL.revokeObjectURL(url);
  });

  document.getElementById('bim-export-bbs')?.addEventListener('click', () => {
    const items = state.bbs?.items;
    if (!items?.length) return;
    const header = ['Mark', 'Member', 'Dia_mm', 'Shape', 'Formula', 'Cut_Len_m', 'Count', 'Total_Len_m', 'Weight_kg'];
    const csvRows = [header.join(',')].concat(items.map((r) => [
      r.mark, `"${r.member}"`, r.dia_mm, `"${r.shape}"`, `"${r.formula}"`, r.cut_len_m, r.count, r.total_len_m, r.weight_kg,
    ].join(',')));
    const blob = new Blob([csvRows.join('\n')], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'ConstructAI_BBS_IS2502.csv';
    a.click();
    URL.revokeObjectURL(url);
  });

  window.getModelingAnalysis = function () {
    return {
      analysis: state.analysis || getParams(),
      bbs: state.bbs,
      clashes: state.clashes,
      element_counts: state.bim?.element_counts,
    };
  };

  window.getModelingState = function () {
    return getParams();
  };

  window.loadModelingState = function (p) {
    if (!p || typeof p !== 'object') return;
    const set = (id, k) => { const el = document.getElementById(id); if (el && p[k] !== undefined) el.value = p[k]; };
    set('mod-length', 'length_m');
    set('mod-width', 'width_m');
    set('mod-floors', 'floors');
    set('mod-height', 'floor_height_m');
    set('mod-bayx', 'bay_x_m');
    set('mod-bayy', 'bay_y_m');
    set('mod-conc', 'concrete_grade');
    set('mod-steel', 'steel_grade');
    set('mod-sbc', 'sbc_kpa');
    set('mod-ll', 'live_load_kn_m2');
    set('mod-zone', 'seismic_zone');
    const clashChk = document.getElementById('mod-mep-clash');
    if (clashChk && p.mep_clash_demo !== undefined) clashChk.checked = Boolean(p.mep_clash_demo);
    state.cadWalls = Array.isArray(p.cad_walls) ? p.cad_walls : null;
    state.cadOpenings = Array.isArray(p.cad_openings) ? p.cad_openings : null;
    ['wall_thickness_m', 'int_wall_thickness_m', 'slab_thickness_m', 'plinth_height_m',
      'parapet_height_m', 'door_height_m', 'window_sill_m', 'window_height_m', 'roof_type'].forEach((k) => {
      if (p[k] !== undefined) state.archSpecs[k] = p[k];
    });
    runStructuralAnalysis();
  };

  runStructuralAnalysis();
  window.addEventListener('resize', resize);
  if (typeof ResizeObserver !== 'undefined' && canvas.parentElement) {
    new ResizeObserver(() => resize()).observe(canvas.parentElement);
  }
  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail.tabId === 'tab-modeling') {
      requestAnimationFrame(resize);
      setTimeout(resize, 60);
    }
  });
})();
