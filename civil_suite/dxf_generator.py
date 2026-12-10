"""
civil_suite/dxf_generator.py
Bidirectional AutoCAD DXF engine for the 2D CAD Studio:
  - generate_dxf_bytes(entities, project_name, unit): Export 2D CAD entities with exact DXF $INSUNITS
  - parse_dxf_to_cad_entities(file_bytes, max_entities, source_unit): Import .DXF with accurate unit & text scaling
"""
import io
import math
import os
import re
import tempfile
from config import UNIT_TO_METER

try:
    import ezdxf
    EZDXF_OK = True
except ImportError:
    EZDXF_OK = False


LAYER_COLORS = {
    'A-WALL': 7,
    'A-DOOR': 3,
    'A-WIND': 4,
    'S-COL': 1,
    'A-ANNO-DIMS': 2,
    'A-TEXT': 6,
    '0': 7,
}

DRAWING_UNITS = {
    'm':  {'insunits': 6, 'to_m': 1.0,    'from_m': 1.0,              'label': 'Meters (m)'},
    'mm': {'insunits': 4, 'to_m': 0.001,  'from_m': 1000.0,           'label': 'Millimeters (mm)'},
    'cm': {'insunits': 5, 'to_m': 0.01,   'from_m': 100.0,            'label': 'Centimeters (cm)'},
    'ft': {'insunits': 2, 'to_m': 0.3048, 'from_m': 1.0 / 0.3048,     'label': 'Feet (ft)'},
    'in': {'insunits': 1, 'to_m': 0.0254, 'from_m': 1.0 / 0.0254,     'label': 'Inches (in)'},
}

INSUNITS_TO_CODE = {
    1: 'in',
    2: 'ft',
    4: 'mm',
    5: 'cm',
    6: 'm',
}


def _clean_dxf_text(raw: str) -> str:
    if not raw:
        return ''
    s = str(raw)
    # Remove MTEXT inline formatting blocks like {\fArial|b0|i0;TEXT} or \A1; \P
    s = re.sub(r'\\[A-Za-z][^;\\]*;', '', s)
    s = s.replace('\\P', ' ').replace('\\p', ' ').replace('{', '').replace('}', '')
    s = s.replace('%%d', '°').replace('%%D', '°').replace('%%c', '⌀').replace('%%C', '⌀').replace('%%p', '±')
    s = re.sub(r'\s+', ' ', s).strip()
    return s[:80]


def generate_dxf_bytes(entities: list, project_name: str = 'ConstructAI_Drawing', unit: str = 'm') -> bytes:
    """Convert list of 2D CAD entities (internal meters) into DXF file bytes in requested drawing unit."""
    unit_key = str(unit or 'm').lower()
    if unit_key not in DRAWING_UNITS:
        unit_key = 'm'
    uinfo = DRAWING_UNITS[unit_key]
    k = uinfo['from_m']

    if EZDXF_OK:
        doc = ezdxf.new('R2010')
        doc.units = uinfo['insunits']
        doc.header['$INSUNITS'] = uinfo['insunits']
        doc.header['$MEASUREMENT'] = 0 if unit_key in ('ft', 'in') else 1
        msp = doc.modelspace()
        for layer_name, color in LAYER_COLORS.items():
            if layer_name not in doc.layers:
                doc.layers.add(layer_name, color=color)

        for ent in entities:
            etype = ent.get('type')
            layer = str(ent.get('layer', '0') or '0')
            if layer not in doc.layers:
                doc.layers.add(layer, color=7)

            if etype in ('wall', 'line'):
                x1, y1 = float(ent.get('x1', 0)) * k, float(ent.get('y1', 0)) * k
                x2, y2 = float(ent.get('x2', 0)) * k, float(ent.get('y2', 0)) * k
                msp.add_line((x1, -y1), (x2, -y2), dxfattribs={'layer': layer})

            elif etype == 'polyline':
                pts = ent.get('points') or []
                if len(pts) >= 2:
                    dxf_pts = [(float(p['x']) * k, -float(p['y']) * k) for p in pts]
                    msp.add_lwpolyline(dxf_pts, close=bool(ent.get('closed', False)), dxfattribs={'layer': layer})

            elif etype == 'circle':
                cx, cy = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                r = max(0.02 * k, float(ent.get('r', 1.0)) * k)
                msp.add_circle((cx, -cy), radius=r, dxfattribs={'layer': layer})

            elif etype == 'arc':
                cx, cy = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                r = max(0.02 * k, float(ent.get('r', 1.0)) * k)
                a1 = float(ent.get('a1', 0))
                a2 = float(ent.get('a2', 90))
                msp.add_arc((cx, -cy), radius=r, start_angle=-a2, end_angle=-a1, dxfattribs={'layer': layer})

            elif etype == 'room':
                x, y = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                w, h = float(ent.get('w', 0)) * k, float(ent.get('h', 0)) * k
                pts = [(x, -y), (x + w, -y), (x + w, -(y + h)), (x, -(y + h))]
                msp.add_lwpolyline(pts, close=True, dxfattribs={'layer': layer})
                label = ent.get('label', '')
                if label:
                    msp.add_text(
                        label,
                        dxfattribs={'height': 0.25 * k, 'layer': 'A-TEXT'},
                    ).set_placement((x + w * 0.2, -(y + h * 0.5)))

            elif etype == 'column':
                x, y = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                s = (float(ent.get('size', 0.30)) * k) / 2.0
                pts = [(x - s, -(y - s)), (x + s, -(y - s)), (x + s, -(y + s)), (x - s, -(y + s))]
                msp.add_lwpolyline(pts, close=True, dxfattribs={'layer': 'S-COL'})

            elif etype in ('door', 'window'):
                x, y = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                w = float(ent.get('width', 0.9 if etype == 'door' else 1.2)) * k
                ang = float(ent.get('angle', 0))
                dx = w * math.cos(ang)
                dy = w * math.sin(ang)
                msp.add_line((x, -y), (x + dx, -(y + dy)), dxfattribs={'layer': layer})
                if etype == 'door':
                    msp.add_arc(
                        (x, -y),
                        radius=w,
                        start_angle=math.degrees(-ang),
                        end_angle=math.degrees(-ang) + 90,
                        dxfattribs={'layer': 'A-DOOR'},
                    )

            elif etype == 'dim':
                x1, y1 = float(ent.get('x1', 0)) * k, float(ent.get('y1', 0)) * k
                x2, y2 = float(ent.get('x2', 0)) * k, float(ent.get('y2', 0)) * k
                msp.add_line((x1, -y1), (x2, -y2), dxfattribs={'layer': 'A-ANNO-DIMS'})
                dist_u = math.hypot(x2 - x1, y2 - y1)
                suffix = unit_key
                msp.add_text(
                    f'{dist_u:.2f} {suffix}' if unit_key == 'm' else f'{dist_u:.0f} {suffix}',
                    dxfattribs={'height': 0.22 * k, 'layer': 'A-ANNO-DIMS'},
                ).set_placement(((x1 + x2) / 2, -(y1 + y2) / 2 + 0.15 * k))

            elif etype == 'text':
                x, y = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
                txt = str(ent.get('text', 'Label'))
                th = max(0.05, float(ent.get('height', 0.22) or 0.22)) * k
                msp.add_text(txt, dxfattribs={'height': th, 'layer': layer}).set_placement((x, -y))

        buf = io.StringIO()
        doc.write(buf)
        return buf.getvalue().encode('utf-8')

    # Minimal R12 ASCII DXF fallback
    lines = ['0', 'SECTION', '2', 'ENTITIES']
    for ent in entities:
        etype = ent.get('type')
        layer = ent.get('layer', '0')
        if etype in ('wall', 'line', 'dim'):
            lines.extend([
                '0', 'LINE', '8', layer,
                '10', f"{float(ent.get('x1', 0)) * k:.4f}",
                '20', f"{-float(ent.get('y1', 0)) * k:.4f}",
                '30', '0.0',
                '11', f"{float(ent.get('x2', 0)) * k:.4f}",
                '21', f"{-float(ent.get('y2', 0)) * k:.4f}",
                '31', '0.0',
            ])
        elif etype == 'circle':
            lines.extend([
                '0', 'CIRCLE', '8', layer,
                '10', f"{float(ent.get('x', 0)) * k:.4f}",
                '20', f"{-float(ent.get('y', 0)) * k:.4f}",
                '30', '0.0',
                '40', f"{float(ent.get('r', 1.0)) * k:.4f}",
            ])
        elif etype == 'room':
            x, y = float(ent.get('x', 0)) * k, float(ent.get('y', 0)) * k
            w, h = float(ent.get('w', 0)) * k, float(ent.get('h', 0)) * k
            segs = [
                (x, -y, x + w, -y),
                (x + w, -y, x + w, -(y + h)),
                (x + w, -(y + h), x, -(y + h)),
                (x, -(y + h), x, -y),
            ]
            for x1, y1, x2, y2 in segs:
                lines.extend([
                    '0', 'LINE', '8', layer,
                    '10', f'{x1:.4f}', '20', f'{y1:.4f}', '30', '0.0',
                    '11', f'{x2:.4f}', '21', f'{y2:.4f}', '31', '0.0',
                ])
    lines.extend(['0', 'ENDSEC', '0', 'EOF'])
    return '\n'.join(lines).encode('utf-8')


def parse_dxf_to_cad_entities(file_bytes: bytes, max_entities: int = 4000, source_unit: str = 'auto') -> dict:
    """
    Parse an uploaded DXF file into normalized 2D CAD Studio JSON entities (meters, +Y down),
    preserving layer assignments, INSERT block geometry, and proportional world text heights.
    """
    if not EZDXF_OK:
        raise RuntimeError('ezdxf is required for DXF import into the 2D CAD Studio.')

    with tempfile.NamedTemporaryFile(suffix='.dxf', delete=False) as tf:
        tf.write(file_bytes)
        tmp_path = tf.name

    try:
        doc = ezdxf.readfile(tmp_path)
        msp = doc.modelspace()
        insunits = int(doc.header.get('$INSUNITS', 0) or 0)
        measurement = int(doc.header.get('$MEASUREMENT', 1) or 1)

        raw_entities = []
        all_xs, all_ys = [], []
        text_raw_heights = []

        def track(x, y):
            if math.isfinite(x) and math.isfinite(y):
                all_xs.append(x)
                all_ys.append(y)

        def collect_entity(e, depth=0):
            if len(raw_entities) >= max_entities:
                return
            dxftype = e.dxftype()
            layer = str(getattr(e.dxf, 'layer', '0') or '0')
            low_l = layer.lower()
            is_wall = any(k in low_l for k in ('wall', 'wl')) and 'dim' not in low_l

            if dxftype == 'LINE':
                s = e.dxf.start
                en = e.dxf.end
                track(s.x, s.y)
                track(en.x, en.y)
                raw_entities.append({
                    'type': 'wall' if is_wall else 'line',
                    'layer': layer,
                    'x1': float(s.x), 'y1': float(s.y), 'x2': float(en.x), 'y2': float(en.y),
                })
            elif dxftype == 'LWPOLYLINE':
                pts = list(e.get_points('xy'))
                if len(pts) >= 2:
                    for px, py in pts:
                        track(px, py)
                    raw_entities.append({
                        'type': 'polyline',
                        'layer': layer,
                        'closed': bool(e.closed),
                        'points': [{'x': float(px), 'y': float(py)} for px, py in pts],
                    })
            elif dxftype == 'POLYLINE':
                try:
                    pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                    if len(pts) >= 2:
                        for px, py in pts:
                            track(px, py)
                        raw_entities.append({
                            'type': 'polyline',
                            'layer': layer,
                            'closed': bool(e.is_closed),
                            'points': [{'x': float(px), 'y': float(py)} for px, py in pts],
                        })
                except Exception:
                    pass
            elif dxftype == 'CIRCLE':
                c = e.dxf.center
                r = float(e.dxf.radius)
                track(c.x, c.y)
                raw_entities.append({
                    'type': 'circle', 'layer': layer,
                    'x': float(c.x), 'y': float(c.y), 'r': r,
                })
            elif dxftype == 'ARC':
                c = e.dxf.center
                r = float(e.dxf.radius)
                track(c.x, c.y)
                raw_entities.append({
                    'type': 'arc', 'layer': layer,
                    'x': float(c.x), 'y': float(c.y), 'r': r,
                    'a1': float(e.dxf.start_angle), 'a2': float(e.dxf.end_angle),
                })
            elif dxftype in ('TEXT', 'MTEXT'):
                raw_txt = e.dxf.text if dxftype == 'TEXT' else e.plain_text()
                txt = _clean_dxf_text(raw_txt)
                ins = e.dxf.insert
                raw_h = float(getattr(e.dxf, 'height', 0) or getattr(e.dxf, 'char_height', 0) or 0)
                if raw_h > 0:
                    text_raw_heights.append(raw_h)
                if txt:
                    track(ins.x, ins.y)
                    raw_entities.append({
                        'type': 'text',
                        'layer': layer if layer != '0' else 'A-TEXT',
                        'x': float(ins.x), 'y': float(ins.y),
                        'height': raw_h,
                        'text': txt,
                    })
            elif dxftype in ('INSERT', 'DIMENSION') and depth < 2:
                try:
                    for sub in e.virtual_entities():
                        collect_entity(sub, depth + 1)
                except Exception:
                    pass

        for ent in msp:
            if len(raw_entities) >= max_entities:
                break
            collect_entity(ent, 0)

        if not raw_entities or not all_xs:
            raise ValueError('No supported 2D CAD geometry found in DXF modelspace.')

        # Trimmed extent (5th..95th percentile if large count) to avoid single stray artifact spoiling scale
        s_xs = sorted(all_xs)
        s_ys = sorted(all_ys)
        if len(s_xs) >= 20:
            lo = max(0, int(len(s_xs) * 0.02))
            hi = min(len(s_xs) - 1, int(len(s_xs) * 0.98))
            span_robust = max(s_xs[hi] - s_xs[lo], s_ys[hi] - s_ys[lo])
        else:
            span_robust = max(s_xs[-1] - s_xs[0], s_ys[-1] - s_ys[0])

        src_key = str(source_unit or 'auto').lower().strip()
        if src_key in DRAWING_UNITS:
            scale = DRAWING_UNITS[src_key]['to_m']
            detected_unit = src_key
        elif insunits in INSUNITS_TO_CODE:
            detected_unit = INSUNITS_TO_CODE[insunits]
            scale = UNIT_TO_METER[insunits]
        else:
            # $INSUNITS == 0 (unitless) or custom -> infer from geometry & text height
            med_h = sorted(text_raw_heights)[len(text_raw_heights) // 2] if text_raw_heights else 0.0
            if measurement == 0:  # Imperial unitless
                if span_robust > 150 or med_h >= 2.5:
                    detected_unit = 'in'
                    scale = DRAWING_UNITS['in']['to_m']
                else:
                    detected_unit = 'ft'
                    scale = DRAWING_UNITS['ft']['to_m']
            else:  # Metric unitless
                if span_robust > 1500 or med_h >= 35.0:
                    detected_unit = 'mm'
                    scale = DRAWING_UNITS['mm']['to_m']
                elif span_robust > 200 or med_h >= 3.5:
                    detected_unit = 'cm'
                    scale = DRAWING_UNITS['cm']['to_m']
                else:
                    detected_unit = 'm'
                    scale = 1.0

        min_x = min(all_xs) * scale
        max_y = max(all_ys) * scale  # CAD top becomes y=0 in canvas (+Y downward)

        entities = []
        layers_seen = set()
        for ent in raw_entities:
            t = ent['type']
            layers_seen.add(ent['layer'])
            if t in ('wall', 'line'):
                entities.append({
                    'type': t,
                    'layer': ent['layer'],
                    'x1': round(ent['x1'] * scale - min_x, 4),
                    'y1': round(max_y - ent['y1'] * scale, 4),
                    'x2': round(ent['x2'] * scale - min_x, 4),
                    'y2': round(max_y - ent['y2'] * scale, 4),
                })
            elif t == 'polyline':
                entities.append({
                    'type': 'polyline',
                    'layer': ent['layer'],
                    'closed': ent['closed'],
                    'points': [
                        {
                            'x': round(p['x'] * scale - min_x, 4),
                            'y': round(max_y - p['y'] * scale, 4),
                        }
                        for p in ent['points']
                    ],
                })
            elif t in ('circle', 'arc'):
                item = {
                    'type': t,
                    'layer': ent['layer'],
                    'x': round(ent['x'] * scale - min_x, 4),
                    'y': round(max_y - ent['y'] * scale, 4),
                    'r': round(max(0.01, ent['r'] * scale), 4),
                }
                if t == 'arc':
                    item['a1'] = round(-ent['a2'], 2)
                    item['a2'] = round(-ent['a1'], 2)
                entities.append(item)
            elif t == 'text':
                raw_h = float(ent.get('height') or 0)
                h_m = round(max(0.04, min(1.8, raw_h * scale)), 4) if raw_h > 0 else 0.20
                entities.append({
                    'type': 'text',
                    'layer': ent['layer'],
                    'x': round(ent['x'] * scale - min_x, 4),
                    'y': round(max_y - ent['y'] * scale, 4),
                    'height': h_m,
                    'text': ent['text'],
                })

        return {
            'entities': entities,
            'layers': sorted(layers_seen),
            'scale_m_per_unit': scale,
            'detected_unit': detected_unit,
            'insunits': insunits,
            'count': len(entities),
        }
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def generate_cad_pdf_bytes(
    entities: list,
    project_name: str = 'ConstructAI_Drawing',
    unit: str = 'm',
    paper_size: str = 'A3',
) -> bytes:
    """
    Plot 2D CAD entities (internal meters, +Y down) onto a scaled vector A3/A4 Landscape PDF
    blueprint sheet with engineering title block via ReportLab.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, A4, landscape
    from reportlab.pdfgen import canvas as pdf_canvas

    unit_key = str(unit or 'm').lower()
    if unit_key not in DRAWING_UNITS:
        unit_key = 'm'
    uinfo = DRAWING_UNITS[unit_key]
    factor = uinfo['from_m']

    page_w, page_h = landscape(A4 if str(paper_size).upper() == 'A4' else A3)
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=(page_w, page_h))
    c.setTitle(project_name)

    margin = 22.0
    title_h = 44.0
    # Outer technical border
    c.setStrokeColor(colors.HexColor('#0f172a'))
    c.setLineWidth(1.4)
    c.rect(margin, margin, page_w - 2 * margin, page_h - 2 * margin)

    # Viewport area above title strip
    vp_x = margin + 12
    vp_y = margin + title_h + 10
    vp_w = page_w - 2 * margin - 24
    vp_h = page_h - 2 * margin - title_h - 22

    # Compute world extents
    xs, ys = [], []
    def track(x, y):
        if math.isfinite(x) and math.isfinite(y):
            xs.append(x)
            ys.append(y)

    for e in (entities or []):
        t = e.get('type')
        if 'x1' in e and 'x2' in e:
            track(float(e.get('x1', 0)), float(e.get('y1', 0)))
            track(float(e.get('x2', 0)), float(e.get('y2', 0)))
        elif t == 'room':
            rx, ry = float(e.get('x', 0)), float(e.get('y', 0))
            rw, rh = float(e.get('w', 0)), float(e.get('h', 0))
            track(rx, ry)
            track(rx + rw, ry + rh)
        elif t == 'polyline':
            for pt in (e.get('points') or []):
                if isinstance(pt, dict) and 'x' in pt and 'y' in pt:
                    track(float(pt['x']), float(pt['y']))
        elif t in ('circle', 'arc'):
            cx, cy, r = float(e.get('x', 0)), float(e.get('y', 0)), float(e.get('r', 0.5))
            track(cx - r, cy - r)
            track(cx + r, cy + r)
        elif 'x' in e and 'y' in e:
            track(float(e.get('x', 0)), float(e.get('y', 0)))

    if not xs:
        xs, ys = [0.0, 10.0], [0.0, 8.0]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)

    scale_pt_m = min((vp_w - 20) / span_x, (vp_h - 20) / span_y)
    # 1 meter = 2834.64567 pt => metric scale ratio ~ 1 : (2834.65 / scale_pt_m)
    ratio_1_n = max(1, round(2834.64567 / max(0.1, scale_pt_m)))
    draw_w = span_x * scale_pt_m
    draw_h = span_y * scale_pt_m
    ox = vp_x + (vp_w - draw_w) / 2.0
    oy_top = vp_y + vp_h - (vp_h - draw_h) / 2.0

    def tx(wx):
        return ox + (wx - min_x) * scale_pt_m

    def ty(wy):
        return oy_top - (wy - min_y) * scale_pt_m

    # Render entities crisp vector ink
    c.saveState()
    for e in (entities or []):
        t = e.get('type')
        if t == 'wall':
            x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
            x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
            p1x, p1y, p2x, p2y = tx(x1), ty(y1), tx(x2), ty(y2)
            thk_pt = max(0.8, float(e.get('thickness', 0.23) or 0.23) * scale_pt_m)
            c.setStrokeColor(colors.HexColor('#0f172a'))
            c.setLineWidth(min(4.0, thk_pt))
            c.line(p1x, p1y, p2x, p2y)
        elif t == 'line':
            c.setStrokeColor(colors.HexColor('#1e293b'))
            c.setLineWidth(0.75)
            c.line(tx(float(e.get('x1', 0))), ty(float(e.get('y1', 0))), tx(float(e.get('x2', 0))), ty(float(e.get('y2', 0))))
        elif t == 'polyline':
            pts = e.get('points') or []
            if len(pts) >= 2:
                c.setStrokeColor(colors.HexColor('#0f172a'))
                c.setLineWidth(0.9)
                path = c.beginPath()
                for idx, pt in enumerate(pts):
                    px = tx(float(pt['x'] if isinstance(pt, dict) else pt[0]))
                    py = ty(float(pt['y'] if isinstance(pt, dict) else pt[1]))
                    if idx == 0:
                        path.moveTo(px, py)
                    else:
                        path.lineTo(px, py)
                if e.get('closed'):
                    path.close()
                c.drawPath(path, stroke=1, fill=0)
        elif t == 'circle':
            r_pt = max(0.5, float(e.get('r', 0.5)) * scale_pt_m)
            c.setStrokeColor(colors.HexColor('#0f172a'))
            c.setLineWidth(0.8)
            c.circle(tx(float(e.get('x', 0))), ty(float(e.get('y', 0))), r_pt, stroke=1, fill=0)
        elif t == 'arc':
            cx_pt = tx(float(e.get('x', 0)))
            cy_pt = ty(float(e.get('y', 0)))
            r_pt = max(0.5, float(e.get('r', 0.5)) * scale_pt_m)
            a1 = float(e.get('a1', 0))
            a2 = float(e.get('a2', 90))
            # Canvas +Y down corresponds to inverted Y in PDF => flip angles
            start_deg = -a2
            extent_deg = a2 - a1
            c.setStrokeColor(colors.HexColor('#15803d'))
            c.setLineWidth(0.7)
            c.arc(cx_pt - r_pt, cy_pt - r_pt, cx_pt + r_pt, cy_pt + r_pt, startAng=start_deg, extent=extent_deg)
        elif t == 'room':
            rx, ry = float(e.get('x', 0)), float(e.get('y', 0))
            rw, rh = float(e.get('w', 0)), float(e.get('h', 0))
            x_left = tx(min(rx, rx + rw))
            y_bot = ty(max(ry, ry + rh))
            w_pt = abs(rw) * scale_pt_m
            h_pt = abs(rh) * scale_pt_m
            c.setFillColor(colors.HexColor('#eff6ff'))
            c.setStrokeColor(colors.HexColor('#0f172a'))
            c.setLineWidth(max(1.0, min(3.0, 0.16 * scale_pt_m)))
            c.rect(x_left, y_bot, w_pt, h_pt, stroke=1, fill=1)
            f_pt = min(10.0, min(w_pt * 0.14, h_pt * 0.22, 0.28 * scale_pt_m))
            if f_pt >= 4.0 and w_pt >= 20 and h_pt >= 14:
                c.setFillColor(colors.HexColor('#0f172a'))
                c.setFont('Helvetica-Bold', f_pt)
                c.drawCentredString(x_left + w_pt / 2.0, y_bot + h_pt / 2.0 + 2, str(e.get('label', 'Room')))
                dim_s = f'{abs(rw) * factor:.2f} × {abs(rh) * factor:.2f} {unit_key}' if unit_key in ('m', 'ft') else f'{abs(rw) * factor:.0f} × {abs(rh) * factor:.0f} {unit_key}'
                c.setFont('Helvetica', max(3.5, f_pt * 0.8))
                c.setFillColor(colors.HexColor('#1d4ed8'))
                c.drawCentredString(x_left + w_pt / 2.0, y_bot + h_pt / 2.0 - f_pt, dim_s)
        elif t == 'column':
            cx_pt, cy_pt = tx(float(e.get('x', 0))), ty(float(e.get('y', 0)))
            s_pt = max(2.0, float(e.get('size', 0.30)) * scale_pt_m)
            c.setFillColor(colors.HexColor('#dc2626'))
            c.setStrokeColor(colors.HexColor('#7f1d1d'))
            c.setLineWidth(0.6)
            c.rect(cx_pt - s_pt / 2.0, cy_pt - s_pt / 2.0, s_pt, s_pt, stroke=1, fill=1)
        elif t in ('door', 'window'):
            dx_m = float(e.get('x', 0))
            dy_m = float(e.get('y', 0))
            w_m = float(e.get('width', 0.9 if t == 'door' else 1.2))
            ang = float(e.get('angle', 0.0))
            p1x, p1y = tx(dx_m), ty(dy_m)
            p2x, p2y = tx(dx_m + w_m * math.cos(ang)), ty(dy_m + w_m * math.sin(ang))
            c.setStrokeColor(colors.HexColor('#15803d' if t == 'door' else '#0284c7'))
            c.setLineWidth(1.2 if t == 'door' else 2.0)
            c.line(p1x, p1y, p2x, p2y)
            if t == 'door':
                r_pt = w_m * scale_pt_m
                c.setLineWidth(0.5)
                a_deg = -math.degrees(ang)
                c.arc(p1x - r_pt, p1y - r_pt, p1x + r_pt, p1y + r_pt, startAng=a_deg - 90, extent=90)
        elif t == 'dim':
            x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
            x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
            p1x, p1y, p2x, p2y = tx(x1), ty(y1), tx(x2), ty(y2)
            c.setStrokeColor(colors.HexColor('#b45309'))
            c.setLineWidth(0.75)
            c.line(p1x, p1y, p2x, p2y)
            dist_u = math.hypot(x2 - x1, y2 - y1) * factor
            lbl = f'{dist_u:.2f} {unit_key}' if unit_key in ('m', 'ft') else f'{dist_u:.0f} {unit_key}'
            d_f = max(4.0, min(9.5, 0.22 * scale_pt_m))
            c.setFillColor(colors.HexColor('#92400e'))
            c.setFont('Helvetica-Bold', d_f)
            c.drawCentredString((p1x + p2x) / 2.0, (p1y + p2y) / 2.0 + 3, lbl)
        elif t == 'text':
            h_pt = float(e.get('height', 0.22) or 0.22) * scale_pt_m
            if h_pt >= 2.0:
                c.setFillColor(colors.HexColor('#1e293b'))
                c.setFont('Helvetica-Bold', min(28.0, h_pt))
                c.drawString(tx(float(e.get('x', 0))), ty(float(e.get('y', 0))), str(e.get('text', '')))
    c.restoreState()

    # Title Block along bottom border
    c.setFillColor(colors.HexColor('#f8fafc'))
    c.setStrokeColor(colors.HexColor('#0f172a'))
    c.setLineWidth(1.0)
    c.rect(margin, margin, page_w - 2 * margin, title_h, stroke=1, fill=1)
    c.setFillColor(colors.HexColor('#0f172a'))
    c.setFont('Helvetica-Bold', 11)
    c.drawString(margin + 12, margin + 25, f'DRAWING: {project_name}')
    c.setFont('Helvetica', 8.5)
    c.drawString(margin + 12, margin + 10, f'ConstructAI Pro — 2D CAD Blueprint Plot  |  Paper: {str(paper_size).upper()} Landscape  |  Entities: {len(entities or [])}')
    c.drawRightString(page_w - margin - 12, margin + 25, f'Defined Units: {uinfo["label"]}   |   Scale ~ 1:{ratio_1_n}')
    c.drawRightString(page_w - margin - 12, margin + 10, 'Sheet A-101  |  Vector CAD Output')

    c.showPage()
    c.save()
    return buf.getvalue()
