"""
parsers/dxf_svg_renderer.py  v3
Returns raw geometry arrays (lines, polys, arcs) for canvas-based rendering.

Scale detection priority (when $INSUNITS is 0/missing):
  1. $LUNITS header variable (4=architectural → inches, 3=engineering → inches)
  2. $MEASUREMENT header (0=imperial → inches, 1=metric → mm)
  3. Bounding-box size — pick scale where longest dim falls 3–600 m
  4. 75th-percentile large-poly area — pick scale where area is 5–500 m²
"""
import re, math, logging
logger = logging.getLogger(__name__)

EXCLUDE = {
    'dim','dimension','anno','defpoints','viewport','title',
    'border','frame','grid','furhatch','furniture','furn',
    'ele1','ele2','sheet','railing','dnos','sec_',
}

SCALE_MAP = {4:0.001, 5:0.01, 2:0.3048, 1:0.0254, 6:1.0}


def render_dxf_to_svg_data(dxf_path, scale=0.001, max_vectors=25000):
    """
    Parse DXF and return geometry for canvas rendering + smart scale detection.
    Returns dict with: lines, polys, arcs, scale_m, bbox, counts
    """
    with open(dxf_path, 'r', errors='ignore') as f:
        raw = f.read().replace('\r\n', '\n').replace('\r', '\n')

    # Step 0: Try $INSUNITS first (definitive when present)
    m = re.search(r'\$INSUNITS\s*\n\s*70\s*\n\s*(\d+)', raw)
    insunits = int(m.group(1)) if m else 0
    if insunits in SCALE_MAP and insunits != 0:
        scale = SCALE_MAP[insunits]
        logger.info("Scale from $INSUNITS=%d: %.4f m/unit", insunits, scale)

    lunits_m = re.search(r'\$LUNITS\s*\n\s*70\s*\n\s*(\d+)', raw)
    measure_m = re.search(r'\$MEASUREMENT\s*\n\s*70\s*\n\s*(\d+)', raw)
    lunits = int(lunits_m.group(1)) if lunits_m else 2
    measurement = int(measure_m.group(1)) if measure_m else 0

    ent_idx = raw.find('\nENTITIES\n')
    ent_raw = raw[ent_idx:] if ent_idx >= 0 else raw
    del raw

    lines = []   # [sx, sy, ex, ey, layer]
    polys = []   # [[verts], layer, closed]
    arcs  = []   # [cx, cy, r, a1, a2, layer]

    # Single linear pass split on group code 0 (eliminates DOTALL backtracking & keeps worker RAM low)
    for blk in re.split(r'\n\s*0\n', ent_raw):
        if len(lines) + len(polys) + len(arcs) >= max_vectors:
            break
        nl = blk.find('\n')
        if nl < 0:
            continue
        etype = blk[:nl].strip().upper()
        if etype not in ('LINE', 'LWPOLYLINE', 'ARC'):
            continue
        content = blk[nl:]
        lm = re.search(r'\n\s*8\n([^\n]+)', content)
        layer = lm.group(1).strip() if lm else ''
        if any(ex in layer.lower() for ex in EXCLUDE):
            continue

        if etype == 'LINE':
            coords = re.findall(r'\n\s*[12][01]\n([\-\d.eE+]+)', content)
            if len(coords) >= 4:
                try:
                    sx, sy, ex, ey = float(coords[0]), float(coords[1]), float(coords[2]), float(coords[3])
                    if math.hypot(ex - sx, ey - sy) > 0.1:
                        lines.append([round(sx, 2), round(sy, 2), round(ex, 2), round(ey, 2), layer])
                except Exception:
                    pass
        elif etype == 'LWPOLYLINE':
            pts = re.findall(r'(?:^|\n)\s*10\n([\-\d.eE+]+)\n\s*20\n([\-\d.eE+]+)', content)
            if len(pts) >= 2:
                try:
                    verts = [[round(float(x), 2), round(float(y), 2)] for x, y in pts]
                    closed = bool(re.search(r'\n\s*70\n\s*[13579]\b', content))
                    polys.append([verts, layer, closed])
                except Exception:
                    pass
        elif etype == 'ARC':
            try:
                cx = float(re.search(r'\n\s*10\n([\-\d.eE+]+)', content).group(1))
                cy = float(re.search(r'\n\s*20\n([\-\d.eE+]+)', content).group(1))
                r  = float(re.search(r'\n\s*40\n([\-\d.eE+]+)', content).group(1))
                a1 = float(re.search(r'\n\s*50\n([\-\d.eE+]+)', content).group(1))
                a2 = float(re.search(r'\n\s*51\n([\-\d.eE+]+)', content).group(1))
                arcs.append([round(cx, 2), round(cy, 2), round(r, 2), round(a1, 2), round(a2, 2), layer])
            except Exception:
                pass

    del ent_raw

    if not lines and not polys:
        return None

    # Bounding box with percentile outlier removal
    all_x = ([l[0] for l in lines]+[l[2] for l in lines]+
             [v[0] for p,_,__ in polys for v in p])
    all_y = ([l[1] for l in lines]+[l[3] for l in lines]+
             [v[1] for p,_,__ in polys for v in p])
    all_x.sort(); all_y.sort()
    n = len(all_x)
    x0 = all_x[max(0,n//20)];  x1 = all_x[min(n-1,n*19//20)]
    y0 = all_y[max(0,n//20)];  y1 = all_y[min(n-1,n*19//20)]
    W  = x1-x0; H = y1-y0

    # ── Smart scale detection when $INSUNITS is missing/zero ────────────────
    # Helper: check if a candidate scale makes the drawing bbox a realistic building
    # (between 3 m and 600 m in longest dimension).
    longest_bbox = max(W, H) if W > 0 and H > 0 else 0

    def _bbox_ok(s):
        if longest_bbox <= 0: return True   # can't verify, allow
        d = longest_bbox * s
        return 3.0 <= d <= 600.0

    if insunits == 0:
        detected = False

        # Priority 1: $LUNITS header variable — but VALIDATE against bbox.
        # Many Indian CAD drawings are drawn in mm yet have $MEASUREMENT=0 (imperial default).
        # So we only trust the $LUNITS hint when the resulting bbox is realistic.

        candidate = None
        if lunits in (3, 4):
            candidate = (0.0254, f'inch ($LUNITS={lunits})')
        elif lunits == 2 and measurement == 1:
            candidate = (0.001, 'mm ($LUNITS=2 metric)')
        elif lunits == 2 and measurement == 0:
            candidate = (0.0254, 'inch ($LUNITS=2 imperial)')

        if candidate:
            c_scale, c_name = candidate
            if _bbox_ok(c_scale):
                scale = c_scale; detected = True
                logger.info("Auto scale: %s — bbox OK (%.1fm)", c_name, longest_bbox * c_scale)
            else:
                logger.info("Auto scale: $LUNITS hint '%s' rejected — bbox %.1fm unrealistic, "
                            "falling through to bbox method", c_name, longest_bbox * c_scale)

        # Priority 2: Bounding-box longest dimension (3–600 m).
        # Try mm first since most metric DXFs without $INSUNITS are in mm.
        if not detected and longest_bbox > 0:
            for try_scale, name in [
                (0.001,'mm'), (0.01,'cm'), (0.0254,'inch'), (0.3048,'ft'), (1.0,'m')
            ]:
                dim_m = longest_bbox * try_scale
                if 3.0 <= dim_m <= 600.0:
                    scale = try_scale; detected = True
                    logger.info("Auto scale: %s (bbox longest %.1fm)", name, dim_m)
                    break

        # Priority 3: 75th-percentile of large polys (≥4 verts).
        # Excludes tiny furniture/hatch polys that confuse a simple median.
        if not detected and polys:
            big_areas = []
            for verts, _, closed in polys:
                if len(verts) < 4: continue
                nv = len(verts)
                a  = abs(sum(verts[i][0]*verts[(i+1)%nv][1] - verts[(i+1)%nv][0]*verts[i][1]
                             for i in range(nv))) / 2
                if a > 0:
                    big_areas.append(a)
            big_areas.sort()
            if big_areas:
                idx = min(len(big_areas)-1, int(len(big_areas)*0.75))
                ref = big_areas[idx]
                for try_scale, name in [
                    (0.001,'mm'), (0.01,'cm'), (0.0254,'inch'), (0.3048,'ft'), (1.0,'m')
                ]:
                    ref_m2 = ref * try_scale**2
                    if 5 <= ref_m2 <= 500:
                        scale = try_scale
                        logger.info("Auto scale: %s (p75 poly %.1fm2)", name, ref_m2)
                        break

    return {
        'lines':   lines,
        'polys':   polys,
        'arcs':    arcs,
        'scale_m': scale,
        'bbox': {
            'x0': round(x0,2), 'y0': round(y0,2),
            'x1': round(x1,2), 'y1': round(y1,2),
            'w':  round(W,2),  'h':  round(H,2),
            'cx': round((x0+x1)/2,2), 'cy': round((y0+y1)/2,2),
        },
        'counts': {
            'lines':  len(lines),
            'polys':  len(polys),
            'arcs':   len(arcs),
            'regions': 0,
        },
        'svg': '',   # kept for backward compat
    }