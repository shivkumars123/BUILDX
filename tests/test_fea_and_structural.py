"""Unit & engineering verification tests for FEA, ETABS dynamics, and IS-456 sizing."""
import math
from civil_suite.fea_solver import E_MODULUS_KPA, analyze_etabs_building, solve_frame_fea
from civil_suite.structural_engine import analyze_building_structure


def test_fixed_fixed_beam_exact_statics():
    # L = 6m, unfactored UDL = 20 kN/m, load_combo = 1.5(DL+LL) => w = 30 kN/m
    res = solve_frame_fea({
        'load_combo': '1.5(DL+LL)',
        'nodes': [
            {'id': 'N1', 'x': 0, 'y': 0, 'restraint': 'fixed'},
            {'id': 'N2', 'x': 6, 'y': 0, 'restraint': 'fixed'},
        ],
        'members': [
            {
                'id': 'B1', 'n1': 'N1', 'n2': 'N2',
                'b_mm': 300, 'd_mm': 500, 'material': 'M25',
                'udl_kn_m': 20, 'include_sw': False,
            }
        ],
        'nodal_loads': [],
    })
    assert abs(res['summary']['max_moment_knm'] - 90.0) < 0.05
    assert abs(res['summary']['max_shear_kn'] - 90.0) < 0.05
    assert abs(res['summary']['total_vertical_reaction_kn'] - 180.0) < 0.05
    # Midspan moment = wL^2/24 = 45 kN-m
    mid = res['members'][0]['samples'][8]
    assert abs(mid['moment_knm'] - 45.0) < 0.05


def test_cantilever_tip_load_exact_deflection_and_moment():
    # L = 4m, tip load P_unfactored = -10 kN, factor 1.5 => P = 15 kN downward
    b_m, d_m, L = 0.30, 0.50, 4.0
    E = E_MODULUS_KPA['M25']
    I = b_m * (d_m ** 3) / 12.0
    P = 15.0
    expected_deflection_mm = (P * (L ** 3) / (3.0 * E * I)) * 1000.0

    res = solve_frame_fea({
        'load_combo': '1.5(DL+LL)',
        'nodes': [
            {'id': 'N1', 'x': 0, 'y': 0, 'restraint': 'fixed'},
            {'id': 'N2', 'x': 4, 'y': 0, 'restraint': 'free'},
        ],
        'members': [
            {
                'id': 'C1', 'n1': 'N1', 'n2': 'N2',
                'b_mm': 300, 'd_mm': 500, 'material': 'M25',
                'udl_kn_m': 0, 'include_sw': False,
            }
        ],
        'nodal_loads': [{'node_id': 'N2', 'fx': 0, 'fy': -10, 'mz': 0}],
    })
    assert abs(res['summary']['max_moment_knm'] - 60.0) < 0.05
    assert abs(res['summary']['max_shear_kn'] - 15.0) < 0.05
    assert abs(res['summary']['max_displacement_mm'] - expected_deflection_mm) < 0.05


def test_etabs_modal_periods_and_drift():
    et = analyze_etabs_building({
        'floors': 6, 'floor_height_m': 3.2, 'bays_x': 3, 'bay_x_m': 4.5,
        'width_m': 12, 'col_size_mm': 350, 'concrete_grade': 'M25',
        'seismic_zone': 'III', 'soil_type': 'II', 'wind_speed_ms': 39,
    })
    modes = et['modes']
    assert len(modes) == 3
    assert modes[0]['period_s'] > modes[1]['period_s'] > modes[2]['period_s'] > 0
    assert et['summary']['drift_limit_ratio'] == 0.004
    assert len(et['storeys']) == 6
    # Base storey shear equals total seismic base shear
    assert abs(et['storeys'][0]['shear_eq_kn'] - et['summary']['base_shear_eq_kn']) < 0.5


def test_is456_building_structure_bounds():
    res = analyze_building_structure({
        'length_m': 16.0, 'width_m': 12.0, 'floors': 4,
        'concrete_grade': 'M25', 'steel_grade': 'Fe500D', 'sbc_kpa': 200,
    })
    assert res['design']['column']['b_mm'] >= 230
    assert res['design']['slab']['thickness_mm'] >= 125
    assert res['takeoff']['concrete_m3'] > 0
    assert res['takeoff']['steel_kg'] > 0
    assert res['takeoff']['formwork_m2'] > 0


def test_is2502_bbs_formula_and_totals():
    from civil_suite.structural_engine import compute_bar_bending_schedule

    res = analyze_building_structure({
        'length_m': 15.0, 'width_m': 12.0, 'floors': 3,
        'concrete_grade': 'M25', 'steel_grade': 'Fe500D', 'sbc_kpa': 180,
    })
    bbs = compute_bar_bending_schedule(res)
    assert len(bbs['items']) == 7
    # Exact IS-456 Ld/phi ratio for M25 HYSD (tau_bd = 1.4 * 1.6 = 2.24 MPa): 0.87*500 / (4*2.24) = 48.55 -> 48.5 or 48.6
    assert 48.0 <= bbs['ld_phi_ratio'] <= 49.0
    calc_sum = round(sum(row['weight_kg'] for row in bbs['items']), 1)
    assert abs(bbs['total_steel_kg'] - calc_sum) < 0.2
    assert abs(sum(bbs['summary_by_dia_kg'].values()) - bbs['total_steel_kg']) < 0.5


def test_bim_elements_and_3d_clash_detection():
    from civil_suite.structural_engine import detect_bim_clashes, generate_bim_elements

    res = analyze_building_structure({'length_m': 15.0, 'width_m': 12.0, 'floors': 3})
    bim_clear = generate_bim_elements(res, {'mep_clash_demo': False})
    clashes_clear = detect_bim_clashes(bim_clear, res)
    assert clashes_clear['status'] == 'CLEAR'
    assert clashes_clear['total_clashes'] == 0

    bim_clash = generate_bim_elements(res, {'mep_clash_demo': True})
    clashes_found = detect_bim_clashes(bim_clash, res)
    assert clashes_found['status'] == 'CLASH_FOUND'
    assert clashes_found['critical_count'] >= 3
    assert any(c['category'] == 'MEP vs Structural Beam' for c in clashes_found['clashes'])


def test_infer_bim_from_cad_entities():
    from civil_suite.structural_engine import infer_bim_params_from_cad

    inf = infer_bim_params_from_cad([
        {'type': 'room', 'x': 0, 'y': 0, 'w': 6.0, 'h': 5.0, 'label': 'Living'},
        {'type': 'room', 'x': 6.0, 'y': 0, 'w': 4.0, 'h': 5.0, 'label': 'Kitchen'},
        {'type': 'wall', 'x1': 0, 'y1': 5.0, 'x2': 10.0, 'y2': 5.0},
    ])
    assert inf['length_m'] == 10.0
    assert inf['width_m'] == 5.0
    assert len(inf['cad_walls']) >= 6


def test_simply_supported_point_load_via_end_releases():
    # Hinged-hinged ISMB-300 beam L=6m with 20kN unfactored center point load -> 30kN factored
    res = solve_frame_fea({
        'load_combo': '1.5(DL+LL)',
        'nodes': [
            {'id': 'N1', 'x': 0, 'y': 0, 'restraint': 'fixed'},
            {'id': 'N2', 'x': 6, 'y': 0, 'restraint': 'fixed'},
        ],
        'members': [{
            'id': 'B1', 'n1': 'N1', 'n2': 'N2',
            'profile': 'ISMB-300', 'udl_kn_m': 0, 'include_sw': False,
            'point_load_kn': 20.0, 'point_load_ratio': 0.5,
            'release_start': 'moment', 'release_end': 'moment',
        }],
    })
    assert abs(res['nodes'][0]['mz_knm']) < 0.05
    assert abs(res['nodes'][1]['mz_knm']) < 0.05
    assert abs(res['nodes'][0]['ry_kn'] - 15.0) < 0.05
    mid = res['members'][0]['samples'][8]
    assert abs(mid['moment_knm'] - 45.0) < 0.05  # P*L/4 = 30*6/4
    assert 'ISMB-300' in res['members'][0]['section']


def test_3d_space_frame_cantilever_biaxial_exact_mechanics():
    from civil_suite.fea_solver import solve_3d_frame_fea

    b_m, d_m, L = 0.25, 0.40, 4.0
    E = E_MODULUS_KPA['M25']
    Iz = (b_m * (d_m ** 3)) / 12.0
    Iy = (d_m * (b_m ** 3)) / 12.0
    fy_factored = -15.0  # -10 * 1.5
    fz_factored = 12.0   # +8 * 1.5 under 1.5(DL+EQX)

    expected_dy_mm = (fy_factored * (L ** 3) / (3.0 * E * Iz)) * 1000.0
    expected_dz_mm = (fz_factored * (L ** 3) / (3.0 * E * Iy)) * 1000.0

    res = solve_3d_frame_fea({
        'load_combo': '1.5(DL+EQX)',
        'nodes': [
            {'id': 'N1', 'x': 0, 'y': 0, 'z': 0, 'restraint': 'fixed'},
            {'id': 'N2', 'x': L, 'y': 0, 'z': 0, 'restraint': 'free'},
        ],
        'members': [{
            'id': 'B1', 'n1': 'N1', 'n2': 'N2',
            'b_mm': 250, 'd_mm': 400, 'material': 'M25', 'udl_kn_m': 0, 'include_sw': False,
        }],
        'nodal_loads': [{'node_id': 'N2', 'fx': 0, 'fy': -10, 'fz': 8}],
    })
    tip = res['nodes'][1]
    assert abs(tip['uy_mm'] - expected_dy_mm) < 0.05
    assert abs(tip['uz_mm'] - expected_dz_mm) < 0.05
    assert abs(res['members'][0]['mz_knm'] - 60.0) < 0.05
    assert abs(res['members'][0]['my_knm'] - 48.0) < 0.05

    # Also test 3D Portal Frame Generator (2x2x2 -> 27 nodes -> 162 DOFs)
    wiz = solve_3d_frame_fea({'bays_x': 2, 'bays_z': 2, 'floors': 2})
    assert wiz['summary']['total_dofs'] == 162
    assert wiz['summary']['total_vertical_reaction_kn'] > 500.0


def test_2d_to_3d_architectural_extrusion_specs():
    from civil_suite.structural_engine import (
        analyze_building_structure,
        generate_bim_elements,
        infer_bim_params_from_cad,
    )

    inf = infer_bim_params_from_cad([
        {'type': 'room', 'x': 0, 'y': 0, 'w': 6.0, 'h': 5.0, 'label': 'Living'},
        {'type': 'room', 'x': 6.0, 'y': 0, 'w': 4.0, 'h': 5.0, 'label': 'Bedroom'},
        {'type': 'door', 'x': 2.5, 'y': 0, 'width': 1.0, 'angle': 0},
        {'type': 'window', 'x': 8.0, 'y': 5.0, 'width': 1.5, 'angle': 0},
    ])
    assert inf['door_count'] == 1 and inf['window_count'] == 1

    res = analyze_building_structure({'length_m': inf['length_m'], 'width_m': inf['width_m'], 'floors': 2})
    bim = generate_bim_elements(res, {
        'cad_walls': inf['cad_walls'],
        'cad_openings': inf['cad_openings'],
        'wall_thickness_m': 0.30,
        'plinth_height_m': 0.60,
        'parapet_height_m': 1.0,
        'door_height_m': 2.20,
        'window_sill_m': 0.85,
        'window_height_m': 1.30,
        'roof_type': 'pitched',
    })
    types = {e['ifc_type'] for e in bim['elements']}
    assert {'IfcDoor', 'IfcWindow', 'IfcRoof', 'IfcWall'}.issubset(types)
    assert any(e['mark'] == 'L0-PLINTH' and e['dy'] == 0.60 for e in bim['elements'])
    assert any(e['mark'] == 'ROOF-PARAPET-N' and e['dy'] == 1.0 for e in bim['elements'])
    doors = [e for e in bim['elements'] if e['ifc_type'] == 'IfcDoor']
    assert len(doors) == 2 and doors[0]['dy'] == 2.20


def test_2d_to_3d_faithful_wall_cutouts_angled_walls_and_columns():
    from civil_suite.structural_engine import (
        analyze_building_structure,
        generate_bim_elements,
        infer_bim_params_from_cad,
    )

    entities = [
        # L-shaped 2-room plan + angled bay wall + noisy DXF dimension/furniture layers
        {'type': 'room', 'x': 0, 'y': 0, 'w': 6.0, 'h': 5.0, 'label': 'Living Room'},
        {'type': 'room', 'x': 0, 'y': 5.0, 'w': 3.5, 'h': 4.0, 'label': 'Staircase'},
        {'type': 'wall', 'x1': 6.0, 'y1': 0.0, 'x2': 8.0, 'y2': 3.0},  # angled wall!
        {'type': 'door', 'x': 2.0, 'y': 0.0, 'width': 1.0, 'angle': 0.0},
        {'type': 'window', 'x': 0.0, 'y': 1.5, 'width': 1.5, 'angle': 1.5708},
        {'type': 'column', 'x': 0.0, 'y': 0.0, 'size': 0.30},
        {'type': 'column', 'x': 6.0, 'y': 0.0, 'size': 0.30},
        {'type': 'column', 'x': 3.5, 'y': 9.0, 'size': 0.30},
        {'type': 'line', 'layer': 'A-DIM', 'x1': -5.0, 'y1': -5.0, 'x2': 25.0, 'y2': -5.0},
        {'type': 'line', 'layer': 'A-FURN', 'x1': 1.0, 'y1': 1.0, 'x2': 3.0, 'y2': 1.0},
    ]

    inf = infer_bim_params_from_cad(entities)
    # Noisy A-DIM [-5..25] must NOT corrupt building footprint [0..8, 0..9]
    assert abs(inf['cad_span_x'] - 8.0) < 0.05
    assert abs(inf['cad_span_z'] - 9.0) < 0.05
    assert len(inf['cad_columns']) == 3
    assert len(inf['cad_rooms']) == 2

    res = analyze_building_structure({'length_m': inf['length_m'], 'width_m': inf['width_m'], 'floors': 1})
    bim = generate_bim_elements(res, {**inf, 'floors': 1, 'floor_height_m': 3.2})
    els = bim['elements']

    # 1. Exact 3 CAD columns (not arbitrary grid spray)
    cols = [e for e in els if e['ifc_type'] == 'IfcColumn']
    assert len(cols) == 3

    # 2. Angled bay wall kept & assigned non-zero yaw_rad
    angled = [e for e in els if e['ifc_type'] == 'IfcWall' and abs(e.get('yaw_rad', 0.0)) > 0.2]
    assert len(angled) >= 1

    # 3. Wall cutout headers & window sills emitted cleanly around hosted door & window
    marks = {e['mark'] for e in els}
    assert any('WLIN-' in m for m in marks)
    assert any('WSIL-' in m for m in marks)

    # 4. L-shaped slabs (2 room slabs, NOT single 8x9 slab) and stair placed inside Staircase room
    slabs = [e for e in els if e['ifc_type'] == 'IfcSlab' and 'PLINTH' not in e['mark']]
    assert len(slabs) == 2
    stairs = [e for e in els if e['ifc_type'] == 'IfcStair']
    assert len(stairs) == 1 and stairs[0]['grid_ref'] == 'Staircase'


def test_2d_to_3d_whole_sheet_plan_elevation_grid_and_builtup_separation():
    from civil_suite.structural_engine import (
        analyze_building_structure,
        generate_bim_elements,
        infer_bim_params_from_cad,
        reconcile_analysis_with_bim,
    )

    entities = [
        # --- VIEW 1: Ground Floor Plan (L-shaped 64 m² built-up inside 10×8m + grid + plot boundary) ---
        {'type': 'text', 'x': 3.0, 'y': 9.2, 'text': 'GROUND FLOOR PLAN'},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 0.0, 'y1': 0.0, 'x2': 10.0, 'y2': 0.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 10.0, 'y1': 0.0, 'x2': 10.0, 'y2': 4.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 10.0, 'y1': 4.0, 'x2': 6.0, 'y2': 4.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 6.0, 'y1': 4.0, 'x2': 6.0, 'y2': 8.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 6.0, 'y1': 8.0, 'x2': 0.0, 'y2': 8.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 0.0, 'y1': 8.0, 'x2': 0.0, 'y2': 0.0},
        # Grid lines extending beyond walls + circular bubbles on layer '0' (must NOT become walls or columns!)
        {'type': 'line', 'layer': 'S-GRID', 'x1': 0.0, 'y1': -1.0, 'x2': 0.0, 'y2': 9.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 6.0, 'y1': -1.0, 'x2': 6.0, 'y2': 9.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 10.0, 'y1': -1.0, 'x2': 10.0, 'y2': 9.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': -1.0, 'y1': 0.0, 'x2': 11.0, 'y2': 0.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': -1.0, 'y1': 4.0, 'x2': 11.0, 'y2': 4.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': -1.0, 'y1': 8.0, 'x2': 11.0, 'y2': 8.0},
        {'type': 'circle', 'layer': '0', 'x': 0.0, 'y': -1.0, 'r': 0.25},
        {'type': 'circle', 'layer': '0', 'x': 10.0, 'y': -1.0, 'r': 0.25},
        {'type': 'text', 'layer': 'A-TEXT', 'x': 0.0, 'y': -1.0, 'text': 'A'},
        # Plot boundary (must NOT extrude into 3m masonry walls!)
        {'type': 'line', 'layer': 'PLOT-BOUND', 'x1': -1.8, 'y1': -1.8, 'x2': 11.8, 'y2': -1.8},
        {'type': 'line', 'layer': 'PLOT-BOUND', 'x1': 11.8, 'y1': -1.8, 'x2': 11.8, 'y2': 9.8},

        # --- VIEW 2: First Floor Setback Plan (48 m², placed 14m to the right on sheet) ---
        {'type': 'text', 'x': 27.0, 'y': 9.2, 'text': 'FIRST FLOOR PLAN'},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 25.0, 'y1': 0.0, 'x2': 31.0, 'y2': 0.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 31.0, 'y1': 0.0, 'x2': 31.0, 'y2': 8.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 31.0, 'y1': 8.0, 'x2': 25.0, 'y2': 8.0},
        {'type': 'line', 'layer': 'A-WALL', 'x1': 25.0, 'y1': 8.0, 'x2': 25.0, 'y2': 0.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 25.0, 'y1': -1.0, 'x2': 25.0, 'y2': 9.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 31.0, 'y1': -1.0, 'x2': 31.0, 'y2': 9.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 24.0, 'y1': 0.0, 'x2': 32.0, 'y2': 0.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 24.0, 'y1': 4.0, 'x2': 32.0, 'y2': 4.0},
        {'type': 'line', 'layer': 'S-GRID', 'x1': 24.0, 'y1': 8.0, 'x2': 32.0, 'y2': 8.0},

        # --- VIEW 3: Front Elevation (placed below plan, must NOT be extruded as horizontal walls!) ---
        {'type': 'text', 'x': 3.5, 'y': 26.5, 'text': 'FRONT ELEVATION'},
        {'type': 'line', 'layer': 'A-ELEV', 'x1': 0.0, 'y1': 18.0, 'x2': 10.0, 'y2': 18.0},
        {'type': 'line', 'layer': 'A-ELEV', 'x1': 0.0, 'y1': 24.0, 'x2': 10.0, 'y2': 24.0},
        {'type': 'line', 'layer': 'A-ELEV', 'x1': 0.0, 'y1': 18.0, 'x2': 0.0, 'y2': 24.0},
        {'type': 'line', 'layer': 'A-ELEV', 'x1': 10.0, 'y1': 18.0, 'x2': 10.0, 'y2': 24.0},
        {'type': 'text', 'x': 10.3, 'y': 24.0, 'text': 'GL +0.00'},
        {'type': 'text', 'x': 10.3, 'y': 23.4, 'text': 'PLINTH +0.60'},
        {'type': 'text', 'x': 10.3, 'y': 20.2, 'text': 'GF +3.80'},
        {'type': 'text', 'x': 10.3, 'y': 17.1, 'text': 'FF +6.90'},
        {'type': 'text', 'x': 10.3, 'y': 16.1, 'text': 'PARAPET +7.90'},
    ]

    inf = infer_bim_params_from_cad(entities)
    roles = {v['role'] for v in inf['detected_views']}
    assert {'plan', 'elevation'}.issubset(roles)
    # Envelope span must stay constrained to Ground Floor (10x8), NOT inflated to 32x26 sheet size!
    assert abs(inf['cad_span_x'] - 10.0) < 0.05
    assert abs(inf['cad_span_z'] - 8.0) < 0.05
    # Ground Floor built-up = 64 m², First Floor built-up = 48 m²
    assert abs(inf['builtup_area_m2'] - 64.0) < 0.2
    assert len(inf['floor_plans']) == 2
    assert abs(inf['floor_plans'][1]['builtup_area_m2'] - 48.0) < 0.2
    # Grid lines & bubbles separated cleanly (not turned into walls or corner (10,8) column in cutout!)
    assert inf['grid_lines_filtered_count'] >= 6
    assert len(inf['cad_walls']) == 6
    cad_ox, cad_oz = -inf['cad_span_x'] / 2.0, -inf['cad_span_z'] / 2.0
    assert not any(abs(c['x'] - 10.0) < 0.2 and abs(c['z'] - 8.0) < 0.2 for c in inf['cad_columns'])

    # Elevation heights parsed cleanly
    elev = inf['elevation_specs']
    assert elev['plinth_height_m'] == 0.60
    assert elev['parapet_height_m'] == 1.0
    assert elev['floor_heights_m'] == [3.2, 3.1]
    assert inf['suggested_floors'] == 2

    res = analyze_building_structure({
        'length_m': inf['length_m'], 'width_m': inf['width_m'],
        'floors': inf['suggested_floors'], 'floor_height_m': elev['floor_height_m'],
    })
    bim = generate_bim_elements(res, {
        **inf,
        'floors': 2,
        'level_heights_m': elev['floor_heights_m'],
        'plinth_height_m': elev['plinth_height_m'],
        'parapet_height_m': elev['parapet_height_m'],
    })
    reconcile_analysis_with_bim(res, bim)

    assert abs(bim['builtup_area_m2'] - 112.0) < 0.5
    assert abs(res['grid']['builtup_area_m2'] - 112.0) < 0.5
    assert bim['levels'][1]['rl_m'] == 3.2
    assert bim['levels'][2]['rl_m'] == 6.3

    # Verify zero Level-1 beams float inside the empty L-cutout zone (x > 6.5 and z > 4.5 in local => > 1.5, > 0.5 centered)
    l1_beams = [e for e in bim['elements'] if e['ifc_type'] == 'IfcBeam' and e['level_idx'] == 1]
    for bm in l1_beams:
        cx_w = bm['x'] + bm['dx'] * 0.5
        cz_w = bm['z'] + bm['dz'] * 0.5
        assert not (cx_w > cad_ox + 6.4 and cz_w > cad_oz + 4.4), f'Floating cutout beam detected: {bm}'
    # Setback open terrace parapet generated on lower roof where Ground Floor protrudes beyond First Floor
    assert any('TERRACE-PAR' in e['mark'] for e in bim['elements'])
