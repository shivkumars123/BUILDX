"""Unit & reconciliation tests for CostCalculator, BOQGenerator, CPM, and DXF export."""
import os
import tempfile
from civil_suite.cpm_scheduler import compute_cpm, export_ms_project_xml
from civil_suite.dxf_generator import generate_dxf_bytes
from config import DEFAULT_RATES
from cost_engine.boq_generator import BOQGenerator
from cost_engine.cost_calculator import CostCalculator
from parsers.dxf_parser import DXFParser


def test_config_rate_keys_uncommented():
    for k in ('steel', 'steel_high', 'door_flush', 'door_panel', 'door_upvc', 'door'):
        assert k in DEFAULT_RATES and DEFAULT_RATES[k] > 0


def test_cost_calculator_gst_toggle_and_boq_reconciliation():
    calc = CostCalculator()
    boq_gen = BOQGenerator()
    features = {
        'total_builtup_area_sqft': 2000,
        'carpet_area_sqft': 1400,
        'floor_count': 2,
        'num_rooms': 6,
        'door_count': 8,
        'window_count': 10,
    }

    est_no_gst = calc.estimate(features, 'architectural', region='mumbai', spec='premium', include_gst=False)
    assert est_no_gst['include_gst'] is False
    assert est_no_gst['gst_on_materials'] == 0.0
    assert est_no_gst['gst_on_services'] == 0.0
    assert est_no_gst['total_with_gst'] == est_no_gst['total_cost']

    est_gst = calc.estimate(features, 'architectural', region='mumbai', spec='premium', include_gst=True)
    assert est_gst['include_gst'] is True
    assert est_gst['gst_on_materials'] > 0
    assert est_gst['gst_on_services'] > 0
    assert est_gst['total_with_gst'] > est_gst['total_cost']

    boq_rows = boq_gen.generate(est_gst)
    boq_sum = sum(r['amount'] for r in boq_rows)
    assert abs(boq_sum - est_gst['total_cost']) < 100.0


def test_cpm_critical_path_and_scurve():
    tasks = [
        {'id': '1', 'name': 'A', 'phase': 'Sub', 'duration_days': 10, 'predecessors': [], 'cost': 100000, 'progress': 100},
        {'id': '2', 'name': 'B', 'phase': 'Super', 'duration_days': 20, 'predecessors': ['1'], 'cost': 200000, 'progress': 50},
        {'id': '3', 'name': 'C', 'phase': 'MEP', 'duration_days': 5, 'predecessors': ['1'], 'cost': 50000, 'progress': 0},
        {'id': '4', 'name': 'D', 'phase': 'End', 'duration_days': 8, 'predecessors': ['2', '3'], 'cost': 80000, 'progress': 0},
    ]
    cpm = compute_cpm(tasks, '2026-01-01')
    assert cpm['total_duration_days'] == 38
    assert cpm['critical_path_ids'] == ['1', '2', '4']
    by_id = {t['id']: t for t in cpm['tasks']}
    assert by_id['3']['float_days'] == 15
    xml = export_ms_project_xml(cpm, 'Unit Test Project')
    assert '<Project' in xml and '<Critical>1</Critical>' in xml


def test_cpm_ss_ff_lags_pert_evm_and_resource_leveling():
    tasks = [
        {'id': '1', 'name': 'Excavation', 'phase': 'Sub', 'duration_days': 10, 'opt_days': 7, 'pess_days': 13, 'predecessors': [], 'crew_size': 10, 'cost': 100000, 'actual_cost': 120000, 'progress': 100},
        {'id': '2', 'name': 'Footings', 'phase': 'Sub', 'duration_days': 12, 'opt_days': 9, 'pess_days': 15, 'predecessors': ['1SS+4'], 'crew_size': 10, 'cost': 120000, 'actual_cost': 60000, 'progress': 50},
        {'id': '3', 'name': 'Plinth', 'phase': 'Sub', 'duration_days': 8, 'opt_days': 6, 'pess_days': 10, 'predecessors': ['2FF+2'], 'crew_size': 6, 'cost': 80000, 'actual_cost': 0, 'progress': 0},
    ]
    cpm = compute_cpm(tasks, '2026-01-01', status_day=10, pert_target_days=18)
    by_id = {t['id']: t for t in cpm['tasks']}
    assert by_id['2']['es'] == 4 and by_id['2']['ef'] == 16
    assert by_id['3']['ef'] == 18 and by_id['3']['es'] == 10
    assert cpm['total_duration_days'] == 18

    # Exact EVM at status_day=10: PV=100k+60k=160k, EV=160k, AC=180k
    evm = cpm['evm']
    assert abs(evm['pv'] - 160000.0) < 1.0
    assert abs(evm['ev'] - 160000.0) < 1.0
    assert abs(evm['ac'] - 180000.0) < 1.0
    assert abs(evm['spi'] - 1.0) < 0.01
    assert abs(evm['cpi'] - (160000.0 / 180000.0)) < 0.01

    # PERT exact critical mean=18.0 -> 50% at target=18d
    assert abs(cpm['pert']['expected_days'] - 18.0) < 0.05
    assert abs(cpm['pert']['probability_pct'] - 50.0) < 0.5

    # Resource Leveling over parallel tasks exceeding limit
    par = [
        {'id': 'A', 'name': 'Crew A', 'duration_days': 5, 'predecessors': [], 'crew_size': 10},
        {'id': 'B', 'name': 'Crew B', 'duration_days': 5, 'predecessors': [], 'crew_size': 10},
    ]
    lev = compute_cpm(par, '2026-01-01', max_workers=12, level_resources=True)
    assert lev['resources']['unlevelled_peak'] == 20
    assert lev['resources']['peak_workers'] <= 12
    assert lev['resources']['levelled'] is True
    assert lev['total_duration_days'] >= 10


def test_dxf_export_roundtrip():
    from civil_suite.dxf_generator import parse_dxf_to_cad_entities
    entities = [
        {'type': 'room', 'layer': 'A-WALL', 'x': 0, 'y': 0, 'w': 6, 'h': 5, 'label': 'Hall'},
        {'type': 'polyline', 'layer': 'A-WALL', 'closed': True, 'points': [{'x': 0, 'y': 0}, {'x': 4, 'y': 0}, {'x': 4, 'y': 3}]},
        {'type': 'circle', 'layer': '0', 'x': 2, 'y': 2, 'r': 1.5},
        {'type': 'column', 'layer': 'S-COL', 'x': 0, 'y': 0, 'size': 0.3},
        {'type': 'door', 'layer': 'A-DOOR', 'x': 2, 'y': 0, 'width': 0.9, 'angle': 0},
    ]
    dxf_bytes = generate_dxf_bytes(entities, 'RoundTripTest')
    assert b'ENTITIES' in dxf_bytes

    imported = parse_dxf_to_cad_entities(dxf_bytes)
    assert imported['count'] >= 4
    types = {e['type'] for e in imported['entities']}
    assert 'polyline' in types and 'circle' in types

    with tempfile.NamedTemporaryFile(suffix='.dxf', delete=False) as tf:
        tf.write(dxf_bytes)
        tmp_path = tf.name
    try:
        parsed = DXFParser().parse(tmp_path)
        assert parsed.get('total_builtup_area_sqft', 0) > 0
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
