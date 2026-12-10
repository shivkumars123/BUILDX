/* drawing-cad.js — Independent Free AutoCAD-Style 2D CAD Drawing Studio */
(function () {
  'use strict';

  const canvas = document.getElementById('cad-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const hud = document.getElementById('cad-hud');
  const cmdInput = document.getElementById('cad-cmd-input');
  const cmdPrompt = document.getElementById('cad-cmd-prompt');
  const propBox = document.getElementById('cad-prop-inspector');

  const UNITS = {
    m:  { factor: 1.0,          decimals: 2, suffix: 'm',  grid: 0.5 },
    mm: { factor: 1000.0,       decimals: 0, suffix: 'mm', grid: 0.5 },
    cm: { factor: 100.0,        decimals: 1, suffix: 'cm', grid: 0.5 },
    ft: { factor: 1 / 0.3048,   decimals: 2, suffix: 'ft', grid: 0.3048 },
    in: { factor: 1 / 0.0254,   decimals: 1, suffix: 'in', grid: 0.1524 },
  };

  const state = {
    tool: 'wall',
    unit: 'm',
    textScale: 1.0,
    snap: true,
    osnap: true,
    ortho: false,
    gridStep: 0.5,
    wallThickness: 0.23,
    pxPerMeter: 38,
    offsetX: 110,
    offsetY: 95,
    entities: [],
    undoStack: [],
    redoStack: [],
    selectedIdx: -1,
    modifyStep: null, // { action: 'move'|'copy'|'mirror', targetIdx, basePt, p1 }
    polyPoints: null,
    drawing: null,
    panning: false,
    panStart: null,
    mouseWorld: { x: 0, y: 0 },
    activeSnap: null, // { x, y, kind: 'endpoint'|'midpoint'|'center'|'grid' }
    layers: {
      'A-WALL': { visible: true, color: '#f8fafc', label: 'Walls (A-WALL)' },
      'S-COL': { visible: true, color: '#ef4444', label: 'Columns (S-COL)' },
      'A-DOOR': { visible: true, color: '#22c55e', label: 'Doors (A-DOOR)' },
      'A-WIND': { visible: true, color: '#38bdf8', label: 'Windows (A-WIND)' },
      'A-ANNO-DIMS': { visible: true, color: '#f59e0b', label: 'Dimensions' },
      'A-TEXT': { visible: true, color: '#c084fc', label: 'Labels (A-TEXT)' },
      '0': { visible: true, color: '#cbd5e1', label: 'Layer 0 (General)' },
    },
  };

  const uMeta = () => UNITS[state.unit] || UNITS.m;
  const toU = (m) => Number((m * uMeta().factor).toFixed(uMeta().decimals));
  const fromU = (val) => (Number(val) || 0) / uMeta().factor;
  const fmtU = (m) => `${(m * uMeta().factor).toFixed(uMeta().decimals)} ${uMeta().suffix}`;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function setPrompt(msg) {
    if (cmdPrompt) cmdPrompt.textContent = msg;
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
    render();
  }

  function pushUndo() {
    state.undoStack.push(JSON.stringify(state.entities));
    if (state.undoStack.length > 60) state.undoStack.shift();
    state.redoStack = [];
  }

  function toScreen(wx, wy) {
    return {
      x: state.offsetX + wx * state.pxPerMeter,
      y: state.offsetY + wy * state.pxPerMeter,
    };
  }

  function rawWorld(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (clientX - rect.left - state.offsetX) / state.pxPerMeter,
      y: (clientY - rect.top - state.offsetY) / state.pxPerMeter,
    };
  }

  // OSNAP (Endpoint, Midpoint, Center) + Grid Snap
  function findSnap(wx, wy) {
    if (state.osnap) {
      const tol = Math.max(0.22, 12 / state.pxPerMeter);
      let best = null;
      let bestD = tol;
      const checkPt = (px, py, kind) => {
        const d = Math.hypot(px - wx, py - wy);
        if (d < bestD) {
          bestD = d;
          best = { x: Number(px.toFixed(3)), y: Number(py.toFixed(3)), kind };
        }
      };

      for (const e of state.entities) {
        const lay = state.layers[e.layer];
        if (lay && !lay.visible) continue;
        if ('x1' in e && 'x2' in e) {
          checkPt(e.x1, e.y1, 'endpoint');
          checkPt(e.x2, e.y2, 'endpoint');
          checkPt((e.x1 + e.x2) / 2, (e.y1 + e.y2) / 2, 'midpoint');
        } else if (e.type === 'room') {
          const pts = [
            [e.x, e.y], [e.x + e.w, e.y],
            [e.x + e.w, e.y + e.h], [e.x, e.y + e.h],
          ];
          pts.forEach((p, idx) => {
            checkPt(p[0], p[1], 'endpoint');
            const nxt = pts[(idx + 1) % 4];
            checkPt((p[0] + nxt[0]) / 2, (p[1] + nxt[1]) / 2, 'midpoint');
          });
        } else if (e.type === 'polyline' && Array.isArray(e.points)) {
          e.points.forEach((p, idx) => {
            checkPt(p.x, p.y, 'endpoint');
            if (idx + 1 < e.points.length) {
              const n = e.points[idx + 1];
              checkPt((p.x + n.x) / 2, (p.y + n.y) / 2, 'midpoint');
            }
          });
        } else if (e.type === 'circle' || e.type === 'arc') {
          checkPt(e.x, e.y, 'center');
        } else if (e.type === 'column') {
          checkPt(e.x, e.y, 'center');
        }
      }
      if (best) return best;
    }

    if (state.snap) {
      return {
        x: Number((Math.round(wx / state.gridStep) * state.gridStep).toFixed(3)),
        y: Number((Math.round(wy / state.gridStep) * state.gridStep).toFixed(3)),
        kind: 'grid',
      };
    }
    return { x: Number(wx.toFixed(3)), y: Number(wy.toFixed(3)), kind: null };
  }

  function applyOrtho(start, end) {
    if (!state.ortho) return end;
    const dx = Math.abs(end.x - start.x);
    const dy = Math.abs(end.y - start.y);
    return dx >= dy ? { x: end.x, y: start.y } : { x: start.x, y: end.y };
  }

  function drawGrid(w, h) {
    const stepPx = state.gridStep * state.pxPerMeter;
    if (stepPx >= 8) {
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.09)';
      ctx.lineWidth = 1;
      const sx = ((state.offsetX % stepPx) + stepPx) % stepPx;
      const sy = ((state.offsetY % stepPx) + stepPx) % stepPx;
      ctx.beginPath();
      for (let x = sx; x < w; x += stepPx) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
      for (let y = sy; y < h; y += stepPx) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
      ctx.stroke();
    }
    const majorPx = state.pxPerMeter;
    if (majorPx >= 12) {
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.22)';
      ctx.lineWidth = 1;
      const sx = ((state.offsetX % majorPx) + majorPx) % majorPx;
      const sy = ((state.offsetY % majorPx) + majorPx) % majorPx;
      ctx.beginPath();
      for (let x = sx; x < w; x += majorPx) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
      for (let y = sy; y < h; y += majorPx) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
      ctx.stroke();
    }
    // UCS Origin
    const orig = toScreen(0, 0);
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.55)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(orig.x - 16, orig.y); ctx.lineTo(orig.x + 16, orig.y);
    ctx.moveTo(orig.x, orig.y - 16); ctx.lineTo(orig.x, orig.y + 16);
    ctx.stroke();
  }

  function drawEntity(ent, isPreview = false, isSelected = false) {
    const layer = state.layers[ent.layer] || { visible: true, color: '#f8fafc' };
    if (!layer.visible && !isPreview) return;

    ctx.save();
    const strokeClr = isSelected ? '#38bdf8' : (isPreview ? '#38bdf8' : layer.color);
    ctx.strokeStyle = strokeClr;
    ctx.fillStyle = isSelected ? 'rgba(56, 189, 248, 0.28)' : layer.color;
    if (isPreview) ctx.setLineDash([5, 4]);

    if (ent.type === 'wall') {
      const p1 = toScreen(ent.x1, ent.y1);
      const p2 = toScreen(ent.x2, ent.y2);
      const hasExplicitThk = ent.thickness !== undefined && ent.thickness !== null;
      const worldThk = hasExplicitThk ? ent.thickness : state.wallThickness;
      const thkPx = Math.max(1, worldThk * state.pxPerMeter);
      const dx = p2.x - p1.x, dy = p2.y - p1.y;
      const len = Math.hypot(dx, dy) || 1;
      if (thkPx >= 2.2) {
        const nx = (-dy / len) * (thkPx / 2);
        const ny = (dx / len) * (thkPx / 2);
        ctx.fillStyle = isSelected ? 'rgba(56, 189, 248, 0.35)' : 'rgba(226, 232, 240, 0.22)';
        ctx.beginPath();
        ctx.moveTo(p1.x + nx, p1.y + ny);
        ctx.lineTo(p2.x + nx, p2.y + ny);
        ctx.lineTo(p2.x - nx, p2.y - ny);
        ctx.lineTo(p1.x - nx, p1.y - ny);
        ctx.closePath();
        ctx.fill();
      }
      ctx.lineWidth = isSelected ? 2 : 1.25;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
    } else if (ent.type === 'line') {
      const p1 = toScreen(ent.x1, ent.y1);
      const p2 = toScreen(ent.x2, ent.y2);
      ctx.lineWidth = isSelected ? 2.4 : 1.3;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
    } else if (ent.type === 'polyline' && Array.isArray(ent.points) && ent.points.length >= 2) {
      ctx.lineWidth = isSelected ? 2.4 : 1.4;
      ctx.beginPath();
      ent.points.forEach((pt, idx) => {
        const px = Array.isArray(pt) ? pt[0] : pt.x;
        const py = Array.isArray(pt) ? pt[1] : pt.y;
        const sp = toScreen(px, py);
        if (idx === 0) ctx.moveTo(sp.x, sp.y);
        else ctx.lineTo(sp.x, sp.y);
      });
      if (ent.closed) ctx.closePath();
      ctx.stroke();
    } else if (ent.type === 'circle') {
      const c = toScreen(ent.x, ent.y);
      const r = Math.max(0.5, (ent.r || 1) * state.pxPerMeter);
      ctx.lineWidth = isSelected ? 2.4 : 1.4;
      ctx.beginPath(); ctx.arc(c.x, c.y, r, 0, Math.PI * 2); ctx.stroke();
    } else if (ent.type === 'arc') {
      const c = toScreen(ent.x, ent.y);
      const r = Math.max(0.5, (ent.r || 1) * state.pxPerMeter);
      ctx.lineWidth = isSelected ? 2.4 : 1.4;
      ctx.beginPath();
      ctx.arc(c.x, c.y, r, (ent.a1 || 0) * Math.PI / 180, (ent.a2 || 90) * Math.PI / 180);
      ctx.stroke();
    } else if (ent.type === 'room') {
      const p = toScreen(ent.x, ent.y);
      const pw = ent.w * state.pxPerMeter;
      const ph = ent.h * state.pxPerMeter;
      ctx.fillStyle = isSelected ? 'rgba(56, 189, 248, 0.22)' : 'rgba(37, 99, 235, 0.10)';
      ctx.fillRect(p.x, p.y, pw, ph);
      ctx.lineWidth = Math.max(1.2, Math.min(4, 0.16 * state.pxPerMeter));
      ctx.strokeRect(p.x, p.y, pw, ph);
      const fontPx = Math.min(13, Math.min(pw * 0.12, ph * 0.22, 0.28 * state.pxPerMeter * state.textScale));
      if (fontPx >= 4.5 && pw >= 26 && ph >= 18) {
        ctx.fillStyle = '#e2e8f0';
        ctx.font = `600 ${fontPx.toFixed(1)}px Segoe UI, sans-serif`;
        ctx.textAlign = 'center';
        ctx.fillText(ent.label || 'Room', p.x + pw / 2, p.y + ph / 2 - fontPx * 0.25);
        const subPx = Math.max(4, fontPx * 0.85);
        ctx.fillStyle = '#7dd3fc';
        ctx.font = `${subPx.toFixed(1)}px monospace`;
        ctx.fillText(`${fmtU(Math.abs(ent.w))} × ${fmtU(Math.abs(ent.h))}`, p.x + pw / 2, p.y + ph / 2 + fontPx);
      }
    } else if (ent.type === 'column') {
      const p = toScreen(ent.x, ent.y);
      const s = Math.max(2, (ent.size || 0.30) * state.pxPerMeter);
      ctx.fillStyle = isSelected ? 'rgba(56,189,248,0.85)' : 'rgba(239, 68, 68, 0.78)';
      ctx.fillRect(p.x - s / 2, p.y - s / 2, s, s);
      ctx.lineWidth = 1.2;
      ctx.strokeRect(p.x - s / 2, p.y - s / 2, s, s);
    } else if (ent.type === 'door') {
      const p = toScreen(ent.x, ent.y);
      const r = (ent.width || 0.9) * state.pxPerMeter;
      const ang = ent.angle || 0;
      ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x + r * Math.cos(ang), p.y + r * Math.sin(ang)); ctx.stroke();
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(p.x, p.y, r, ang, ang + Math.PI / 2); ctx.stroke();
    } else if (ent.type === 'window') {
      const p = toScreen(ent.x, ent.y);
      const w = (ent.width || 1.2) * state.pxPerMeter;
      const ang = ent.angle || 0;
      ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x + w * Math.cos(ang), p.y + w * Math.sin(ang)); ctx.stroke();
    } else if (ent.type === 'dim') {
      const p1 = toScreen(ent.x1, ent.y1);
      const p2 = toScreen(ent.x2, ent.y2);
      ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
      const dimPx = Math.min(12, 0.22 * state.pxPerMeter * state.textScale);
      if (dimPx >= 4.5) {
        const dist = Math.hypot(ent.x2 - ent.x1, ent.y2 - ent.y1);
        ctx.fillStyle = '#fbbf24';
        ctx.font = `700 ${dimPx.toFixed(1)}px monospace`;
        ctx.textAlign = 'center';
        ctx.fillText(fmtU(dist), (p1.x + p2.x) / 2, (p1.y + p2.y) / 2 - Math.max(3, dimPx * 0.45));
      }
    } else if (ent.type === 'text') {
      const pxH = (ent.height || 0.22) * state.textScale * state.pxPerMeter;
      if (pxH < 2.2) {
        ctx.restore();
        return;
      }
      const p = toScreen(ent.x, ent.y);
      ctx.fillStyle = strokeClr;
      const fontPx = Math.min(64, pxH);
      ctx.font = `600 ${fontPx.toFixed(1)}px Segoe UI, sans-serif`;
      ctx.fillText(ent.text || 'Label', p.x, p.y);
    }
    ctx.restore();
  }

  function drawSnapMarker() {
    const s = state.activeSnap;
    if (!s || !s.kind || s.kind === 'grid') return;
    const p = toScreen(s.x, s.y);
    ctx.save();
    ctx.lineWidth = 2;
    if (s.kind === 'endpoint') {
      ctx.strokeStyle = '#22c55e';
      ctx.strokeRect(p.x - 5, p.y - 5, 10, 10);
    } else if (s.kind === 'midpoint') {
      ctx.strokeStyle = '#f59e0b';
      ctx.beginPath();
      ctx.moveTo(p.x, p.y - 6);
      ctx.lineTo(p.x + 6, p.y + 5);
      ctx.lineTo(p.x - 6, p.y + 5);
      ctx.closePath();
      ctx.stroke();
    } else if (s.kind === 'center') {
      ctx.strokeStyle = '#38bdf8';
      ctx.beginPath(); ctx.arc(p.x, p.y, 6, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  function updateTakeoff() {
    let wallLenM = 0;
    let roomAreaM2 = 0;
    let rooms = 0, cols = 0, doors = 0, windows = 0;
    state.entities.forEach((e) => {
      if (e.type === 'wall') wallLenM += Math.hypot(e.x2 - e.x1, e.y2 - e.y1);
      else if (e.type === 'room') {
        rooms += 1;
        const w = Math.abs(e.w), h = Math.abs(e.h);
        roomAreaM2 += w * h;
        wallLenM += 2 * (w + h);
      } else if (e.type === 'column') cols += 1;
      else if (e.type === 'door') doors += 1;
      else if (e.type === 'window') windows += 1;
    });

    let areaM2 = roomAreaM2;
    if (areaM2 === 0 && state.entities.length > 0) {
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      state.entities.forEach((e) => {
        if ('x1' in e) {
          minX = Math.min(minX, e.x1, e.x2); maxX = Math.max(maxX, e.x1, e.x2);
          minY = Math.min(minY, e.y1, e.y2); maxY = Math.max(maxY, e.y1, e.y2);
        } else if (e.type === 'polyline' && Array.isArray(e.points)) {
          e.points.forEach((p) => {
            minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
            minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
          });
        }
      });
      if (isFinite(minX)) areaM2 = Math.max(0, (maxX - minX) * (maxY - minY));
    }
    const areaSqft = areaM2 * 10.7639;
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('cad-stat-area', `${areaSqft.toFixed(0)} sqft (${areaM2.toFixed(1)} m²)`);
    set('cad-stat-walls', `${fmtU(wallLenM)} (${wallLenM.toFixed(1)}m)`);
    set('cad-stat-rooms', String(rooms));
    set('cad-stat-cols', String(cols));
    set('cad-stat-openings', `${doors} Doors / ${windows} Win`);
    set('cad-stat-entities', String(state.entities.length));
  }

  function renderProperties() {
    if (!propBox) return;
    const idx = state.selectedIdx;
    if (idx < 0 || idx >= state.entities.length) {
      propBox.innerHTML = '<div style="font-size:0.76rem;color:#94a3b8">Use <strong>Select</strong> tool and click any object to edit its properties.</div>';
      return;
    }
    const e = state.entities[idx];
    const uSuf = uMeta().suffix;
    let fields = `<div style="font-size:0.76rem;margin-bottom:6px"><strong>Type:</strong> ${esc(e.type.toUpperCase())} <span style="color:#7dd3fc">(${esc(uSuf)})</span></div>`;
    fields += `<div class="form-group" style="margin-bottom:6px"><label>Layer</label><input type="text" id="prop-layer" value="${esc(e.layer || '0')}"/></div>`;
    if (e.type === 'room') {
      fields += `<div class="form-group" style="margin-bottom:6px"><label>Room Label</label><input type="text" id="prop-label" value="${esc(e.label || '')}"/></div>`;
      fields += `<div class="form-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin-bottom:6px">
        <div class="form-group"><label>Width (${esc(uSuf)})</label><input type="number" step="any" id="prop-w" value="${toU(e.w)}"/></div>
        <div class="form-group"><label>Depth (${esc(uSuf)})</label><input type="number" step="any" id="prop-h" value="${toU(e.h)}"/></div>
      </div>`;
    } else if (e.type === 'circle' || e.type === 'arc') {
      fields += `<div class="form-group" style="margin-bottom:6px"><label>Radius (${esc(uSuf)})</label><input type="number" step="any" id="prop-r" value="${toU(e.r)}"/></div>`;
    } else if (e.type === 'text') {
      fields += `<div class="form-group" style="margin-bottom:6px"><label>Text</label><input type="text" id="prop-text" value="${esc(e.text || '')}"/></div>`;
      fields += `<div class="form-group" style="margin-bottom:6px"><label>Text Height (${esc(uSuf)})</label><input type="number" step="any" id="prop-texth" value="${toU(e.height || 0.22)}"/></div>`;
    } else if (e.type === 'wall') {
      fields += `<div class="form-group" style="margin-bottom:6px"><label>Wall Thickness (${esc(uSuf)})</label><input type="number" step="any" id="prop-thk" value="${toU(e.thickness || state.wallThickness)}"/></div>`;
    }
    fields += `<button type="button" id="prop-del-btn" class="btn btn-sm" style="width:100%;background:#fee2e2;color:#991b1b;margin-top:4px">🗑️ Delete Selected</button>`;
    propBox.innerHTML = fields;

    const bind = (id, fn) => document.getElementById(id)?.addEventListener('change', (ev) => { pushUndo(); fn(ev.target.value); render(); });
    bind('prop-layer', (v) => { e.layer = v; });
    bind('prop-label', (v) => { e.label = v; });
    bind('prop-w', (v) => { e.w = Math.max(0.1, fromU(v) || 1); });
    bind('prop-h', (v) => { e.h = Math.max(0.1, fromU(v) || 1); });
    bind('prop-r', (v) => { e.r = Math.max(0.02, fromU(v) || 1); });
    bind('prop-text', (v) => { e.text = v; });
    bind('prop-texth', (v) => { e.height = Math.max(0.03, Math.min(3.0, fromU(v) || 0.22)); });
    bind('prop-thk', (v) => { e.thickness = Math.max(0.02, fromU(v) || 0.23); });
    document.getElementById('prop-del-btn')?.addEventListener('click', () => {
      pushUndo();
      state.entities.splice(idx, 1);
      state.selectedIdx = -1;
      render();
    });
  }

  function render() {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width || 800;
    const h = rect.height || 520;
    ctx.fillStyle = '#081019';
    ctx.fillRect(0, 0, w, h);

    drawGrid(w, h);
    state.entities.forEach((e, idx) => drawEntity(e, false, idx === state.selectedIdx));
    if (state.drawing) drawEntity(state.drawing, true, false);
    if (state.polyPoints && state.polyPoints.length > 0) {
      drawEntity({ type: 'polyline', layer: 'A-WALL', points: [...state.polyPoints, state.mouseWorld] }, true, false);
    }
    drawSnapMarker();

    if (hud) {
      const m = state.mouseWorld;
      let extra = '';
      if (state.drawing && ('x1' in state.drawing)) {
        const len = Math.hypot(state.drawing.x2 - state.drawing.x1, state.drawing.y2 - state.drawing.y1);
        extra = ` | Len: ${fmtU(len)}`;
      } else if (state.drawing && state.drawing.type === 'room') {
        const a = Math.abs(state.drawing.w * state.drawing.h);
        extra = ` | Area: ${(a * 10.7639).toFixed(0)} sqft`;
      } else if (state.drawing && state.drawing.type === 'circle') {
        extra = ` | R: ${fmtU(state.drawing.r)}`;
      }
      const snapTxt = state.activeSnap?.kind ? ` [${state.activeSnap.kind.toUpperCase()}]` : '';
      hud.textContent = `X: ${fmtU(m.x)} Y: ${fmtU(m.y)}${snapTxt} | Unit: ${state.unit.toUpperCase()} | Tool: ${state.tool.toUpperCase()} | Zoom: ${state.pxPerMeter.toFixed(1)}px/m${extra}`;
    }
    updateTakeoff();
    renderProperties();
  }

  function hitTestEntity(pt) {
    const tol = Math.max(0.35, 12 / state.pxPerMeter);
    for (let i = state.entities.length - 1; i >= 0; i--) {
      const e = state.entities[i];
      if ('x1' in e && 'x2' in e) {
        const dx = e.x2 - e.x1, dy = e.y2 - e.y1;
        const len2 = dx * dx + dy * dy || 1;
        const t = Math.max(0, Math.min(1, ((pt.x - e.x1) * dx + (pt.y - e.y1) * dy) / len2));
        if (Math.hypot(pt.x - (e.x1 + t * dx), pt.y - (e.y1 + t * dy)) <= tol) return i;
      } else if (e.type === 'room') {
        const rx1 = Math.min(e.x, e.x + e.w), rx2 = Math.max(e.x, e.x + e.w);
        const ry1 = Math.min(e.y, e.y + e.h), ry2 = Math.max(e.y, e.y + e.h);
        if (pt.x >= rx1 - tol && pt.x <= rx2 + tol && pt.y >= ry1 - tol && pt.y <= ry2 + tol) return i;
      } else if (e.type === 'circle' || e.type === 'arc') {
        const d = Math.hypot(pt.x - e.x, pt.y - e.y);
        if (Math.abs(d - e.r) <= tol || d <= tol) return i;
      } else if (e.type === 'polyline' && Array.isArray(e.points)) {
        for (let j = 0; j + 1 < e.points.length; j++) {
          const a = e.points[j], b = e.points[j + 1];
          const dx = b.x - a.x, dy = b.y - a.y, len2 = dx * dx + dy * dy || 1;
          const t = Math.max(0, Math.min(1, ((pt.x - a.x) * dx + (pt.y - a.y) * dy) / len2));
          if (Math.hypot(pt.x - (a.x + t * dx), pt.y - (a.y + t * dy)) <= tol) return i;
        }
      } else if ('x' in e && Math.hypot(pt.x - e.x, pt.y - e.y) <= tol + 0.3) {
        return i;
      }
    }
    return -1;
  }

  function translateEntity(ent, dx, dy) {
    const copy = JSON.parse(JSON.stringify(ent));
    if ('x1' in copy) { copy.x1 += dx; copy.y1 += dy; copy.x2 += dx; copy.y2 += dy; }
    else if (copy.type === 'polyline') { copy.points = copy.points.map((p) => ({ x: p.x + dx, y: p.y + dy })); }
    else if ('x' in copy) { copy.x += dx; copy.y += dy; }
    return copy;
  }

  function rotatePoint(px, py, cx, cy, rad) {
    const c = Math.cos(rad), s = Math.sin(rad);
    return {
      x: Number((cx + (px - cx) * c - (py - cy) * s).toFixed(3)),
      y: Number((cy + (px - cx) * s + (py - cy) * c).toFixed(3)),
    };
  }

  function entityCenter(e) {
    if ('x1' in e) return { x: (e.x1 + e.x2) / 2, y: (e.y1 + e.y2) / 2 };
    if (e.type === 'room') return { x: e.x + e.w / 2, y: e.y + e.h / 2 };
    if (e.type === 'polyline' && e.points.length) {
      const sx = e.points.reduce((a, p) => a + p.x, 0) / e.points.length;
      const sy = e.points.reduce((a, p) => a + p.y, 0) / e.points.length;
      return { x: sx, y: sy };
    }
    return { x: e.x || 0, y: e.y || 0 };
  }

  function mirrorPoint(px, py, ax1, ay1, ax2, ay2) {
    const dx = ax2 - ax1, dy = ay2 - ay1;
    const len2 = dx * dx + dy * dy || 1;
    const u = ((px - ax1) * dx + (py - ay1) * dy) / len2;
    const projX = ax1 + u * dx, projY = ay1 + u * dy;
    return { x: Number((2 * projX - px).toFixed(3)), y: Number((2 * projY - py).toFixed(3)) };
  }

  function setTool(toolName) {
    state.tool = toolName;
    state.drawing = null;
    state.polyPoints = null;
    state.modifyStep = null;
    document.querySelectorAll('[data-cad-tool]').forEach((b) => {
      const active = b.dataset.cadTool === toolName;
      b.classList.toggle('active', active);
      b.setAttribute('aria-pressed', String(active));
    });
    const prompts = {
      select: 'SELECT: Click any object to inspect or edit. Press Delete to remove.',
      wall: 'WALL: Click start point, then click end point (or type length e.g. 5 + Enter).',
      line: 'LINE: Click start point, then click end point (or type length / @dx,dy + Enter).',
      polyline: 'PLINE: Click vertices. Press Enter to finish, or type C + Enter to close.',
      room: 'ROOM (REC): Click first corner, drag/click opposite corner.',
      circle: 'CIRCLE: Click center point, then click radius point.',
      column: 'COLUMN: Click grid intersection to place 300×300mm RCC column.',
      door: 'DOOR: Click wall opening point to place 0.9m swing door.',
      window: 'WINDOW: Click wall point to place 1.2m glazed window.',
      dim: 'DIM: Click first point and second point to measure distance.',
      text: 'TEXT: Click placement point for annotation label.',
      offset: 'OFFSET: Click a line, wall, or room to offset by 0.5m.',
      move: 'MOVE: Click object -> click base point -> click destination point.',
      copy: 'COPY: Click object -> click base point -> click destination point.',
      rotate: 'ROTATE: Click object to rotate 90° clockwise around its center.',
      mirror: 'MIRROR: Click object -> click 1st axis point -> click 2nd axis point.',
      erase: 'ERASE: Click any object to remove it.',
      pan: 'PAN: Drag canvas to pan. Scroll wheel to zoom.',
    };
    setPrompt(prompts[toolName] || `Tool: ${toolName.toUpperCase()}`);
    render();
  }

  function zoomExtents() {
    if (!state.entities.length) {
      state.pxPerMeter = 38; state.offsetX = 110; state.offsetY = 95;
      render(); return;
    }
    const xs = [], ys = [];
    const bump = (x, y) => { if (isFinite(x) && isFinite(y)) { xs.push(x); ys.push(y); } };
    state.entities.forEach((e) => {
      if ('x1' in e) { bump(e.x1, e.y1); bump(e.x2, e.y2); }
      else if (e.type === 'room') { bump(e.x, e.y); bump(e.x + e.w, e.y + e.h); }
      else if (e.type === 'polyline' && Array.isArray(e.points)) e.points.forEach((p) => bump(p.x, p.y));
      else if (e.type === 'circle' || e.type === 'arc') { bump(e.x - e.r, e.y - e.r); bump(e.x + e.r, e.y + e.r); }
      else if ('x' in e) bump(e.x, e.y);
    });
    if (!xs.length) return;
    xs.sort((a, b) => a - b);
    ys.sort((a, b) => a - b);
    let minX = xs[0], maxX = xs[xs.length - 1];
    let minY = ys[0], maxY = ys[ys.length - 1];
    // Trim extreme single stray annotation/origin artifacts (>6x core span)
    if (xs.length >= 20) {
      const lo = Math.floor(xs.length * 0.02), hi = Math.min(xs.length - 1, Math.floor(xs.length * 0.98));
      const coreW = xs[hi] - xs[lo], coreH = ys[hi] - ys[lo];
      if (coreW > 0.5 && (maxX - minX) > coreW * 6) { minX = xs[lo]; maxX = xs[hi]; }
      if (coreH > 0.5 && (maxY - minY) > coreH * 6) { minY = ys[lo]; maxY = ys[hi]; }
    }
    const rect = canvas.getBoundingClientRect();
    const w = rect.width || 800, h = rect.height || 520;
    const spanX = Math.max(0.5, maxX - minX), spanY = Math.max(0.5, maxY - minY);
    state.pxPerMeter = Math.min(450, Math.max(0.05, Math.min((w - 80) / spanX, (h - 80) / spanY)));
    state.offsetX = (w - spanX * state.pxPerMeter) / 2 - minX * state.pxPerMeter;
    state.offsetY = (h - spanY * state.pxPerMeter) / 2 - minY * state.pxPerMeter;
    render();
  }

  // Canvas interactions (Mouse, Touch & Stylus Pointer Events)
  canvas.addEventListener('pointerdown', (e) => {
    if (e.isPrimary === false) return;
    try { canvas.setPointerCapture?.(e.pointerId); } catch (_) {}
    if (e.button === 1 || state.tool === 'pan') {
      state.panning = true;
      state.panStart = { x: e.clientX - state.offsetX, y: e.clientY - state.offsetY };
      return;
    }
    const raw = rawWorld(e.clientX, e.clientY);
    const snapped = findSnap(raw.x, raw.y);
    const pt = { x: snapped.x, y: snapped.y };
    state.activeSnap = snapped;
    state.mouseWorld = pt;

    if (state.tool === 'select') {
      state.selectedIdx = hitTestEntity(raw);
      render();
      return;
    }
    if (state.tool === 'erase') {
      const idx = hitTestEntity(raw);
      if (idx >= 0) {
        pushUndo();
        state.entities.splice(idx, 1);
        if (state.selectedIdx === idx) state.selectedIdx = -1;
        render();
      }
      return;
    }
    if (state.tool === 'offset') {
      const idx = hitTestEntity(raw);
      if (idx >= 0) {
        const ent = state.entities[idx];
        const d = Math.max(0.01, fromU(document.getElementById('cad-offset-dist')?.value || toU(0.5)));
        pushUndo();
        if ('x1' in ent) {
          const dx = ent.x2 - ent.x1, dy = ent.y2 - ent.y1;
          const len = Math.hypot(dx, dy) || 1;
          const nx = (-dy / len) * d, ny = (dx / len) * d;
          state.entities.push({ ...ent, x1: ent.x1 + nx, y1: ent.y1 + ny, x2: ent.x2 + nx, y2: ent.y2 + ny });
        } else if (ent.type === 'room') {
          state.entities.push({ ...ent, x: ent.x - d, y: ent.y - d, w: ent.w + 2 * d, h: ent.h + 2 * d, label: ent.label + ' (Offset)' });
        }
        render();
      }
      return;
    }
    if (state.tool === 'rotate') {
      const idx = hitTestEntity(raw);
      if (idx >= 0) {
        const ent = state.entities[idx];
        const ctr = entityCenter(ent);
        const rad = Math.PI / 2;
        pushUndo();
        if ('x1' in ent) {
          const p1 = rotatePoint(ent.x1, ent.y1, ctr.x, ctr.y, rad);
          const p2 = rotatePoint(ent.x2, ent.y2, ctr.x, ctr.y, rad);
          ent.x1 = p1.x; ent.y1 = p1.y; ent.x2 = p2.x; ent.y2 = p2.y;
        } else if (ent.type === 'room') {
          const nw = ent.h, nh = ent.w;
          ent.x = Number((ctr.x - nw / 2).toFixed(3));
          ent.y = Number((ctr.y - nh / 2).toFixed(3));
          ent.w = nw; ent.h = nh;
        } else if (ent.type === 'door' || ent.type === 'window') {
          ent.angle = (ent.angle || 0) + rad;
        }
        render();
      }
      return;
    }
    if (state.tool === 'move' || state.tool === 'copy') {
      if (!state.modifyStep) {
        const idx = hitTestEntity(raw);
        if (idx >= 0) {
          state.selectedIdx = idx;
          state.modifyStep = { action: state.tool, targetIdx: idx, basePt: null };
          setPrompt(`${state.tool.toUpperCase()}: Specify base point...`);
          render();
        }
      } else if (!state.modifyStep.basePt) {
        state.modifyStep.basePt = pt;
        setPrompt(`${state.tool.toUpperCase()}: Specify destination point...`);
      } else {
        const dx = pt.x - state.modifyStep.basePt.x;
        const dy = pt.y - state.modifyStep.basePt.y;
        pushUndo();
        const moved = translateEntity(state.entities[state.modifyStep.targetIdx], dx, dy);
        if (state.modifyStep.action === 'move') state.entities[state.modifyStep.targetIdx] = moved;
        else state.entities.push(moved);
        state.modifyStep = null;
        setTool(state.tool);
      }
      return;
    }
    if (state.tool === 'mirror') {
      if (!state.modifyStep) {
        const idx = hitTestEntity(raw);
        if (idx >= 0) {
          state.selectedIdx = idx;
          state.modifyStep = { action: 'mirror', targetIdx: idx, p1: null };
          setPrompt('MIRROR: Specify 1st point of mirror axis...');
          render();
        }
      } else if (!state.modifyStep.p1) {
        state.modifyStep.p1 = pt;
        setPrompt('MIRROR: Specify 2nd point of mirror axis...');
      } else {
        const a = state.modifyStep.p1, b = pt;
        const orig = state.entities[state.modifyStep.targetIdx];
        pushUndo();
        const mir = JSON.parse(JSON.stringify(orig));
        if ('x1' in mir) {
          const q1 = mirrorPoint(mir.x1, mir.y1, a.x, a.y, b.x, b.y);
          const q2 = mirrorPoint(mir.x2, mir.y2, a.x, a.y, b.x, b.y);
          mir.x1 = q1.x; mir.y1 = q1.y; mir.x2 = q2.x; mir.y2 = q2.y;
        } else if (mir.type === 'room') {
          const q1 = mirrorPoint(mir.x, mir.y, a.x, a.y, b.x, b.y);
          const q2 = mirrorPoint(mir.x + mir.w, mir.y + mir.h, a.x, a.y, b.x, b.y);
          mir.x = Math.min(q1.x, q2.x); mir.y = Math.min(q1.y, q2.y);
          mir.w = Math.abs(q2.x - q1.x); mir.h = Math.abs(q2.y - q1.y);
        } else if ('x' in mir) {
          const q = mirrorPoint(mir.x, mir.y, a.x, a.y, b.x, b.y);
          mir.x = q.x; mir.y = q.y;
        }
        state.entities.push(mir);
        state.modifyStep = null;
        setTool('mirror');
      }
      return;
    }

    if (state.tool === 'column') {
      pushUndo(); state.entities.push({ type: 'column', layer: 'S-COL', x: pt.x, y: pt.y, size: 0.30 }); render(); return;
    }
    if (state.tool === 'door') {
      pushUndo(); state.entities.push({ type: 'door', layer: 'A-DOOR', x: pt.x, y: pt.y, width: 0.9, angle: 0 }); render(); return;
    }
    if (state.tool === 'window') {
      pushUndo(); state.entities.push({ type: 'window', layer: 'A-WIND', x: pt.x, y: pt.y, width: 1.2, angle: 0 }); render(); return;
    }
    if (state.tool === 'text') {
      const txt = window.prompt('Enter CAD annotation text:', 'Living Room');
      if (txt) { pushUndo(); state.entities.push({ type: 'text', layer: 'A-TEXT', x: pt.x, y: pt.y, text: txt }); render(); }
      return;
    }
    if (state.tool === 'polyline') {
      if (!state.polyPoints) state.polyPoints = [pt];
      else state.polyPoints.push(applyOrtho(state.polyPoints[state.polyPoints.length - 1], pt));
      render();
      return;
    }

    if (['wall', 'line', 'dim'].includes(state.tool)) {
      const layer = state.tool === 'wall' ? 'A-WALL' : (state.tool === 'dim' ? 'A-ANNO-DIMS' : '0');
      state.drawing = { type: state.tool, layer, x1: pt.x, y1: pt.y, x2: pt.x, y2: pt.y, thickness: state.wallThickness };
    } else if (state.tool === 'room') {
      state.drawing = { type: 'room', layer: 'A-WALL', x: pt.x, y: pt.y, w: 0, h: 0, label: 'Room' };
    } else if (state.tool === 'circle') {
      state.drawing = { type: 'circle', layer: '0', x: pt.x, y: pt.y, r: 0.1 };
    }
    render();
  });

  window.addEventListener('pointermove', (e) => {
    if (e.isPrimary === false) return;
    if (state.panning && state.panStart) {
      state.offsetX = e.clientX - state.panStart.x;
      state.offsetY = e.clientY - state.panStart.y;
      render();
      return;
    }
    if (canvas.closest('[hidden]')) return;
    const raw = rawWorld(e.clientX, e.clientY);
    const snapped = findSnap(raw.x, raw.y);
    const pt = { x: snapped.x, y: snapped.y };
    state.activeSnap = snapped;
    state.mouseWorld = pt;

    if (state.drawing) {
      if ('x1' in state.drawing) {
        const end = applyOrtho({ x: state.drawing.x1, y: state.drawing.y1 }, pt);
        state.drawing.x2 = end.x; state.drawing.y2 = end.y;
      } else if (state.drawing.type === 'room') {
        state.drawing.w = pt.x - state.drawing.x;
        state.drawing.h = pt.y - state.drawing.y;
      } else if (state.drawing.type === 'circle') {
        state.drawing.r = Math.max(0.1, Number(Math.hypot(pt.x - state.drawing.x, pt.y - state.drawing.y).toFixed(3)));
      }
    }
    render();
  });

  function finishPointerDraw() {
    if (state.panning) { state.panning = false; state.panStart = null; return; }
    if (!state.drawing) return;
    const d = state.drawing;
    state.drawing = null;
    if ('x1' in d && Math.hypot(d.x2 - d.x1, d.y2 - d.y1) >= 0.1) {
      pushUndo(); state.entities.push(d);
    } else if (d.type === 'room' && Math.abs(d.w) >= 0.4 && Math.abs(d.h) >= 0.4) {
      const nx = d.w < 0 ? d.x + d.w : d.x;
      const ny = d.h < 0 ? d.y + d.h : d.y;
      pushUndo();
      const label = document.getElementById('cad-room-label')?.value || 'Room';
      state.entities.push({ type: 'room', layer: 'A-WALL', x: nx, y: ny, w: Math.abs(d.w), h: Math.abs(d.h), label });
    } else if (d.type === 'circle' && d.r >= 0.2) {
      pushUndo(); state.entities.push(d);
    }
    render();
  }
  window.addEventListener('pointerup', finishPointerDraw);
  window.addEventListener('pointercancel', finishPointerDraw);

  canvas.addEventListener('dblclick', () => {
    if (state.tool === 'polyline' && state.polyPoints && state.polyPoints.length >= 2) {
      pushUndo();
      state.entities.push({ type: 'polyline', layer: 'A-WALL', points: state.polyPoints, closed: false });
      state.polyPoints = null;
      render();
    }
  });

  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    const newScale = Math.max(0.05, Math.min(800, state.pxPerMeter * factor));
    const ratio = newScale / state.pxPerMeter;
    state.offsetX = mx - (mx - state.offsetX) * ratio;
    state.offsetY = my - (my - state.offsetY) * ratio;
    state.pxPerMeter = newScale;
    render();
  }, { passive: false });

  // AutoCAD Command-Bar Parser (Aliases + Direct Distance + @dx,dy)
  if (cmdInput) {
    cmdInput.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const rawCmd = cmdInput.value.trim();
      cmdInput.value = '';
      if (!rawCmd) {
        if (state.tool === 'polyline' && state.polyPoints && state.polyPoints.length >= 2) {
          pushUndo();
          state.entities.push({ type: 'polyline', layer: 'A-WALL', points: state.polyPoints, closed: false });
          state.polyPoints = null;
          render();
        }
        return;
      }

      const up = rawCmd.toUpperCase();
      const aliasMap = {
        L: 'line', LINE: 'line', PL: 'polyline', PLINE: 'polyline',
        W: 'wall', WALL: 'wall', REC: 'room', RECT: 'room', ROOM: 'room',
        C: 'circle', CIRCLE: 'circle', COL: 'column', DR: 'door', WIN: 'window',
        DI: 'dim', DIM: 'dim', T: 'text', M: 'move', CO: 'copy', CP: 'copy',
        O: 'offset', RO: 'rotate', MI: 'mirror', E: 'erase', SEL: 'select', P: 'pan',
      };

      if (up === 'C' && state.tool === 'polyline' && state.polyPoints && state.polyPoints.length >= 3) {
        pushUndo();
        state.entities.push({ type: 'polyline', layer: 'A-WALL', points: state.polyPoints, closed: true });
        state.polyPoints = null;
        render();
        return;
      }
      if (up === 'ZE' || up === 'Z') { zoomExtents(); setPrompt('Zoom Extents applied.'); return; }
      if (up === 'U' || up === 'UNDO') { document.getElementById('cad-undo')?.click(); return; }
      if (aliasMap[up]) { setTool(aliasMap[up]); return; }

      // Direct numeric distance during polyline or @dx,dy entry (in active drawing units)
      if (state.polyPoints && state.polyPoints.length > 0) {
        const last = state.polyPoints[state.polyPoints.length - 1];
        if (rawCmd.startsWith('@')) {
          const [dxU, dyU] = rawCmd.slice(1).split(',').map(Number);
          if (isFinite(dxU) && isFinite(dyU)) {
            state.polyPoints.push({ x: Number((last.x + fromU(dxU)).toFixed(4)), y: Number((last.y + fromU(dyU)).toFixed(4)) });
            render();
            return;
          }
        } else if (/^\d+(\.\d+)?$/.test(rawCmd)) {
          const dist = fromU(Number(rawCmd));
          const ang = Math.atan2(state.mouseWorld.y - last.y, state.mouseWorld.x - last.x);
          state.polyPoints.push({
            x: Number((last.x + dist * Math.cos(ang)).toFixed(4)),
            y: Number((last.y + dist * Math.sin(ang)).toFixed(4)),
          });
          render();
          return;
        }
      }

      // Absolute x,y entry for start of polyline (in active drawing units)
      if (/^-?\d+(\.\d+)?,-?\d+(\.\d+)?$/.test(rawCmd)) {
        const [xU, yU] = rawCmd.split(',').map(Number);
        if (state.tool === 'polyline') {
          state.polyPoints = state.polyPoints || [];
          state.polyPoints.push({ x: fromU(xU), y: fromU(yU) });
          render();
          return;
        }
      }
      setPrompt(`Unknown command "${rawCmd}". Try: L, PL, W, REC, C, COL, DR, DIM, M, CO, O, RO, MI, ZE, U`);
    });
  }

  // Global keyboard shortcuts when Drawing tab is active
  window.addEventListener('keydown', (e) => {
    if (canvas.closest('[hidden]')) return;
    if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
    if (e.key === 'F8') { e.preventDefault(); document.getElementById('cad-toggle-ortho')?.click(); }
    else if (e.key === 'F3') { e.preventDefault(); document.getElementById('cad-toggle-osnap')?.click(); }
    else if (e.key === 'F9') { e.preventDefault(); document.getElementById('cad-toggle-snap')?.click(); }
    else if (e.key === 'Escape') { state.drawing = null; state.polyPoints = null; state.modifyStep = null; render(); }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && state.selectedIdx >= 0) {
      e.preventDefault();
      pushUndo();
      state.entities.splice(state.selectedIdx, 1);
      state.selectedIdx = -1;
      render();
    } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z') {
      e.preventDefault();
      document.getElementById('cad-undo')?.click();
    }
  });

  // Toolbar bindings
  document.querySelectorAll('[data-cad-tool]').forEach((btn) => {
    btn.addEventListener('click', () => setTool(btn.dataset.cadTool));
  });

  document.getElementById('cad-toggle-snap')?.addEventListener('click', (e) => {
    state.snap = !state.snap;
    e.currentTarget.classList.toggle('active', state.snap);
    e.currentTarget.setAttribute('aria-pressed', String(state.snap));
    render();
  });

  document.getElementById('cad-toggle-osnap')?.addEventListener('click', (e) => {
    state.osnap = !state.osnap;
    e.currentTarget.classList.toggle('active', state.osnap);
    e.currentTarget.setAttribute('aria-pressed', String(state.osnap));
    render();
  });

  document.getElementById('cad-toggle-ortho')?.addEventListener('click', (e) => {
    state.ortho = !state.ortho;
    e.currentTarget.classList.toggle('active', state.ortho);
    e.currentTarget.setAttribute('aria-pressed', String(state.ortho));
    render();
  });

  document.getElementById('cad-undo')?.addEventListener('click', () => {
    if (!state.undoStack.length) return;
    state.redoStack.push(JSON.stringify(state.entities));
    state.entities = JSON.parse(state.undoStack.pop());
    state.selectedIdx = -1;
    render();
  });

  document.getElementById('cad-redo')?.addEventListener('click', () => {
    if (!state.redoStack.length) return;
    state.undoStack.push(JSON.stringify(state.entities));
    state.entities = JSON.parse(state.redoStack.pop());
    render();
  });

  document.getElementById('cad-clear')?.addEventListener('click', () => {
    pushUndo();
    state.entities = [];
    state.selectedIdx = -1;
    render();
  });

  document.getElementById('cad-fit')?.addEventListener('click', zoomExtents);

  // Layer toggles & dynamic DXF layer registration
  const LAYER_PALETTE = ['#38bdf8', '#22c55e', '#f59e0b', '#c084fc', '#fb7185', '#2dd4bf', '#a3e635', '#f8fafc'];
  function rebuildLayersUI() {
    const layerBox = document.getElementById('cad-layers-list');
    if (!layerBox) return;
    layerBox.innerHTML = '';
    Object.entries(state.layers).forEach(([, info]) => {
      const row = document.createElement('label');
      row.style.cssText = 'display:flex;align-items:center;gap:8px;padding:4px 0;cursor:pointer;font-size:0.78rem;';
      row.innerHTML = `<input type="checkbox" ${info.visible ? 'checked' : ''} style="width:auto"> <span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${esc(info.color)}"></span> <span>${esc(info.label)}</span>`;
      row.querySelector('input').addEventListener('change', (ev) => { info.visible = ev.target.checked; render(); });
      layerBox.appendChild(row);
    });
  }
  function registerImportedLayers(layerNames) {
    let pi = 0;
    (layerNames || []).forEach((name) => {
      if (!name || state.layers[name]) return;
      state.layers[name] = {
        visible: true,
        color: LAYER_PALETTE[pi++ % LAYER_PALETTE.length],
        label: name,
      };
    });
    rebuildLayersUI();
  }
  rebuildLayersUI();

  function applyDrawingUnit(newUnit) {
    if (!UNITS[newUnit] || newUnit === state.unit) return;
    const oldOffsetM = fromU(document.getElementById('cad-offset-dist')?.value || 0.5);
    state.unit = newUnit;
    state.gridStep = uMeta().grid;
    document.querySelectorAll('.cad-unit-lbl').forEach((el) => { el.textContent = uMeta().suffix; });
    const offInp = document.getElementById('cad-offset-dist');
    if (offInp) offInp.value = toU(oldOffsetM);
    const sel = document.getElementById('cad-unit-select');
    if (sel) sel.value = newUnit;
    render();
  }

  document.getElementById('cad-unit-select')?.addEventListener('change', (e) => applyDrawingUnit(e.target.value));
  document.getElementById('cad-text-scale')?.addEventListener('change', (e) => {
    state.textScale = Math.max(0.25, Math.min(3.0, Number(e.target.value) || 1.0));
    render();
  });

  document.getElementById('cad-rescale-btn')?.addEventListener('click', () => {
    const f = Number(document.getElementById('cad-rescale-factor')?.value || 1);
    if (!isFinite(f) || f <= 0 || Math.abs(f - 1) < 1e-6 || !state.entities.length) return;
    pushUndo();
    state.entities = state.entities.map((ent) => {
      const c = JSON.parse(JSON.stringify(ent));
      if ('x1' in c) { c.x1 *= f; c.y1 *= f; c.x2 *= f; c.y2 *= f; }
      if ('x' in c) c.x *= f;
      if ('y' in c) c.y *= f;
      if ('w' in c) c.w *= f;
      if ('h' in c) c.h *= f;
      if ('r' in c) c.r = Math.max(0.01, c.r * f);
      if ('size' in c) c.size *= f;
      if ('width' in c) c.width *= f;
      if ('thickness' in c) c.thickness *= f;
      if ('height' in c) c.height = Math.max(0.04, Math.min(2.0, c.height * f));
      if (Array.isArray(c.points)) c.points = c.points.map((p) => ({ x: p.x * f, y: p.y * f }));
      return c;
    });
    zoomExtents();
    setPrompt(`Rescaled active drawing geometry by ×${f}. Press Undo if needed.`);
  });

  // Presets
  function loadPreset(name) {
    pushUndo();
    state.selectedIdx = -1;
    if (name === '2bhk') {
      state.entities = [
        { type: 'room', layer: 'A-WALL', x: 0, y: 0, w: 5.5, h: 4.5, label: 'Living + Dining' },
        { type: 'room', layer: 'A-WALL', x: 5.5, y: 0, w: 3.5, h: 3.5, label: 'Kitchen' },
        { type: 'room', layer: 'A-WALL', x: 0, y: 4.5, w: 4.0, h: 3.8, label: 'Master Bedroom' },
        { type: 'room', layer: 'A-WALL', x: 4.0, y: 4.5, w: 3.5, h: 3.8, label: 'Bedroom 2' },
        { type: 'room', layer: 'A-WALL', x: 7.5, y: 3.5, w: 1.5, h: 4.8, label: 'Bath & Utility' },
        { type: 'door', layer: 'A-DOOR', x: 2.0, y: 0, width: 1.0, angle: 0 },
        { type: 'door', layer: 'A-DOOR', x: 1.5, y: 4.5, width: 0.9, angle: 0 },
        { type: 'door', layer: 'A-DOOR', x: 5.0, y: 4.5, width: 0.9, angle: 0 },
        { type: 'window', layer: 'A-WIND', x: 0, y: 1.5, width: 1.5, angle: Math.PI / 2 },
        { type: 'window', layer: 'A-WIND', x: 1.5, y: 8.3, width: 1.5, angle: 0 },
        { type: 'column', layer: 'S-COL', x: 0, y: 0, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 5.5, y: 0, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 9.0, y: 0, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 0, y: 4.5, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 4.0, y: 4.5, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 9.0, y: 4.5, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 0, y: 8.3, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 4.0, y: 8.3, size: 0.30 },
        { type: 'column', layer: 'S-COL', x: 9.0, y: 8.3, size: 0.30 },
        { type: 'dim', layer: 'A-ANNO-DIMS', x1: 0, y1: -0.8, x2: 9.0, y2: -0.8 },
        { type: 'dim', layer: 'A-ANNO-DIMS', x1: -0.8, y1: 0, x2: -0.8, y2: 8.3 },
      ];
    } else if (name === 'villa') {
      state.entities = [
        { type: 'room', layer: 'A-WALL', x: 0, y: 0, w: 6.5, h: 5.0, label: 'Grand Hall' },
        { type: 'room', layer: 'A-WALL', x: 6.5, y: 0, w: 4.5, h: 4.0, label: 'Kitchen + Store' },
        { type: 'room', layer: 'A-WALL', x: 0, y: 5.0, w: 4.5, h: 4.5, label: 'Master Suite' },
        { type: 'room', layer: 'A-WALL', x: 4.5, y: 5.0, w: 4.0, h: 4.5, label: 'Guest Room' },
        { type: 'room', layer: 'A-WALL', x: 8.5, y: 4.0, w: 2.5, h: 5.5, label: 'Stair & Baths' },
        { type: 'dim', layer: 'A-ANNO-DIMS', x1: 0, y1: -0.8, x2: 11.0, y2: -0.8 },
      ];
    } else if (name === 'grid') {
      state.entities = [];
      for (let gx = 0; gx <= 13.5; gx += 4.5) {
        for (let gy = 0; gy <= 8.0; gy += 4.0) {
          state.entities.push({ type: 'column', layer: 'S-COL', x: gx, y: gy, size: 0.35 });
        }
      }
      for (let gy = 0; gy <= 8.0; gy += 4.0) {
        state.entities.push({ type: 'line', layer: 'A-WALL', x1: 0, y1: gy, x2: 13.5, y2: gy });
      }
      for (let gx = 0; gx <= 13.5; gx += 4.5) {
        state.entities.push({ type: 'line', layer: 'A-WALL', x1: gx, y1: 0, x2: gx, y2: 8.0 });
      }
    }
    zoomExtents();
  }

  document.getElementById('cad-preset-select')?.addEventListener('change', (e) => {
    if (e.target.value) loadPreset(e.target.value);
  });

  // Bidirectional DXF Import
  const dxfImportInp = document.getElementById('cad-dxf-import-inp');
  document.getElementById('cad-import-dxf')?.addEventListener('click', () => dxfImportInp?.click());
  dxfImportInp?.addEventListener('change', async () => {
    const file = dxfImportInp.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    const chosenUnit = document.getElementById('cad-import-unit')?.value || 'auto';
    fd.append('unit', chosenUnit);
    setPrompt(`Importing ${file.name} (unit=${chosenUnit})…`);
    try {
      const res = await fetch('/api/drawing/import-dxf', { method: 'POST', body: fd });
      const data = await res.json();
      if (data.status !== 'success') throw new Error(data.error || 'Import failed');
      pushUndo();
      state.entities = data.entities;
      state.selectedIdx = -1;
      if (document.getElementById('cad-project-name')) {
        document.getElementById('cad-project-name').value = data.project_name || 'Imported_DXF';
      }
      if (data.detected_unit && UNITS[data.detected_unit]) {
        applyDrawingUnit(data.detected_unit);
      }
      registerImportedLayers(data.layers);
      zoomExtents();
      setPrompt(`Imported ${data.count} entities in ${(data.detected_unit || 'm').toUpperCase()} (${data.layers.length} layers, scale=${data.scale_m_per_unit}m/unit)`);
      window.buildxCloud?.recordUpload?.({
        module: 'drawing',
        fileName: file.name,
        fileType: 'application/dxf',
        sizeBytes: file.size || 0,
        summary: `${data.count} CAD entities imported (unit: ${(data.detected_unit || 'm').toUpperCase()}, ${data.layers.length} layers)`,
        payloadObj: {
          kind: 'cad_dxf',
          project_name: data.project_name || file.name,
          unit: data.detected_unit || 'm',
          entities: data.entities,
        },
      });
    } catch (err) {
      setPrompt('DXF import failed: ' + err.message);
    } finally {
      dxfImportInp.value = '';
    }
  });

  // Exports & Print: PDF, Print Sheet, DXF, SVG, PNG
  function buildVectorSVG(lightTheme = false) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const bump = (x, y) => { if (isFinite(x) && isFinite(y)) { minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y); } };
    state.entities.forEach((e) => {
      if ('x1' in e) { bump(e.x1, e.y1); bump(e.x2, e.y2); }
      else if (e.type === 'room') { bump(e.x, e.y); bump(e.x + e.w, e.y + e.h); }
      else if (e.type === 'polyline' && Array.isArray(e.points)) e.points.forEach((p) => bump(p.x, p.y));
      else if (e.type === 'circle' || e.type === 'arc') { bump(e.x - e.r, e.y - e.r); bump(e.x + e.r, e.y + e.r); }
      else if ('x' in e) bump(e.x, e.y);
    });
    if (!isFinite(minX)) { minX = -2; minY = -2; maxX = 14; maxY = 10; }
    const pad = Math.max(0.5, Math.max(maxX - minX, maxY - minY) * 0.06);
    const vbX = (minX - pad).toFixed(2), vbY = (minY - pad).toFixed(2);
    const vbW = Math.max(2, maxX - minX + 2 * pad).toFixed(2);
    const vbH = Math.max(2, maxY - minY + 2 * pad).toFixed(2);
    const bg = lightTheme ? '#ffffff' : '#081019';
    const defInk = lightTheme ? '#0f172a' : '#f8fafc';
    const parts = [`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vbX} ${vbY} ${vbW} ${vbH}" style="background:${bg};width:100%;height:100%">`];
    state.entities.forEach((e) => {
      const clr = lightTheme ? (e.type === 'dim' ? '#b45309' : (e.type === 'door' ? '#15803d' : (e.type === 'window' ? '#0284c7' : '#0f172a'))) : (state.layers[e.layer]?.color || defInk);
      if ('x1' in e) parts.push(`<line x1="${e.x1}" y1="${e.y1}" x2="${e.x2}" y2="${e.y2}" stroke="${clr}" stroke-width="${e.type === 'wall' ? Math.max(0.06, e.thickness || 0.16) : 0.04}"/>`);
      else if (e.type === 'room') parts.push(`<rect x="${e.x}" y="${e.y}" width="${e.w}" height="${e.h}" fill="${lightTheme ? 'rgba(37,99,235,0.06)' : 'rgba(37,99,235,0.12)'}" stroke="${clr}" stroke-width="0.10"/>`);
      else if (e.type === 'polyline' && Array.isArray(e.points) && e.points.length >= 2) {
        const tag = e.closed ? 'polygon' : 'polyline';
        const pts = e.points.map((p) => `${p.x},${p.y}`).join(' ');
        parts.push(`<${tag} points="${pts}" fill="none" stroke="${clr}" stroke-width="0.06"/>`);
      }
      else if (e.type === 'circle') parts.push(`<circle cx="${e.x}" cy="${e.y}" r="${e.r}" fill="none" stroke="${clr}" stroke-width="0.05"/>`);
      else if (e.type === 'column') parts.push(`<rect x="${e.x - 0.15}" y="${e.y - 0.15}" width="0.3" height="0.3" fill="#dc2626"/>`);
      else if (e.type === 'text') parts.push(`<text x="${e.x}" y="${e.y}" fill="${clr}" font-size="${(e.height || 0.22)}" font-family="sans-serif">${esc(e.text || '')}</text>`);
    });
    parts.push('</svg>');
    return parts.join('');
  }

  document.getElementById('cad-export-pdf')?.addEventListener('click', async () => {
    const name = document.getElementById('cad-project-name')?.value || 'ConstructAI_CAD';
    const paperSize = document.getElementById('cad-paper-size')?.value || 'A3';
    try {
      const res = await fetch('/api/drawing/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_name: name,
          unit: state.unit,
          paper_size: paperSize,
          entities: state.entities,
        }),
      });
      if (!res.ok) throw new Error('PDF export failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name.replace(/\s+/g, '_') + '.pdf';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('PDF export error: ' + err.message);
    }
  });

  document.getElementById('cad-print')?.addEventListener('click', () => {
    const sheet = document.getElementById('cad-print-sheet');
    if (!sheet) {
      window.print();
      return;
    }
    const name = document.getElementById('cad-project-name')?.value || 'ConstructAI_CAD';
    const areaTxt = document.getElementById('cad-stat-area')?.textContent || '';
    const svg = buildVectorSVG(true);
    sheet.innerHTML = `
      <div style="flex:1;min-height:0;display:flex;align-items:center;justify-content:center;overflow:hidden;border:1px solid #cbd5e1">${svg}</div>
      <div style="display:flex;justify-content:space-between;align-items:center;border-top:1.5px solid #0f172a;padding:8px 12px;margin-top:8px;font-size:12px;background:#f8fafc">
        <div><strong>DRAWING:</strong> ${esc(name)} &nbsp;|&nbsp; <strong>Area:</strong> ${esc(areaTxt)}</div>
        <div><strong>Units:</strong> ${esc(state.unit.toUpperCase())} &nbsp;|&nbsp; <strong>Entities:</strong> ${state.entities.length} &nbsp;|&nbsp; ConstructAI Pro CAD Sheet A-101</div>
      </div>`;
    document.body.classList.add('printing-cad');
    const cleanup = () => {
      document.body.classList.remove('printing-cad');
      window.removeEventListener('afterprint', cleanup);
    };
    window.addEventListener('afterprint', cleanup);
    setTimeout(() => {
      window.print();
      setTimeout(cleanup, 1200);
    }, 60);
  });

  document.getElementById('cad-export-dxf')?.addEventListener('click', async () => {
    const name = document.getElementById('cad-project-name')?.value || 'ConstructAI_CAD';
    try {
      const res = await fetch('/api/drawing/export-dxf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_name: name, unit: state.unit, entities: state.entities }),
      });
      if (!res.ok) throw new Error('Export failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name.replace(/\s+/g, '_') + '.dxf';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('DXF export error: ' + err.message);
    }
  });

  document.getElementById('cad-export-svg')?.addEventListener('click', () => {
    const svgText = buildVectorSVG(false);
    const blob = new Blob([svgText], { type: 'image/svg+xml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = (document.getElementById('cad-project-name')?.value || 'drawing') + '.svg';
    a.click();
    URL.revokeObjectURL(url);
  });

  document.getElementById('cad-export-png')?.addEventListener('click', () => {
    const a = document.createElement('a');
    a.href = canvas.toDataURL('image/png');
    a.download = (document.getElementById('cad-project-name')?.value || 'drawing') + '.png';
    a.click();
  });

  loadPreset('2bhk');

  window.getCADContext = function (maxEntities = 200) {
    return {
      project_name: document.getElementById('cad-project-name')?.value || 'CAD_Drawing',
      entities_count: state.entities.length,
      entities: state.entities.slice(0, maxEntities),
    };
  };

  window.loadCADEntities = function (entities, projectName) {
    if (!Array.isArray(entities)) return;
    pushUndo();
    state.entities = entities;
    state.selectedIdx = -1;
    if (projectName && document.getElementById('cad-project-name')) {
      document.getElementById('cad-project-name').value = projectName;
    }
    zoomExtents();
  };

  window.addEventListener('resize', resize);
  if (typeof ResizeObserver !== 'undefined' && canvas.parentElement) {
    new ResizeObserver(() => resize()).observe(canvas.parentElement);
  }
  window.addEventListener('suite:tabchange', (e) => {
    if (e.detail.tabId === 'tab-drawing') {
      requestAnimationFrame(resize);
      setTimeout(resize, 60);
    }
  });
})();
