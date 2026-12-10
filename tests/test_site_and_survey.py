"""Unit, engineering validation & API tests for Site Management (Dept F) and Surveying (Dept G)."""
import io
import math
import ezdxf
from wsgi import app
from civil_suite.site_ops import (
    evaluate_concrete_pour,
    evaluate_dpr,
    evaluate_hira,
    generate_site_ops_pdf_bytes,
)
from civil_suite.surveying_engine import (
    compute_cogo_inverse,
    compute_contours_and_earthwork,
    compute_levelling,
    compute_polar_radiation,
    compute_polygon_area,
    compute_traverse,
    generate_survey_dxf_bytes,
    generate_survey_pdf_bytes,
    parse_survey_file,
)


def test_cogo_inverse_polar_and_shoelace_area():
    inv = compute_cogo_inverse(1000.0, 1000.0, 1030.0, 1040.0, rl1=100.0, rl2=103.0)
    assert abs(inv['horizontal_dist_m'] - 50.0) < 1e-4
    assert abs(inv['wcb_deg'] - math.degrees(math.atan2(30.0, 40.0))) < 1e-4
    assert abs(inv['slope_dist_m'] - math.hypot(50.0, 3.0)) < 1e-4

    pol = compute_polar_radiation(
        station_e=1000.0, station_n=1000.0, station_rl=100.0,
        slope_dist=100.0, bearing_deg='045°00\'00"', vert_angle_deg=0.0,
        hi=1.5, ht=1.5,
    )
    expected_d = 100.0 * math.sin(math.radians(45.0))
    assert abs(pol['easting'] - (1000.0 + expected_d)) < 1e-3
    assert abs(pol['northing'] - (1000.0 + expected_d)) < 1e-3
    assert abs(pol['rl'] - 100.0) < 1e-3

    area = compute_polygon_area([(0, 0), (40, 0), (40, 25), (0, 25), (0, 0)])
    assert abs(area['area_sqm'] - 1000.0) < 1e-3
    assert abs(area['perimeter_m'] - 130.0) < 1e-3


def test_traverse_bowditch_and_transit_closure():
    # Rectangular loop with intentional East/North misclosure
    legs = [
        {'from_pt': 'A', 'to_pt': 'B', 'distance_m': 100.0, 'bearing': "000°00'00\""},
        {'from_pt': 'B', 'to_pt': 'C', 'distance_m': 80.5, 'bearing': "090°00'00\""},
        {'from_pt': 'C', 'to_pt': 'D', 'distance_m': 100.3, 'bearing': "180°00'00\""},
        {'from_pt': 'D', 'to_pt': 'A', 'distance_m': 80.0, 'bearing': "270°00'00\""},
    ]
    bow = compute_traverse(legs, start_e=1000.0, start_n=1000.0, method='bowditch', closed_loop=True)
    assert abs(bow['misclosure_e_m'] - 0.5) < 1e-3
    assert abs(bow['misclosure_n_m'] - (-0.3)) < 1e-3
    assert abs(bow['linear_misclosure_m'] - math.hypot(0.5, -0.3)) < 1e-3
    assert bow['post_adjust_closure_m'] < 1e-5

    tr = compute_traverse(legs, start_e=1000.0, start_n=1000.0, method='transit', closed_loop=True)
    assert tr['post_adjust_closure_m'] < 1e-5
    # Transit rule preserves 0 correction when dE==0 or dN==0
    assert tr['legs'][0]['corr_e'] == 0.0
    assert tr['legs'][1]['corr_n'] == 0.0


def test_levelling_hi_and_rise_fall_arithmetic_checks():
    rows = [
        {'station': 'BM-1', 'chainage_m': 0, 'bs': 1.500, 'is_reading': None, 'fs': None},
        {'station': 'Ch20', 'chainage_m': 20, 'bs': None, 'is_reading': 1.200, 'fs': None},
        {'station': 'TP-1', 'chainage_m': 40, 'bs': 2.100, 'is_reading': None, 'fs': 1.800},
        {'station': 'BM-2', 'chainage_m': 60, 'bs': None, 'is_reading': None, 'fs': 1.400},
    ]
    res = compute_levelling(rows, benchmark_rl=100.000, method='hi')
    assert res['arithmetic_check_passed'] is True
    assert abs(res['sum_bs'] - 3.600) < 1e-4
    assert abs(res['sum_fs'] - 3.200) < 1e-4
    # 100.0 + 1.5 - 1.8 = 99.7 at TP1; + 2.1 - 1.4 = 100.4 at BM2
    assert abs(res['last_rl'] - 100.400) < 1e-4
    assert abs(res['sum_bs_minus_fs'] - res['last_minus_first_rl']) < 1e-4
    assert abs(res['sum_rise_minus_fall'] - res['last_minus_first_rl']) < 1e-4

    # Closing adjustment check
    adj = compute_levelling(rows, benchmark_rl=100.000, closing_bm=100.380, route_km=1.0)
    assert abs(adj['misclosure_mm'] - 20.0) < 1e-2
    assert abs(adj['rows'][-1]['adj_rl'] - 100.380) < 1e-4


def test_contours_and_exact_earthwork_volumes():
    # Analytical 1: Flat 10m x 10m block at RL 100.0m, cut to Design RL 98.0m => 200.0 m3 exact
    flat_pts = [
        {'id': 'P1', 'e': 0.0, 'n': 0.0, 'z': 100.0},
        {'id': 'P2', 'e': 10.0, 'n': 0.0, 'z': 100.0},
        {'id': 'P3', 'e': 10.0, 'n': 10.0, 'z': 100.0},
        {'id': 'P4', 'e': 0.0, 'n': 10.0, 'z': 100.0},
    ]
    ew_flat = compute_contours_and_earthwork(flat_pts, design_rl=98.0, grid_n=12, swell_factor=1.2, shrinkage_factor=0.9)
    assert abs(ew_flat['earthwork']['cut_bank_m3'] - 200.0) < 1e-3
    assert ew_flat['earthwork']['fill_compacted_m3'] == 0.0

    # Analytical 2: Linear ramp from z=98 (x=0) to z=102 (x=20) on 20m x 10m = 200 m2 with Design RL 100
    ramp_pts = []
    for x in (0.0, 5.0, 10.0, 15.0, 20.0):
        for y in (0.0, 5.0, 10.0):
            ramp_pts.append({'id': f'{x}_{y}', 'e': x, 'n': y, 'z': 98.0 + 0.2 * x})
    ew_ramp = compute_contours_and_earthwork(ramp_pts, contour_interval=0.5, design_rl=100.0, grid_n=25)
    # Exact analytical Cut = 100 m3, Fill = 100 m3 (minor IDW edge curvature allowed < 3 m3)
    assert abs(ew_ramp['earthwork']['cut_bank_m3'] - 100.0) < 3.5
    assert abs(ew_ramp['earthwork']['fill_compacted_m3'] - 100.0) < 3.5
    assert len(ew_ramp['contours']) >= 4


def test_survey_importers_and_dxf_pdf_exports():
    csv_raw = b"Pt,Easting,Northing,RL,Code\nS1,1000,1000,100.5,BM\nS2,1020,1000,101.2,PEG\nS3,1020,1020,102.0,PEG\nS4,1000,1020,100.8,PEG\n"
    parsed_csv = parse_survey_file(csv_raw, 'site.csv')
    assert parsed_csv['count'] == 4 and parsed_csv['points'][2]['z'] == 102.0

    sdr_raw = b"08TP PT1 1000.0 1000.0 100.0 TOPO\n08TP PT2 1010.0 1020.0 101.5 TOPO\n"
    parsed_sdr = parse_survey_file(sdr_raw, 'job.sdr')
    assert parsed_sdr['format'] == 'sokkia_sdr' and parsed_sdr['count'] == 2

    gsi_raw = b"110001+00000101 81..00+00100000 82..00+00200000 83..00+00010500\n"
    parsed_gsi = parse_survey_file(gsi_raw, 'job.gsi')
    assert parsed_gsi['format'] == 'leica_gsi' and abs(parsed_gsi['points'][0]['z'] - 10.5) < 1e-4

    surf = compute_contours_and_earthwork(parsed_csv['points'], contour_interval=0.25, design_rl=101.0)
    dxf_bytes = generate_survey_dxf_bytes(surf, 'TestSurvey')
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode('utf-8')))
    assert 'SURV-POINTS' in doc.layers and 'SURV-CONTOUR-MAJOR' in doc.layers

    pdf_bytes = generate_survey_pdf_bytes({'earthwork': surf['earthwork'], 'elevation_stats': surf['elevation_stats'], 'plan_area_sqm': surf['plan_area_sqm']}, 'TestSurvey')
    assert pdf_bytes.startswith(b'%PDF') and len(pdf_bytes) > 1000


def test_site_ops_is456_cube_acceptance_and_hira():
    # M25 28-day target mean >= 28.3 MPa, ind >= 22.0 MPa
    ok = evaluate_concrete_pour({'grade': 'M25', 'test_age_days': 28, 'cubes_mpa': [29.4, 30.8, 28.9]})
    assert ok['verdict'] == 'Pass (IS 456 Compliant)'
    assert ok['variation_valid'] is True

    # Failure load in kN -> MPa conversion (675 kN / 22500 mm2 = 30.0 MPa)
    ok_kn = evaluate_concrete_pour({'grade': 'M25', 'test_age_days': 28, 'cubes_kn': [675, 680, 665]})
    assert abs(ok_kn['cubes_mpa'][0] - 30.0) < 0.05
    assert ok_kn['verdict'] == 'Pass (IS 456 Compliant)'

    # Individual variation > ±15% violates IS 456 Cl. 15.4
    invalid = evaluate_concrete_pour({'grade': 'M25', 'test_age_days': 28, 'cubes_mpa': [18.0, 32.0, 34.0]})
    assert invalid['variation_valid'] is False
    assert 'Invalid' in invalid['verdict']

    low = evaluate_concrete_pour({'grade': 'M25', 'test_age_days': 28, 'cubes_mpa': [21.5, 22.0, 21.8]})
    assert 'Fail' in low['verdict']

    dpr = evaluate_dpr({'skilled_workers': 10, 'unskilled_workers': 10, 'planned_qty': 40, 'actual_qty': 30, 'qty_unit': 'm³'})
    assert dpr['total_workers'] == 20 and dpr['productivity_per_worker'] == 1.5 and dpr['target_achievement_pct'] == 75.0

    hira = evaluate_hira({'likelihood': 4, 'severity': 5, 'residual_likelihood': 1, 'residual_severity': 3})
    assert hira['initial_score'] == 20 and hira['initial_band'] == 'Critical' and hira['permit_to_work_required'] is True
    assert hira['residual_score'] == 3 and hira['residual_acceptable'] is True

    site_pdf = generate_site_ops_pdf_bytes([{'ref_no': 'DPR-001', 'category': 'dpr', 'record_date': '2026-12-10', 'title': 'Slab Pour', 'status': 'Submitted', 'payload': dpr}])
    assert site_pdf.startswith(b'%PDF') and len(site_pdf) > 1000


def test_site_and_survey_api_routes_and_tenant_isolation(tmp_path, monkeypatch):
    import blueprints.site_bp as site_bp
    db_file = str(tmp_path / 'site_survey_test.db')
    monkeypatch.setenv('CONSTRUCTAI_DB_PATH', db_file)
    monkeypatch.setattr(site_bp, 'SITE_PHOTOS_DIR', str(tmp_path / 'photos'))

    c1 = app.test_client()
    c2 = app.test_client()
    c1.post('/api/auth/register', json={'name': 'SiteEng A', 'email': 'sitea@example.com', 'password': 'password1'})
    c2.post('/api/auth/register', json={'name': 'SiteEng B', 'email': 'siteb@example.com', 'password': 'password2'})

    # Create NCR as User A
    r_create = c1.post('/api/site/records', json={
        'category': 'ncr',
        'title': 'Beam Cover Deficiency at B2',
        'payload': {'location': 'Level 2', 'severity': 'Major'},
    })
    assert r_create.status_code == 201
    rec_id = r_create.get_json()['record']['id']
    assert r_create.get_json()['record']['ref_no'] == 'NCR-001'

    # User B cannot see, update, or delete User A's NCR
    assert len(c2.get('/api/site/records').get_json()['records']) == 0
    assert c2.patch(f'/api/site/records/{rec_id}', json={'status': 'Closed'}).status_code == 404
    assert c2.delete(f'/api/site/records/{rec_id}').status_code == 404

    # User A can close NCR & export PDF
    r_patch = c1.patch(f'/api/site/records/{rec_id}', json={'status': 'Verified & Closed'})
    assert r_patch.status_code == 200 and r_patch.get_json()['record']['status'] == 'Verified & Closed'

    r_pdf = c1.post('/api/site/export-pdf', json={'project_name': 'Site_Test'})
    assert r_pdf.status_code == 200 and r_pdf.data.startswith(b'%PDF')

    # Photo upload guards disallowed extension and accepts PNG
    bad_img = c1.post('/api/site/upload-photo', data={'photo': (io.BytesIO(b'bad'), 'shell.exe')}, content_type='multipart/form-data')
    assert bad_img.status_code == 400
    good_img = c1.post('/api/site/upload-photo', data={'photo': (io.BytesIO(b'\x89PNG\r\n\x1a\nfake'), 'slab.png')}, content_type='multipart/form-data')
    assert good_img.status_code == 200 and '/api/site/photo/' in good_img.get_json()['url']

    # Surveying HTTP APIs roundtrip
    r_imp = c1.post('/api/survey/import', data={
        'file': (io.BytesIO(b"Pt,Easting,Northing,RL\nP1,0,0,100\nP2,10,0,100\nP3,10,10,100\nP4,0,10,100\n"), 'pts.csv')
    }, content_type='multipart/form-data')
    assert r_imp.status_code == 200 and r_imp.get_json()['count'] == 4

    r_ew = c1.post('/api/survey/contours-earthwork', json={'points': r_imp.get_json()['points'], 'design_rl': 98.0})
    assert r_ew.status_code == 200 and abs(r_ew.get_json()['surface']['earthwork']['cut_bank_m3'] - 200.0) < 1e-2

    r_dxf = c1.post('/api/survey/export-dxf', json={'points': r_imp.get_json()['points'], 'contours': r_ew.get_json()['surface']['contours']})
    assert r_dxf.status_code == 200 and b'SURV-POINTS' in r_dxf.data

    r_spdf = c1.post('/api/survey/export-pdf', json={'earthwork': r_ew.get_json()['surface']['earthwork'], 'elevation_stats': r_ew.get_json()['surface']['elevation_stats'], 'plan_area_sqm': 100})
    assert r_spdf.status_code == 200 and r_spdf.data.startswith(b'%PDF')
