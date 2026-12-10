"""
civil_suite/structural_engine.py
IS-456:2000, IS-875 (Part 1 & 2), and IS-1893:2016 preliminary structural
analysis, member sizing, and 3D BIM element generator.
"""
import math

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

    levels = [{'index': 0, 'name': 'Level 0 (Plinth / Foundation)', 'rl_m': 0.0}]
    for fl in range(F):
        lbl = f'Level {fl + 1} (Roof)' if fl == F - 1 else f'Level {fl + 1} (Slab +{round((fl + 1) * H, 2)}m)'
        levels.append({'index': fl + 1, 'name': lbl, 'rl_m': round((fl + 1) * H, 2)})

    elements = []

    # 1. Footings
    for i in range(nx + 1):
        for j in range(ny + 1):
            px = ox + i * bx - foot_s / 2.0
            pz = oz + j * by - foot_s / 2.0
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

    # Optional synced CAD elements & essential architectural modeling specs
    cad_walls = params.get('cad_walls') if isinstance(params.get('cad_walls'), list) else None
    cad_openings = params.get('cad_openings') if isinstance(params.get('cad_openings'), list) else None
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

    if plinth_h > 0.05:
        elements.append({
            'mark': 'L0-PLINTH',
            'ifc_type': 'IfcSlab',
            'discipline': 'Architectural',
            'level_idx': 0,
            'level': 'Level 0 (Plinth)',
            'x': round(ox - 0.12, 3), 'y': round(-plinth_h, 3), 'z': round(oz - 0.12, 3),
            'dx': round(L + 0.24, 3), 'dy': round(plinth_h, 3), 'dz': round(W + 0.24, 3),
            'section': f'{round(plinth_h * 1000)} mm Plinth Masonry / Earth Fill',
            'material': 'PCC & Compacted Fill',
            'volume_m3': round((L + 0.24) * (W + 0.24) * plinth_h, 3),
            'grid_ref': 'Plinth Base',
        })

    for fl in range(F):
        y_base = fl * H
        lvl_name = f'Level {fl + 1}'

        # Columns
        for i in range(nx + 1):
            for j in range(ny + 1):
                px = ox + i * bx - col_w / 2.0
                pz = oz + j * by - col_d / 2.0
                col_h = H - slab_t
                elements.append({
                    'mark': f'L{fl+1}-C-{x_labels[i]}{y_labels[j]}',
                    'ifc_type': 'IfcColumn',
                    'discipline': 'Structural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(px, 3), 'y': round(y_base, 3), 'z': round(pz, 3),
                    'dx': round(col_w, 3), 'dy': round(col_h, 3), 'dz': round(col_d, 3),
                    'section': des['column']['size_mm'] + ' mm',
                    'material': conc_grade,
                    'volume_m3': round(col_w * col_d * col_h, 3),
                    'grid_ref': f'{x_labels[i]}-{y_labels[j]}',
                })

        # Beams X & Y
        beam_drop = max(0.05, beam_d - slab_t)
        for j in range(ny + 1):
            pz = oz + j * by - beam_w / 2.0
            elements.append({
                'mark': f'L{fl+1}-BX-{y_labels[j]}',
                'ifc_type': 'IfcBeam',
                'discipline': 'Structural',
                'level_idx': fl + 1,
                'level': lvl_name,
                'x': round(ox, 3), 'y': round(y_base + H - beam_d, 3), 'z': round(pz, 3),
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
                'x': round(px, 3), 'y': round(y_base + H - beam_d, 3), 'z': round(oz, 3),
                'dx': round(beam_w, 3), 'dy': round(beam_drop, 3), 'dz': round(W, 3),
                'section': des['beam']['size_mm'] + ' mm',
                'material': conc_grade,
                'volume_m3': round(W * beam_drop * beam_w, 3),
                'grid_ref': f'Grid {x_labels[i]}',
            })

        # Slab
        elements.append({
            'mark': f'L{fl+1}-SLAB',
            'ifc_type': 'IfcSlab',
            'discipline': 'Structural',
            'level_idx': fl + 1,
            'level': lvl_name,
            'x': round(ox - 0.15, 3), 'y': round(y_base + H - slab_t, 3), 'z': round(oz - 0.15, 3),
            'dx': round(L + 0.30, 3), 'dy': round(slab_t, 3), 'dz': round(W + 0.30, 3),
            'section': f"{des['slab']['thickness_mm']} mm {des['slab']['type']}",
            'material': conc_grade,
            'volume_m3': round((L + 0.30) * (W + 0.30) * slab_t, 3),
            'grid_ref': 'Full Plate',
        })

        # Walls (custom CAD-synced walls OR architectural perimeter walls)
        wall_h = max(0.5, H - slab_t) if cad_walls else max(0.5, H - beam_d - 0.05)
        if cad_walls:
            for wi, cw in enumerate(cad_walls[:120]):
                wx1 = float(cw.get('x1', 0)) - L / 2.0
                wz1 = float(cw.get('z1', 0)) - W / 2.0
                wx2 = float(cw.get('x2', 0)) - L / 2.0
                wz2 = float(cw.get('z2', 0)) - W / 2.0
                span_dx = abs(wx2 - wx1)
                span_dz = abs(wz2 - wz1)
                if min(span_dx, span_dz) > 0.35:
                    continue
                is_perim = (abs(wx1 - ox) < 0.35 and abs(wx2 - ox) < 0.35) or (abs(wx1 - (ox + L)) < 0.35 and abs(wx2 - (ox + L)) < 0.35) or (abs(wz1 - oz) < 0.35 and abs(wz2 - oz) < 0.35) or (abs(wz1 - (oz + W)) < 0.35 and abs(wz2 - (oz + W)) < 0.35)
                w_thk = float(cw.get('thk') or (ext_wall_thk if is_perim else int_wall_thk))
                if span_dx >= span_dz:
                    x0 = min(wx1, wx2)
                    z0 = (wz1 + wz2) / 2.0 - w_thk / 2.0
                    wlen_x, wlen_z = max(w_thk, span_dx), w_thk
                else:
                    x0 = (wx1 + wx2) / 2.0 - w_thk / 2.0
                    z0 = min(wz1, wz2)
                    wlen_x, wlen_z = w_thk, max(w_thk, span_dz)
                elements.append({
                    'mark': f'L{fl+1}-WALL-{wi+1}',
                    'ifc_type': 'IfcWall',
                    'discipline': 'Architectural',
                    'level_idx': fl + 1,
                    'level': lvl_name,
                    'x': round(x0, 3), 'y': round(y_base, 3), 'z': round(z0, 3),
                    'dx': round(wlen_x, 3), 'dy': round(wall_h, 3), 'dz': round(wlen_z, 3),
                    'section': f'{round(w_thk * 1000)}mm Wall (CAD→3D)',
                    'material': 'AAC / Brick Masonry',
                    'volume_m3': round(wlen_x * wlen_z * wall_h, 3),
                    'grid_ref': 'CAD Plan',
                })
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

        # Hosted 3D Doors & Windows extruded from 2D CAD openings
        if cad_openings:
            for oi, op in enumerate(cad_openings[:60]):
                op_kind = op.get('kind', 'door')
                op_w = max(0.4, float(op.get('width', 0.9)))
                ang = float(op.get('angle', 0.0))
                ox_c = float(op.get('x', 0)) - L / 2.0
                oz_c = float(op.get('z', 0)) - W / 2.0
                is_horiz = abs(math.cos(ang)) >= abs(math.sin(ang))
                odx = op_w if is_horiz else ext_wall_thk + 0.04
                odz = (ext_wall_thk + 0.04) if is_horiz else op_w
                x_pos = ox_c if is_horiz else (ox_c - odx / 2.0)
                z_pos = (oz_c - odz / 2.0) if is_horiz else oz_c
                if op_kind == 'door':
                    elements.append({
                        'mark': f'L{fl+1}-DR-{oi+1}',
                        'ifc_type': 'IfcDoor',
                        'discipline': 'Architectural',
                        'level_idx': fl + 1,
                        'level': lvl_name,
                        'x': round(x_pos, 3), 'y': round(y_base, 3), 'z': round(z_pos, 3),
                        'dx': round(odx, 3), 'dy': round(door_h, 3), 'dz': round(odz, 3),
                        'section': f'Teakwood Frame Door ({round(op_w * 1000)}×{round(door_h * 1000)}mm)',
                        'material': 'Timber & Hardware',
                        'volume_m3': round(odx * odz * door_h, 3),
                        'grid_ref': 'CAD Opening',
                    })
                else:
                    elements.append({
                        'mark': f'L{fl+1}-WIN-{oi+1}',
                        'ifc_type': 'IfcWindow',
                        'discipline': 'Architectural',
                        'level_idx': fl + 1,
                        'level': lvl_name,
                        'x': round(x_pos, 3), 'y': round(y_base + win_sill, 3), 'z': round(z_pos, 3),
                        'dx': round(odx, 3), 'dy': round(win_h, 3), 'dz': round(odz, 3),
                        'section': f'UPVC Glazed Window ({round(op_w * 1000)}×{round(win_h * 1000)}mm)',
                        'material': 'Toughened Glass + UPVC',
                        'volume_m3': round(odx * odz * win_h, 3),
                        'grid_ref': 'CAD Opening',
                    })

        # Stair Core (placed inside last bay, clear of perimeter beams)
        if include_stair and fl < F:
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
                'dx': st_w, 'dy': round(H, 3), 'dz': st_l,
                'section': f'Dog-Legged RCC Stair ({st_w}m × {st_l}m)',
                'material': conc_grade,
                'volume_m3': round(st_w * st_l * 0.18, 3),
                'grid_ref': f'Bay {x_labels[-2]}-{y_labels[-2]}',
            })

    # Optional Roof Parapet Wall & Pitched Roof above top slab
    roof_y = F * H
    if parapet_h > 0.05:
        p_thk = min(0.23, ext_wall_thk)
        parapets = [
            ('ROOF-PARAPET-N', ox - 0.12, oz - 0.12, L + 0.24, p_thk),
            ('ROOF-PARAPET-S', ox - 0.12, oz + W + 0.12 - p_thk, L + 0.24, p_thk),
            ('ROOF-PARAPET-W', ox - 0.12, oz - 0.12 + p_thk, p_thk, max(0.2, W + 0.24 - 2 * p_thk)),
            ('ROOF-PARAPET-E', ox + L + 0.12 - p_thk, oz - 0.12 + p_thk, p_thk, max(0.2, W + 0.24 - 2 * p_thk)),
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
            shrink_x = (L * 0.18) * step
            shrink_z = (W * 0.18) * step
            rw = max(1.0, L + 0.6 - 2 * shrink_x)
            rd = max(1.0, W + 0.6 - 2 * shrink_z)
            elements.append({
                'mark': f'ROOF-HIP-{step+1}',
                'ifc_type': 'IfcRoof',
                'discipline': 'Architectural',
                'level_idx': F,
                'level': 'Pitched Roof',
                'x': round(ox - 0.3 + shrink_x, 3), 'y': round(roof_y + step * 0.42, 3), 'z': round(oz - 0.3 + shrink_z, 3),
                'dx': round(rw, 3), 'dy': 0.42, 'dz': round(rd, 3),
                'section': f'Sloped Roof Tier {step+1}',
                'material': 'Clay Tile / Truss Roof',
                'volume_m3': round(rw * rd * 0.15, 3),
                'grid_ref': 'Roof',
            })

    # MEP Service Riser Shaft (continuous vertical duct)
    if include_mep:
        # When mep_clash_demo is True, center duct right onto interior Beam Grid 1/B so real clash triggers;
        # otherwise offset cleanly mid-bay away from beam lines.
        duct_s = 0.55
        if mep_clash_demo:
            mx = round(ox + min(1, nx) * bx - duct_s / 2.0, 3)
            mz = round(oz + 0.45 * by - duct_s / 2.0, 3)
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
            'dx': duct_s, 'dy': round(F * H, 3), 'dz': duct_s,
            'section': '550 × 550 mm Plumbing/HVAC Vertical Riser',
            'material': 'GI / uPVC Service Core',
            'volume_m3': round(duct_s * duct_s * F * H, 3),
            'grid_ref': 'Service Core',
        })

    return {
        'levels': levels,
        'grid_axes': {
            'x_labels': x_labels,
            'y_labels': y_labels,
            'x_coords': [round(ox + i * bx, 3) for i in range(nx + 1)],
            'z_coords': [round(oz + j * by, 3) for j in range(ny + 1)],
        },
        'elements': elements,
        'element_counts': {
            'footings': (nx + 1) * (ny + 1),
            'columns': (nx + 1) * (ny + 1) * F,
            'beams': ((ny + 1) + (nx + 1)) * F,
            'slabs': F,
            'walls': len([e for e in elements if e['ifc_type'] == 'IfcWall']),
            'total': len(elements),
        },
    }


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


def infer_bim_params_from_cad(entities: list) -> dict:
    """
    Extract building dimensions, structural bay estimate, and architectural wall segments
    from active 2D CAD Drawing entities (including imported DXF plans) for 3D BIM extrusion.
    """
    if not isinstance(entities, list) or not entities:
        raise ValueError('No 2D CAD entities found to sync into 3D BIM.')

    xs, ys = [], []
    raw_walls = []
    raw_openings = []
    col_count = 0
    room_count = 0

    for e in entities:
        if not isinstance(e, dict):
            continue
        t = str(e.get('type', '')).lower()
        if t == 'room':
            room_count += 1
            x, y = float(e.get('x', 0)), float(e.get('y', 0))
            w, h = float(e.get('w', 3)), float(e.get('h', 3))
            xs.extend([x, x + w])
            ys.extend([y, y + h])
            raw_walls.extend([
                (x, y, x + w, y),
                (x + w, y, x + w, y + h),
                (x + w, y + h, x, y + h),
                (x, y + h, x, y),
            ])
        elif t in ('wall', 'line'):
            x1, y1 = float(e.get('x1', 0)), float(e.get('y1', 0))
            x2, y2 = float(e.get('x2', 0)), float(e.get('y2', 0))
            xs.extend([x1, x2])
            ys.extend([y1, y2])
            if math.hypot(x2 - x1, y2 - y1) >= 0.4:
                raw_walls.append((x1, y1, x2, y2))
        elif t == 'polyline':
            pts = e.get('points') or []
            norm_pts = []
            for p in pts:
                if isinstance(p, dict) and 'x' in p and 'y' in p:
                    norm_pts.append((float(p['x']), float(p['y'])))
                elif isinstance(p, (list, tuple)) and len(p) >= 2:
                    norm_pts.append((float(p[0]), float(p[1])))
            for px, py in norm_pts:
                xs.append(px)
                ys.append(py)
            for k in range(len(norm_pts) - 1):
                raw_walls.append((norm_pts[k][0], norm_pts[k][1], norm_pts[k + 1][0], norm_pts[k + 1][1]))
            if e.get('closed') and len(norm_pts) >= 3:
                raw_walls.append((norm_pts[-1][0], norm_pts[-1][1], norm_pts[0][0], norm_pts[0][1]))
        elif t == 'column':
            col_count += 1
            xs.append(float(e.get('x', 0)))
            ys.append(float(e.get('y', 0)))
        elif t in ('door', 'window'):
            ox_val, oy_val = float(e.get('x', 0)), float(e.get('y', 0))
            xs.append(ox_val)
            ys.append(oy_val)
            raw_openings.append({
                'kind': t,
                'x': ox_val, 'y': oy_val,
                'width': float(e.get('width', 0.9 if t == 'door' else 1.2)),
                'angle': float(e.get('angle', 0.0)),
            })
        elif t in ('circle', 'arc', 'text'):
            xs.append(float(e.get('x', 0)))
            ys.append(float(e.get('y', 0)))

    if not xs or not ys:
        raise ValueError('Could not determine plan bounding box from CAD entities.')

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = round(max(4.0, min(100.0, max_x - min_x)), 1)
    span_y = round(max(4.0, min(100.0, max_y - min_y)), 1)

    nx_est = max(1, min(12, round(span_x / 4.2)))
    ny_est = max(1, min(12, round(span_y / 3.8)))
    bay_x = round(max(2.5, min(9.0, span_x / nx_est)), 1)
    bay_y = round(max(2.5, min(9.0, span_y / ny_est)), 1)

    # Deduplicate & normalize walls to origin (0,0)->(span_x, span_y)
    seen = set()
    cad_walls = []
    for x1, y1, x2, y2 in raw_walls:
        a = (round(x1 - min_x, 2), round(y1 - min_y, 2))
        b = (round(x2 - min_x, 2), round(y2 - min_y, 2))
        key = tuple(sorted([a, b]))
        if key in seen or a == b:
            continue
        seen.add(key)
        cad_walls.append({'x1': a[0], 'z1': a[1], 'x2': b[0], 'z2': b[1]})

    cad_openings = [
        {
            'kind': o['kind'],
            'x': round(o['x'] - min_x, 2),
            'z': round(o['y'] - min_y, 2),
            'width': o['width'],
            'angle': o['angle'],
        }
        for o in raw_openings
    ]

    return {
        'length_m': span_x,
        'width_m': span_y,
        'bay_x_m': bay_x,
        'bay_y_m': bay_y,
        'room_count': room_count,
        'column_count': col_count,
        'door_count': sum(1 for o in cad_openings if o['kind'] == 'door'),
        'window_count': sum(1 for o in cad_openings if o['kind'] == 'window'),
        'cad_walls': cad_walls[:120],
        'cad_openings': cad_openings[:60],
    }
