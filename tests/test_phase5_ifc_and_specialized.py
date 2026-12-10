"""Engineering validation & HTTP API tests for Phase 5: Open IFC, Specialized Eng & Indian Ecosystem."""
import io
import openpyxl
from wsgi import app
from civil_suite.ifc_engine import (
    compute_bim_5d_ledger,
    compute_bim_revision_diff,
    export_ifc_step,
    parse_ifc_file,
)
from civil_suite.indian_standards import (
    compute_dsr_rate_comparison,
    compute_tender_gst_rera,
    generate_dsr_excel_bytes,
)
from civil_suite.specialized_engine import (
    compute_bearing_capacity_is6403,
    compute_building_physics,
    compute_highway,
    compute_hydraulics,
    compute_retaining_wall,
    generate_specialized_pdf_bytes,
)


def test_ifc_step_export_parse_roundtrip_and_rev_diff():
    elements = [
        {'mark': 'C1', 'ifc_type': 'IfcColumn', 'level': 'Level 1', 'x': -3.0, 'y': 0.0, 'z': -2.0, 'dx': 0.35, 'dy': 3.1, 'dz': 0.35, 'material': 'M25'},
        {'mark': 'W1', 'ifc_type': 'IfcWall', 'level': 'Level 1', 'x': -3.0, 'y': 0.0, 'z': -2.0, 'dx': 4.0, 'dy': 3.0, 'dz': 0.23, 'material': 'Brick'},
        {'mark': 'S1', 'ifc_type': 'IfcSlab', 'level': 'Level 1', 'x': -3.0, 'y': 3.1, 'z': -2.0, 'dx': 6.0, 'dy': 0.15, 'dz': 5.0, 'material': 'M25'},
    ]
    step_str = export_ifc_step(elements, project_name='Phase5_BIM')
    assert 'ISO-10303-21;' in step_str and "FILE_SCHEMA(('IFC4'))" in step_str

    parsed = parse_ifc_file(step_str.encode('utf-8'), 'Phase5_BIM.ifc')
    assert parsed['total_elements'] == 3
    assert parsed['element_counts']['IfcColumn'] == 1
    assert parsed['takeoff']['concrete_m3'] > 4.0

    # Millimeter STEP dialect check
    mm_step = """ISO-10303-21;
DATA;
#1=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#2=IFCCARTESIANPOINT((1000.,2000.,0.));
#3=IFCAXIS2PLACEMENT3D(#2,$,$);
#4=IFCLOCALPLACEMENT($,#3);
#5=IFCRECTANGLEPROFILEDEF(.AREA.,'P',$,400.,400.);
#6=IFCEXTRUDEDAREASOLID(#5,#3,$,3000.);
#7=IFCSHAPEREPRESENTATION($,'Body','SweptSolid',(#6));
#8=IFCPRODUCTDEFINITIONSHAPE($,$,(#7));
#9=IFCCOLUMN('g',$,'MM-COL',$,$,#4,#8,$);
ENDSEC;
END-ISO-10303-21;"""
    mm_parsed = parse_ifc_file(mm_step.encode('utf-8'), 'mm_model.ifc')
    assert mm_parsed['total_elements'] == 1
    assert abs(mm_parsed['elements'][0]['dx'] - 0.4) < 1e-3
    assert abs(mm_parsed['elements'][0]['dy'] - 3.0) < 1e-3

    # Rev A vs Rev B diff & 5D ledger
    rev_b = [
        {'mark': 'C1', 'ifc_type': 'IfcColumn', 'level': 'Level 1', 'x': -3.0, 'y': 0.0, 'z': -2.0, 'dx': 0.35, 'dy': 3.1, 'dz': 0.35, 'volume_m3': 0.38},
        {'mark': 'W1', 'ifc_type': 'IfcWall', 'level': 'Level 1', 'x': -3.0, 'y': 0.0, 'z': -2.0, 'dx': 5.0, 'dy': 3.0, 'dz': 0.23, 'volume_m3': 3.45},
        {'mark': 'B1', 'ifc_type': 'IfcBeam', 'level': 'Level 1', 'x': 0, 'y': 3.0, 'z': 0, 'dx': 4.0, 'dy': 0.45, 'dz': 0.25, 'volume_m3': 0.45},
    ]
    diff = compute_bim_revision_diff(elements, rev_b)
    assert diff['added_count'] == 1 and diff['removed_count'] == 1 and diff['modified_count'] == 1
    ledger = compute_bim_5d_ledger(rev_b)
    assert ledger['total_cost_inr'] > 10000


def test_geotech_is6403_and_retaining_wall():
    # Pure clay phi=0, strip footing, Df=0 => Nc=5.14, qnu=50*5.14=257.0, qns=102.8 kPa
    clay = compute_bearing_capacity_is6403({
        'shape': 'strip', 'width_b_m': 1.5, 'length_l_m': 10.0,
        'depth_df_m': 0.0, 'water_table_dw_m': 10.0,
        'cohesion_c_kpa': 50.0, 'phi_deg': 0.0, 'fos': 2.5,
    })
    assert abs(clay['factors']['Nc'] - 5.14) < 0.02
    assert abs(clay['q_net_ultimate_kpa'] - 257.0) < 0.5
    assert abs(clay['q_net_safe_kpa'] - 102.8) < 0.3

    wet = compute_bearing_capacity_is6403({'width_b_m': 2.0, 'depth_df_m': 1.5, 'water_table_dw_m': 1.0})
    assert wet['water_factors']['Rw_base'] == 0.5

    safe_rw = compute_retaining_wall({'height_m': 4.0, 'base_width_m': 2.8, 'toe_m': 0.6, 'phi_deg': 32, 'allowable_sbc_kpa': 200})
    assert safe_rw['overall_safe'] is True and safe_rw['fos_overturning'] >= 1.5

    unsafe_rw = compute_retaining_wall({'height_m': 5.0, 'base_width_m': 1.2, 'toe_m': 0.2, 'phi_deg': 26})
    assert unsafe_rw['overall_safe'] is False


def test_hydraulics_highway_and_physics():
    # Rectangular b=2.0, y=1.0 -> A=2.0, R=0.5, n=0.015, S=0.0025 => V=2.0999 m/s, Q=4.1997 m3/s
    hyd = compute_hydraulics({
        'shape': 'rectangular', 'width_m': 2.0, 'depth_m': 1.0,
        'manning_n': 0.015, 'bed_slope': 0.0025,
        'runoff_coeff_c': 0.6, 'rainfall_mm_hr': 100.0, 'catchment_ha': 18.0,
    })
    assert abs(hyd['channel']['velocity_m_s'] - 2.10) < 0.02
    assert abs(hyd['channel']['discharge_m3_s'] - 4.20) < 0.04
    assert abs(hyd['stormwater']['rational_peak_m3_s'] - 3.0) < 1e-3

    # Highway SSD at 80 km/h flat (0% grade) = 0.278*80*2.5 + 80^2/(254*0.35) = 127.6 m; MSA @ 0% growth = 10.95
    hwy = compute_highway({
        'speed_kmph': 80, 'radius_m': 250, 'grade_pct': 0.0, 'friction_f': 0.35,
        'cvpd_a': 1000, 'growth_pct': 0.0, 'design_life_yrs': 10, 'ldf_d': 0.75, 'vdf_f': 4.0, 'subgrade_cbr_pct': 8.0,
    })
    assert abs(hwy['geometry']['ssd_upgrade_m'] - 127.6) < 0.3
    assert abs(hwy['pavement_irc37']['design_msa'] - 10.95) < 0.05

    # Check U-value threshold math: 200mm AAC (k=0.18) + 25mm insul => U ~0.49 (>0.44); 50mm insul => U ~0.36 (<=0.44)
    phy_25 = compute_building_physics({'wall_mm': 200, 'wall_k_w_mk': 0.18, 'insulation_mm': 25, 'room_area_m2': 20, 'window_area_m2': 4.0, 'facade_area_m2': 15})
    assert abs(phy_25['wall_u_value_w_m2k'] - 0.493) < 0.02 and phy_25['ecbc_u_compliant'] is False
    phy = compute_building_physics({'wall_mm': 200, 'wall_k_w_mk': 0.18, 'insulation_mm': 50, 'room_area_m2': 20, 'window_area_m2': 4.0, 'facade_area_m2': 15})
    assert phy['ecbc_u_compliant'] is True and phy['nbc_ventilation_ok'] is True

    geo = compute_bearing_capacity_is6403({'width_b_m': 2.0})
    pdf_bytes = generate_specialized_pdf_bytes({'geotech': geo, 'hydraulics': hyd, 'highway': hwy, 'physics': phy})
    assert pdf_bytes.startswith(b'%PDF') and len(pdf_bytes) > 1000


def test_indian_dsr_gst_tender_and_rera():
    comp = compute_dsr_rate_comparison(state_code='karnataka_pwd', cost_index_pct=0.0)
    assert comp['effective_multiplier'] == 1.04
    r0 = comp['rows'][0]
    assert abs(r0['state_sor_rate'] - round(r0['cpwd_dsr_rate'] * 1.04, 2)) <= 0.02

    xlsx_bytes = generate_dsr_excel_bytes(comp)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert 'DSR_Rate_Analysis' in wb.sheetnames

    t_ok = compute_tender_gst_rera({
        'engineer_estimate_inr': 10000000, 'bid_quote_inr': 9450000, 'gst_pct': 18,
        'rera_collections_inr': 50000000, 'rera_est_total_cost_inr': 80000000,
        'rera_land_cost_inr': 20000000, 'rera_completion_pct': 50, 'rera_withdrawn_inr': 25000000,
    })
    assert abs(t_ok['tender']['variance_pct'] - (-5.5)) < 1e-2
    assert t_ok['rera_escrow']['mandatory_70pct_escrow_inr'] == 35000000.0
    assert t_ok['rera_escrow']['compliant'] is True

    t_over = compute_tender_gst_rera({'rera_collections_inr': 20000000, 'rera_withdrawn_inr': 19000000})
    assert t_over['rera_escrow']['compliant'] is False


def test_phase5_api_endpoints():
    c = app.test_client()

    r_step = c.post('/api/modeling/export-ifc-step', json={'length_m': 10, 'width_m': 8, 'floors': 2})
    assert r_step.status_code == 200 and b'ISO-10303-21;' in r_step.data

    r_imp = c.post('/api/modeling/import-ifc', data={
        'file': (io.BytesIO(r_step.data), 'roundtrip.ifc'),
    }, content_type='multipart/form-data')
    assert r_imp.status_code == 200 and r_imp.get_json()['model']['total_elements'] >= 4

    els = r_imp.get_json()['model']['elements']
    assert c.post('/api/modeling/ledger-5d', json={'elements': els}).get_json()['ledger']['total_cost_inr'] > 0
    assert c.post('/api/modeling/rev-diff', json={'rev_a': els, 'rev_b': els[:-1]}).get_json()['diff']['removed_count'] == 1

    assert c.post('/api/specialized/geotech', json={'width_b_m': 2.0}).status_code == 200
    assert c.post('/api/specialized/retaining-wall', json={'height_m': 4.0}).status_code == 200
    assert c.post('/api/specialized/hydraulics', json={'width_m': 1.2}).status_code == 200
    assert c.post('/api/specialized/highway', json={'speed_kmph': 80}).status_code == 200
    assert c.post('/api/specialized/physics', json={'wall_mm': 230}).status_code == 200
    r_spdf = c.post('/api/specialized/export-pdf', json={'project_name': 'SpecTest'})
    assert r_spdf.status_code == 200 and r_spdf.data.startswith(b'%PDF')

    assert c.get('/api/indian/catalog').get_json()['status'] == 'success'
    assert c.post('/api/indian/dsr-compare', json={'state_code': 'maharashtra_ssr'}).get_json()['comparison']['effective_multiplier'] == 1.16
    assert c.post('/api/indian/dsr-excel', json={'state_code': 'cpwd_delhi'}).status_code == 200
    assert c.post('/api/indian/tender-gst-rera', json={'engineer_estimate_inr': 5000000, 'bid_quote_inr': 4800000}).status_code == 200
