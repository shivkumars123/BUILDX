"""
civil_suite/structural_engine.py
IS-456:2000, IS-875 (Part 1 & 2), and IS-1893:2016 preliminary structural
analysis, member sizing, and 3D BIM element generator.
"""
import math
import re
from collections import deque

CONCRETE_FCK = {'M20': 20.0, 'M25': 25.0, 'M30': 30.0, 'M35': 35.0}
STEEL_FY = {'Fe415': 415.0, 'Fe500D': 500.0, 'Fe550': 550.0}
SEISMIC_Z = {'II': 0.10, 'III': 0.16, 'IV': 0.24, 'V': 0.36}


def _round_up(val: float, step: float) -> float:
    return math.ceil(val / step) * step


def analyze_building_structure(params: dict) -> dict:
    """
    Perform preliminary IS-456:2000 structural member design & 3D BIM takeoff.
    Inputs: length_m, width_m, floors, floor_height_m, bay_x_m, bay_y_m,
            concrete_grade, steel_grade, sbc_kpa, live_load_kn_m2,
            wall_load_kn_m, seismic_zone
    """
    length_m = max(3.0, min(120.0, float(params.get('length_m', 15.0))))
    width_m = max(3.0, min(120.0, float(params.get('width_m', 12.0))))
    floors = max(1, min(20, int(params.get('floors', 3))))
    floor_h = max(2.6, min(6.0, float(params.get('floor_height_m', 3.1))))
    bay_x = max(2.5, min(10.0, float(params.get('bay_x_m', 4.5))))
    bay_y = max(2.5, min(10.0, float(params.get('bay_y_m', 4.0))))

    conc_grade = str(params.get('concrete_grade', 'M25')).upper()
    steel_grade = str(params.get('steel_grade', 'Fe500D'))
    if steel_grade.upper() == 'FE415':
        steel_grade = 'Fe415'
    elif steel_grade.upper() == 'FE550':
        steel_grade = 'Fe550'
    else:
        steel_grade = 'Fe500D'

    fck = CONCRETE_FCK.get(conc_grade, 25.0)
    fy = STEEL_FY.get(steel_grade, 500.0)
    sbc = max(60.0, min(800.0, float(params.get('sbc_kpa', 180.0))))
    live_load = max(1.5, min(15.0, float(params.get('live_load_kn_m2', 3.0))))
    wall_load = max(0.0, min(25.0, float(params.get('wall_load_kn_m', 10.5))))
    zone = str(params.get('seismic_zone', 'III')).upper()
    z_factor = SEISMIC_Z.get(zone, 0.16)

    # Grid geometry
    nx = max(1, round(length_m / bay_x))
    ny = max(1, round(width_m / bay_y))
    actual_bay_x = round(length_m / nx, 3)
    actual_bay_y = round(width_m / ny, 3)

    num_cols_per_floor = (nx + 1) * (ny + 1)
    num_beams_x = nx * (ny + 1)
    num_beams_y = ny * (nx + 1)
    num_slabs_per_floor = nx * ny

    # ── 1. Slab Design (IS-456 Cl. 24 & Annex D) ────────────────────────────
    lx = min(actual_bay_x, actual_bay_y)
    ly = max(actual_bay_x, actual_bay_y)
    aspect_ratio = round(ly / lx, 2)
    slab_type = 'Two-Way Slab' if aspect_ratio <= 2.0 else 'One-Way Slab'

    # Basic L/d ratio: ~28 for continuous two-way, ~23 for one-way
    span_d_limit = 28.0 if aspect_ratio <= 2.0 else 23.0
    slab_d_req_mm = (lx * 1000.0) / span_d_limit + 25.0
    slab_thickness_mm = int(max(125, _round_up(slab_d_req_mm, 25)))
    slab_eff_depth_mm = slab_thickness_mm - 25

    dl_slab = (slab_thickness_mm / 1000.0) * 25.0 + 1.5  # self-weight + floor finish (kN/m2)
    wu_slab = 1.5 * (dl_slab + live_load)
    # Approximate bending coefficient alpha_x (IS-456 Table 26 interior panel ~0.047-0.065)
    alpha_x = 0.056 if aspect_ratio <= 2.0 else 0.125
    mux_slab = round(alpha_x * wu_slab * (lx ** 2), 2)  # kN-m/m
    ast_min_slab = 0.0012 * 1000.0 * slab_thickness_mm  # Fe500/Fe415 HYSD 0.12%
    ast_req_slab = max(
        ast_min_slab,
        (mux_slab * 1e6) / (0.87 * fy * 0.90 * slab_eff_depth_mm),
    )
    bar_area_10 = 78.54
    spacing_slab = int(min(300, max(100, math.floor((bar_area_10 / ast_req_slab) * 1000.0 / 25.0) * 25)))
    slab_check = 'PASS' if (lx * 1000.0 / slab_eff_depth_mm) <= 32.0 else 'WARN'

    # ── 2. Beam Design (IS-456 Cl. 22 & 26) ─────────────────────────────────
    beam_span = max(actual_bay_x, actual_bay_y)
    beam_b_mm = int(max(230, _round_up(max(230, beam_span * 45), 25)))
    if beam_b_mm > 350:
        beam_b_mm = 350
    beam_d_mm = int(max(300, _round_up((beam_span * 1000.0) / 12.0, 25)))
    beam_eff_d = beam_d_mm - 35

    trib_width = min(actual_bay_x, actual_bay_y) * 0.5
    beam_sw = (beam_b_mm / 1000.0) * (beam_d_mm / 1000.0) * 25.0
    wu_beam = 1.5 * (beam_sw + wall_load + (dl_slab + live_load) * trib_width)
    mu_beam = round(wu_beam * (beam_span ** 2) / 10.0, 2)  # continuous beam ~ wL^2/10
    vu_beam = round(0.6 * wu_beam * beam_span, 2)

    # Limiting moment Mu,lim
    xu_max_d = 0.48 if fy <= 415 else (0.46 if fy <= 500 else 0.44)
    k_lim = 0.36 * xu_max_d * (1.0 - 0.42 * xu_max_d)
    mu_lim = round(k_lim * fck * beam_b_mm * (beam_eff_d ** 2) / 1e6, 2)

    if mu_beam > mu_lim:
        # Increase beam depth to remain singly reinforced where reasonable
        beam_d_mm = int(_round_up(math.sqrt((mu_beam * 1e6) / (k_lim * fck * beam_b_mm)) + 35, 25))
        beam_eff_d = beam_d_mm - 35
        mu_lim = round(k_lim * fck * beam_b_mm * (beam_eff_d ** 2) / 1e6, 2)

    ast_beam = round(max(
        (0.85 / fy) * beam_b_mm * beam_eff_d,
        (mu_beam * 1e6) / (0.87 * fy * 0.88 * beam_eff_d),
    ), 1)
    n_bars_16 = max(2, math.ceil(ast_beam / 201.06))
    tau_v = round((vu_beam * 1000.0) / (beam_b_mm * beam_eff_d), 2)
    tau_c_max = 2.8 if fck == 20 else (3.1 if fck == 25 else 3.5)
    beam_check = 'PASS' if (mu_beam <= mu_lim * 1.05 and tau_v <= tau_c_max) else 'WARN'

    # ── 3. Column Design (IS-456 Cl. 39.3) ──────────────────────────────────
    trib_area_col = actual_bay_x * actual_bay_y
    col_self_wt_per_floor = 0.30 * 0.30 * floor_h * 25.0
    beam_wt_per_col = (actual_bay_x + actual_bay_y) * (beam_sw + wall_load)
    slab_wt_per_col = trib_area_col * (dl_slab + live_load)
    p_service_col = floors * (col_self_wt_per_floor + beam_wt_per_col + slab_wt_per_col)
    pu_col = round(1.5 * p_service_col, 2)  # kN

    # Target ~1.5% steel (p=0.015): Pu = 0.4*fck*Ac + 0.67*fy*Asc
    req_ag_mm2 = (pu_col * 1000.0) / (0.4 * fck * 0.985 + 0.67 * fy * 0.015)
    col_side = int(max(230, _round_up(math.sqrt(req_ag_mm2), 25)))
    # Keep practical rectangular/square proportion
    col_b_mm = col_side if col_side <= 450 else int(_round_up(col_side * 0.85, 25))
    col_d_mm = int(_round_up(req_ag_mm2 / col_b_mm, 25))
    col_d_mm = max(col_b_mm, min(900, col_d_mm))
    col_ag = col_b_mm * col_d_mm
    asc_col = round(max(0.008 * col_ag, (pu_col * 1000.0 - 0.4 * fck * col_ag) / max(1.0, (0.67 * fy - 0.4 * fck))), 1)
    steel_pct_col = round((asc_col / col_ag) * 100.0, 2)
    n_col_bars = max(4, math.ceil(asc_col / 201.06))
    if n_col_bars % 2 == 1:
        n_col_bars += 1
    col_check = 'PASS' if (col_b_mm >= 230 and steel_pct_col <= 4.0) else 'WARN'

    # ── 4. Isolated Pad Footing Design (IS-456 Cl. 34) ──────────────────────
    p_footing_service = p_service_col * 1.10  # +10% self-weight of footing & backfill
    req_footing_area_m2 = p_footing_service / sbc
    footing_side_m = round(max(1.0, _round_up(math.sqrt(req_footing_area_m2), 0.1)), 2)
    footing_depth_mm = int(max(300, _round_up(200 + (footing_side_m - col_b_mm / 1000.0) * 180, 50)))
    net_soil_pressure = round(p_service_col / (footing_side_m ** 2), 1)
    footing_check = 'PASS' if net_soil_pressure <= sbc else 'WARN'

    # ── 5. Seismic Base Shear (IS-1893:2016 simplified) ─────────────────────
    total_seismic_weight = round(num_cols_per_floor * p_service_col * 0.85, 1)  # kN (DL + 25% LL approx)
    sa_g = 2.5  # medium soil short-period plateau
    r_omrf = 5.0  # SMRF
    ah = round((z_factor / 2.0) * (1.0 / r_omrf) * sa_g, 4)
    base_shear_kn = round(ah * total_seismic_weight, 1)

    # ── 6. Material Takeoff ─────────────────────────────────────────────────
    slab_vol = floors * length_m * width_m * (slab_thickness_mm / 1000.0)
    total_beam_len = floors * (num_beams_x * actual_bay_x + num_beams_y * actual_bay_y)
    beam_vol = total_beam_len * (beam_b_mm / 1000.0) * (max(0, beam_d_mm - slab_thickness_mm) / 1000.0)
    col_vol = floors * num_cols_per_floor * (col_b_mm / 1000.0) * (col_d_mm / 1000.0) * floor_h
    footing_vol = num_cols_per_floor * (footing_side_m ** 2) * (footing_depth_mm / 1000.0)
    total_concrete_m3 = round(slab_vol + beam_vol + col_vol + footing_vol, 2)

    steel_kg = round(
        slab_vol * 78.0 + beam_vol * 115.0 + col_vol * 155.0 + footing_vol * 65.0,
        1,
    )
    formwork_m2 = round(
        floors * (length_m * width_m)
        + total_beam_len * (2 * (max(0, beam_d_mm - slab_thickness_mm) / 1000.0) + beam_b_mm / 1000.0)
        + floors * num_cols_per_floor * 2 * ((col_b_mm + col_d_mm) / 1000.0) * floor_h
        + num_cols_per_floor * 4 * footing_side_m * (footing_depth_mm / 1000.0),
        1,
    )

    return {
        'inputs': {
            'length_m': length_m,
            'width_m': width_m,
            'floors': floors,
            'floor_height_m': floor_h,
            'bay_x_m': actual_bay_x,
            'bay_y_m': actual_bay_y,
            'nx': nx,
            'ny': ny,
            'concrete_grade': conc_grade,
            'steel_grade': steel_grade,
            'sbc_kpa': sbc,
            'live_load_kn_m2': live_load,
            'seismic_zone': zone,
        },
        'grid': {
            'columns_per_floor': num_cols_per_floor,
            'total_columns': num_cols_per_floor * floors,
            'beams_per_floor': num_beams_x + num_beams_y,
            'slabs_per_floor': num_slabs_per_floor,
            'builtup_area_m2': round(length_m * width_m * floors, 2),
            'builtup_area_sqft': round(length_m * width_m * floors * 10.7639, 1),
        },
        'design': {
            'slab': {
                'type': slab_type,
                'aspect_ratio': aspect_ratio,
                'thickness_mm': slab_thickness_mm,
                'mu_knm_m': mux_slab,
                'rebar': f'10mm φ @ {spacing_slab}mm c/c',
                'status': slab_check,
            },
            'beam': {
                'size_mm': f'{beam_b_mm} × {beam_d_mm}',
                'b_mm': beam_b_mm,
                'd_mm': beam_d_mm,
                'mu_knm': mu_beam,
                'mu_lim_knm': mu_lim,
                'vu_kn': vu_beam,
                'tau_v_mpa': tau_v,
                'rebar': f'{n_bars_16}-16mm φ + 8mm stirrups @ 150mm c/c',
                'status': beam_check,
            },
            'column': {
                'size_mm': f'{col_b_mm} × {col_d_mm}',
                'b_mm': col_b_mm,
                'd_mm': col_d_mm,
                'pu_kn': pu_col,
                'steel_pct': steel_pct_col,
                'rebar': f'{n_col_bars}-16mm φ + 8mm ties @ 175mm c/c',
                'status': col_check,
            },
            'footing': {
                'size_m': f'{footing_side_m} × {footing_side_m} × {footing_depth_mm/1000:.2f}',
                'side_m': footing_side_m,
                'depth_mm': footing_depth_mm,
                'net_pressure_kpa': net_soil_pressure,
                'sbc_kpa': sbc,
                'status': footing_check,
            },
            'seismic': {
                'zone': zone,
                'ah': ah,
                'seismic_weight_kn': total_seismic_weight,
                'base_shear_kn': base_shear_kn,
            },
        },
        'takeoff': {
            'concrete_m3': total_concrete_m3,
            'steel_kg': steel_kg,
            'steel_mt': round(steel_kg / 1000.0, 2),
            'formwork_m2': formwork_m2,
        },
        'assumptions': [
            'Preliminary limit-state sizing per IS-456:2000 & IS-1893:2016 (Zone Factor Z, I=1.0, R=5.0 SMRF, Medium Soil Sa/g=2.5).',
            'Tributary area gravity framing assumed; detailed 3D FEA verification should run in Structural Analysis before IFC issuance.',
            f'Concrete Grade {conc_grade} (fck={fck:.0f} MPa), Rebar {steel_grade} (fy={fy:.0f} MPa), Clear Covers: Slab 20mm, Beam 25mm, Column 40mm, Footing 50mm.',
        ],
    }


def compute_bar_bending_schedule(analysis: dict) -> dict:
    """
    Generate IS-2502:1963 & IS-456:2000 Bar Bending Schedule (BBS) from building structural sizing.
    Uses unit weight w = d^2 / 162.2 kg/m, HYSD development length Ld per IS-456 Cl. 26.2.1.1,
    and 90-deg / 135-deg bend allowances per IS-2502.
    """
    inp = analysis['inputs']
    des = analysis['design']
    grd = analysis['grid']

    fck_grade = inp.get('concrete_grade', 'M25')
    fck = CONCRETE_FCK.get(fck_grade, 25.0)
    fy = STEEL_FY.get(inp.get('steel_grade', 'Fe500D'), 500.0)
    tau_bd_plain = {20.0: 1.2, 25.0: 1.4, 30.0: 1.5, 35.0: 1.7}.get(fck, 1.4)
    tau_bd = tau_bd_plain * 1.6  # IS-456 Cl. 26.2.1.1 +60% for deformed HYSD bars
    ld_factor = (0.87 * fy) / (4.0 * tau_bd)  # Ld / phi ratio

    floors = int(inp['floors'])
    floor_h = float(inp['floor_height_m'])
    nx, ny = int(inp['nx']), int(inp['ny'])
    bx, by = float(inp['bay_x_m']), float(inp['bay_y_m'])
    cols_per_floor = int(grd['columns_per_floor'])
    total_beams = int(grd['beams_per_floor']) * floors

    # 1. Column longitudinal bars (16mm) + Lateral Ties (8mm)
    col_b_m = des['column']['b_mm'] / 1000.0
    col_d_m = des['column']['d_mm'] / 1000.0
    col_cover = 0.040
    n_col_bars = int(str(des['column']['rebar']).split('-')[0])
    dia_col = 16.0
    ld_col_m = (ld_factor * dia_col) / 1000.0
    col_cut_len = round(floors * floor_h + 0.30 + ld_col_m, 3)  # footing L-crank + full height + Ld/lap
    col_count = cols_per_floor * n_col_bars

    tie_dia = 8.0
    tie_a = max(0.10, col_b_m - 2 * col_cover)
    tie_b = max(0.10, col_d_m - 2 * col_cover)
    tie_cut_len = round(2 * (tie_a + tie_b) + 20 * (tie_dia / 1000.0) - 6 * (tie_dia / 1000.0), 3)
    ties_per_col_floor = math.ceil((floor_h - des['beam']['d_mm'] / 1000.0) / 0.175) + 1
    tie_count = cols_per_floor * floors * ties_per_col_floor

    # 2. Beam longitudinal bars (16mm) + Shear Stirrups (8mm)
    beam_b_m = des['beam']['b_mm'] / 1000.0
    beam_d_m = des['beam']['d_mm'] / 1000.0
    beam_cover = 0.025
    n_beam_main = int(str(des['beam']['rebar']).split('-')[0])
    n_beam_top = max(2, math.ceil(n_beam_main * 0.6))
    dia_beam = 16.0
    ld_beam_m = (ld_factor * dia_beam) / 1000.0
    avg_beam_span = ((nx * (ny + 1) * bx) + (ny * (nx + 1) * by)) / max(1, (nx * (ny + 1) + ny * (nx + 1)))
    beam_cut_len = round(avg_beam_span + 2 * ld_beam_m - 4 * (dia_beam / 1000.0), 3)
    beam_bar_count = total_beams * (n_beam_main + n_beam_top)

    stir_a = max(0.10, beam_b_m - 2 * beam_cover)
    stir_b = max(0.10, beam_d_m - 2 * beam_cover)
    stir_cut_len = round(2 * (stir_a + stir_b) + 20 * (tie_dia / 1000.0) - 6 * (tie_dia / 1000.0), 3)
    stirs_per_beam = math.ceil(avg_beam_span / 0.150) + 1
    stir_count = total_beams * stirs_per_beam

    # 3. Slab main + distribution bars (10mm) with alternate crank
    slab_thk_m = des['slab']['thickness_mm'] / 1000.0
    slab_cover = 0.020
    slab_crank_d = max(0.05, slab_thk_m - 2 * slab_cover - 0.010)
    try:
        slab_spacing_mm = int(str(des['slab']['rebar']).split('@')[1].split('mm')[0].strip())
    except Exception:
        slab_spacing_mm = 150
    slab_spacing_m = max(0.10, slab_spacing_mm / 1000.0)
    total_slabs = floors * nx * ny
    slab_x_len = round(bx + 2 * 0.15 + 0.42 * slab_crank_d, 3)
    slab_x_count = total_slabs * (math.ceil(by / slab_spacing_m) + 1)
    slab_y_len = round(by + 2 * 0.15 + 0.42 * slab_crank_d, 3)
    slab_y_count = total_slabs * (math.ceil(bx / slab_spacing_m) + 1)

    # 4. Isolated Pad Footing Mat (12mm both ways @ 150mm c/c)
    foot_side = float(des['footing']['side_m'])
    foot_depth_m = des['footing']['depth_mm'] / 1000.0
    foot_cover = 0.050
    foot_turn = max(0.08, foot_depth_m - 2 * foot_cover)
    foot_cut_len = round((foot_side - 2 * foot_cover) + 2 * foot_turn - 4 * 0.012, 3)
    bars_per_dir = math.ceil((foot_side - 2 * foot_cover) / 0.150) + 1
    foot_count = cols_per_floor * 2 * bars_per_dir

    raw_rows = [
        {
            'mark': 'C-M1', 'member': 'Columns (Longitudinal)', 'dia_mm': 16,
            'shape': 'Straight + Footing L-Bend',
            'formula': f'F*H + 0.30 + Ld ({ld_col_m:.2f}m)',
            'cut_len_m': col_cut_len, 'count': col_count,
        },
        {
            'mark': 'C-ST1', 'member': 'Columns (Lateral Ties)', 'dia_mm': 8,
            'shape': 'Closed Loop (135° Hooks)',
            'formula': '2(a+b) + 20φ - 3(2φ)',
            'cut_len_m': tie_cut_len, 'count': tie_count,
        },
        {
            'mark': 'B-M1', 'member': 'Beams (Top & Bottom)', 'dia_mm': 16,
            'shape': 'Anchored Both Ends (2×Ld)',
            'formula': f'L_span + 2*Ld ({2*ld_beam_m:.2f}m) - 4φ',
            'cut_len_m': beam_cut_len, 'count': beam_bar_count,
        },
        {
            'mark': 'B-ST1', 'member': 'Beams (Shear Stirrups)', 'dia_mm': 8,
            'shape': '2-Leg Closed Stirrup (135°)',
            'formula': '2(a+b) + 20φ - 3(2φ)',
            'cut_len_m': stir_cut_len, 'count': stir_count,
        },
        {
            'mark': 'S-X1', 'member': 'Slabs (Short Span Cranked)', 'dia_mm': 10,
            'shape': 'Bent-Up Crank (+0.42d)',
            'formula': 'Lx + 2*Bearing + 0.42*d',
            'cut_len_m': slab_x_len, 'count': slab_x_count,
        },
        {
            'mark': 'S-Y1', 'member': 'Slabs (Long Span Bars)', 'dia_mm': 10,
            'shape': 'Bent-Up Crank (+0.42d)',
            'formula': 'Ly + 2*Bearing + 0.42*d',
            'cut_len_m': slab_y_len, 'count': slab_y_count,
        },
        {
            'mark': 'F-M1', 'member': 'Pad Footings (Both-Way Mesh)', 'dia_mm': 12,
            'shape': 'U-Shaped Mat',
            'formula': '(S - 2c) + 2*(D - 2c) - 4φ',
            'cut_len_m': foot_cut_len, 'count': foot_count,
        },
    ]

    items = []
    by_dia = {}
    total_kg = 0.0
    for row in raw_rows:
        d = row['dia_mm']
        unit_wt = (d ** 2) / 162.2
        tot_len = round(row['cut_len_m'] * row['count'], 2)
        wt_kg = round(tot_len * unit_wt, 1)
        total_kg += wt_kg
        by_dia[d] = round(by_dia.get(d, 0.0) + wt_kg, 1)
        items.append({**row, 'unit_wt_kg_m': round(unit_wt, 3), 'total_len_m': tot_len, 'weight_kg': wt_kg})

    return {
        'standard': 'IS-2502:1963 & IS-456:2000 Cl. 26.2.1',
        'ld_phi_ratio': round(ld_factor, 1),
        'items': items,
        'summary_by_dia_kg': {f'{k}mm': v for k, v in sorted(by_dia.items())},
        'total_steel_kg': round(total_kg, 1),
        'total_steel_mt': round(total_kg / 1000.0, 2),
    }


def _aabb_overlap(a: dict, b: dict, eps: float = 0.005) -> dict:
    """Return 3D AABB intersection volume details if two BIM elements overlap more than eps (m)."""
    ax0, ay0, az0 = a['x'], a['y'], a['z']
    ax1, ay1, az1 = ax0 + a['dx'], ay0 + a['dy'], az0 + a['dz']
    bx0, by0, bz0 = b['x'], b['y'], b['z']
    bx1, by1, bz1 = bx0 + b['dx'], by0 + b['dy'], bz0 + b['dz']

    ox = min(ax1, bx1) - max(ax0, bx0)
    oy = min(ay1, by1) - max(ay0, by0)
    oz = min(az1, bz1) - max(az0, bz0)
    if ox > eps and oy > eps and oz > eps:
        cx = (max(ax0, bx0) + min(ax1, bx1)) / 2.0
        cy = (max(ay0, by0) + min(ay1, by1)) / 2.0
        cz = (max(az0, bz0) + min(az1, bz1)) / 2.0
        return {
            'x': round(max(ax0, bx0), 3), 'y': round(max(ay0, by0), 3), 'z': round(max(az0, bz0), 3),
            'dx': round(ox, 3), 'dy': round(oy, 3), 'dz': round(oz, 3),
            'center': [round(cx, 2), round(cy, 2), round(cz, 2)],
        }
    return None


def generate_bim_elements(analysis: dict, params: dict = None) -> dict:
    """
    Generate parametric IFC4-aligned 3D BIM elements (Footings, Columns, Beams, Slabs,
    Perimeter/CAD Walls, Stair Core, MEP Shaft), Levels, and Structural Grid Axes.
    """
    params = params or {}
    inp = analysis['inputs']
    des = analysis['design']

    L = float(inp['length_m'])
    W = float(inp['width_m'])
    F = int(inp['floors'])
    H = float(inp['floor_height_m'])
    nx, ny = int(inp['nx']), int(inp['ny'])
    bx, by = L / nx, W / ny
    ox, oz = -L / 2.0, -W / 2.0

    col_w = des['column']['b_mm'] / 1000.0
    col_d = des['column']['d_mm'] / 1000.0
    beam_w = des['beam']['b_mm'] / 1000.0
    beam_d = des['beam']['d_mm'] / 1000.0
    slab_t = des['slab']['thickness_mm'] / 1000.0
    foot_s = float(des['footing']['side_m'])
    foot_d = des['footing']['depth_mm'] / 1000.0
    conc_grade = inp.get('concrete_grade', 'M25')

    x_labels = [chr(65 + i) if i < 26 else f'G{i+1}' for i in range(nx + 1)]
    y_labels = [str(j + 1) for j in range(ny + 1)]

    # Optional synced CAD elements & essential architectural modeling specs
    cad_walls = params.get('cad_walls') if isinstance(params.get('cad_walls'), list) else None
    cad_openings = params.get('cad_openings') if isinstance(params.get('cad_openings'), list) else None
    cad_columns = params.get('cad_columns') if isinstance(params.get('cad_columns'), list) and params.get('cad_columns') else None
    cad_rooms = params.get('cad_rooms') if isinstance(params.get('cad_rooms'), list) and params.get('cad_rooms') else None
    cad_builtup_zones = params.get('builtup_zones') if isinstance(params.get('builtup_zones'), list) and params.get('builtup_zones') else None
    cad_floor_plans = params.get('floor_plans') if isinstance(params.get('floor_plans'), list) and params.get('floor_plans') else None
    cad_grid = params.get('cad_grid') if isinstance(params.get('cad_grid'), dict) else (params.get('grid_axes') if isinstance(params.get('grid_axes'), dict) else None)
    raw_level_heights = params.get('level_heights_m') if isinstance(params.get('level_heights_m'), list) else None
    has_cad_mode = bool(cad_walls or cad_columns or cad_rooms or cad_builtup_zones or cad_floor_plans)

    cad_L = float(params.get('cad_span_x') or L) if has_cad_mode else L
    cad_W = float(params.get('cad_span_z') or W) if has_cad_mode else W
    cad_ox, cad_oz = -cad_L / 2.0, -cad_W / 2.0

    # Per-storey vertical heights (supports elevation/section variable storey heights)
    storey_heights = []
    for fl in range(F):
        fh_val = H
        if raw_level_heights and fl < len(raw_level_heights):
            try:
                fh_val = max(2.4, min(6.5, float(raw_level_heights[fl])))
            except (TypeError, ValueError):
                fh_val = H
        elif raw_level_heights:
            try:
                fh_val = max(2.4, min(6.5, float(raw_level_heights[-1])))
            except (TypeError, ValueError):
                fh_val = H
        storey_heights.append(round(fh_val, 3))

    cum_elevs = [0.0]
    for sh in storey_heights:
        cum_elevs.append(round(cum_elevs[-1] + sh, 3))

    levels = [{'index': 0, 'name': 'Level 0 (Plinth / Foundation)', 'rl_m': 0.0}]
    for fl in range(F):
        lbl = f'Level {fl + 1} (Roof)' if fl == F - 1 else f'Level {fl + 1} (Slab +{cum_elevs[fl + 1]:.2f}m)'
        levels.append({'index': fl + 1, 'name': lbl, 'rl_m': cum_elevs[fl + 1], 'height_m': storey_heights[fl]})

    elements = []

    include_stair = bool(params.get('include_stair', True))
    include_mep = bool(params.get('include_mep', True))
    mep_clash_demo = bool(params.get('mep_clash_demo', False))

    ext_wall_thk = max(0.08, min(0.60, float(params.get('wall_thickness_m', 0.23) or 0.23)))
    int_wall_thk = max(0.06, min(0.45, float(params.get('int_wall_thickness_m', 0.115) or 0.115)))
    plinth_h = max(0.0, min(1.8, float(params.get('plinth_height_m', 0.0) or 0.0)))
    parapet_h = max(0.0, min(1.8, float(params.get('parapet_height_m', 0.0) or 0.0)))
    door_h = max(1.8, min(H - 0.1, float(params.get('door_height_m', 2.10) or 2.10)))
    win_sill = max(0.2, min(1.5, float(params.get('window_sill_m', 0.90) or 0.90)))
    win_h = max(0.4, min(H - win_sill - 0.1, float(params.get('window_height_m', 1.20) or 1.20)))
    roof_type = str(params.get('roof_type', 'flat')).lower()
    if params.get('slab_thickness_m'):
        slab_t = max(0.10, min(0.35, float(params['slab_thickness_m'])))

    def _zone_contains(wx, wz, zones, tol=0.35):
        for zn in zones:
            zx = cad_ox + float(zn.get('x', 0)) - tol
            zz = cad_oz + float(zn.get('z', 0)) - tol
            zdx = float(zn.get('dx', 0)) + 2.0 * tol
            zdz = float(zn.get('dz', 0)) + 2.0 * tol
            if zx <= wx <= zx + zdx and zz <= wz <= zz + zdz:
                return True
        return False

    def _cluster_coords(vals, tol=0.28):
        out = []
        for v in sorted(vals):
            if not out or abs(v - out[-1][-1]) > tol:
                out.append([v])
            else:
                out[-1].append(v)
        return [round(sum(g) / len(g), 3) for g in out]

    def _resolve_floor_plan(fl_idx):
        if cad_floor_plans:
            # Prefer exact matching level_idx, else fallback for repeating typical floors (skipping terrace plans on lower storeys)
            exact = next((fp for fp in cad_floor_plans if int(fp.get('level_idx', -99)) == fl_idx and not fp.get('is_terrace')), None)
            if exact:
                return exact
            if fl_idx == F - 1:
                terr = next((fp for fp in cad_floor_plans if fp.get('is_terrace')), None)
                if terr and not cad_floor_plans[0].get('is_terrace'):
                    pass  # regular upper floor still built unless only terrace exists
            non_terr = [fp for fp in cad_floor_plans if not fp.get('is_terrace')]
            if non_terr:
                return non_terr[min(fl_idx, len(non_terr) - 1)]
            return cad_floor_plans[0]
        return {
            'level_idx': fl_idx,
            'cad_walls': cad_walls,
            'cad_openings': cad_openings,
            'cad_columns': cad_columns,
            'cad_rooms': cad_rooms,
            'builtup_zones': cad_builtup_zones,
            'grid_x': (cad_grid or {}).get('x') if isinstance(cad_grid, dict) else None,
            'grid_z': (cad_grid or {}).get('z') if isinstance(cad_grid, dict) else None,
        }

    base_fp = _resolve_floor_plan(0)
    base_zones = (base_fp.get('cad_rooms') or base_fp.get('builtup_zones')) or [{'x': 0.0, 'z': 0.0, 'dx': cad_L, 'dz': cad_W, 'label': 'Plinth Base'}]
    base_cols = base_fp.get('cad_columns') or cad_columns

    # 1. Footings: exact 2D CAD column positions (level 0 / base floor), else bay grid inside built-up zone
    if base_cols:
        for ci, cc in enumerate(base_cols[:120]):
            cs = max(0.20, float(cc.get('size_m', col_w) or col_w))
            f_side = max(foot_s, cs * 3.0)
            px = cad_ox + float(cc.get('x', 0)) - f_side / 2.0
            pz = cad_oz + float(cc.get('z', 0)) - f_side / 2.0
            elements.append({
                'mark': f'F-C{ci+1}',
                'ifc_type': 'IfcFooting',
                'discipline': 'Structural',
                'level_idx': 0,
                'level': 'Level 0 (Plinth)',
                'x': round(px, 3), 'y': round(-foot_d, 3), 'z': round(pz, 3),
                'dx': round(f_side, 3), 'dy': round(foot_d, 3), 'dz': round(f_side, 3),
                'section': des['footing']['size_m'] + ' m',
                'material': conc_grade,
                'volume_m3': round(f_side * f_side * foot_d, 3),
                'grid_ref': str(cc.get('grid_ref') or f'CAD-Col-{ci+1}'),
            })
    else:
        for i in range(nx + 1):
            for j in range(ny + 1):
                cx_w, cz_w = ox + i * bx, oz + j * by
                if has_cad_mode and not _zone_contains(cx_w, cz_w, base_zones, tol=0.45):
                    continue
                px = cx_w - foot_s / 2.0
                pz = cz_w - foot_s / 2.0
                elements.append({
                    'mark': f'F-{x_labels[i]}{y_labels[j]}',
                    'ifc_type': 'IfcFooting',
                    'discipline': 'Structural',
                    'level_idx': 0,
                    'level': 'Level 0 (Plinth)',
                    'x': round(px, 3), 'y': round(-foot_d, 3), 'z': round(pz, 3),
                    'dx': round(foot_s, 3), 'dy': round(foot_d, 3), 'dz': round(foot_s, 3),
                    'section': des['footing']['size_m'] + ' m',
                    'material': conc_grade,
                    'volume_m3': round(foot_s * foot_s * foot_d, 3),
                    'grid_ref': f'{x_labels[i]}-{y_labels[j]}',
                })

    if plinth_h > 0.05:
        if has_cad_mode and base_zones:
            for ri, rm in enumerate(base_zones[:60]):
                rx = cad_ox + float(rm.get('x', 0)) - 0.12
                rz = cad_oz + float(rm.get('z', 0)) - 0.12
                rdx = float(rm.get('dx', 3.0)) + 0.24
                rdz = float(rm.get('dz', 3.0)) + 0.24
                elements.append({
                    'mark': 'L0-PLINTH' if ri == 0 else f'L0-PLINTH-{ri+1}',
                    'ifc_type': 'IfcSlab',
                    'discipline': 'Architectural',
                    'level_idx': 0,
                    'level': 'Level 0 (Plinth)',
                    'x': round(rx, 3), 'y': round(-plinth_h, 3), 'z': round(rz, 3),
                    'dx': round(rdx, 3), 'dy': round(plinth_h, 3), 'dz': round(rdz, 3),
                    'section': f'{round(plinth_h * 1000)} mm Plinth Masonry / Earth Fill',
                    'material': 'PCC & Compacted Fill',
                    'volume_m3': round(rdx * rdz * plinth_h, 3),
                    'grid_ref': str(rm.get('label') or 'Plinth Base'),
                })
        else:
            elements.append({
                'mark': 'L0-PLINTH',
                'ifc_type': 'IfcSlab',
                'discipline': 'Architectural',
                'level_idx': 0,
                'level': 'Level 0 (Plinth)',
                'x': round(cad_ox - 0.12, 3), 'y': round(-plinth_h, 3), 'z': round(cad_oz - 0.12, 3),
                'dx': round(cad_L + 0.24, 3), 'dy': round(plinth_h, 3), 'dz': round(cad_W + 0.24, 3),
                'section': f'{round(plinth_h * 1000)} mm Plinth Masonry / Earth Fill',
                'material': 'PCC & Compacted Fill',
                'volume_m3': round((cad_L + 0.24) * (cad_W + 0.24) * plinth_h, 3),
                'grid_ref': 'Plinth Base',
            })

    def _emit_oriented_box(mark, ifc_type, disc, lvl_idx, lvl_name, cx, y0, cz, length, height, thk, yaw, section, material, grid_ref):
        ux, uz = math.cos(yaw), math.sin(yaw)
        if abs(uz) < 0.04:
            x0, z0, bdx, bdz, box_yaw = cx - length / 2.0, cz - thk / 2.0, length, thk, 0.0
        elif abs(ux) < 0.04:
            x0, z0, bdx, bdz, box_yaw = cx - thk / 2.0, cz - length / 2.0, thk, length, 0.0
        else:
            x0, z0, bdx, bdz, box_yaw = cx - length / 2.0, cz - thk / 2.0, length, thk, yaw
        elements.append({
            'mark': mark,
            'ifc_type': ifc_type,
            'discipline': disc,
            'level_idx': lvl_idx,
            'level': lvl_name,
            'x': round(x0, 3), 'y': round(y0, 3), 'z': round(z0, 3),
            'dx': round(max(0.04, bdx), 3), 'dy': round(max(0.05, height), 3), 'dz': round(max(0.04, bdz), 3),
            'yaw_rad': round(box_yaw, 4),
            'section': section,
            'material': material,
            'volume_m3': round(max(0.04, length) * max(0.05, height) * max(0.04, thk), 3),
            'grid_ref': grid_ref,
        })

    def _span_inside_zones(x1, z1, x2, z2, zones, tol=0.40):
        for t in (0.25, 0.5, 0.75):
            if not _zone_contains(x1 + (x2 - x1) * t, z1 + (z2 - z1) * t, zones, tol=tol):
                return False
        return True

    level_summary = []
    final_grid_x = [round(ox + i * bx, 3) for i in range(nx + 1)]
    final_grid_z = [round(oz + j * by, 3) for j in range(ny + 1)]
    prev_zones = None

    for fl in range(F):
        H_fl = storey_heights[fl]
        y_base = cum_elevs[fl]
        lvl_name = f'Level {fl + 1}'
        fp = _resolve_floor_plan(fl)

        fp_walls = fp.get('cad_walls') if isinstance(fp.get('cad_walls'), list) else cad_walls
        fp_openings = fp.get('cad_openings') if isinstance(fp.get('cad_openings'), list) else cad_openings
        fp_rooms = fp.get('cad_rooms') if isinstance(fp.get('cad_rooms'), list) and fp.get('cad_rooms') else None
        raw_fp_zones = fp_rooms or (fp.get('builtup_zones') if isinstance(fp.get('builtup_zones'), list) and fp.get('builtup_zones') else None) or cad_builtup_zones
        fp_zones = raw_fp_zones or ([{'x': 0.0, 'z': 0.0, 'dx': cad_L, 'dz': cad_W, 'label': 'Built-Up Plate'}] if has_cad_mode else None)

        raw_fp_cols = fp.get('cad_columns') if isinstance(fp.get('cad_columns'), list) and fp.get('cad_columns') else cad_columns
        fp_cols = None
        if raw_fp_cols:
            if fp_zones:
                fp_cols = [c for c in raw_fp_cols if _zone_contains(cad_ox + float(c.get('x', 0)), cad_oz + float(c.get('z', 0)), fp_zones, tol=0.45)]
            else:
                fp_cols = raw_fp_cols

        # Columns (exact 2D CAD locations if available, else bay grid constrained inside built-up footprint when CAD synced)
        col_h = max(0.5, H_fl - slab_t)
        placed_col_pts = []
        if fp_cols:
            for ci, cc in enumerate(fp_cols[:120]):
                cs_x = max(col_w, float(cc.get('size_m', col_w) or col_w))
                cs_z = max(col_d, float(cc.get('size_m', col_d) or col_d))
                cx_w = cad_ox + float(cc.get('x', 0))
                cz_w = cad_oz + float(cc.get('z', 0))
                placed_col_pts.append((cx_w, cz_w))
                elements.append({
                    'mark': f'L{fl+1}-C-{ci+1}',
                    'ifc_type': 'IfcColumn',
                    'discipline': 'Structural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(cx_w - cs_x / 2.0, 3), 'y': round(y_base, 3), 'z': round(cz_w - cs_z / 2.0, 3),
                    'dx': round(cs_x, 3), 'dy': round(col_h, 3), 'dz': round(cs_z, 3),
                    'section': f'{round(cs_x*1000)}×{round(cs_z*1000)} mm',
                    'material': conc_grade,
                    'volume_m3': round(cs_x * cs_z * col_h, 3),
                    'grid_ref': str(cc.get('grid_ref') or f'CAD-Col-{ci+1}'),
                })
        else:
            for i in range(nx + 1):
                for j in range(ny + 1):
                    cx_w, cz_w = ox + i * bx, oz + j * by
                    if has_cad_mode and fp_zones and not _zone_contains(cx_w, cz_w, fp_zones, tol=0.45):
                        continue
                    placed_col_pts.append((cx_w, cz_w))
                    elements.append({
                        'mark': f'L{fl+1}-C-{x_labels[i]}{y_labels[j]}',
                        'ifc_type': 'IfcColumn',
                        'discipline': 'Structural',
                        'level_idx': fl + 1,
                        'level': lvl_name,
                        'x': round(cx_w - col_w / 2.0, 3), 'y': round(y_base, 3), 'z': round(cz_w - col_d / 2.0, 3),
                        'dx': round(col_w, 3), 'dy': round(col_h, 3), 'dz': round(col_d, 3),
                        'section': des['column']['size_mm'] + ' mm',
                        'material': conc_grade,
                        'volume_m3': round(col_w * col_d * col_h, 3),
                        'grid_ref': f'{x_labels[i]}-{y_labels[j]}',
                    })

        # Beams X & Y — in CAD mode, connect only grid/column spans inside built-up footprint (zero floating setback/grid beams)
        beam_drop = max(0.05, beam_d - slab_t)
        if has_cad_mode and fp_zones:
            fp_gx = [cad_ox + float(v) for v in (fp.get('grid_x') or [])]
            fp_gz = [cad_oz + float(v) for v in (fp.get('grid_z') or [])]
            raw_gx = [p[0] for p in placed_col_pts] + fp_gx
            raw_gz = [p[1] for p in placed_col_pts] + fp_gz
            for zn in fp_zones:
                zx = cad_ox + float(zn.get('x', 0))
                zz = cad_oz + float(zn.get('z', 0))
                raw_gx.extend([zx, zx + float(zn.get('dx', 0))])
                raw_gz.extend([zz, zz + float(zn.get('dz', 0))])
            gx_axes = _cluster_coords(raw_gx, tol=0.28)
            gz_axes = _cluster_coords(raw_gz, tol=0.28)
            if fl == 0 and gx_axes and gz_axes:
                final_grid_x = gx_axes
                final_grid_z = gz_axes

            bx_idx = 0
            for j, gz_v in enumerate(gz_axes):
                lbl_z = y_labels[j] if j < len(y_labels) else str(j + 1)
                row_xs = sorted({x for x in gx_axes if _zone_contains(x, gz_v, fp_zones, tol=0.40)})
                for k in range(len(row_xs) - 1):
                    xa, xb = row_xs[k], row_xs[k + 1]
                    span_x_len = xb - xa
                    if span_x_len >= 0.45 and _span_inside_zones(xa, gz_v, xb, gz_v, fp_zones, tol=0.40):
                        bx_idx += 1
                        elements.append({
                            'mark': f'L{fl+1}-BX-{lbl_z}-{bx_idx}',
                            'ifc_type': 'IfcBeam',
                            'discipline': 'Structural',
                            'level_idx': fl + 1,
                            'level': lvl_name,
                            'x': round(xa, 3), 'y': round(y_base + H_fl - beam_d, 3), 'z': round(gz_v - beam_w / 2.0, 3),
                            'dx': round(span_x_len, 3), 'dy': round(beam_drop, 3), 'dz': round(beam_w, 3),
                            'section': des['beam']['size_mm'] + ' mm',
                            'material': conc_grade,
                            'volume_m3': round(span_x_len * beam_drop * beam_w, 3),
                            'grid_ref': f'Grid {lbl_z}',
                        })

            by_idx = 0
            for i, gx_v in enumerate(gx_axes):
                lbl_x = x_labels[i] if i < len(x_labels) else f'G{i+1}'
                col_zs = sorted({z for z in gz_axes if _zone_contains(gx_v, z, fp_zones, tol=0.40)})
                for k in range(len(col_zs) - 1):
                    za, zb = col_zs[k], col_zs[k + 1]
                    span_z_len = zb - za
                    if span_z_len >= 0.45 and _span_inside_zones(gx_v, za, gx_v, zb, fp_zones, tol=0.40):
                        by_idx += 1
                        elements.append({
                            'mark': f'L{fl+1}-BY-{lbl_x}-{by_idx}',
                            'ifc_type': 'IfcBeam',
                            'discipline': 'Structural',
                            'level_idx': fl + 1,
                            'level': lvl_name,
                            'x': round(gx_v - beam_w / 2.0, 3), 'y': round(y_base + H_fl - beam_d, 3), 'z': round(za, 3),
                            'dx': round(beam_w, 3), 'dy': round(beam_drop, 3), 'dz': round(span_z_len, 3),
                            'section': des['beam']['size_mm'] + ' mm',
                            'material': conc_grade,
                            'volume_m3': round(span_z_len * beam_drop * beam_w, 3),
                            'grid_ref': f'Grid {lbl_x}',
                        })
        else:
            for j in range(ny + 1):
                pz = oz + j * by - beam_w / 2.0
                elements.append({
                    'mark': f'L{fl+1}-BX-{y_labels[j]}',
                    'ifc_type': 'IfcBeam',
                    'discipline': 'Structural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(ox, 3), 'y': round(y_base + H_fl - beam_d, 3), 'z': round(pz, 3),
                    'dx': round(L, 3), 'dy': round(beam_drop, 3), 'dz': round(beam_w, 3),
                    'section': des['beam']['size_mm'] + ' mm',
                    'material': conc_grade,
                    'volume_m3': round(L * beam_drop * beam_w, 3),
                    'grid_ref': f'Grid {y_labels[j]}',
                })
            for i in range(nx + 1):
                px = ox + i * bx - beam_w / 2.0
                elements.append({
                    'mark': f'L{fl+1}-BY-{x_labels[i]}',
                    'ifc_type': 'IfcBeam',
                    'discipline': 'Structural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(px, 3), 'y': round(y_base + H_fl - beam_d, 3), 'z': round(oz, 3),
                    'dx': round(beam_w, 3), 'dy': round(beam_drop, 3), 'dz': round(W, 3),
                    'section': des['beam']['size_mm'] + ' mm',
                    'material': conc_grade,
                    'volume_m3': round(W * beam_drop * beam_w, 3),
                    'grid_ref': f'Grid {x_labels[i]}',
                })

        # Slabs (matched per CAD room / flood-filled built-up zone so cutouts & upper setbacks stay exact)
        fl_area = 0.0
        slab_zones = fp_rooms or (fp_zones if has_cad_mode else None)
        if slab_zones:
            for ri, rm in enumerate(slab_zones[:60]):
                rx = cad_ox + float(rm.get('x', 0)) - 0.12
                rz = cad_oz + float(rm.get('z', 0)) - 0.12
                rdx = float(rm.get('dx', 3.0)) + 0.24
                rdz = float(rm.get('dz', 3.0)) + 0.24
                fl_area += float(rm.get('dx', 0)) * float(rm.get('dz', 0))
                elements.append({
                    'mark': f'L{fl+1}-SLAB-{ri+1}',
                    'ifc_type': 'IfcSlab',
                    'discipline': 'Structural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(rx, 3), 'y': round(y_base + H_fl - slab_t, 3), 'z': round(rz, 3),
                    'dx': round(rdx, 3), 'dy': round(slab_t, 3), 'dz': round(rdz, 3),
                    'section': f"{des['slab']['thickness_mm']} mm {rm.get('label', 'Built-Up Slab')}",
                    'material': conc_grade,
                    'volume_m3': round(rdx * rdz * slab_t, 3),
                    'grid_ref': str(rm.get('label') or 'Built-Up Zone'),
                })
        else:
            fl_area = cad_L * cad_W
            elements.append({
                'mark': f'L{fl+1}-SLAB',
                'ifc_type': 'IfcSlab',
                'discipline': 'Structural',
                'level_idx': fl + 1,
                'level': lvl_name,
                'x': round(cad_ox - 0.15, 3), 'y': round(y_base + H_fl - slab_t, 3), 'z': round(cad_oz - 0.15, 3),
                'dx': round(cad_L + 0.30, 3), 'dy': round(slab_t, 3), 'dz': round(cad_W + 0.30, 3),
                'section': f"{des['slab']['thickness_mm']} mm {des['slab']['type']}",
                'material': conc_grade,
                'volume_m3': round((cad_L + 0.30) * (cad_W + 0.30) * slab_t, 3),
                'grid_ref': 'Full Plate',
            })

        # Step-back open terrace guardrail/parapet if lower floor built-up extends beyond upper floor
        if prev_zones and fp_zones and parapet_h > 0.05:
            prev_area_chk = sum(float(z.get('dx', 0)) * float(z.get('dz', 0)) for z in prev_zones)
            if fl_area < prev_area_chk * 0.90:
                p_thk_step = min(0.20, ext_wall_thk)
                for pzi, pzn in enumerate(prev_zones[:20]):
                    px0 = cad_ox + float(pzn.get('x', 0))
                    pz0 = cad_oz + float(pzn.get('z', 0))
                    pdx = float(pzn.get('dx', 0))
                    pdz = float(pzn.get('dz', 0))
                    edges = [
                        ('N', px0, pz0, pdx, p_thk_step, px0 + pdx * 0.5, pz0 + 0.15),
                        ('S', px0, pz0 + pdz - p_thk_step, pdx, p_thk_step, px0 + pdx * 0.5, pz0 + pdz - 0.15),
                        ('W', px0, pz0, p_thk_step, pdz, px0 + 0.15, pz0 + pdz * 0.5),
                        ('E', px0 + pdx - p_thk_step, pz0, p_thk_step, pdz, px0 + pdx - 0.15, pz0 + pdz * 0.5),
                    ]
                    for tag, ex, ez, edx, edz, mx_c, mz_c in edges:
                        if not _zone_contains(mx_c, mz_c, fp_zones, tol=0.25):
                            elements.append({
                                'mark': f'L{fl}-TERRACE-PAR-{pzi+1}-{tag}',
                                'ifc_type': 'IfcWall',
                                'discipline': 'Architectural',
                                'level_idx': fl,
                                'level': f'Level {fl} Terrace',
                                'x': round(ex, 3), 'y': round(y_base, 3), 'z': round(ez, 3),
                                'dx': round(edx, 3), 'dy': round(parapet_h, 3), 'dz': round(edz, 3),
                                'section': f'{round(p_thk_step * 1000)}mm Setback Terrace Parapet',
                                'material': 'Brick Masonry + Coping',
                                'volume_m3': round(edx * edz * parapet_h, 3),
                                'grid_ref': 'Terrace Setback',
                            })
        prev_zones = fp_zones

        # Walls + Cutout Door/Window Openings + Angled Wall Extrusion
        wall_h = max(0.5, H_fl - slab_t) if fp_walls else max(0.5, H_fl - beam_d - 0.05)
        door_h_fl = min(door_h, wall_h - 0.05) if wall_h > 1.85 else max(0.4, wall_h * 0.8)
        win_sill_fl = min(win_sill, wall_h * 0.4)
        win_h_fl = max(0.35, min(win_h, wall_h - win_sill_fl - 0.08))
        if fp_walls:
            parsed_openings = []
            for oi, op in enumerate((fp_openings or [])[:120]):
                op_kind = str(op.get('kind', 'door')).lower()
                op_w = max(0.4, float(op.get('width', 0.9 if op_kind == 'door' else 1.2) or 0.9))
                ang = float(op.get('angle', 0.0) or 0.0)
                ox1 = cad_ox + float(op.get('x', 0))
                oz1 = cad_oz + float(op.get('z', 0))
                ox2 = ox1 + op_w * math.cos(ang)
                oz2 = oz1 + op_w * math.sin(ang)
                parsed_openings.append({
                    'oi': oi, 'kind': op_kind, 'w': op_w, 'ang': ang,
                    'mx': (ox1 + ox2) * 0.5, 'mz': (oz1 + oz2) * 0.5,
                    'ox1': ox1, 'oz1': oz1, 'matched': False,
                })

            for wi, cw in enumerate(fp_walls[:240]):
                wx1 = cad_ox + float(cw.get('x1', 0))
                wz1 = cad_oz + float(cw.get('z1', 0))
                wx2 = cad_ox + float(cw.get('x2', 0))
                wz2 = cad_oz + float(cw.get('z2', 0))
                vx, vz = wx2 - wx1, wz2 - wz1
                w_len = math.hypot(vx, vz)
                if w_len < 0.08:
                    continue
                ux, uz = vx / w_len, vz / w_len
                yaw = math.atan2(uz, ux)
                if 'is_perim' in cw:
                    is_perim = bool(cw['is_perim'])
                else:
                    is_perim = (
                        (abs(wx1 - cad_ox) < 0.35 and abs(wx2 - cad_ox) < 0.35)
                        or (abs(wx1 - (cad_ox + cad_L)) < 0.35 and abs(wx2 - (cad_ox + cad_L)) < 0.35)
                        or (abs(wz1 - cad_oz) < 0.35 and abs(wz2 - cad_oz) < 0.35)
                        or (abs(wz1 - (cad_oz + cad_W)) < 0.35 and abs(wz2 - (cad_oz + cad_W)) < 0.35)
                    )
                w_thk = float(cw.get('thk') or (ext_wall_thk if is_perim else int_wall_thk))

                wall_cuts = []
                for pop in parsed_openings:
                    if pop['matched']:
                        continue
                    ang_cos = abs(ux * math.cos(pop['ang']) + uz * math.sin(pop['ang']))
                    if ang_cos < 0.85:
                        continue
                    perp = abs((pop['mx'] - wx1) * uz - (pop['mz'] - wz1) * ux)
                    t_mid = (pop['mx'] - wx1) * ux + (pop['mz'] - wz1) * uz
                    if perp <= max(0.45, w_thk * 1.8) and -0.25 <= t_mid <= w_len + 0.25:
                        t0 = max(0.0, t_mid - pop['w'] * 0.5)
                        t1 = min(w_len, t_mid + pop['w'] * 0.5)
                        if t1 - t0 >= 0.30:
                            pop['matched'] = True
                            wall_cuts.append((t0, t1, pop))

                wall_cuts.sort(key=lambda item: item[0])
                cursor = 0.0
                seg_idx = 0
                for t0, t1, pop in wall_cuts:
                    if t0 < cursor:
                        t0 = cursor
                    if t0 - cursor >= 0.08:
                        seg_idx += 1
                        seg_len = t0 - cursor
                        t_c = cursor + seg_len * 0.5
                        _emit_oriented_box(
                            f'L{fl+1}-WALL-{wi+1}-{seg_idx}', 'IfcWall', 'Architectural',
                            fl + 1, lvl_name, wx1 + ux * t_c, y_base, wz1 + uz * t_c,
                            seg_len, wall_h, w_thk, yaw,
                            f'{round(w_thk * 1000)}mm Wall (CAD→3D)', 'AAC / Brick Masonry', 'CAD Plan',
                        )
                    cut_len = t1 - t0
                    if cut_len >= 0.30:
                        t_op_c = (t0 + t1) * 0.5
                        op_cx = wx1 + ux * t_op_c
                        op_cz = wz1 + uz * t_op_c
                        if pop['kind'] == 'door':
                            lintel_h = wall_h - door_h_fl
                            if lintel_h >= 0.08:
                                _emit_oriented_box(
                                    f'L{fl+1}-WLIN-{wi+1}-{pop["oi"]+1}', 'IfcWall', 'Architectural',
                                    fl + 1, lvl_name, op_cx, y_base + door_h_fl, op_cz,
                                    cut_len, lintel_h, w_thk, yaw,
                                    f'{round(w_thk * 1000)}mm Lintel Wall', 'AAC / RCC Lintel', 'CAD Opening Header',
                                )
                            _emit_oriented_box(
                                f'L{fl+1}-DR-{pop["oi"]+1}', 'IfcDoor', 'Architectural',
                                fl + 1, lvl_name, op_cx, y_base, op_cz,
                                cut_len, door_h_fl, min(0.10, w_thk * 0.65), yaw,
                                f'Teakwood Frame Door ({round(cut_len * 1000)}×{round(door_h_fl * 1000)}mm)',
                                'Timber & Hardware', 'CAD Opening',
                            )
                        else:
                            if win_sill_fl >= 0.08:
                                _emit_oriented_box(
                                    f'L{fl+1}-WSIL-{wi+1}-{pop["oi"]+1}', 'IfcWall', 'Architectural',
                                    fl + 1, lvl_name, op_cx, y_base, op_cz,
                                    cut_len, win_sill_fl, w_thk, yaw,
                                    f'{round(w_thk * 1000)}mm Sill Wall', 'AAC / Brick Masonry', 'CAD Window Sill',
                                )
                            lintel_y = win_sill_fl + win_h_fl
                            lintel_h = wall_h - lintel_y
                            if lintel_h >= 0.08:
                                _emit_oriented_box(
                                    f'L{fl+1}-WLIN-{wi+1}-{pop["oi"]+1}', 'IfcWall', 'Architectural',
                                    fl + 1, lvl_name, op_cx, y_base + lintel_y, op_cz,
                                    cut_len, lintel_h, w_thk, yaw,
                                    f'{round(w_thk * 1000)}mm Lintel Wall', 'AAC / RCC Lintel', 'CAD Window Header',
                                )
                            _emit_oriented_box(
                                f'L{fl+1}-WIN-{pop["oi"]+1}', 'IfcWindow', 'Architectural',
                                fl + 1, lvl_name, op_cx, y_base + win_sill_fl, op_cz,
                                cut_len, win_h_fl, min(0.09, w_thk * 0.55), yaw,
                                f'UPVC Glazed Window ({round(cut_len * 1000)}×{round(win_h_fl * 1000)}mm)',
                                'Toughened Glass + UPVC', 'CAD Opening',
                            )
                    cursor = max(cursor, t1)

                if w_len - cursor >= 0.08:
                    seg_len = w_len - cursor
                    t_c = cursor + seg_len * 0.5
                    suffix = f'-{seg_idx+1}' if seg_idx else ''
                    _emit_oriented_box(
                        f'L{fl+1}-WALL-{wi+1}{suffix}', 'IfcWall', 'Architectural',
                        fl + 1, lvl_name, wx1 + ux * t_c, y_base, wz1 + uz * t_c,
                        seg_len, wall_h, w_thk, yaw,
                        f'{round(w_thk * 1000)}mm Wall (CAD→3D)', 'AAC / Brick Masonry', 'CAD Plan',
                    )

            for pop in parsed_openings:
                if pop['matched']:
                    continue
                if pop['kind'] == 'door':
                    _emit_oriented_box(
                        f'L{fl+1}-DR-{pop["oi"]+1}', 'IfcDoor', 'Architectural',
                        fl + 1, lvl_name, pop['mx'], y_base, pop['mz'],
                        pop['w'], door_h_fl, min(0.10, ext_wall_thk * 0.65), pop['ang'],
                        f'Teakwood Frame Door ({round(pop["w"] * 1000)}×{round(door_h_fl * 1000)}mm)',
                        'Timber & Hardware', 'CAD Opening',
                    )
                else:
                    _emit_oriented_box(
                        f'L{fl+1}-WIN-{pop["oi"]+1}', 'IfcWindow', 'Architectural',
                        fl + 1, lvl_name, pop['mx'], y_base + win_sill_fl, pop['mz'],
                        pop['w'], win_h_fl, min(0.09, ext_wall_thk * 0.55), pop['ang'],
                        f'UPVC Glazed Window ({round(pop["w"] * 1000)}×{round(win_h_fl * 1000)}mm)',
                        'Toughened Glass + UPVC', 'CAD Opening',
                    )
        else:
            perim_walls = [
                (f'L{fl+1}-W-N', ox, oz, L, ext_wall_thk),
                (f'L{fl+1}-W-S', ox, oz + W - ext_wall_thk, L, ext_wall_thk),
                (f'L{fl+1}-W-W', ox, oz + ext_wall_thk, ext_wall_thk, max(0.2, W - 2 * ext_wall_thk)),
                (f'L{fl+1}-W-E', ox + L - ext_wall_thk, oz + ext_wall_thk, ext_wall_thk, max(0.2, W - 2 * ext_wall_thk)),
            ]
            for wm, wx, wz, wdx, wdz in perim_walls:
                elements.append({
                    'mark': wm,
                    'ifc_type': 'IfcWall',
                    'discipline': 'Architectural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(wx, 3), 'y': round(y_base, 3), 'z': round(wz, 3),
                    'dx': round(wdx, 3), 'dy': round(wall_h, 3), 'dz': round(wdz, 3),
                    'section': f'{round(ext_wall_thk * 1000)}mm Exterior Composite Wall',
                    'material': 'Brick + 15mm Plaster',
                    'volume_m3': round(wdx * wdz * wall_h, 3),
                    'grid_ref': 'Perimeter',
                })

        # Stair Core: place inside CAD stair-labelled room if detected, else parametric bay core when no CAD plan
        if include_stair and fl < F:
            stair_room = None
            chk_rooms = fp_rooms or cad_rooms
            if chk_rooms:
                stair_room = next((r for r in chk_rooms if 'stair' in str(r.get('label', '')).lower()), None)
            if stair_room:
                st_w = round(max(1.2, float(stair_room.get('dx', 2.2)) * 0.8), 3)
                st_l = round(max(1.8, float(stair_room.get('dz', 3.4)) * 0.85), 3)
                st_x = round(cad_ox + float(stair_room.get('x', 0)) + (float(stair_room.get('dx', st_w)) - st_w) * 0.5, 3)
                st_z = round(cad_oz + float(stair_room.get('z', 0)) + (float(stair_room.get('dz', st_l)) - st_l) * 0.5, 3)
                elements.append({
                    'mark': f'L{fl+1}-STAIR',
                    'ifc_type': 'IfcStair',
                    'discipline': 'Architectural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': st_x, 'y': round(y_base, 3), 'z': st_z,
                    'dx': st_w, 'dy': round(H_fl, 3), 'dz': st_l,
                    'section': f'Dog-Legged RCC Stair ({st_w}m × {st_l}m)',
                    'material': conc_grade,
                    'volume_m3': round(st_w * st_l * 0.18, 3),
                    'grid_ref': str(stair_room.get('label') or 'Stair Core'),
                })
            elif not fp_walls:
                st_w = round(min(2.2, bx * 0.55), 3)
                st_l = round(min(3.4, by * 0.72), 3)
                st_x = round(ox + (nx - 0.5) * bx - st_w / 2.0, 3)
                st_z = round(oz + (ny - 0.5) * by - st_l / 2.0, 3)
                elements.append({
                    'mark': f'L{fl+1}-STAIR',
                    'ifc_type': 'IfcStair',
                    'discipline': 'Architectural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': st_x, 'y': round(y_base, 3), 'z': st_z,
                    'dx': st_w, 'dy': round(H_fl, 3), 'dz': st_l,
                    'section': f'Dog-Legged RCC Stair ({st_w}m × {st_l}m)',
                    'material': conc_grade,
                    'volume_m3': round(st_w * st_l * 0.18, 3),
                    'grid_ref': f'Bay {x_labels[-2]}-{y_labels[-2]}',
                })

        level_summary.append({
            'level_idx': fl + 1,
            'level': lvl_name,
            'height_m': H_fl,
            'rl_top_m': cum_elevs[fl + 1],
            'builtup_area_m2': round(fl_area, 2),
        })

    # Optional Roof Parapet Wall & Pitched Roof above top slab (tightened to top floor envelope)
    roof_y = cum_elevs[-1]
    top_zones = prev_zones or [{'x': 0.0, 'z': 0.0, 'dx': cad_L, 'dz': cad_W}]
    top_min_x = cad_ox + min(float(z.get('x', 0)) for z in top_zones)
    top_min_z = cad_oz + min(float(z.get('z', 0)) for z in top_zones)
    top_max_x = cad_ox + max(float(z.get('x', 0)) + float(z.get('dx', cad_L)) for z in top_zones)
    top_max_z = cad_oz + max(float(z.get('z', 0)) + float(z.get('dz', cad_W)) for z in top_zones)
    top_L = max(1.0, top_max_x - top_min_x)
    top_W = max(1.0, top_max_z - top_min_z)

    if parapet_h > 0.05:
        p_thk = min(0.23, ext_wall_thk)
        parapets = [
            ('ROOF-PARAPET-N', top_min_x - 0.12, top_min_z - 0.12, top_L + 0.24, p_thk),
            ('ROOF-PARAPET-S', top_min_x - 0.12, top_max_z + 0.12 - p_thk, top_L + 0.24, p_thk),
            ('ROOF-PARAPET-W', top_min_x - 0.12, top_min_z - 0.12 + p_thk, p_thk, max(0.2, top_W + 0.24 - 2 * p_thk)),
            ('ROOF-PARAPET-E', top_max_x + 0.12 - p_thk, top_min_z - 0.12 + p_thk, p_thk, max(0.2, top_W + 0.24 - 2 * p_thk)),
        ]
        for pm, px, pz, pdx, pdz in parapets:
            elements.append({
                'mark': pm,
                'ifc_type': 'IfcWall',
                'discipline': 'Architectural',
                'level_idx': F,
                'level': 'Roof Terrace',
                'x': round(px, 3), 'y': round(roof_y, 3), 'z': round(pz, 3),
                'dx': round(pdx, 3), 'dy': round(parapet_h, 3), 'dz': round(pdz, 3),
                'section': f'{round(p_thk * 1000)}mm Parapet Wall ({parapet_h}m ht)',
                'material': 'Brick Masonry + Coping',
                'volume_m3': round(pdx * pdz * parapet_h, 3),
                'grid_ref': 'Roof Edge',
            })
    if roof_type == 'pitched':
        for step in range(4):
            shrink_x = (top_L * 0.18) * step
            shrink_z = (top_W * 0.18) * step
            rw = max(1.0, top_L + 0.6 - 2 * shrink_x)
            rd = max(1.0, top_W + 0.6 - 2 * shrink_z)
            elements.append({
                'mark': f'ROOF-HIP-{step+1}',
                'ifc_type': 'IfcRoof',
                'discipline': 'Architectural',
                'level_idx': F,
                'level': 'Pitched Roof',
                'x': round(top_min_x - 0.3 + shrink_x, 3), 'y': round(roof_y + step * 0.42, 3), 'z': round(top_min_z - 0.3 + shrink_z, 3),
                'dx': round(rw, 3), 'dy': 0.42, 'dz': round(rd, 3),
                'section': f'Sloped Roof Tier {step+1}',
                'material': 'Clay Tile / Truss Roof',
                'volume_m3': round(rw * rd * 0.15, 3),
                'grid_ref': 'Roof',
            })

    # MEP Service Riser Shaft (continuous vertical duct bounded within built-up core)
    if include_mep:
        duct_s = 0.55
        if mep_clash_demo:
            mx = round(ox + min(1, nx) * bx - duct_s / 2.0, 3)
            mz = round(oz + 0.45 * by - duct_s / 2.0, 3)
        elif has_cad_mode and top_zones:
            z0 = top_zones[0]
            mx = round(cad_ox + float(z0.get('x', 0)) + float(z0.get('dx', 3.0)) * 0.45 - duct_s / 2.0, 3)
            mz = round(cad_oz + float(z0.get('z', 0)) + float(z0.get('dz', 3.0)) * 0.45 - duct_s / 2.0, 3)
        else:
            mx = round(ox + 0.45 * bx - duct_s / 2.0, 3)
            mz = round(oz + 0.45 * by - duct_s / 2.0, 3)
        elements.append({
            'mark': 'MEP-SHAFT-1',
            'ifc_type': 'IfcDistributionFlowElement',
            'discipline': 'MEP',
            'level_idx': 0,
            'level': 'All Storeys',
            'x': mx, 'y': 0.0, 'z': mz,
            'dx': duct_s, 'dy': round(roof_y, 3), 'dz': duct_s,
            'section': '550 × 550 mm Plumbing/HVAC Vertical Riser',
            'material': 'GI / uPVC Service Core',
            'volume_m3': round(duct_s * duct_s * roof_y, 3),
            'grid_ref': 'Service Core',
        })

    gx_labels = [chr(65 + i) if i < 26 else f'G{i+1}' for i in range(len(final_grid_x))]
    gz_labels = [str(j + 1) for j in range(len(final_grid_z))]
    total_builtup_m2 = round(sum(ls['builtup_area_m2'] for ls in level_summary), 2)

    return {
        'levels': levels,
        'level_summary': level_summary,
        'builtup_area_m2': total_builtup_m2,
        'grid_axes': {
            'x_labels': gx_labels,
            'y_labels': gz_labels,
            'x_coords': final_grid_x,
            'z_coords': final_grid_z,
        },
        'elements': elements,
        'element_counts': {
            'footings': len([e for e in elements if e['ifc_type'] == 'IfcFooting']),
            'columns': len([e for e in elements if e['ifc_type'] == 'IfcColumn']),
            'beams': len([e for e in elements if e['ifc_type'] == 'IfcBeam']),
            'slabs': len([e for e in elements if e['ifc_type'] == 'IfcSlab' and 'PLINTH' not in e['mark']]),
            'walls': len([e for e in elements if e['ifc_type'] == 'IfcWall']),
            'doors': len([e for e in elements if e['ifc_type'] == 'IfcDoor']),
            'windows': len([e for e in elements if e['ifc_type'] == 'IfcWindow']),
            'total': len(elements),
        },
    }


def reconcile_analysis_with_bim(analysis: dict, bim: dict) -> dict:
    """Align built-up area and column/beam counts with separated CAD floor plates when available."""
    if not isinstance(analysis, dict) or not isinstance(bim, dict):
        return analysis
    grd = analysis.get('grid')
    inp = analysis.get('inputs') or {}
    if isinstance(grd, dict) and bim.get('builtup_area_m2') and float(bim['builtup_area_m2']) > 0:
        b_m2 = round(float(bim['builtup_area_m2']), 2)
        grd['builtup_area_m2'] = b_m2
        grd['builtup_area_sqft'] = round(b_m2 * 10.7639, 1)
        counts = bim.get('element_counts') or {}
        floors = max(1, int(inp.get('floors', 1) or 1))
        if counts.get('columns'):
            grd['total_columns'] = int(counts['columns'])
            grd['columns_per_floor'] = max(1, round(int(counts['columns']) / floors))
    return analysis


def detect_bim_clashes(bim_data: dict, analysis: dict) -> dict:
    """
    Run 3D AABB geometric clash detection & NBC-2016 structural clearance checks across BIM elements.
    """
    elements = bim_data.get('elements', [])
    inp = analysis['inputs']
    des = analysis['design']
    clashes = []

    footings = [e for e in elements if e['ifc_type'] == 'IfcFooting']
    beams = [e for e in elements if e['ifc_type'] == 'IfcBeam']
    cols = [e for e in elements if e['ifc_type'] == 'IfcColumn']
    meps = [e for e in elements if e['ifc_type'] == 'IfcDistributionFlowElement']
    stairs = [e for e in elements if e['ifc_type'] == 'IfcStair']

    # 1. Footing vs Footing Overlap
    for i in range(len(footings)):
        for j in range(i + 1, len(footings)):
            ov = _aabb_overlap(footings[i], footings[j])
            if ov:
                clashes.append({
                    'id': f'CL-{len(clashes)+1:02d}',
                    'severity': 'CRITICAL',
                    'category': 'Foundation Overlap',
                    'element_a': footings[i]['mark'],
                    'element_b': footings[j]['mark'],
                    'location': f"({ov['center'][0]}m, {ov['center'][2]}m)",
                    'description': f"Isolated pad footings overlap by {ov['dx']}m × {ov['dz']}m.",
                    'resolution': 'Convert overlapping pads to a Combined Footing or Raft Mat Foundation.',
                    'bbox': ov,
                })

    # 2. MEP Riser vs Structural Beam / Column intersection
    for mep in meps:
        for bm in beams:
            ov = _aabb_overlap(mep, bm)
            if ov:
                clashes.append({
                    'id': f'CL-{len(clashes)+1:02d}',
                    'severity': 'CRITICAL',
                    'category': 'MEP vs Structural Beam',
                    'element_a': mep['mark'],
                    'element_b': bm['mark'],
                    'location': f"Level {bm['level_idx']} @ ({ov['center'][0]}m, {ov['center'][2]}m)",
                    'description': f"MEP shaft {mep['mark']} cuts directly through primary RCC beam {bm['mark']}.",
                    'resolution': 'Shift MEP riser off structural gridline (min 300mm clear) or provide sleeved core.',
                    'bbox': ov,
                })
        for col in cols:
            ov = _aabb_overlap(mep, col)
            if ov:
                clashes.append({
                    'id': f'CL-{len(clashes)+1:02d}',
                    'severity': 'CRITICAL',
                    'category': 'MEP vs Column',
                    'element_a': mep['mark'],
                    'element_b': col['mark'],
                    'location': f"Level {col['level_idx']}",
                    'description': f"MEP riser intersects load-bearing column {col['mark']}.",
                    'resolution': 'Relocate MEP shaft outside column footprint.',
                    'bbox': ov,
                })

    # 3. Staircase vs Primary Grid Beam check
    for st in stairs:
        for bm in beams:
            if bm['level_idx'] == st['level_idx']:
                ov = _aabb_overlap(st, bm)
                if ov:
                    clashes.append({
                        'id': f'CL-{len(clashes)+1:02d}',
                        'severity': 'CRITICAL',
                        'category': 'Stair Core vs Beam',
                        'element_a': st['mark'],
                        'element_b': bm['mark'],
                        'location': f"Level {bm['level_idx']}",
                        'description': f"Stair flight envelope clashes with {bm['mark']}.",
                        'resolution': 'Frame secondary trimmer beams around stair opening.',
                        'bbox': ov,
                    })

    # 4. Headroom clearance under deepest beam (NBC-2016 minimum 2.40 m clear in habitable bays)
    clear_headroom = round(float(inp['floor_height_m']) - (des['beam']['d_mm'] / 1000.0), 3)
    if clear_headroom < 2.40:
        sev = 'CRITICAL' if clear_headroom < 2.15 else 'WARNING'
        clashes.append({
            'id': f'CL-{len(clashes)+1:02d}',
            'severity': sev,
            'category': 'Beam Soffit Headroom',
            'element_a': 'Floor Slab Ceiling',
            'element_b': 'L1-BX-1 Beam Soffit',
            'location': 'Typical Floor Soffit',
            'description': f'Clear soffit headroom is {clear_headroom:.2f}m (below NBC-2016 2.40m guideline).',
            'resolution': 'Increase floor-to-floor height or widen beam to reduce structural depth.',
            'bbox': {'x': -1.0, 'y': 0.0, 'z': -1.0, 'dx': 2.0, 'dy': clear_headroom, 'dz': 2.0, 'center': [0, 1.0, 0]},
        })

    critical_n = sum(1 for c in clashes if c['severity'] == 'CRITICAL')
    warning_n = sum(1 for c in clashes if c['severity'] == 'WARNING')
    return {
        'status': 'CLASH_FOUND' if critical_n > 0 else ('WARNING' if warning_n > 0 else 'CLEAR'),
        'total_clashes': len(clashes),
        'critical_count': critical_n,
        'warning_count': warning_n,
        'clear_headroom_m': clear_headroom,
        'clashes': clashes,
    }


_CAD_IGNORED_LAYERS = (
    'dim', 'anno', 'defpoints', 'furn', 'fitout', 'text', 'note',
    'title', 'border', 'frame', 'viewport', 'hatch', 'tree', 'plant',
    'car', 'sanitary', 'plumb', 'elec',
)
_CAD_GRID_LAYERS = ('grid', 'axis', 's-grid', 'center', 'centre', 'centerline', 'centreline', 'c-line')
_CAD_BOUNDARY_LAYERS = ('plot', 'site', 'bound', 'setback', 'compound', 'property', 'prop', 'road', 'pave')
_CAD_BEAM_LAYERS = ('beam', 's-beam', 'plinth-beam', 'lintel')
_CAD_ELEV_LAYERS = ('elev', 'facade', 'a-elev')
_CAD_SEC_LAYERS = ('sec', 'section', 'a-sec')


def _cad_layer_role(layer_str: str) -> str:
    l = str(layer_str or '').lower().strip()
    if not l or l == '0':
        return 'general'
    if any(k in l for k in _CAD_ELEV_LAYERS):
        return 'elev'
    if any(k in l for k in _CAD_SEC_LAYERS):
        return 'sec'
    if l == 'cl' or any(k in l for k in _CAD_GRID_LAYERS):
        return 'grid'
    if any(k in l for k in _CAD_BOUNDARY_LAYERS):
        return 'boundary'
    if any(k in l for k in _CAD_BEAM_LAYERS):
        return 'beam'
    if any(k in l for k in ('col', 'pil', 'pier', 's-col')):
        return 'column'
    if 'door' in l:
        return 'door'
    if 'win' in l or 'glaz' in l:
        return 'window'
    if any(k in l for k in ('wall', 'wl', 'part', 'masonry')):
        return 'wall'
    if any(k in l for k in _CAD_IGNORED_LAYERS):
        return 'ignore'
    return 'general'


def _cad_entity_bbox(e: dict):
    t = str(e.get('type', '')).lower()
    if t == 'room':
        x, y = float(e.get('x', 0)), float(e.get('y', 0))
        w, h = abs(float(e.get('w', 0))), abs(float(e.get('h', 0)))
        return (x, y, x + w, y + h)
    if t in ('wall', 'line', 'dim'):
        x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
        x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    if t == 'polyline':
        pts = []
        for p in (e.get('points') or []):
            if isinstance(p, dict) and 'x' in p and 'y' in p:
                pts.append((float(p['x']), float(p['y'])))
            elif isinstance(p, (list, tuple)) and len(p) >= 2:
                pts.append((float(p[0]), float(p[1])))
        if not pts:
            return None
        pxs = [p[0] for p in pts]
        pys = [p[1] for p in pts]
        return (min(pxs), min(pys), max(pxs), max(pys))
    if t == 'column':
        x, y = float(e.get('x', 0)), float(e.get('y', 0))
        hs = float(e.get('size', e.get('width', 0.30)) or 0.30) * 0.5
        return (x - hs, y - hs, x + hs, y + hs)
    if t in ('door', 'window'):
        x, y = float(e.get('x', 0)), float(e.get('y', 0))
        w = float(e.get('width', 0.9) or 0.9)
        ang = float(e.get('angle', 0.0) or 0.0)
        x2, y2 = x + w * math.cos(ang), y + w * math.sin(ang)
        return (min(x, x2), min(y, y2), max(x, x2), max(y, y2))
    if t in ('circle', 'arc'):
        x, y = float(e.get('x', 0)), float(e.get('y', 0))
        r = max(0.05, float(e.get('r', 0.15) or 0.15))
        return (x - r, y - r, x + r, y + r)
    if t == 'text':
        x, y = float(e.get('x', 0)), float(e.get('y', 0))
        return (x, y, x + 0.1, y + 0.1)
    return None


def _cluster_cad_views(entities: list) -> list:
    """Partition multi-view 2D CAD sheets into spatial viewport clusters and attach labels."""
    geom_items = []
    text_items = []
    raw_items = []

    for e in entities:
        if not isinstance(e, dict):
            continue
        t = str(e.get('type', '')).lower()
        role = _cad_layer_role(e.get('layer', ''))
        bbox = _cad_entity_bbox(e)
        if not bbox:
            continue
        raw_items.append((e, t, role, bbox))
        if t == 'text':
            txt = str(e.get('text', '') or '').strip()
            if txt:
                text_items.append({'e': e, 'text': txt, 'x': bbox[0], 'y': bbox[1]})
            continue
        is_arch = t in ('room', 'wall', 'door', 'window', 'column')
        if not is_arch and (role == 'ignore' or t == 'dim'):
            continue
        geom_items.append({'e': e, 't': t, 'role': role, 'bbox': bbox})

    if not geom_items:
        # Retry unfiltered except pure text if everything lived on ignored layers
        for e, t, role, bbox in raw_items:
            if t != 'text':
                geom_items.append({'e': e, 't': t, 'role': role, 'bbox': bbox})

    if not geom_items:
        return []

    # Exclude sheet-wide titleblock frames wrapping smaller disjoint drawings
    if len(geom_items) >= 8:
        all_xmin = min(g['bbox'][0] for g in geom_items)
        all_ymin = min(g['bbox'][1] for g in geom_items)
        all_xmax = max(g['bbox'][2] for g in geom_items)
        all_ymax = max(g['bbox'][3] for g in geom_items)
        sheet_w = max(1.0, all_xmax - all_xmin)
        sheet_h = max(1.0, all_ymax - all_ymin)
        if sheet_w > 28.0 or sheet_h > 24.0:
            geom_items = [
                g for g in geom_items
                if not (
                    g['t'] in ('polyline', 'line', 'wall')
                    and (g['bbox'][2] - g['bbox'][0]) > sheet_w * 0.90
                    and (g['bbox'][3] - g['bbox'][1]) > sheet_h * 0.90
                )
            ] or geom_items

    n = len(geom_items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj

    pad = 1.45
    for i in range(n):
        ax0, ay0, ax1, ay1 = geom_items[i]['bbox']
        ax0 -= pad; ay0 -= pad; ax1 += pad; ay1 += pad
        for j in range(i + 1, n):
            bx0, by0, bx1, by1 = geom_items[j]['bbox']
            if ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1:
                union(i, j)

    groups = {}
    for i, item in enumerate(geom_items):
        groups.setdefault(find(i), []).append(item)

    clusters = []
    for gid, items in groups.items():
        xmin = min(g['bbox'][0] for g in items)
        ymin = min(g['bbox'][1] for g in items)
        xmax = max(g['bbox'][2] for g in items)
        ymax = max(g['bbox'][3] for g in items)
        clusters.append({
            'id': len(clusters) + 1,
            'items': items,
            'entities': [g['e'] for g in items],
            'bbox': (xmin, ymin, xmax, ymax),
            'texts': [],
        })

    # Discard tiny disconnected noise dots (< 0.35m) when substantial views exist
    real_clusters = [
        c for c in clusters
        if (c['bbox'][2] - c['bbox'][0] >= 0.8 or c['bbox'][3] - c['bbox'][1] >= 0.8)
        or any(g['t'] in ('room', 'column', 'door', 'window') for g in c['items'])
    ]
    if real_clusters:
        clusters = real_clusters

    for tx in text_items:
        best_c = None
        best_score = 1e9
        for c in clusters:
            x0, y0, x1, y1 = c['bbox']
            span = max(x1 - x0, y1 - y0, 3.0)
            margin = max(4.5, 0.32 * span)
            dx = max(0.0, x0 - tx['x'], tx['x'] - x1)
            dy = max(0.0, y0 - tx['y'], tx['y'] - y1)
            dist = math.hypot(dx, dy)
            if dist <= margin:
                # Prefer cluster whose X-band matches caption text directly above/below
                score = dist - (0.6 if x0 - 1.0 <= tx['x'] <= x1 + 1.0 else 0.0)
                if score < best_score:
                    best_score = score
                    best_c = c
        if best_c is not None:
            best_c['texts'].append(tx)
            best_c['entities'].append(tx['e'])

    return clusters


def _classify_cad_cluster(cluster: dict, idx: int) -> dict:
    """Classify a spatial CAD viewport into plan / elevation / section / framing with floor level order."""
    items = cluster['items']
    texts = [t['text'] for t in cluster['texts']]
    joined = ' \n '.join(texts).lower()

    elev_layers = sum(1 for g in items if g['role'] == 'elev')
    sec_layers = sum(1 for g in items if g['role'] == 'sec')
    grid_layers = sum(1 for g in items if g['role'] in ('grid', 'column', 'beam'))
    has_arch_plan = any(g['t'] in ('room', 'door', 'window') for g in items)
    total = max(1, len(items))

    datum_hits = re.findall(r'[+-]\s*\d+\.\d{1,3}', joined)
    has_elev_words = bool(re.search(r'\b(?:front|rear|back|left|right|north|south|east|west|side)?\s*elev(?:ation)?\b|\bfacade\b', joined))
    has_sec_words = bool(re.search(r'\b(?:cross\s*)?sec(?:tion)?(?:\s+[a-z0-9]+-[a-z0-9]+)?\b', joined))
    has_framing_words = bool(re.search(r'\b(?:column|beam|cent(?:re|er)\s*line|framing|footing|foundation|structural)\s*(?:layout|plan|grid)?\b', joined))
    has_plan_words = bool(re.search(r'\b(?:ground|gf|stilt|parking|first|ff|1st|second|2nd|third|3rd|fourth|4th|typical|terrace|roof|mumty|basement|floor)\s*(?:plan|lvl|level)?\b|\bfloor\s*plan\b', joined))

    if has_sec_words or (sec_layers / total >= 0.25 and not has_arch_plan):
        role = 'section'
    elif has_elev_words or (elev_layers / total >= 0.25 and not has_arch_plan) or (
        not has_arch_plan and not has_plan_words and len(datum_hits) >= 2 and re.search(r'\b(?:ffl|ssl|tos|rl|gl|pl|plinth|parapet|terrace)\b', joined)
    ):
        role = 'elevation'
    elif has_framing_words and not has_plan_words and not has_arch_plan:
        role = 'framing'
    elif has_plan_words or has_arch_plan:
        role = 'plan'
    elif grid_layers / total >= 0.55 and len(items) >= 4:
        role = 'framing'
    else:
        role = 'plan'

    level_order = idx
    level_label = f'Floor {idx + 1}'
    is_terrace = False
    if role == 'plan':
        if re.search(r'\bbasement\b', joined):
            level_order, level_label = -1, 'Basement'
        elif re.search(r'\b(?:ground|gf|stilt|parking)\b', joined):
            level_order, level_label = 0, 'Ground Floor'
        elif re.search(r'\b(?:first|ff|1st|level\s*2)\b', joined):
            level_order, level_label = 1, 'First Floor'
        elif re.search(r'\b(?:second|sf|2nd|level\s*3)\b', joined):
            level_order, level_label = 2, 'Second Floor'
        elif re.search(r'\b(?:third|3rd|level\s*4)\b', joined):
            level_order, level_label = 3, 'Third Floor'
        elif re.search(r'\b(?:terrace|roof|mumty)\b', joined):
            level_order, level_label, is_terrace = 99, 'Terrace / Mumty', True
    elif role == 'elevation':
        level_label = 'Elevation'
    elif role == 'section':
        level_label = 'Section'
    elif role == 'framing':
        level_label = 'Structural Grid / Framing'

    x0, y0, x1, y1 = cluster['bbox']
    return {
        'id': cluster['id'],
        'role': role,
        'level_order': level_order,
        'label': level_label,
        'is_terrace': is_terrace,
        'bbox': cluster['bbox'],
        'span_x': round(x1 - x0, 3),
        'span_y': round(y1 - y0, 3),
        'texts': texts[:40],
        'entities': cluster['entities'],
        'items': items,
    }


def _to_m_value(num_str: str, unit_hint: str = '') -> float:
    val = abs(float(num_str))
    u = str(unit_hint or '').lower().strip()
    if u == 'mm' or val >= 60.0:
        return val / 1000.0
    if u in ('ft', "'"):
        return val * 0.3048
    if u == 'cm':
        return val / 100.0
    return val


def _extract_elev_sec_specs(elev_clusters: list, sec_clusters: list, all_text_strings: list) -> dict:
    """Parse datum heights, storey heights, plinth, parapet, slab & sill specs from Elevation/Section views."""
    texts = []
    for c in elev_clusters + sec_clusters:
        texts.extend(c.get('texts') or [])
    for s in all_text_strings:
        if any(k in s.lower() for k in ('plinth', 'parapet', 'elev', 'lvl', 'ffl', 'ssl', 'rl ', 'slab', 'lintel', 'sill', 'floor ht', 'floor height')):
            texts.append(s)

    joined = ' \n '.join(texts)
    low = joined.lower()
    specs = {'elevation_sources': len(elev_clusters), 'section_sources': len(sec_clusters)}

    pl_m = re.search(r'(?:plinth|p\.?\s*l\.?)\s*(?:lvl|level|ht|height)?\s*[:=@]?\s*\+?\s*(\d+(?:\.\d+)?)\s*(mm|cm|ft|m|\')?', low)
    if pl_m:
        v = _to_m_value(pl_m.group(1), pl_m.group(2) or '')
        if 0.15 <= v <= 1.8:
            specs['plinth_height_m'] = round(v, 2)

    par_m = re.search(r'(?:parapet|coping)\s*(?:lvl|level|ht|height)?\s*[:=@]?\s*\+?\s*(\d+(?:\.\d+)?)\s*(mm|cm|ft|m|\')?', low)
    if par_m:
        v = _to_m_value(par_m.group(1), par_m.group(2) or '')
        if 0.30 <= v <= 1.8:
            specs['parapet_height_m'] = round(v, 2)

    sl_m = re.search(r'(?:slab\s*(?:thk|thickness)|rcc\s*slab)\s*[:=@]?\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)?', low)
    if sl_m:
        v = _to_m_value(sl_m.group(1), sl_m.group(2) or ('mm' if float(sl_m.group(1)) >= 80 else 'm'))
        if 0.10 <= v <= 0.35:
            specs['slab_thickness_m'] = round(v, 3)

    sill_m = re.search(r'(?:sill\s*(?:lvl|ht|height)?)\s*[:=@]?\s*\+?\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)?', low)
    if sill_m:
        v = _to_m_value(sill_m.group(1), sill_m.group(2) or '')
        if 0.20 <= v <= 1.50:
            specs['window_sill_m'] = round(v, 2)

    lin_m = re.search(r'(?:lintel|door\s*(?:ht|height))\s*(?:lvl)?\s*[:=@]?\s*\+?\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)?', low)
    if lin_m:
        v = _to_m_value(lin_m.group(1), lin_m.group(2) or '')
        if 1.80 <= v <= 3.00:
            specs['door_height_m'] = round(v, 2)

    fh_m = re.search(r'(?:floor\s*to\s*floor|floor\s*(?:ht|height)|storey\s*(?:ht|height)|ceiling\s*(?:ht|height))\s*[:=@]?\s*(\d+(?:\.\d+)?)\s*(mm|cm|ft|m|\')?', low)
    if fh_m:
        v = _to_m_value(fh_m.group(1), fh_m.group(2) or '')
        if 2.60 <= v <= 6.00:
            specs['floor_height_m'] = round(v, 2)

    if any(w in low for w in ('pitched', 'sloped', 'gable', 'hipped')):
        specs['roof_type'] = 'pitched'

    # Parse signed/labelled datum heights (+0.00, +0.45, +3.60, +6.75, +7.65)
    datums = []
    for m in re.finditer(r'(?:lvl|level|ffl|ssl|tos|rl|plinth|ground|gf|ff|first|second|roof|terrace|parapet)?\s*[+-]\s*(\d+\.\d{1,3})\s*(?:m)?', low):
        try:
            v = float(m.group(1))
            if 0.0 <= v <= 65.0:
                datums.append(round(v, 3))
        except ValueError:
            pass
    # Deduplicate datums within 0.08m
    uniq_d = []
    for d in sorted(datums):
        if not uniq_d or abs(d - uniq_d[-1]) > 0.08:
            uniq_d.append(d)

    # Geometric horizontal datum fallback inside Elevation/Section views when numeric texts are sparse
    if len(uniq_d) < 3 and (elev_clusters or sec_clusters):
        ref_c = elev_clusters[0] if elev_clusters else sec_clusters[0]
        c_xmin, c_ymin, c_xmax, c_ymax = ref_c['bbox']
        c_w = max(1.0, c_xmax - c_xmin)
        h_ys = []
        for it in ref_c['items']:
            bx0, by0, bx1, by1 = it['bbox']
            if (by1 - by0) <= 0.12 and (bx1 - bx0) >= c_w * 0.42:
                h_ys.append(round(c_ymax - ((by0 + by1) * 0.5), 3))
        uniq_geo = []
        for hy in sorted(h_ys):
            if not uniq_geo or abs(hy - uniq_geo[-1]) > 0.18:
                uniq_geo.append(hy)
        if len(uniq_geo) >= 2:
            uniq_d = uniq_geo

    if len(uniq_d) >= 2:
        floor_hs = []
        idx_start = 0
        if len(uniq_d) >= 3 and 0.15 <= (uniq_d[1] - uniq_d[0]) <= 1.35:
            specs.setdefault('plinth_height_m', round(uniq_d[1] - uniq_d[0], 2))
            idx_start = 1
        for k in range(idx_start, len(uniq_d) - 1):
            step = round(uniq_d[k + 1] - uniq_d[k], 2)
            if 2.50 <= step <= 5.50:
                floor_hs.append(step)
            elif k == len(uniq_d) - 2 and 0.45 <= step <= 1.50 and floor_hs:
                specs.setdefault('parapet_height_m', step)
        if floor_hs:
            specs['floor_heights_m'] = floor_hs
            specs['suggested_floors'] = len(floor_hs)
            specs.setdefault('floor_height_m', round(sum(floor_hs) / len(floor_hs), 2))

    specs['datum_levels_m'] = uniq_d
    return specs


def _compute_builtup_zones_from_walls(walls: list, openings: list, span_x: float, span_z: float) -> list:
    """Flood-fill enclosed wall cells from outside to isolate exact built-up slab zones vs setbacks/courtyards."""
    if not walls or span_x < 1.0 or span_z < 1.0:
        return [{'x': 0.0, 'z': 0.0, 'dx': round(span_x, 3), 'dz': round(span_z, 3), 'label': 'Built-Up Plate'}]

    raw_xs = [0.0, span_x]
    raw_zs = [0.0, span_z]
    segs = []
    for x1, z1, x2, z2 in walls:
        if math.hypot(x2 - x1, z2 - z1) < 0.25:
            continue
        segs.append((x1, z1, x2, z2))
        if abs(x1 - x2) <= 0.25:
            raw_xs.append((x1 + x2) * 0.5)
        if abs(z1 - z2) <= 0.25:
            raw_zs.append((z1 + z2) * 0.5)
    for op in (openings or []):
        w = float(op.get('width', 0.9) or 0.9)
        ang = float(op.get('angle', 0.0) or 0.0)
        ox1, oz1 = float(op.get('x', 0)), float(op.get('z', 0))
        segs.append((ox1, oz1, ox1 + w * math.cos(ang), oz1 + w * math.sin(ang)))

    def _cluster_axis(vals, tol=0.22):
        out = []
        for v in sorted(vals):
            if not out or abs(v - out[-1][-1]) > tol:
                out.append([v])
            else:
                out[-1].append(v)
        return [round(sum(g) / len(g), 3) for g in out]

    xs_inner = _cluster_axis(raw_xs)
    zs_inner = _cluster_axis(raw_zs)
    if len(xs_inner) < 2 or len(zs_inner) < 2 or len(xs_inner) > 40 or len(zs_inner) > 40:
        return [{'x': 0.0, 'z': 0.0, 'dx': round(span_x, 3), 'dz': round(span_z, 3), 'label': 'Built-Up Plate'}]

    xs_grid = [xs_inner[0] - 2.0] + xs_inner + [xs_inner[-1] + 2.0]
    zs_grid = [zs_inner[0] - 2.0] + zs_inner + [zs_inner[-1] + 2.0]
    nx_c, nz_c = len(xs_grid) - 1, len(zs_grid) - 1

    def _edge_blocked_v(x_val, za, zb):
        edge_len = zb - za
        if edge_len <= 0.08:
            return False
        covered = 0.0
        for x1, z1, x2, z2 in segs:
            if abs(x1 - x_val) <= 0.25 and abs(x2 - x_val) <= 0.25:
                lo, hi = max(za, min(z1, z2)), min(zb, max(z1, z2))
                if hi > lo:
                    covered += (hi - lo)
        return covered >= edge_len * 0.42

    def _edge_blocked_h(z_val, xa, xb):
        edge_len = xb - xa
        if edge_len <= 0.08:
            return False
        covered = 0.0
        for x1, z1, x2, z2 in segs:
            if abs(z1 - z_val) <= 0.25 and abs(z2 - z_val) <= 0.25:
                lo, hi = max(xa, min(x1, x2)), min(xb, max(x1, x2))
                if hi > lo:
                    covered += (hi - lo)
        return covered >= edge_len * 0.42

    visited = [[False] * nz_c for _ in range(nx_c)]
    q = deque([(0, 0)])
    visited[0][0] = True
    while q:
        ci, cj = q.popleft()
        if ci + 1 < nx_c and not visited[ci + 1][cj] and not _edge_blocked_v(xs_grid[ci + 1], zs_grid[cj], zs_grid[cj + 1]):
            visited[ci + 1][cj] = True; q.append((ci + 1, cj))
        if ci - 1 >= 0 and not visited[ci - 1][cj] and not _edge_blocked_v(xs_grid[ci], zs_grid[cj], zs_grid[cj + 1]):
            visited[ci - 1][cj] = True; q.append((ci - 1, cj))
        if cj + 1 < nz_c and not visited[ci][cj + 1] and not _edge_blocked_h(zs_grid[cj + 1], xs_grid[ci], xs_grid[ci + 1]):
            visited[ci][cj + 1] = True; q.append((ci, cj + 1))
        if cj - 1 >= 0 and not visited[ci][cj - 1] and not _edge_blocked_h(zs_grid[cj], xs_grid[ci], xs_grid[ci + 1]):
            visited[ci][cj - 1] = True; q.append((ci, cj - 1))

    # Collect interior unreached cells and merge into horizontal strips then vertical rectangles
    zones = []
    for cj in range(1, nz_c - 1):
        row_runs = []
        run_start = None
        for ci in range(1, nx_c - 1):
            is_inside = not visited[ci][cj]
            if is_inside and run_start is None:
                run_start = xs_grid[ci]
            elif not is_inside and run_start is not None:
                row_runs.append((run_start, xs_grid[ci]))
                run_start = None
        if run_start is not None:
            row_runs.append((run_start, xs_grid[nx_c - 1]))
        for xa, xb in row_runs:
            za, zb = zs_grid[cj], zs_grid[cj + 1]
            if (xb - xa) >= 0.45 and (zb - za) >= 0.45:
                merged = False
                for zn in zones:
                    if abs(zn['x'] - xa) < 0.05 and abs((zn['x'] + zn['dx']) - xb) < 0.05 and abs((zn['z'] + zn['dz']) - za) < 0.05:
                        zn['dz'] = round(zn['dz'] + (zb - za), 3)
                        merged = True
                        break
                if not merged:
                    zones.append({'x': round(xa, 3), 'z': round(za, 3), 'dx': round(xb - xa, 3), 'dz': round(zb - za, 3), 'label': f'Built-Up {len(zones)+1}'})

    if not zones:
        return [{'x': 0.0, 'z': 0.0, 'dx': round(span_x, 3), 'dz': round(span_z, 3), 'label': 'Built-Up Plate'}]
    return zones


def _extract_view_plan_data(entities: list, texts: list = None) -> dict:
    """Parse one plan/framing cluster while isolating structural grid lines & plot boundaries from masonry walls."""
    raw_walls = []
    raw_openings = []
    raw_columns = []
    raw_rooms = []
    raw_grid_segs = []
    raw_beams = []
    raw_circles = []
    boundary_count = 0
    col_count = 0
    room_count = 0

    grid_text_pts = []
    for tx in (texts or []):
        tstr = str(tx.get('text', '') or '').strip()
        if re.match(r'^(?:[A-Z]{1,2}\d?|\d{1,2})$', tstr):
            grid_text_pts.append((float(tx.get('x', 0)), float(tx.get('y', 0)), tstr))

    for pass_unfiltered in (False, True):
        raw_walls.clear(); raw_openings.clear(); raw_columns.clear(); raw_rooms.clear()
        raw_grid_segs.clear(); raw_beams.clear(); raw_circles.clear()
        boundary_count = 0; col_count = 0; room_count = 0

        for e in entities:
            if not isinstance(e, dict):
                continue
            t = str(e.get('type', '')).lower()
            role = _cad_layer_role(e.get('layer', ''))
            is_arch_explicit = t in ('room', 'wall', 'door', 'window', 'column')
            # Never turn grid, plot boundary, elevation, section, or beam annotations into brick walls
            if role in ('grid', 'boundary', 'elev', 'sec', 'beam'):
                if role == 'grid' and t in ('line', 'wall'):
                    x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
                    x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
                    if math.hypot(x2 - x1, y2 - y1) >= 0.8:
                        raw_grid_segs.append((x1, y1, x2, y2))
                elif role == 'boundary':
                    boundary_count += 1
                elif role == 'beam' and t in ('line', 'wall'):
                    raw_beams.append((float(e.get('x1', 0)), float(e.get('y1', 0)), float(e.get('x2', 0)), float(e.get('y2', 0))))
                continue
            if not pass_unfiltered and not is_arch_explicit and role == 'ignore':
                continue

            if t == 'room':
                room_count += 1
                x, y = float(e.get('x', 0)), float(e.get('y', 0))
                w, h = abs(float(e.get('w', 3))), abs(float(e.get('h', 3)))
                if w >= 0.4 and h >= 0.4:
                    raw_rooms.append({'x': x, 'y': y, 'dx': w, 'dz': h, 'label': str(e.get('label') or f'Room {room_count}')[:40]})
                raw_walls.extend([
                    (x, y, x + w, y), (x + w, y, x + w, y + h),
                    (x + w, y + h, x, y + h), (x, y + h, x, y),
                ])
            elif t in ('wall', 'line'):
                x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
                x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
                seg_l = math.hypot(x2 - x1, y2 - y1)
                if role == 'door' and 0.45 <= seg_l <= 3.5:
                    raw_openings.append({'kind': 'door', 'x': x1, 'y': y1, 'width': seg_l, 'angle': math.atan2(y2 - y1, x2 - x1)})
                elif role == 'window' and 0.45 <= seg_l <= 4.0:
                    raw_openings.append({'kind': 'window', 'x': x1, 'y': y1, 'width': seg_l, 'angle': math.atan2(y2 - y1, x2 - x1)})
                elif seg_l >= 0.25:
                    raw_walls.append((x1, y1, x2, y2))
            elif t == 'polyline':
                pts = []
                for p in (e.get('points') or []):
                    if isinstance(p, dict) and 'x' in p and 'y' in p:
                        pts.append((float(p['x']), float(p['y'])))
                    elif isinstance(p, (list, tuple)) and len(p) >= 2:
                        pts.append((float(p[0]), float(p[1])))
                if not pts:
                    continue
                pxs, pys = [pt[0] for pt in pts], [pt[1] for pt in pts]
                bb_w, bb_h = max(pxs) - min(pxs), max(pys) - min(pys)
                if e.get('closed') and (role == 'column' or (0.15 <= bb_w <= 0.95 and 0.15 <= bb_h <= 0.95 and max(bb_w, bb_h) / max(0.05, min(bb_w, bb_h)) <= 2.5)):
                    col_count += 1
                    raw_columns.append({'x': (min(pxs) + max(pxs)) * 0.5, 'y': (min(pys) + max(pys)) * 0.5, 'size_m': round(max(0.23, (bb_w + bb_h) * 0.5), 3)})
                    continue
                for k in range(len(pts) - 1):
                    if math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]) >= 0.25:
                        raw_walls.append((pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]))
                if e.get('closed') and len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) >= 0.25:
                    raw_walls.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1]))
            elif t == 'column':
                col_count += 1
                sz = float(e.get('size', e.get('width', 0.30)) or 0.30)
                raw_columns.append({'x': float(e.get('x', 0)), 'y': float(e.get('y', 0)), 'size_m': round(max(0.20, min(1.5, sz)), 3)})
            elif t in ('door', 'window'):
                raw_openings.append({
                    'kind': t, 'x': float(e.get('x', 0)), 'y': float(e.get('y', 0)),
                    'width': float(e.get('width', 0.9 if t == 'door' else 1.2)), 'angle': float(e.get('angle', 0.0)),
                })
            elif t == 'circle':
                cx, cy, r = float(e.get('x', 0)), float(e.get('y', 0)), float(e.get('r', 0) or 0)
                raw_circles.append({'x': cx, 'y': cy, 'r': r, 'role': role, 'layer': str(e.get('layer', '') or '').lower()})

        if raw_walls or raw_rooms or raw_columns or raw_grid_segs:
            break

    # Identify geometric grid lines on layer '0' (lines anchored to grid-label bubbles OR overhanging perpendicular crossings on BOTH ends)
    if raw_walls:
        label_circles = [
            rc for rc in raw_circles
            if any(math.hypot(rc['x'] - gtx, rc['y'] - gty) <= max(0.75, rc['r'] * 2.2) for gtx, gty, _ in grid_text_pts)
        ]
        # Snapshot horizontal and vertical spans so unlayered double-ended overhang grid lines are separated accurately
        v_lines = [( (x1 + x2) * 0.5, min(y1, y2), max(y1, y2) ) for x1, y1, x2, y2 in raw_walls if abs(x1 - x2) <= 0.08 and abs(y2 - y1) >= 1.2]
        h_lines = [( (y1 + y2) * 0.5, min(x1, x2), max(x1, x2) ) for x1, y1, x2, y2 in raw_walls if abs(y1 - y2) <= 0.08 and abs(x2 - x1) >= 1.2]

        filtered_walls = []
        for w in raw_walls:
            x1, y1, x2, y2 = w
            is_h = abs(y1 - y2) <= 0.08 and abs(x2 - x1) >= 2.0
            is_v = abs(x1 - x2) <= 0.08 and abs(y2 - y1) >= 2.0
            anchored_lbl_circle = any(
                math.hypot(x1 - lc['x'], y1 - lc['y']) <= lc['r'] * 2.1 or math.hypot(x2 - lc['x'], y2 - lc['y']) <= lc['r'] * 2.1
                for lc in label_circles
            )
            double_overhang = False
            if is_h and len(v_lines) >= 2:
                ym = (y1 + y2) * 0.5
                xlo, xhi = min(x1, x2), max(x1, x2)
                crossings = [vx for vx, vy0, vy1 in v_lines if vy0 - 0.1 <= ym <= vy1 + 0.1 and xlo <= vx <= xhi]
                if len(crossings) >= 2 and (min(crossings) - xlo) >= 0.45 and (xhi - max(crossings)) >= 0.45:
                    double_overhang = True
            elif is_v and len(h_lines) >= 2:
                xm = (x1 + x2) * 0.5
                ylo, yhi = min(y1, y2), max(y1, y2)
                crossings = [hy for hy, hx0, hx1 in h_lines if hx0 - 0.1 <= xm <= hx1 + 0.1 and ylo <= hy <= yhi]
                if len(crossings) >= 2 and (min(crossings) - ylo) >= 0.45 and (yhi - max(crossings)) >= 0.45:
                    double_overhang = True

            if (is_h or is_v) and (anchored_lbl_circle or double_overhang):
                raw_grid_segs.append(w)
            else:
                filtered_walls.append(w)
        raw_walls = filtered_walls

    # Classify circular entities after separating geometric grid lines: grid-bubble circles are NOT concrete columns
    for rc in raw_circles:
        is_bubble = False
        for gx1, gy1, gx2, gy2 in raw_grid_segs:
            if math.hypot(rc['x'] - gx1, rc['y'] - gy1) <= max(0.75, rc['r'] * 2.1) or math.hypot(rc['x'] - gx2, rc['y'] - gy2) <= max(0.75, rc['r'] * 2.1):
                is_bubble = True
                break
        if not is_bubble and grid_text_pts:
            for gtx, gty, _ in grid_text_pts:
                if math.hypot(rc['x'] - gtx, rc['y'] - gty) <= max(0.75, rc['r'] * 2.2):
                    is_bubble = True
                    break
        if not is_bubble and 0.08 <= rc['r'] <= 0.65 and (rc['role'] == 'column' or 'struct' in rc['layer'] or rc['layer'] == '0'):
            col_count += 1
            raw_columns.append({'x': rc['x'], 'y': rc['y'], 'size_m': round(max(0.23, rc['r'] * 2.0), 3)})

    # Build strict plan bounding box from built-up walls, rooms, openings & columns (NOT overhanging grid lines or boundary frames!)
    xs, ys = [], []
    for x1, y1, x2, y2 in raw_walls:
        xs.extend([x1, x2]); ys.extend([y1, y2])
    for op in raw_openings:
        w, ang = op['width'], op['angle']
        xs.extend([op['x'], op['x'] + w * math.cos(ang)])
        ys.extend([op['y'], op['y'] + w * math.sin(ang)])
    for col in raw_columns:
        xs.append(col['x']); ys.append(col['y'])
    if not xs or not ys:
        for gx1, gy1, gx2, gy2 in raw_grid_segs:
            xs.extend([gx1, gx2]); ys.extend([gy1, gy2])
    if not xs or not ys:
        raise ValueError('Could not determine plan bounding box from CAD entities.')

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    exact_span_x = round(max(1.0, min(120.0, max_x - min_x)), 3)
    exact_span_y = round(max(1.0, min(120.0, max_y - min_y)), 3)

    seen = set()
    cad_walls = []
    for x1, y1, x2, y2 in raw_walls:
        a = (round(x1 - min_x, 3), round(y1 - min_y, 3))
        b = (round(x2 - min_x, 3), round(y2 - min_y, 3))
        key = tuple(sorted([a, b]))
        if key in seen or a == b:
            continue
        seen.add(key)
        is_perim = (
            (a[0] <= 0.35 and b[0] <= 0.35)
            or (a[0] >= exact_span_x - 0.35 and b[0] >= exact_span_x - 0.35)
            or (a[1] <= 0.35 and b[1] <= 0.35)
            or (a[1] >= exact_span_y - 0.35 and b[1] >= exact_span_y - 0.35)
        )
        cad_walls.append({'x1': a[0], 'z1': a[1], 'x2': b[0], 'z2': b[1], 'is_perim': is_perim})

    cad_openings = [
        {'kind': o['kind'], 'x': round(o['x'] - min_x, 3), 'z': round(o['y'] - min_y, 3), 'width': o['width'], 'angle': o['angle']}
        for o in raw_openings
    ]

    cad_columns = []
    for col in raw_columns:
        nx_c = round(col['x'] - min_x, 3)
        nz_c = round(col['y'] - min_y, 3)
        if not any(math.hypot(c['x'] - nx_c, c['z'] - nz_c) < 0.25 for c in cad_columns):
            cad_columns.append({'x': nx_c, 'z': nz_c, 'size_m': col['size_m']})

    cad_rooms = [
        {'x': round(r['x'] - min_x, 3), 'z': round(r['y'] - min_y, 3), 'dx': round(r['dx'], 3), 'dz': round(r['dz'], 3), 'label': r['label']}
        for r in raw_rooms
    ]

    # Normalized structural grid coordinates cropped to built-up range
    def _uniq_grid(vals, lo, hi):
        sorted_v = sorted(vals)
        out = []
        for v in sorted_v:
            if lo - 0.6 <= v <= hi + 0.6 and (not out or abs(v - out[-1]) > 0.25):
                out.append(round(max(0.0, min(hi, v)), 3))
        return out

    grid_x = _uniq_grid([(gx1 + gx2) * 0.5 - min_x for gx1, gy1, gx2, gy2 in raw_grid_segs if abs(gx1 - gx2) <= 0.12], 0.0, exact_span_x)
    grid_z = _uniq_grid([(gy1 + gy2) * 0.5 - min_y for gx1, gy1, gx2, gy2 in raw_grid_segs if abs(gy1 - gy2) <= 0.12], 0.0, exact_span_y)

    # Built-up zones: use cad_rooms if present, else wall-enclosed flood-fill separating courtyards/setbacks
    builtup_zones = cad_rooms if cad_rooms else _compute_builtup_zones_from_walls(
        [(w['x1'], w['z1'], w['x2'], w['z2']) for w in cad_walls],
        cad_openings,
        exact_span_x,
        exact_span_y,
    )
    builtup_area_m2 = round(sum(float(z.get('dx', 0)) * float(z.get('dz', 0)) for z in builtup_zones), 2)

    # Place grid columns strictly at grid intersections inside built-up footprint when CAD grid lines exist without explicit columns
    if not cad_columns and len(grid_x) >= 2 and len(grid_z) >= 2:
        for xi, gx in enumerate(grid_x):
            for zi, gz in enumerate(grid_z):
                inside = any(
                    zn['x'] - 0.35 <= gx <= zn['x'] + zn['dx'] + 0.35
                    and zn['z'] - 0.35 <= gz <= zn['z'] + zn['dz'] + 0.35
                    for zn in builtup_zones
                )
                if inside:
                    cad_columns.append({
                        'x': gx, 'z': gz, 'size_m': 0.30,
                        'grid_ref': f'{chr(65 + xi) if xi < 26 else f"G{xi+1}"}-{zi+1}',
                    })

    return {
        'raw_origin': (round(min_x, 3), round(min_y, 3)),
        'exact_span_x': exact_span_x,
        'exact_span_z': exact_span_y,
        'room_count': room_count,
        'column_count': len(cad_columns) or col_count,
        'cad_walls': cad_walls[:240],
        'cad_openings': cad_openings[:120],
        'cad_columns': cad_columns[:120],
        'cad_rooms': cad_rooms[:60],
        'builtup_zones': builtup_zones[:60],
        'builtup_area_m2': builtup_area_m2,
        'grid_x': grid_x,
        'grid_z': grid_z,
        'grid_lines_filtered': len(raw_grid_segs),
        'boundary_lines_filtered': boundary_count,
    }


def infer_bim_params_from_cad(entities: list) -> dict:
    """
    Analyze a complete 2D CAD / DXF sheet mindfully: separate spatial views (Plans per floor,
    Elevations, Sections, Framing/Centerline Grids), extract elevation & section heights, isolate
    structural grid & plot boundaries from brick walls, and compute built-up footprint per storey.
    """
    if not isinstance(entities, list) or not entities:
        raise ValueError('No 2D CAD entities found to sync into 3D BIM.')

    all_text_strings = [str(e.get('text', '') or '').strip() for e in entities if isinstance(e, dict) and str(e.get('type', '')).lower() == 'text']
    raw_clusters = _cluster_cad_views(entities)
    if not raw_clusters:
        raise ValueError('Could not determine plan bounding box from CAD entities.')

    classified = [_classify_cad_cluster(c, idx) for idx, c in enumerate(raw_clusters)]
    plan_clusters = [c for c in classified if c['role'] == 'plan']
    elev_clusters = [c for c in classified if c['role'] == 'elevation']
    sec_clusters = [c for c in classified if c['role'] == 'section']
    framing_clusters = [c for c in classified if c['role'] == 'framing']

    if not plan_clusters and framing_clusters:
        plan_clusters = framing_clusters[:1]
        framing_clusters = framing_clusters[1:]
    if not plan_clusters:
        # Sheet only classified everything else -> fall back safely to largest cluster as plan
        largest = max(classified, key=lambda c: len(c['entities']))
        plan_clusters = [largest]

    plan_clusters.sort(key=lambda c: (c['level_order'], c['bbox'][1], c['bbox'][0]))

    parsed_plans = []
    for idx, pc in enumerate(plan_clusters):
        try:
            pdata = _extract_view_plan_data(pc['entities'], raw_clusters[pc['id'] - 1]['texts'])
            pdata['level_idx'] = idx if pc['level_order'] < 90 else len(plan_clusters) - 1
            pdata['level_name'] = pc['label']
            pdata['is_terrace'] = pc['is_terrace']
            pdata['view_id'] = pc['id']
            parsed_plans.append(pdata)
        except ValueError:
            continue

    if not parsed_plans:
        pdata = _extract_view_plan_data(entities, [])
        pdata['level_idx'] = 0
        pdata['level_name'] = 'Ground Floor'
        pdata['is_terrace'] = False
        parsed_plans = [pdata]

    # Merge explicit framing/grid view columns & grid axes into ground plan when separate framing cluster exists
    base = parsed_plans[0]
    if framing_clusters:
        try:
            fr_data = _extract_view_plan_data(framing_clusters[0]['entities'], raw_clusters[framing_clusters[0]['id'] - 1]['texts'])
            if not base['cad_columns'] and fr_data['cad_columns']:
                base['cad_columns'] = fr_data['cad_columns']
                base['column_count'] = len(fr_data['cad_columns'])
            if not base['grid_x'] and fr_data['grid_x']:
                base['grid_x'] = fr_data['grid_x']
            if not base['grid_z'] and fr_data['grid_z']:
                base['grid_z'] = fr_data['grid_z']
        except ValueError:
            pass

    # Align upper floor plans onto Ground Floor grid/envelope (so setback upper floors sit accurately on top)
    base_gx = base.get('grid_x') or []
    base_gz = base.get('grid_z') or []
    for p in parsed_plans[1:]:
        p_gx = p.get('grid_x') or []
        p_gz = p.get('grid_z') or []
        shift_x = round(base_gx[0] - p_gx[0], 3) if (base_gx and p_gx and 0.0 <= base_gx[0] - p_gx[0] <= base['exact_span_x'] * 0.6) else 0.0
        shift_z = round(base_gz[0] - p_gz[0], 3) if (base_gz and p_gz and 0.0 <= base_gz[0] - p_gz[0] <= base['exact_span_z'] * 0.6) else 0.0
        if shift_x or shift_z:
            for w in p['cad_walls']:
                w['x1'] = round(w['x1'] + shift_x, 3); w['x2'] = round(w['x2'] + shift_x, 3)
                w['z1'] = round(w['z1'] + shift_z, 3); w['z2'] = round(w['z2'] + shift_z, 3)
            for op in p['cad_openings']:
                op['x'] = round(op['x'] + shift_x, 3); op['z'] = round(op['z'] + shift_z, 3)
            for col in p['cad_columns']:
                col['x'] = round(col['x'] + shift_x, 3); col['z'] = round(col['z'] + shift_z, 3)
            for zn in p['builtup_zones']:
                zn['x'] = round(zn['x'] + shift_x, 3); zn['z'] = round(zn['z'] + shift_z, 3)
            for rm in p['cad_rooms']:
                rm['x'] = round(rm['x'] + shift_x, 3); rm['z'] = round(rm['z'] + shift_z, 3)
            p['grid_x'] = [round(v + shift_x, 3) for v in p_gx]
            p['grid_z'] = [round(v + shift_z, 3) for v in p_gz]

    elev_sec = _extract_elev_sec_specs(elev_clusters, sec_clusters, all_text_strings)
    exact_span_x = base['exact_span_x']
    exact_span_y = base['exact_span_z']
    span_x = round(max(4.0, min(100.0, exact_span_x)), 1)
    span_y = round(max(4.0, min(100.0, exact_span_y)), 1)

    nx_est = max(1, min(12, len(base['grid_x']) - 1 if len(base['grid_x']) >= 2 else round(span_x / 4.2)))
    ny_est = max(1, min(12, len(base['grid_z']) - 1 if len(base['grid_z']) >= 2 else round(span_y / 3.8)))
    bay_x = round(max(2.5, min(9.0, span_x / nx_est)), 1)
    bay_y = round(max(2.5, min(9.0, span_y / ny_est)), 1)

    detected_views = [
        {
            'id': c['id'],
            'role': c['role'],
            'label': c['label'],
            'span_x': c['span_x'],
            'span_y': c['span_y'],
            'texts': c['texts'][:12],
        }
        for c in classified
    ]
    non_terrace_plans = [p for p in parsed_plans if not p.get('is_terrace')]
    floor_plans_out = []
    for li, p in enumerate(non_terrace_plans):
        p_copy = dict(p)
        p_copy['level_idx'] = li
        p_copy['cad_walls'] = p['cad_walls'][:240]
        p_copy['cad_openings'] = p['cad_openings'][:120]
        p_copy['cad_columns'] = p['cad_columns'][:120]
        p_copy['cad_rooms'] = p['cad_rooms'][:60]
        p_copy['builtup_zones'] = p['builtup_zones'][:60]
        floor_plans_out.append(p_copy)

    # Keep suggested floor count synced when multiple floor plans OR elevation levels exist
    plan_count = len(non_terrace_plans)
    elev_floors = int(elev_sec.get('suggested_floors') or 0)
    suggested_floors = max(1, plan_count, elev_floors) if (plan_count > 1 or elev_floors > 1) else 1

    return {
        'length_m': span_x,
        'width_m': span_y,
        'cad_span_x': exact_span_x,
        'cad_span_z': exact_span_y,
        'bay_x_m': bay_x,
        'bay_y_m': bay_y,
        'room_count': base['room_count'],
        'column_count': base['column_count'],
        'door_count': sum(1 for o in base['cad_openings'] if o['kind'] == 'door'),
        'window_count': sum(1 for o in base['cad_openings'] if o['kind'] == 'window'),
        'cad_walls': base['cad_walls'][:240],
        'cad_openings': base['cad_openings'][:120],
        'cad_columns': base['cad_columns'][:120],
        'cad_rooms': base['cad_rooms'][:60],
        'builtup_zones': base['builtup_zones'][:60],
        'builtup_area_m2': base['builtup_area_m2'],
        'cad_grid': {
            'x': base['grid_x'],
            'z': base['grid_z'],
            'x_labels': [chr(65 + i) if i < 26 else f'G{i+1}' for i in range(len(base['grid_x']))],
            'z_labels': [str(j + 1) for j in range(len(base['grid_z']))],
        },
        'floor_plans': floor_plans_out,
        'detected_views': detected_views,
        'elevation_specs': elev_sec,
        'suggested_floors': suggested_floors,
        'grid_lines_filtered_count': base['grid_lines_filtered'],
        'boundary_lines_filtered_count': base['boundary_lines_filtered'],
    }
