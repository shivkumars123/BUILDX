"""
civil_suite/ifc_engine.py
Open BIM & IFC Interoperability Engine (Department H):
  - Parse ISO-10303-21 STEP (.ifc) & ConstructAI IFC4 JSON models into inspectable 3D elements
  - Export genuine ISO-10303-21 STEP (.ifc, IFC4 schema) files from ConstructAI BIM elements
  - Element Quantity Takeoff extraction & 5D Cost Ledger by IFC class and Storey
  - Model Revision Comparison (Rev A vs Rev B diff & volume delta)
"""
from datetime import datetime
import json
import re


_STEP_ENTITY_RE = re.compile(r'#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*;?\s*$')


def _split_step_args(arg_str: str) -> list:
    """Split top-level STEP function arguments respecting nested parens and quoted strings."""
    args = []
    cur = []
    depth = 0
    in_str = False
    i = 0
    while i < len(arg_str):
        ch = arg_str[i]
        if ch == "'":
            if in_str and i + 1 < len(arg_str) and arg_str[i + 1] == "'":
                cur.append("''")
                i += 2
                continue
            in_str = not in_str
            cur.append(ch)
        elif not in_str:
            if ch == '(':
                depth += 1
                cur.append(ch)
            elif ch == ')':
                depth = max(0, depth - 1)
                cur.append(ch)
            elif ch == ',' and depth == 0:
                args.append(''.join(cur).strip())
                cur = []
                i += 1
                continue
            else:
                cur.append(ch)
        else:
            cur.append(ch)
        i += 1
    if cur or arg_str.strip():
        tail = ''.join(cur).strip()
        if tail:
            args.append(tail)
    return args


def _unquote(s: str) -> str:
    s = (s or '').strip()
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    return s


def _ref_id(token: str):
    m = re.match(r'^#(\d+)$', (token or '').strip())
    return int(m.group(1)) if m else None


def _parse_tuple_floats(token: str) -> list:
    s = (token or '').strip()
    if s.startswith('(') and s.endswith(')'):
        s = s[1:-1]
    out = []
    for p in s.split(','):
        p = p.strip()
        try:
            out.append(float(p))
        except ValueError:
            pass
    return out


def parse_ifc_file(raw_bytes: bytes, filename: str = 'model.ifc') -> dict:
    """
    Parse an uploaded .ifc (ISO-10303-21 STEP) or ConstructAI IFC4 .json file into
    normalized 3D BIM elements (with Y vertical, X/Z horizontal coordinates).
    """
    text = raw_bytes.decode('utf-8', errors='replace').strip()

    # Path 1: ConstructAI IFC4 JSON or generic JSON IFC bundle
    if text.startswith('{') or (filename or '').lower().endswith('.json'):
        data = json.loads(text)
        els = data.get('IfcElements') or data.get('elements') or []
        clean_els = []
        for idx, e in enumerate(els):
            dx = max(0.05, float(e.get('dx', 1.0)))
            dy = max(0.05, float(e.get('dy', 1.0)))
            dz = max(0.05, float(e.get('dz', 1.0)))
            cls_name = str(e.get('ifc_type') or e.get('type') or 'IfcBuildingElementProxy')
            clean_els.append({
                'mark': str(e.get('mark', f'EL-{idx+1}')),
                'type': cls_name,
                'ifc_type': cls_name,
                'level': str(e.get('level', 'Level 1')),
                'level_idx': int(e.get('level_idx', 1) or 1),
                'grid': str(e.get('grid', 'Imported')),
                'grid_ref': str(e.get('grid_ref') or e.get('grid') or 'Imported'),
                'section': str(e.get('section', f'{dx:.2f}x{dz:.2f}x{dy:.2f}')),
                'material': str(e.get('material', 'Concrete')),
                'x': float(e.get('x', 0.0)),
                'y': float(e.get('y', 0.0)),
                'z': float(e.get('z', 0.0)),
                'dx': dx,
                'dy': dy,
                'dz': dz,
                'volume_m3': round(float(e.get('volume_m3', dx * dy * dz)), 3),
            })
        return _summarize_parsed_ifc(
            schema=str(data.get('schema', 'IFC4_JSON')),
            project_name=str(data.get('IfcProject', {}).get('Name', filename)),
            elements=clean_els,
            levels=data.get('IfcBuildingStorey') or [],
        )

    # Path 2: ISO-10303-21 STEP (.ifc) parser (handles multi-line statements cleanly)
    joined = []
    buf = ''
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith('/*') or s in ('ISO-10303-21;', 'HEADER;', 'ENDSEC;', 'DATA;', 'END-ISO-10303-21;'):
            continue
        buf = (buf + ' ' + s).strip() if buf else s
        if buf.endswith(';'):
            joined.append(buf)
            buf = ''
    if buf:
        joined.append(buf)

    entities = {}
    schema = 'IFC4'
    project_name = filename
    for stmt in joined:
        if stmt.upper().startswith('FILE_SCHEMA'):
            m_sc = re.search(r"'([^']+)'", stmt)
            if m_sc:
                schema = m_sc.group(1)
            continue
        m = _STEP_ENTITY_RE.match(stmt)
        if not m:
            continue
        eid = int(m.group(1))
        etype = m.group(2).upper()
        args = _split_step_args(m.group(3))
        entities[eid] = {'type': etype, 'args': args}

    def _resolve_point(ref):
        rid = _ref_id(ref)
        ent = entities.get(rid)
        if not ent:
            return (0.0, 0.0, 0.0)
        if ent['type'] == 'IFCCARTESIANPOINT' and ent['args']:
            coords = _parse_tuple_floats(ent['args'][0])
            while len(coords) < 3:
                coords.append(0.0)
            return (coords[0], coords[1], coords[2])
        return (0.0, 0.0, 0.0)

    def _resolve_placement_xyz(ref, visited=None):
        if visited is None:
            visited = set()
        rid = _ref_id(ref)
        if not rid or rid in visited:
            return (0.0, 0.0, 0.0)
        visited.add(rid)
        ent = entities.get(rid)
        if not ent:
            return (0.0, 0.0, 0.0)
        if ent['type'] == 'IFCLOCALPLACEMENT':
            parent_xyz = _resolve_placement_xyz(ent['args'][0], visited) if len(ent['args']) > 0 and ent['args'][0] != '$' else (0.0, 0.0, 0.0)
            rel_xyz = _resolve_placement_xyz(ent['args'][1], visited) if len(ent['args']) > 1 and ent['args'][1] != '$' else (0.0, 0.0, 0.0)
            return (parent_xyz[0] + rel_xyz[0], parent_xyz[1] + rel_xyz[1], parent_xyz[2] + rel_xyz[2])
        if ent['type'] == 'IFCAXIS2PLACEMENT3D' and ent['args']:
            return _resolve_point(ent['args'][0])
        if ent['type'] == 'IFCAXIS2PLACEMENT2D' and ent['args']:
            px, py, _ = _resolve_point(ent['args'][0])
            return (px, py, 0.0)
        return (0.0, 0.0, 0.0)

    def _extract_dims(shape_ref) -> tuple:
        """Follow ProductDefinitionShape -> ShapeRepresentation -> ExtrudedAreaSolid / BoundingBox."""
        sid = _ref_id(shape_ref)
        ent = entities.get(sid)
        if not ent:
            return (1.0, 1.0, 3.0)
        reps = []
        if ent['type'] == 'IFCPRODUCTDEFINITIONSHAPE' and len(ent['args']) >= 3:
            rep_tok = ent['args'][2].strip('() ')
            for tok in rep_tok.split(','):
                rid = _ref_id(tok)
                if rid:
                    reps.append(entities.get(rid))
        elif ent['type'] == 'IFCSHAPEREPRESENTATION':
            reps.append(ent)

        for rep in reps:
            if not rep or len(rep['args']) < 4:
                continue
            item_tok = rep['args'][3].strip('() ')
            for tok in item_tok.split(','):
                iid = _ref_id(tok)
                item = entities.get(iid)
                if not item:
                    continue
                if item['type'] == 'IFCEXTRUDEDAREASOLID' and len(item['args']) >= 4:
                    depth = float(item['args'][3]) if item['args'][3] not in ('$', '') else 3.0
                    prof = entities.get(_ref_id(item['args'][0]))
                    if prof and prof['type'] == 'IFCRECTANGLEPROFILEDEF' and len(prof['args']) >= 5:
                        xdim = max(0.05, float(prof['args'][3]))
                        ydim = max(0.05, float(prof['args'][4]))
                        return (xdim, ydim, abs(depth))
                if item['type'] == 'IFCBOUNDINGBOX' and len(item['args']) >= 4:
                    return (
                        max(0.05, float(item['args'][1])),
                        max(0.05, float(item['args'][2])),
                        max(0.05, float(item['args'][3])),
                    )
        return (0.4, 0.4, 3.0)

    # Detect storey containment map (IfcRelContainedInSpatialStructure)
    elem_storey = {}
    levels = []
    for eid, ent in entities.items():
        if ent['type'] == 'IFCPROJECT' and len(ent['args']) >= 3:
            project_name = _unquote(ent['args'][2]) or project_name
        elif ent['type'] == 'IFCBUILDINGSTOREY':
            lvl_name = _unquote(ent['args'][2]) if len(ent['args']) >= 3 else f'Storey_{eid}'
            elev = 0.0
            if len(ent['args']) >= 10 and ent['args'][9] not in ('$', ''):
                try:
                    elev = float(ent['args'][9])
                except ValueError:
                    elev = 0.0
            levels.append({'level': lvl_name, 'rl_m': round(elev, 3)})
        elif ent['type'] == 'IFCRELCONTAINEDINSPATIALSTRUCTURE' and len(ent['args']) >= 6:
            storey_ent = entities.get(_ref_id(ent['args'][5]))
            sname = _unquote(storey_ent['args'][2]) if storey_ent and len(storey_ent['args']) >= 3 else 'Level 1'
            for tok in ent['args'][4].strip('() ').split(','):
                ref_el = _ref_id(tok)
                if ref_el:
                    elem_storey[ref_el] = sname

    target_map = {
        'IFCWALL': 'IfcWall',
        'IFCWALLSTANDARDCASE': 'IfcWall',
        'IFCCOLUMN': 'IfcColumn',
        'IFCBEAM': 'IfcBeam',
        'IFCSLAB': 'IfcSlab',
        'IFCFOOTING': 'IfcFooting',
        'IFCDOOR': 'IfcDoor',
        'IFCWINDOW': 'IfcWindow',
        'IFCSTAIR': 'IfcStair',
        'IFCROOF': 'IfcRoof',
        'IFCBUILDINGELEMENTPROXY': 'IfcBuildingElementProxy',
    }

    parsed_els = []
    # Check unit conversion factor if MILLIMETRE unit present
    unit_scale = 1.0
    for ent in entities.values():
        if ent['type'] == 'IFCSIUNIT' and len(ent['args']) >= 4:
            if '.LENGTHUNIT.' in ent['args'][1].upper() and '.MILLI.' in ent['args'][2].upper():
                unit_scale = 0.001
                break

    for eid, ent in entities.items():
        ifc_cls = target_map.get(ent['type'])
        if not ifc_cls:
            continue
        name = _unquote(ent['args'][2]) if len(ent['args']) >= 3 and ent['args'][2] != '$' else f'{ifc_cls[:3].upper()}-{eid}'
        # Convert IFC Z-up (x_ifc, y_ifc, z_ifc) -> Viewport Y-up (x=x_ifc, y=z_ifc, z=y_ifc)
        ix, iy, iz = _resolve_placement_xyz(ent['args'][5]) if len(ent['args']) > 5 else (0.0, 0.0, 0.0)
        idx, idy, idz = _extract_dims(ent['args'][6]) if len(ent['args']) > 6 else (0.3, 0.3, 3.0)

        vx = round(ix * unit_scale, 3)
        vy = round(iz * unit_scale, 3)
        vz = round(iy * unit_scale, 3)
        vdx = round(max(0.05, idx * unit_scale), 3)
        vdy = round(max(0.05, idz * unit_scale), 3)
        vdz = round(max(0.05, idy * unit_scale), 3)

        # Default element thickness guesses if geometry wasn't extruded box
        if len(ent['args']) <= 6 or ent['args'][6] == '$':
            if ifc_cls == 'IfcSlab':
                vdx, vdy, vdz = 6.0, 0.15, 6.0
            elif ifc_cls == 'IfcWall':
                vdx, vdy, vdz = 4.0, 3.0, 0.23

        storey_name = elem_storey.get(eid, f'RL {vy:.1f}m')
        parsed_els.append({
            'mark': name[:32],
            'type': ifc_cls,
            'ifc_type': ifc_cls,
            'level': storey_name,
            'level_idx': 0 if ifc_cls == 'IfcFooting' else max(1, int(round(max(0.0, vy) / 3.0)) + 1),
            'grid': 'IFC STEP',
            'grid_ref': 'IFC STEP',
            'section': f'{vdx:.2f}×{vdz:.2f}×{vdy:.2f}m',
            'material': 'IFC Material',
            'x': vx,
            'y': vy,
            'z': vz,
            'dx': vdx,
            'dy': vdy,
            'dz': vdz,
            'volume_m3': round(vdx * vdy * vdz, 3),
        })

    if not parsed_els:
        raise ValueError('No structural or architectural IFC building elements found in uploaded file.')

    return _summarize_parsed_ifc(schema=schema, project_name=project_name, elements=parsed_els, levels=levels)


def _summarize_parsed_ifc(schema: str, project_name: str, elements: list, levels: list) -> dict:
    counts = {}
    concrete_m3 = 0.0
    wall_area_m2 = 0.0
    for e in elements:
        t = e['type']
        counts[t] = counts.get(t, 0) + 1
        vol = float(e.get('volume_m3', 0.0))
        if t in ('IfcColumn', 'IfcBeam', 'IfcSlab', 'IfcFooting', 'IfcStair'):
            concrete_m3 += vol
        elif t in ('IfcWall', 'IfcWallStandardCase'):
            wall_area_m2 += max(float(e['dx']), float(e['dz'])) * float(e['dy'])

    xs = [e['x'] for e in elements] + [e['x'] + e['dx'] for e in elements]
    ys = [e['y'] for e in elements] + [e['y'] + e['dy'] for e in elements]
    zs = [e['z'] for e in elements] + [e['z'] + e['dz'] for e in elements]

    return {
        'schema': schema,
        'project_name': project_name,
        'total_elements': len(elements),
        'element_counts': counts,
        'levels': levels,
        'bounds': {
            'min_x': round(min(xs), 2), 'max_x': round(max(xs), 2),
            'min_y': round(min(ys), 2), 'max_y': round(max(ys), 2),
            'min_z': round(min(zs), 2), 'max_z': round(max(zs), 2),
        },
        'takeoff': {
            'concrete_m3': round(concrete_m3, 2),
            'wall_area_m2': round(wall_area_m2, 2),
            'total_volume_m3': round(sum(float(e.get('volume_m3', 0)) for e in elements), 2),
        },
        'elements': elements,
    }


def export_ifc_step(elements: list, project_name: str = 'ConstructAI_BIM', concrete_grade: str = 'M25') -> str:
    """
    Export ConstructAI 3D BIM elements into a valid ISO-10303-21 STEP (.ifc, IFC4) physical file.
    Converts internal Y-up coordinates (x, y_elev, z) -> IFC Z-up (x, z, y_elev).
    """
    now = datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S')
    safe_proj = str(project_name or 'ConstructAI_BIM').replace("'", '')
    lines = [
        'ISO-10303-21;',
        'HEADER;',
        "FILE_DESCRIPTION(('ViewDefinition [CoordinationView_V2.0]'),'2;1');",
        f"FILE_NAME('{safe_proj}.ifc','{now}',('ConstructAI Pro'),('Open Civil Engineering Suite'),'ConstructAI_IFC4_Exporter','v3.0','');",
        "FILE_SCHEMA(('IFC4'));",
        'ENDSEC;',
        'DATA;',
        '#1=IFCPERSON($,$,\'Engineer\',$,$,$,$,$);',
        '#2=IFCORGANIZATION($,\'ConstructAI Pro\',$,$,$);',
        '#3=IFCPERSONANDORGANIZATION(#1,#2,$);',
        '#4=IFCAPPLICATION(#2,\'3.0\',\'ConstructAI Pro Open Civil Suite\',\'CONSTRUCTAI\');',
        f"#5=IFCOWNERHISTORY(#3,#4,$,.ADDED.,$,#3,#4,{int(datetime.utcnow().timestamp())});",
        '#6=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);',
        '#7=IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.);',
        '#8=IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.);',
        '#9=IFCUNITASSIGNMENT((#6,#7,#8));',
        '#10=IFCCARTESIANPOINT((0.,0.,0.));',
        '#11=IFCDIRECTION((0.,0.,1.));',
        '#12=IFCDIRECTION((1.,0.,0.));',
        '#13=IFCAXIS2PLACEMENT3D(#10,#11,#12);',
        "#14=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.0E-5,#13,$);",
        f"#15=IFCPROJECT('0CONSTRUCTAI_PROJ01',#5,'{safe_proj}',$,$,$,$,(#14),#9);",
        "#16=IFCLOCALPLACEMENT($,#13);",
        f"#17=IFCSITE('0CONSTRUCTAI_SITE01',#5,'Site',$,$,#16,$,$,.ELEMENT.,$,$,$,$,$);",
        "#18=IFCLOCALPLACEMENT(#16,#13);",
        f"#19=IFCBUILDING('0CONSTRUCTAI_BLDG01',#5,'{safe_proj}',$,$,#18,$,$,.ELEMENT.,$,$,$);",
        "#20=IFCRELAGGREGATES('0REL_PROJ_SITE',#5,$,$,#15,(#17));",
        "#21=IFCRELAGGREGATES('0REL_SITE_BLDG',#5,$,$,#17,(#19));",
    ]

    eid = 30
    storey_ids = {}
    storey_elements = {}

    for idx, el in enumerate(elements or []):
        lvl = str(el.get('level', 'Level 1')).replace("'", '')
        if lvl not in storey_ids:
            sid = eid
            eid += 1
            elev = round(float(el.get('y', 0.0)), 3)
            lines.append(f"#{'%d' % sid}=IFCBUILDINGSTOREY('0LVL_{idx:04d}',#5,'{lvl}',$,$,#18,$,$,.ELEMENT.,{elev});")
            storey_ids[lvl] = sid
            storey_elements[sid] = []

        sid = storey_ids[lvl]
        # Internal viewport: (x, y=elev, z) with extents (dx, dy=height, dz)
        cx = round(float(el.get('x', 0.0)) + 0.5 * float(el.get('dx', 0.3)), 4)
        cz_plan = round(float(el.get('z', 0.0)) + 0.5 * float(el.get('dz', 0.3)), 4)
        base_elev = round(float(el.get('y', 0.0)), 4)
        xdim = round(max(0.05, float(el.get('dx', 0.3))), 4)
        ydim_plan = round(max(0.05, float(el.get('dz', 0.3))), 4)
        extrude_h = round(max(0.05, float(el.get('dy', 3.0))), 4)

        pt_id = eid
        ax_id = eid + 1
        pl_id = eid + 2
        prof_id = eid + 3
        ext_id = eid + 4
        rep_id = eid + 5
        prod_id = eid + 6
        elem_id = eid + 7
        eid += 8

        raw_type = str(el.get('ifc_type') or el.get('type') or 'IfcBuildingElementProxy').upper()
        if raw_type not in ('IFCWALL', 'IFCCOLUMN', 'IFCBEAM', 'IFCSLAB', 'IFCFOOTING', 'IFCDOOR', 'IFCWINDOW', 'IFCSTAIR', 'IFCROOF'):
            raw_type = 'IFCBUILDINGELEMENTPROXY'
        mark = str(el.get('mark', f'EL-{idx+1}')).replace("'", '')
        mat = str(el.get('material', concrete_grade)).replace("'", '')

        lines.append(f"#{pt_id}=IFCCARTESIANPOINT(({cx},{cz_plan},{base_elev}));")
        lines.append(f"#{ax_id}=IFCAXIS2PLACEMENT3D(#{pt_id},#11,#12);")
        lines.append(f"#{pl_id}=IFCLOCALPLACEMENT(#18,#{ax_id});")
        lines.append(f"#{prof_id}=IFCRECTANGLEPROFILEDEF(.AREA.,'{mark}_Prof',$,{xdim},{ydim_plan});")
        lines.append(f"#{ext_id}=IFCEXTRUDEDAREASOLID(#{prof_id},#13,#11,{extrude_h});")
        lines.append(f"#{rep_id}=IFCSHAPEREPRESENTATION(#14,'Body','SweptSolid',(#{ext_id}));")
        lines.append(f"#{prod_id}=IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep_id}));")
        lines.append(f"#{elem_id}={raw_type}('0EL_{idx:05d}',#5,'{mark}','{mat}',$,#{pl_id},#{prod_id},'{mark}');")
        storey_elements[sid].append(f"#{elem_id}")

    if storey_ids:
        all_s = ','.join(f'#{s}' for s in storey_ids.values())
        lines.append(f"#{eid}=IFCRELAGGREGATES('0REL_BLDG_STOREY',#5,$,$,#19,({all_s}));")
        eid += 1
        for sid, el_refs in storey_elements.items():
            if el_refs:
                lines.append(f"#{eid}=IFCRELCONTAINEDINSPATIALSTRUCTURE('0REL_CONTAIN_{sid}',#5,$,$,({','.join(el_refs)}),#{sid});")
                eid += 1

    lines.extend(['ENDSEC;', 'END-ISO-10303-21;'])
    return '\n'.join(lines)


def compute_bim_revision_diff(rev_a: list, rev_b: list) -> dict:
    """Compare Rev A baseline elements against current Rev B elements by mark/dimensions."""
    map_a = {str(e.get('mark', f'A{i}')): e for i, e in enumerate(rev_a or [])}
    map_b = {str(e.get('mark', f'B{i}')): e for i, e in enumerate(rev_b or [])}

    added = []
    removed = []
    modified = []
    unchanged = 0

    for m, eb in map_b.items():
        eb_type = eb.get('ifc_type') or eb.get('type', '')
        if m not in map_a:
            added.append({'mark': m, 'type': eb_type, 'level': eb.get('level', ''), 'volume_m3': round(float(eb.get('volume_m3', 0)), 3)})
        else:
            ea = map_a[m]
            diffs = []
            for k in ('x', 'y', 'z', 'dx', 'dy', 'dz'):
                va = float(ea.get(k, 0))
                vb = float(eb.get(k, 0))
                if abs(va - vb) > 1e-3:
                    diffs.append(f"{k}: {va:.2f}→{vb:.2f}m")
            if diffs:
                modified.append({
                    'mark': m,
                    'type': eb_type,
                    'level': eb.get('level', ''),
                    'changes': ', '.join(diffs),
                    'delta_vol_m3': round(float(eb.get('volume_m3', 0)) - float(ea.get('volume_m3', 0)), 3),
                })
            else:
                unchanged += 1

    for m, ea in map_a.items():
        if m not in map_b:
            removed.append({'mark': m, 'type': ea.get('ifc_type') or ea.get('type', ''), 'level': ea.get('level', ''), 'volume_m3': round(float(ea.get('volume_m3', 0)), 3)})

    vol_a = sum(float(e.get('volume_m3', 0)) for e in (rev_a or []))
    vol_b = sum(float(e.get('volume_m3', 0)) for e in (rev_b or []))
    return {
        'rev_a_count': len(map_a),
        'rev_b_count': len(map_b),
        'added_count': len(added),
        'removed_count': len(removed),
        'modified_count': len(modified),
        'unchanged_count': unchanged,
        'delta_volume_m3': round(vol_b - vol_a, 3),
        'added': added[:40],
        'removed': removed[:40],
        'modified': modified[:40],
    }


def compute_bim_5d_ledger(elements: list, rates: dict = None) -> dict:
    """Compute itemized 5D BIM cost ledger across IFC classes & levels using current project rates."""
    r = rates or {}
    conc_rate = float(r.get('concrete_rcc_m25', 6200) or 6200)
    form_rate = float(r.get('formwork_ms', 650) or 650)
    steel_rate = float(r.get('steel', 82) or 82)
    wall_rate_sqm = 1450.0

    by_class = {}
    by_level = {}
    total_cost = 0.0

    for e in elements or []:
        t = str(e.get('ifc_type') or e.get('type') or 'IfcBuildingElementProxy')
        lvl = str(e.get('level', 'Level 1'))
        vol = float(e.get('volume_m3', float(e.get('dx', 0)) * float(e.get('dy', 0)) * float(e.get('dz', 0))))
        cost = 0.0
        if t in ('IfcFooting', 'IfcColumn', 'IfcBeam', 'IfcSlab', 'IfcStair'):
            steel_kg = vol * {'IfcFooting': 65, 'IfcColumn': 135, 'IfcBeam': 115, 'IfcSlab': 75, 'IfcStair': 90}.get(t, 85)
            form_m2 = vol * {'IfcFooting': 2.2, 'IfcColumn': 10.5, 'IfcBeam': 7.5, 'IfcSlab': 6.5, 'IfcStair': 5.0}.get(t, 5.0)
            cost = vol * conc_rate + steel_kg * steel_rate + form_m2 * form_rate
        elif t in ('IfcWall', 'IfcWallStandardCase'):
            area = max(float(e.get('dx', 0)), float(e.get('dz', 0))) * float(e.get('dy', 0))
            cost = area * wall_rate_sqm
        elif t == 'IfcDoor':
            cost = float(r.get('door_flush', 9500) or 9500)
        elif t == 'IfcWindow':
            cost = float(r.get('window_upvc', 5500) or 5500)
        else:
            cost = vol * 3500.0

        total_cost += cost
        c_row = by_class.setdefault(t, {'ifc_class': t, 'count': 0, 'volume_m3': 0.0, 'cost_inr': 0.0})
        c_row['count'] += 1
        c_row['volume_m3'] = round(c_row['volume_m3'] + vol, 2)
        c_row['cost_inr'] = round(c_row['cost_inr'] + cost, 2)

        l_row = by_level.setdefault(lvl, {'level': lvl, 'count': 0, 'volume_m3': 0.0, 'cost_inr': 0.0})
        l_row['count'] += 1
        l_row['volume_m3'] = round(l_row['volume_m3'] + vol, 2)
        l_row['cost_inr'] = round(l_row['cost_inr'] + cost, 2)

    return {
        'total_cost_inr': round(total_cost, 2),
        'by_class': sorted(by_class.values(), key=lambda x: x['cost_inr'], reverse=True),
        'by_level': list(by_level.values()),
    }
