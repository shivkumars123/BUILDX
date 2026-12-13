"""Integration tests for all ConstructAI Pro web pages, APIs, rates, and AI status."""
from app.utils.rate_utils import CUSTOM_RATES_FILE
import os
from wsgi import app


def test_all_ui_and_static_routes():
    client = app.test_client()
    for path in (
        '/', '/health', '/quick-estimate', '/house-cost-calculator',
        '/ml-metrics', '/rates-manager', '/budget-dashboard', '/budget-optimizer',
        '/api/benchmarks', '/api/ai/status',
        '/static/css/workbench.css', '/static/bridge.svg',
        '/static/estimate.svg', '/static/plan.svg', '/static/building.svg',
        '/static/css/suite.css', '/static/js/suite-core.js',
        '/static/js/drawing-cad.js', '/static/js/modeling-3d.js',
        '/static/js/planning-cpm.js', '/static/js/structural-fea.js',
        '/static/js/site-ops.js', '/static/js/surveying.js',
        '/static/js/specialized-indian.js',
        '/static/js/about-feedback.js',
        '/static/js/firebase-cloud.js',
        '/static/js/ai-assistant.js',
        '/about', '/feedback', '/api/firebase/config',
        '/api/site/checklists', '/api/indian/catalog',
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"


def test_ai_status_never_leaks_raw_keys():
    client = app.test_client()
    resp = client.get('/api/ai/status')
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    for k in ('GEMINI_API_KEY_1', 'GEMINI_API_KEY_2', 'GEMINI_API_KEY_3', 'GEMINI_API_KEY_4', 'GEMINI_API_KEY_5'):
        raw = os.environ.get(k, '').strip()
        if len(raw) >= 8:
            assert raw[:10] not in body
    data = resp.get_json()
    assert data['status'] == 'success'
    assert data['ai']['configured_keys'] >= 0
    for slot in data['ai'].get('slots', []):
        assert '••••' in slot['masked'] or slot['masked'] == 'Unset'


def test_rates_persistence_and_reset():
    client = app.test_client()
    had_custom = os.path.exists(CUSTOM_RATES_FILE)
    try:
        r = client.post('/api/rates', json={'cement': 455})
        assert r.status_code == 200 and 'cement' in r.get_json()['updated']
        r2 = client.get('/api/rates')
        assert r2.get_json()['rates']['cement'] == 455.0
    finally:
        if not had_custom:
            client.post('/api/rates/reset')


def test_api_404_returns_json_not_html():
    client = app.test_client()
    resp = client.post('/api/nonexistent-endpoint')
    assert resp.status_code == 404
    assert resp.is_json
    assert resp.get_json()['status'] == 'error'


def test_dxf_import_api_endpoint():
    import io
    from civil_suite.dxf_generator import generate_dxf_bytes
    client = app.test_client()
    dxf_bytes = generate_dxf_bytes([
        {'type': 'wall', 'layer': 'A-WALL', 'x1': 0, 'y1': 0, 'x2': 8, 'y2': 0},
        {'type': 'circle', 'layer': '0', 'x': 4, 'y': 3, 'r': 1.2},
    ])
    resp = client.post('/api/drawing/import-dxf', data={
        'file': (io.BytesIO(dxf_bytes), 'sample.dxf')
    }, content_type='multipart/form-data')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['status'] == 'success' and data['count'] >= 2

    bad = client.post('/api/drawing/import-dxf', data={
        'file': (io.BytesIO(b'bad'), 'sample.txt')
    }, content_type='multipart/form-data')
    assert bad.status_code == 400


def test_ai_cad_patch_ops_preserves_imported_dxf():
    from civil_suite.ai_engine import _sanitize_cad_entities, _apply_cad_ops

    imported = [
        {'type': 'polyline', 'layer': 'A-WALL', 'closed': True, 'points': [{'x': 0, 'y': 0}, {'x': 10, 'y': 0}, {'x': 10, 'y': 8}, {'x': 0, 'y': 8}]},
        {'type': 'circle', 'layer': '0', 'x': 5, 'y': 4, 'r': 1.0},
        {'type': 'arc', 'layer': 'A-DOOR', 'x': 2, 'y': 0, 'r': 0.9, 'a1': 0, 'a2': 90},
        {'type': 'room', 'layer': 'A-WALL', 'x': 0, 'y': 0, 'w': 4, 'h': 3, 'label': 'Kitchen'},
        {'type': 'dim', 'layer': 'A-ANNO-DIMS', 'x1': 0, 'y1': -0.5, 'x2': 10, 'y2': -0.5},
    ]
    sanitized = _sanitize_cad_entities(imported)
    assert len(sanitized) == 5
    assert isinstance(sanitized[0]['points'][0], dict) and 'x' in sanitized[0]['points'][0]

    edited = _apply_cad_ops(sanitized, {
        'ops': [
            {'op': 'update', 'idx': 3, 'patch': {'w': 5.0, 'label': 'Modular Kitchen'}},
            {'op': 'delete', 'indices': [4]},
            {'op': 'add', 'entity': {'type': 'room', 'layer': 'A-WALL', 'x': 10, 'y': 0, 'w': 3, 'h': 4, 'label': 'Balcony'}},
            {'op': 'translate_all', 'dx': 1.0, 'dy': 2.0},
        ]
    })
    assert len(edited) == 5
    # Polyline, circle, arc survived and translated by (+1, +2)
    assert edited[0]['type'] == 'polyline'
    assert edited[0]['points'][0] == {'x': 1.0, 'y': 2.0}
    assert edited[1]['type'] == 'circle' and edited[1]['x'] == 6.0 and edited[1]['y'] == 6.0
    assert edited[2]['type'] == 'arc' and edited[2]['a2'] == 90.0
    assert edited[3]['label'] == 'Modular Kitchen' and edited[3]['w'] == 5.0
    assert edited[4]['label'] == 'Balcony' and edited[4]['x'] == 11.0


def test_ai_generate_cad_edit_route(monkeypatch):
    import json
    import civil_suite.ai_engine as ai_mod

    monkeypatch.setattr(ai_mod, '_call_gemini', lambda *args, **kwargs: {
        'text': json.dumps({
            'project_name': 'Edited_DXF_Plan',
            'summary': 'Added utility room and resized circle',
            'ops': [
                {'op': 'update', 'idx': 1, 'patch': {'r': 1.5}},
                {'op': 'add', 'entity': {'type': 'room', 'layer': 'A-WALL', 'x': 8, 'y': 0, 'w': 2.5, 'h': 3, 'label': 'Utility'}},
            ],
        }),
        'model': 'gemini-2.5-flash',
        'key_slot': 1,
        'pool_size': 5,
    })

    client = app.test_client()
    empty = client.post('/api/ai/generate-cad', json={'description': ''})
    assert empty.status_code == 400

    res = client.post('/api/ai/generate-cad', json={
        'description': 'Resize circle to radius 1.5m and add a 2.5x3m Utility room at x=8',
        'mode': 'edit',
        'project_name': 'Imported_DXF',
        'existing_entities': [
            {'type': 'polyline', 'layer': 'WALLS', 'closed': False, 'points': [{'x': 0, 'y': 0}, {'x': 8, 'y': 0}]},
            {'type': 'circle', 'layer': '0', 'x': 3, 'y': 3, 'r': 0.8},
        ],
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'success'
    assert data['plan']['edited'] is True
    assert len(data['plan']['entities']) == 3
    assert data['plan']['entities'][0]['type'] == 'polyline'
    assert data['plan']['entities'][1]['r'] == 1.5
    assert data['plan']['entities'][2]['label'] == 'Utility'


def test_modeling_bim_bbs_clash_and_sync_routes():
    client = app.test_client()
    r1 = client.post('/api/modeling/analyze', json={
        'length_m': 15, 'width_m': 12, 'floors': 3, 'mep_clash_demo': True,
    })
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1['status'] == 'success'
    assert d1['bbs']['total_steel_kg'] > 0
    assert len(d1['bim']['elements']) > 10
    assert d1['clashes']['critical_count'] >= 3

    r2 = client.post('/api/modeling/sync-cad', json={
        'entities': [{'type': 'room', 'x': 0, 'y': 0, 'w': 12.0, 'h': 9.0, 'label': 'Hall'}]
    })
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2['inferred']['length_m'] == 12.0 and d2['inferred']['width_m'] == 9.0

    r3 = client.post('/api/modeling/export-ifc', json={'length_m': 12, 'width_m': 9, 'floors': 2})
    assert r3.status_code == 200
    ifc = r3.get_json()
    assert ifc['schema'] == 'IFC4_ADD2'
    assert len(ifc['IfcBuildingStorey']) == 3
    assert len(ifc['IfcElements']) > 5
    assert 'BarBendingSchedule' in ifc


def test_structural_3d_steel_and_pdf_routes():
    client = app.test_client()
    r1 = client.get('/api/structural/steel-sections')
    assert r1.status_code == 200
    assert 'ISMB-300' in r1.get_json()['profiles']

    r2 = client.post('/api/structural/frame-3d', json={'bays_x': 1, 'bays_z': 1, 'floors': 2})
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2['status'] == 'success' and d2['fea3d']['summary']['total_dofs'] == 72

    r3 = client.post('/api/structural/export-pdf', json={
        'title': 'Unit Test Report',
        'mode': '3D Frame FEA',
        **d2['fea3d'],
    })
    assert r3.status_code == 200
    assert r3.data.startswith(b'%PDF-')


def test_dxf_units_and_text_height_roundtrip():
    import io
    import ezdxf
    from civil_suite.dxf_generator import generate_dxf_bytes, parse_dxf_to_cad_entities

    # Export in millimeters ($INSUNITS=4): 10m wall -> 10000mm, 0.25m text -> 250mm
    dxf_mm = generate_dxf_bytes([
        {'type': 'wall', 'layer': 'A-WALL', 'x1': 0, 'y1': 0, 'x2': 10.0, 'y2': 0},
        {'type': 'text', 'layer': 'A-TEXT', 'x': 5.0, 'y': 2.0, 'height': 0.25, 'text': 'Hall 10m'},
    ], unit='mm')
    doc = ezdxf.read(io.StringIO(dxf_mm.decode('utf-8')))
    assert int(doc.header.get('$INSUNITS', 0)) == 4

    parsed = parse_dxf_to_cad_entities(dxf_mm)
    assert parsed['detected_unit'] == 'mm'
    assert abs(parsed['scale_m_per_unit'] - 0.001) < 1e-6
    walls = [e for e in parsed['entities'] if e['type'] == 'wall']
    texts = [e for e in parsed['entities'] if e['type'] == 'text']
    assert len(walls) == 1 and abs((walls[0]['x2'] - walls[0]['x1']) - 10.0) < 0.01
    assert len(texts) == 1 and abs(texts[0]['height'] - 0.25) < 0.01

    # Explicit source unit override ('ft') via /api/drawing/import-dxf
    doc_unitless = ezdxf.new('R2010')
    doc_unitless.header['$INSUNITS'] = 0
    msp = doc_unitless.modelspace()
    msp.add_line((0, 0), (40, 0), dxfattribs={'layer': 'WALLS'})
    msp.add_text('Bedroom', dxfattribs={'height': 0.8, 'layer': 'LABELS'}).set_placement((10, 10))
    buf = io.StringIO()
    doc_unitless.write(buf)

    client = app.test_client()
    r = client.post('/api/drawing/import-dxf', data={
        'file': (io.BytesIO(buf.getvalue().encode('utf-8')), 'plan_ft.dxf'),
        'unit': 'ft',
    }, content_type='multipart/form-data')
    assert r.status_code == 200
    imp = r.get_json()
    assert imp['detected_unit'] == 'ft'
    assert abs(imp['scale_m_per_unit'] - 0.3048) < 1e-5
    w_ft = [e for e in imp['entities'] if e['type'] in ('wall', 'line')][0]
    assert abs((w_ft['x2'] - w_ft['x1']) - 40 * 0.3048) < 0.05
    t_ft = [e for e in imp['entities'] if e['type'] == 'text'][0]
    assert abs(t_ft['height'] - 0.8 * 0.3048) < 0.02


def test_ai_bim_spec_form_and_3d_build_routes(monkeypatch):
    import json
    import civil_suite.ai_engine as ai_mod

    responses = iter([
        json.dumps({
            'summary': '2-storey house extruded from 2D CAD with 230mm walls & 1m parapet',
            'params': {
                'floors': 2, 'floor_height_m': 3.2, 'wall_thickness_m': 0.23,
                'int_wall_thickness_m': 0.115, 'slab_thickness_m': 0.15,
                'plinth_height_m': 0.45, 'parapet_height_m': 1.0,
                'door_height_m': 2.1, 'window_sill_m': 0.9, 'window_height_m': 1.2,
                'roof_type': 'flat', 'concrete_grade': 'M25', 'steel_grade': 'Fe500D',
                'sbc_kpa': 180, 'use_2d_drawing': True,
            },
            'essential_notes': [{'field': 'Wall Width', 'advice': 'Confirm 230mm outer thickness'}],
        }),
        json.dumps({
            'summary': 'Added entrance porch canopy',
            'ops': [{
                'op': 'add',
                'element': {
                    'mark': 'PORCH-1', 'ifc_type': 'IfcSlab', 'level': 'Level 1',
                    'level_idx': 1, 'x': -1.5, 'y': 2.9, 'z': 5.0, 'dx': 3.0, 'dy': 0.18, 'dz': 2.0,
                },
            }],
        }),
    ])
    monkeypatch.setattr(ai_mod, '_call_gemini', lambda *a, **kw: {
        'text': next(responses), 'model': 'gemini-2.5-flash', 'key_slot': 1, 'pool_size': 5,
    })

    client = app.test_client()
    r1 = client.post('/api/ai/bim-spec-form', json={
        'description': 'Convert 2D house plan to 2 storey with 1m parapet and front porch canopy',
        'has_2d': True,
        'current_params': {'length_m': 10, 'width_m': 8},
    })
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1['spec']['params']['parapet_height_m'] == 1.0
    assert d1['spec']['params']['wall_thickness_m'] == 0.23

    r2 = client.post('/api/ai/bim-build', json={
        **d1['spec']['params'],
        'length_m': 10, 'width_m': 8,
        'prompt': 'Add front entrance porch canopy',
    })
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2['status'] == 'success'
    assert any(el['mark'] == 'PORCH-1' for el in d2['bim']['elements'])
    assert any(el['mark'] == 'ROOF-PARAPET-N' for el in d2['bim']['elements'])

    # Whole-sheet sync + AI spec with cad_summary (Elevation + Grid + Built-up separation)
    r_sync = client.post('/api/modeling/sync-cad', json={
        'entities': [
            {'type': 'text', 'x': 2.0, 'y': 5.0, 'text': 'GROUND FLOOR PLAN'},
            {'type': 'line', 'layer': 'A-WALL', 'x1': 0, 'y1': 0, 'x2': 8, 'y2': 0},
            {'type': 'line', 'layer': 'A-WALL', 'x1': 8, 'y1': 0, 'x2': 8, 'y2': 4},
            {'type': 'line', 'layer': 'A-WALL', 'x1': 8, 'y1': 4, 'x2': 0, 'y2': 4},
            {'type': 'line', 'layer': 'A-WALL', 'x1': 0, 'y1': 4, 'x2': 0, 'y2': 0},
            {'type': 'line', 'layer': 'S-GRID', 'x1': 0, 'y1': -1, 'x2': 0, 'y2': 5},
            {'type': 'line', 'layer': 'S-GRID', 'x1': 8, 'y1': -1, 'x2': 8, 'y2': 5},
            {'type': 'text', 'x': 2.0, 'y': 18.0, 'text': 'FRONT ELEVATION'},
            {'type': 'line', 'layer': 'A-ELEV', 'x1': 0, 'y1': 14, 'x2': 8, 'y2': 14},
            {'type': 'line', 'layer': 'A-ELEV', 'x1': 0, 'y1': 17, 'x2': 8, 'y2': 17},
            {'type': 'text', 'x': 8.2, 'y': 17, 'text': 'PLINTH +0.60'},
        ],
    })
    assert r_sync.status_code == 200
    inferred = r_sync.get_json()['inferred']
    assert abs(inferred['builtup_area_m2'] - 32.0) < 0.2
    assert any(v['role'] == 'elevation' for v in inferred['detected_views'])

    monkeypatch.setattr(ai_mod, '_call_gemini', lambda *a, **kw: {
        'text': json.dumps({
            'summary': 'Separated Ground Floor Plan & Front Elevation',
            'params': {'floors': 1, 'floor_height_m': 3.3, 'level_heights_m': [3.3], 'use_2d_drawing': True},
            'essential_notes': [{'field': 'Elevation', 'advice': 'Plinth 0.60m parsed'}],
        }),
        'model': 'gemini-2.5-flash', 'key_slot': 1, 'pool_size': 5,
    })
    r_spec = client.post('/api/ai/bim-spec-form', json={
        'description': 'Understand full sheet and extrude',
        'has_2d': True,
        'cad_summary': inferred,
    })
    assert r_spec.status_code == 200
    assert r_spec.get_json()['spec']['params']['level_heights_m'] == [3.3]


def test_cad_drawing_pdf_export_route():
    client = app.test_client()
    r = client.post('/api/drawing/export-pdf', json={
        'project_name': 'Plot_Blueprint_A3',
        'unit': 'ft',
        'paper_size': 'A3',
        'entities': [
            {'type': 'room', 'layer': 'A-WALL', 'x': 0, 'y': 0, 'w': 5, 'h': 4, 'label': 'Living'},
            {'type': 'wall', 'layer': 'A-WALL', 'x1': 0, 'y1': 0, 'x2': 5, 'y2': 0, 'thickness': 0.23},
            {'type': 'polyline', 'layer': 'A-WALL', 'closed': True, 'points': [{'x': 5, 'y': 0}, {'x': 8, 'y': 0}, {'x': 8, 'y': 4}]},
            {'type': 'circle', 'layer': '0', 'x': 2.5, 'y': 2, 'r': 0.6},
            {'type': 'arc', 'layer': 'A-DOOR', 'x': 1, 'y': 0, 'r': 0.9, 'a1': 0, 'a2': 90},
            {'type': 'column', 'layer': 'S-COL', 'x': 0, 'y': 0, 'size': 0.3},
            {'type': 'door', 'layer': 'A-DOOR', 'x': 2, 'y': 0, 'width': 0.9, 'angle': 0},
            {'type': 'window', 'layer': 'A-WIND', 'x': 0, 'y': 2, 'width': 1.2, 'angle': 1.57},
            {'type': 'dim', 'layer': 'A-ANNO-DIMS', 'x1': 0, 'y1': -0.5, 'x2': 5, 'y2': -0.5},
            {'type': 'text', 'layer': 'A-TEXT', 'x': 1, 'y': 2, 'height': 0.25, 'text': 'GF Plan'},
        ],
    })
    assert r.status_code == 200
    assert r.mimetype == 'application/pdf'
    assert r.data.startswith(b'%PDF-')


def test_planning_schedule_pdf_and_evm_routes():
    client = app.test_client()
    payload = {
        'project_name': 'Phase3D_Tower',
        'start_date': '2026-02-01',
        'work_days_per_week': 6,
        'status_day': 15,
        'max_workers': 15,
        'level_resources': True,
        'tasks': [
            {'id': '1', 'name': 'Substructure', 'line_group': 'Base', 'duration_days': 12, 'predecessors': [], 'crew_size': 10, 'cost': 200000, 'actual_cost': 210000, 'progress': 100},
            {'id': '2', 'name': 'Columns L1', 'line_group': 'Floor 1', 'duration_days': 14, 'predecessors': ['1SS+5'], 'crew_size': 10, 'cost': 300000, 'actual_cost': 150000, 'progress': 50},
        ],
    }
    r1 = client.post('/api/planning/cpm', json=payload)
    assert r1.status_code == 200
    sch = r1.get_json()['schedule']
    assert 'evm' in sch and 'pert' in sch and 'resources' in sch
    assert sch['resources']['peak_workers'] <= 15

    r2 = client.post('/api/planning/export-xml', json=payload)
    assert r2.status_code == 200
    assert b'<LinkLag>' in r2.data

    r3 = client.post('/api/planning/export-pdf', json=payload)
    assert r3.status_code == 200
    assert r3.mimetype == 'application/pdf'
    assert r3.data.startswith(b'%PDF-')


def test_buildx_about_feedback_and_firebase_config():
    client = app.test_client()
    for url in ('/about', '/feedback'):
        resp = client.get(url)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'BUILDX' in html
        assert 'id="panel-about"' in html
        assert 'data-initial-tab="about"' in html
        assert 'buildx-32ba8' in html
        assert 'data-fb-google' in html
        assert 'data-fb-apple' in html
        assert 'data-fb-email-form' in html
        assert 'data-fb-phone-form' not in html
        assert 'data-fb-otp-form' not in html
        assert 'viewport-fit=cover' in html
        assert 'class="mobile-dock"' in html
        assert 'id="dock-all" aria-controls="jk-sidebar"' in html
        assert 'id="cloud-history-dialog"' in html
        assert 'id="open-cloud-history-btn"' in html
        assert 'id="ai-session-select"' in html
        assert 'id="layout-mode-btn"' in html
        assert 'id="scroll-float-nav"' in html
        assert 'id="scroll-dept-pill"' in html

    cfg_resp = client.get('/api/firebase/config')
    assert cfg_resp.status_code == 200
    cfg = cfg_resp.get_json()['firebaseConfig']
    assert cfg['projectId'] == 'buildx-32ba8'
    assert cfg['authDomain'] == 'buildx-32ba8.firebaseapp.com'
    assert cfg['apiKey']
    assert cfg['appId']

    fb_js_resp = client.get('/static/js/about-feedback.js')
    assert fb_js_resp.status_code == 200
    fb_js = fb_js_resp.get_data(as_text=True)
    assert 'GoogleAuthProvider' in fb_js
    assert "OAuthProvider('apple.com')" in fb_js
    assert 'signInWithEmailAndPassword' in fb_js
    assert 'RecaptchaVerifier' not in fb_js
    assert 'signInWithPhoneNumber' not in fb_js


def test_jellykit_shell_directory_and_cmd_palette():
    client = app.test_client()
    resp = client.get('/')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for token in (
        'id="jk-sidebar"',
        'id="jk-home-hub"',
        'id="jk-universal-drop"',
        'id="jk-catalog-grid"',
        'data-launch="est-dxf"',
        'data-launch="cad-draft"',
        'data-launch="bim-orbit"',
        'data-launch="str-fea2d"',
        'data-view="grid"',
        'data-view="list"',
        'popovertarget="projects"',
        'id="cmd-palette-dialog"',
        'id="open-cmd-palette-btn"',
        'jellykit-shell.js'
    ):
        assert token in html

    js_resp = client.get('/static/js/jellykit-shell.js')
    assert js_resp.status_code == 200
    assert 'BUILDX_CATALOG' in js_resp.get_data(as_text=True)


def test_dxf_to_estimation_routes_crlf_and_edge_cases():
    import io
    import ezdxf

    doc = ezdxf.new('R2010')
    doc.header['$INSUNITS'] = 6
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (12, 0), (12, 9), (0, 9)], close=True, dxfattribs={'layer': 'A-WALL'})
    buf = io.StringIO()
    doc.write(buf)
    crlf_dxf = buf.getvalue().replace('\n', '\r\n').encode('utf-8')

    client = app.test_client()

    # 1. /view-dxf handles Windows CRLF DXF cleanly (200 HTML viewer, never 502/500)
    r_view = client.post('/view-dxf', data={
        'file': (io.BytesIO(crlf_dxf), 'villa_plan.dxf'),
        'project_name': 'CRLF Test Plan',
        'floor_count': '',
    }, content_type='multipart/form-data')
    assert r_view.status_code == 200
    assert b'DXF Viewer' in r_view.data

    # 2. /predict handles blank floor_count & produces full BOQ report cleanly
    r_pred = client.post('/predict', data={
        'file': (io.BytesIO(crlf_dxf), 'villa_plan.dxf'),
        'project_name': 'Direct Estimate Test',
        'floor_count': '',
        'region': 'bangalore',
        'spec': 'standard',
    }, content_type='multipart/form-data')
    assert r_pred.status_code == 200
    assert b'Estimation Result' in r_pred.data
    assert b'Estimation Error' not in r_pred.data

    # 3. /view-dxf fallback when DXF has no LINES/LWPOLYLINES does NOT emit 307 redirect
    empty_doc = ezdxf.new('R2010')
    empty_doc.modelspace().add_circle((5, 5), 2.5, dxfattribs={'layer': 'A-COLS'})
    ebuf = io.StringIO()
    empty_doc.write(ebuf)
    r_empty = client.post('/view-dxf', data={
        'file': (io.BytesIO(ebuf.getvalue().encode('utf-8')), 'circles_only.dxf'),
        'project_name': 'Fallback Test',
    }, content_type='multipart/form-data')
    assert r_empty.status_code == 200
    assert b'Estimation Result' in r_empty.data


def test_phase6_grounded_ai_across_all_modules(monkeypatch):
    import civil_suite.ai_engine as ai_eng

    client = app.test_client()

    # Check UI hooks for Phase 4 & 5 AI integration and All-Studios context selector
    home_html = client.get('/').get_data(as_text=True)
    for hook in (
        'id="site-ai-review-btn"',
        'id="site-ai-draft-btn"',
        'id="surv-ai-review-btn"',
        'id="spec-ai-review-btn"',
        'id="ind-ai-review-btn"',
        'value="all"',
        'value="site"',
        'value="survey"',
        'value="specialized"',
        'value="indian"',
    ):
        assert hook in home_html

    # Deterministic check: simulate external LLM unavailability to verify grounded checks & fallback
    def _offline_gemini(*args, **kwargs):
        raise RuntimeError('Simulated offline quota cooldown')

    monkeypatch.setattr(ai_eng, '_call_gemini', _offline_gemini)

    samples = {
        'site': {'recordsCount': 5, 'openIssues': 2, 'pourCount': 1, 'latestCrew': 18, 'records': [{'record_type': 'hira', 'data': {'risk_score': 16}}]},
        'survey': {'traverse': {'linear_misclosure_m': 0.012, 'relative_precision_str': '1 : 12500'}, 'levelling': {'arithmetic_check_ok': True}, 'earthwork': {'cut_volume_m3': 340, 'fill_volume_m3': 210}},
        'specialized': {'geotech': {'q_net_safe_kpa': 195.4, 'estimated_settlement_mm': 12.1}, 'hydraulics': {'velocity_m_s': 1.45}},
        'indian': {'dsr_comparison': {'cpwd_total_inr': 1200000, 'state_total_inr': 1296000}, 'tender_evaluation': {'rera_escrow': {'compliant': True, 'eligible_balance_to_withdraw_inr': 4500000}}},
    }
    for mod, payload in samples.items():
        r = client.post('/api/ai/analyze-context', json={'module': mod, 'data': payload})
        assert r.status_code == 200
        d = r.get_json()
        assert d['status'] == 'success'
        assert d['model'] == 'grounded-deterministic'
        assert len(d['grounded_checks']) >= 1

    # Draft endpoint validation & generation
    r_bad = client.post('/api/ai/site-draft', json={'draft_type': 'unknown'})
    assert r_bad.status_code == 400

    for dtype in ('dpr', 'rfi', 'ncr', 'hira', 'recovery'):
        r_draft = client.post('/api/ai/site-draft', json={
            'draft_type': dtype,
            'context': samples['site'],
            'notes': f'Phase 6 draft test {dtype}',
        })
        assert r_draft.status_code == 200
        dj = r_draft.get_json()
        assert dj['status'] == 'success'
        assert dj['draft_type'] == dtype
        assert len(dj['grounded_checks']) >= 1
