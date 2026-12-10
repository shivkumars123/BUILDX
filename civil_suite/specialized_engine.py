"""
civil_suite/specialized_engine.py
Specialized Civil Engineering Calculators (Department I):
  - Geotechnical (IS 6403:1981 Shallow Bearing Capacity + Cantilever Retaining Wall Stability)
  - Hydraulics & Water Resources (Manning's Open Channel / Circular Pipe, Rational Runoff, CPHEEO WTP/STP sizing)
  - Highway & Transportation (IRC:73 Geometric Curves / SSD / Superelevation + IRC:37-2018 MSA & Pavement Layers)
  - Building Physics (Composite U-Value, WWR/OTTV check & NBC-2016 Ventilation ACH)
  - Printable A4 PDF Technical Report (ReportLab)
"""
from datetime import datetime
import io
import math
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _num(data: dict, key: str, default: float) -> float:
    val = data.get(key)
    return float(default) if val in (None, '') else float(val)


# ── 1. Geotechnical Engineering (IS 6403:1981 & Retaining Wall) ───────────────

def compute_bearing_capacity_is6403(data: dict) -> dict:
    """
    Calculate Net Ultimate, Net Safe, and Gross Safe Bearing Capacity per IS 6403:1981,
    including water-table reduction factors Rw and R'w and elastic settlement estimate.
    """
    B = max(0.3, _num(data, 'width_b_m', 2.0))
    L = max(B, _num(data, 'length_l_m', 2.0))
    Df = max(0.0, _num(data, 'depth_df_m', 1.5))
    Dw = _num(data, 'water_table_dw_m', 10.0)
    c = max(0.0, _num(data, 'cohesion_c_kpa', 15.0))
    phi_deg = max(0.0, min(45.0, _num(data, 'phi_deg', 28.0)))
    gamma = max(10.0, _num(data, 'gamma_kn_m3', 18.0))
    fos = max(1.5, _num(data, 'fos', 2.5))
    shape = str(data.get('shape', 'square') or 'square').lower()
    Es = max(1000.0, _num(data, 'soil_es_kpa', 25000.0))
    mu = min(0.49, max(0.1, _num(data, 'poisson_mu', 0.35)))

    phi = math.radians(phi_deg)
    if phi_deg < 1e-4:
        Nq = 1.0
        Nc = 5.14
        Ng = 0.0
    else:
        Nq = math.exp(math.pi * math.tan(phi)) * (math.tan(math.radians(45.0) + 0.5 * phi) ** 2)
        Nc = (Nq - 1.0) / math.tan(phi)
        Ng = 2.0 * (Nq + 1.0) * math.tan(phi)

    # Shape factors (IS 6403 Table 1)
    ratio = min(1.0, B / L)
    if shape == 'strip':
        sc, sq, sg = 1.0, 1.0, 1.0
    elif shape == 'circle':
        sc, sq, sg = 1.3, 1.2, 0.6
    elif shape == 'square':
        sc, sq, sg = 1.3, 1.2, 0.8
    else:
        sc = 1.0 + 0.2 * ratio
        sq = 1.0 + 0.2 * ratio
        sg = 1.0 - 0.4 * ratio

    # Depth factors (IS 6403 Cl. 5.1.2)
    n_phi = math.tan(math.radians(45.0) + 0.5 * phi) ** 2
    sqrt_n_phi = math.sqrt(n_phi)
    dc = 1.0 + 0.2 * (Df / B) * sqrt_n_phi
    if phi_deg > 10.0:
        dq = 1.0 + 0.1 * (Df / B) * sqrt_n_phi
        dg = dq
    else:
        dq, dg = 1.0, 1.0

    # Water-table factors R'w (surcharge) & Rw (base wedge)
    if Dw <= 0.0:
        rw_dash = 0.5
    elif Dw < Df:
        rw_dash = 0.5 + 0.5 * (Dw / max(0.01, Df))
    else:
        rw_dash = 1.0

    if Dw <= Df:
        rw = 0.5
    elif Dw < Df + B:
        rw = 0.5 + 0.5 * ((Dw - Df) / B)
    else:
        rw = 1.0

    q_overburden = gamma * Df
    term_c = c * Nc * sc * dc
    term_q = q_overburden * (Nq - 1.0) * sq * dq * rw_dash
    term_g = 0.5 * gamma * B * Ng * sg * dg * rw

    q_nu = term_c + term_q + term_g
    q_ns = q_nu / fos
    q_safe_gross = q_ns + q_overburden

    # Elastic immediate settlement (Boussinesq / Fox influence If)
    If = 0.88 if shape == 'circle' else (0.95 if shape == 'square' else min(1.8, 0.95 + 0.35 * math.log(max(1.0, L / B))))
    settlement_mm = (q_ns * B * (1.0 - mu * mu) / Es) * If * 1000.0

    warnings = []
    if settlement_mm > 50.0:
        warnings.append(f'Estimated elastic settlement {settlement_mm:.1f} mm exceeds 50 mm isolated footing guideline.')
    if Df < 0.8:
        warnings.append('Embedment depth Df < 0.8 m; verify scour, frost, and shrinkage-heave depth.')
    if Dw <= Df:
        warnings.append('Ground water table is at or above base level — buoyancy/submerged unit weight factor Rw=0.5 applied.')

    return {
        'code': 'IS 6403:1981 (General Shear)',
        'factors': {'Nc': round(Nc, 2), 'Nq': round(Nq, 2), 'Ngamma': round(Ng, 2)},
        'shape_factors': {'sc': round(sc, 3), 'sq': round(sq, 3), 'sgamma': round(sg, 3)},
        'depth_factors': {'dc': round(dc, 3), 'dq': round(dq, 3), 'dgamma': round(dg, 3)},
        'water_factors': {'Rw_surcharge': round(rw_dash, 3), 'Rw_base': round(rw, 3)},
        'q_net_ultimate_kpa': round(q_nu, 2),
        'q_net_safe_kpa': round(q_ns, 2),
        'q_gross_safe_kpa': round(q_safe_gross, 2),
        'estimated_settlement_mm': round(settlement_mm, 2),
        'recommended_bearing_kpa': round(min(q_ns, q_ns * (50.0 / settlement_mm)) if settlement_mm > 50.0 else q_ns, 2),
        'warnings': warnings,
    }


def compute_retaining_wall(data: dict) -> dict:
    """Rankine Active Earth Pressure & Cantilever Retaining Wall Stability (Overturning, Sliding, Bearing)."""
    H = max(1.0, _num(data, 'height_m', 4.0))
    B = max(1.0, _num(data, 'base_width_m', 2.6))
    toe = max(0.1, _num(data, 'toe_m', 0.6))
    tb = max(0.2, _num(data, 'base_thk_m', 0.4))
    stem_bot = max(0.15, _num(data, 'stem_bot_m', 0.4))
    stem_top = max(0.15, _num(data, 'stem_top_m', 0.25))
    heel = max(0.1, B - toe - stem_bot)
    gamma_soil = max(12.0, _num(data, 'gamma_soil', 18.0))
    phi_deg = max(10.0, min(42.0, _num(data, 'phi_deg', 30.0)))
    surcharge = max(0.0, _num(data, 'surcharge_kpa', 10.0))
    mu_base = max(0.25, _num(data, 'base_friction', 0.55))
    sbc = max(50.0, _num(data, 'allowable_sbc_kpa', 180.0))

    phi = math.radians(phi_deg)
    Ka = (1.0 - math.sin(phi)) / (1.0 + math.sin(phi))
    Kp = 1.0 / Ka
    h_stem = max(0.5, H - tb)

    # Vertical stabilizing weights per meter length (moment arms measured from Toe x=0)
    w_base = 25.0 * B * tb
    arm_base = 0.5 * B
    w_stem_rect = 25.0 * stem_top * h_stem
    arm_stem_rect = toe + stem_bot - 0.5 * stem_top
    w_stem_tri = 25.0 * 0.5 * max(0.0, stem_bot - stem_top) * h_stem
    arm_stem_tri = toe + (2.0 / 3.0) * max(0.0, stem_bot - stem_top)
    w_soil = gamma_soil * heel * h_stem
    arm_soil = toe + stem_bot + 0.5 * heel
    w_sur = surcharge * heel
    arm_sur = arm_soil

    sum_w = w_base + w_stem_rect + w_stem_tri + w_soil + w_sur
    mr = (w_base * arm_base + w_stem_rect * arm_stem_rect +
          w_stem_tri * arm_stem_tri + w_soil * arm_soil + w_sur * arm_sur)

    # Horizontal destabilizing earth pressures per meter
    pa_soil = 0.5 * Ka * gamma_soil * (H ** 2)
    pa_sur = Ka * surcharge * H
    pa_total = pa_soil + pa_sur
    mo = pa_soil * (H / 3.0) + pa_sur * (H / 2.0)

    fos_overturn = mr / mo if mo > 1e-6 else 99.0
    fos_sliding = (mu_base * sum_w) / pa_total if pa_total > 1e-6 else 99.0

    x_bar = (mr - mo) / sum_w
    ecc = 0.5 * B - x_bar
    middle_third_ok = abs(ecc) <= (B / 6.0)
    q_toe = (sum_w / B) * (1.0 + 6.0 * ecc / B)
    q_heel = (sum_w / B) * (1.0 - 6.0 * ecc / B)
    sbc_ok = q_toe <= sbc and q_heel >= 0.0

    return {
        'Ka': round(Ka, 4),
        'Kp': round(Kp, 3),
        'heel_width_m': round(heel, 3),
        'vertical_weight_kn_m': round(sum_w, 2),
        'horizontal_thrust_kn_m': round(pa_total, 2),
        'resisting_moment_knm_m': round(mr, 2),
        'overturning_moment_knm_m': round(mo, 2),
        'fos_overturning': round(fos_overturn, 2),
        'fos_sliding': round(fos_sliding, 2),
        'eccentricity_m': round(ecc, 3),
        'b_by_6_m': round(B / 6.0, 3),
        'q_toe_kpa': round(q_toe, 2),
        'q_heel_kpa': round(q_heel, 2),
        'checks': {
            'overturning_ok': fos_overturn >= 1.5,
            'sliding_ok': fos_sliding >= 1.5,
            'middle_third_ok': middle_third_ok,
            'bearing_ok': sbc_ok,
        },
        'overall_safe': (fos_overturn >= 1.5 and fos_sliding >= 1.5 and middle_third_ok and sbc_ok),
    }


# ── 2. Hydraulics, Drainage & Water Treatment ────────────────────────────────

def compute_hydraulics(data: dict) -> dict:
    """
    Manning's open channel / circular drain hydraulics, Rational Stormwater Runoff,
    and CPHEEO Water / Wastewater treatment tank sizing.
    """
    shape = str(data.get('shape', 'trapezoidal') or 'trapezoidal').lower()
    b = max(0.1, _num(data, 'width_m', 1.2))
    y = max(0.05, _num(data, 'depth_m', 0.8))
    z_side = max(0.0, _num(data, 'side_slope_z', 1.0))
    dia = max(0.15, _num(data, 'pipe_dia_m', 0.9))
    fill_ratio = min(1.0, max(0.1, _num(data, 'fill_ratio', 0.8)))
    n = max(0.008, _num(data, 'manning_n', 0.015))
    slope = max(1e-5, _num(data, 'bed_slope', 0.002))

    if shape == 'circular':
        r = 0.5 * dia
        y_act = min(dia, fill_ratio * dia)
        theta = 2.0 * math.acos(max(-1.0, min(1.0, 1.0 - y_act / r)))
        A = 0.5 * r * r * (theta - math.sin(theta))
        P = r * theta
        T = 2.0 * math.sqrt(max(1e-6, y_act * (dia - y_act)))
    elif shape == 'rectangular':
        A = b * y
        P = b + 2.0 * y
        T = b
    else:
        A = (b + z_side * y) * y
        P = b + 2.0 * y * math.sqrt(1.0 + z_side * z_side)
        T = b + 2.0 * z_side * y

    R = A / P if P > 1e-9 else 0.0
    V = (1.0 / n) * (R ** (2.0 / 3.0)) * math.sqrt(slope)
    Q = A * V
    D_h = A / T if T > 1e-9 else y
    Fr = V / math.sqrt(9.81 * max(1e-6, D_h))
    regime = 'Critical' if abs(Fr - 1.0) < 0.05 else ('Supercritical' if Fr > 1.0 else 'Subcritical')

    # Rational stormwater peak runoff Q = C*i*A / 360
    C_runoff = min(1.0, max(0.05, float(data.get('runoff_coeff_c', 0.65) or 0.65)))
    rain_mm_hr = max(5.0, float(data.get('rainfall_mm_hr', 75.0) or 75.0))
    catch_ha = max(0.1, float(data.get('catchment_ha', 12.0) or 12.0))
    Q_storm = (C_runoff * rain_mm_hr * catch_ha) / 360.0

    # Treatment plant quick sizing (CPHEEO standard rates)
    mld = max(0.1, float(data.get('plant_mld', 10.0) or 10.0))
    clarifier_area_m2 = (mld * 1000.0) / 30.0  # 30 m3/m2/day surface overflow rate
    rsf_area_m2 = (mld * 1000.0) / (24.0 * 5.0)  # 5.0 m3/m2/hr rapid sand filter
    bod_in = max(50.0, float(data.get('bod_in_mg_l', 250.0) or 250.0))
    aeration_vol_m3 = ((mld * 1000.0) * bod_in / 1000.0) / (0.15 * 3.0)  # F/M=0.15, MLSS=3 kg/m3

    warnings = []
    if V < 0.75:
        warnings.append(f'Velocity {V:.2f} m/s < 0.75 m/s self-cleansing threshold — increase slope or reduce size.')
    if V > 3.0:
        warnings.append(f'Velocity {V:.2f} m/s > 3.0 m/s may erode/scour standard concrete linings.')
    if Q < Q_storm:
        warnings.append(f'Drain capacity ({Q:.3f} m³/s) is smaller than Rational storm runoff ({Q_storm:.3f} m³/s).')

    return {
        'channel': {
            'area_m2': round(A, 4),
            'wetted_perim_m': round(P, 4),
            'hydraulic_radius_m': round(R, 4),
            'velocity_m_s': round(V, 3),
            'discharge_m3_s': round(Q, 4),
            'discharge_mld': round(Q * 86.4, 2),
            'froude_number': round(Fr, 3),
            'regime': regime,
        },
        'stormwater': {
            'rational_peak_m3_s': round(Q_storm, 4),
            'capacity_adequate': Q >= Q_storm,
        },
        'treatment_cpheeo': {
            'design_flow_mld': round(mld, 2),
            'clarifier_surface_m2': round(clarifier_area_m2, 1),
            'rapid_sand_filter_m2': round(rsf_area_m2, 1),
            'stp_aeration_tank_m3': round(aeration_vol_m3, 1),
        },
        'warnings': warnings,
    }


# ── 3. Highway & Transportation Engineering (IRC:73 & IRC:37) ────────────────

def compute_highway(data: dict) -> dict:
    """
    IRC:73 horizontal curve geometry, superelevation & Stopping Sight Distance (SSD),
    plus IRC:37-2018 cumulative MSA traffic & preliminary flexible pavement crust sizing.
    """
    V = max(20.0, _num(data, 'speed_kmph', 80.0))
    R = max(15.0, _num(data, 'radius_m', 250.0))
    delta_deg = max(1.0, min(175.0, _num(data, 'deflection_deg', 36.0)))
    grade_pct = _num(data, 'grade_pct', 2.0) / 100.0
    f_long = max(0.25, _num(data, 'friction_f', 0.35))
    e_max = max(0.04, _num(data, 'e_max', 0.07))

    # Stopping Sight Distance (IRC:73)
    t_react = 2.5
    ssd_m = 0.278 * V * t_react + (V * V) / (254.0 * max(0.1, f_long + grade_pct))
    ssd_down_m = 0.278 * V * t_react + (V * V) / (254.0 * max(0.1, f_long - abs(grade_pct)))

    # Superelevation (IRC:73 mixed traffic e = V^2 / 225R)
    e_calc = (V * V) / (225.0 * R)
    e_design = min(e_max, max(0.025, e_calc))
    f_lat_check = (V * V) / (127.0 * R) - e_design
    r_min_req = (V * V) / (127.0 * (e_max + 0.15))

    # Horizontal Simple Curve Elements
    half_d = math.radians(0.5 * delta_deg)
    T_len = R * math.tan(half_d)
    L_curve = R * math.radians(delta_deg)
    apex_E = R * (1.0 / math.cos(half_d) - 1.0)
    mid_ord_M = R * (1.0 - math.cos(half_d))

    # IRC:37-2018 Cumulative MSA Traffic
    cvpd = max(10.0, _num(data, 'cvpd_a', 1200.0))
    growth = max(0.0, _num(data, 'growth_pct', 5.0)) / 100.0
    life_yrs = max(5, int(_num(data, 'design_life_yrs', 15)))
    ldf = min(1.0, max(0.2, _num(data, 'ldf_d', 0.75)))
    vdf = max(0.5, _num(data, 'vdf_f', 3.5))
    cbr = max(2.0, min(20.0, _num(data, 'subgrade_cbr_pct', 8.0)))

    if growth > 1e-6:
        msa = (365.0 * (((1.0 + growth) ** life_yrs) - 1.0) / growth * cvpd * ldf * vdf) / 1e6
    else:
        msa = (365.0 * life_yrs * cvpd * ldf * vdf) / 1e6

    # Preliminary IRC:37-2018 layered thickness ranges (GSB + WMM + DBM + BC)
    if cbr >= 10.0:
        gsb_mm, wmm_mm = 200, 250
    elif cbr >= 7.0:
        gsb_mm, wmm_mm = 230, 250
    elif cbr >= 5.0:
        gsb_mm, wmm_mm = 260, 250
    else:
        gsb_mm, wmm_mm = 300, 250

    if msa <= 5.0:
        dbm_mm, bc_mm = 50, 30
    elif msa <= 20.0:
        dbm_mm, bc_mm = 80, 40
    elif msa <= 50.0:
        dbm_mm, bc_mm = 115, 40
    else:
        dbm_mm, bc_mm = 145, 50
    if cbr < 5.0 and msa > 10.0:
        dbm_mm += 25

    warnings = []
    if R < r_min_req:
        warnings.append(f'Curve radius {R:.1f} m < absolute minimum {r_min_req:.1f} m for {V:.0f} km/h (e={e_max}, f=0.15).')
    if f_lat_check > 0.15:
        warnings.append(f'Lateral friction demand ({f_lat_check:.3f}) exceeds IRC limit 0.15; increase curve radius or post speed limit.')
    if cbr < 5.0:
        warnings.append('Subgrade CBR < 5% — IRC:37 recommends stabilized sub-base or 500mm capping layer improvement.')

    return {
        'geometry': {
            'speed_kmph': V,
            'radius_m': R,
            'r_min_absolute_m': round(r_min_req, 1),
            'superelevation_calc': round(e_calc, 4),
            'superelevation_design_pct': round(e_design * 100.0, 2),
            'lateral_friction_used': round(max(0.0, f_lat_check), 3),
            'ssd_upgrade_m': round(ssd_m, 1),
            'ssd_downgrade_m': round(ssd_down_m, 1),
            'tangent_T_m': round(T_len, 2),
            'curve_length_Lc_m': round(L_curve, 2),
            'apex_dist_E_m': round(apex_E, 2),
            'mid_ordinate_M_m': round(mid_ord_M, 2),
        },
        'pavement_irc37': {
            'design_msa': round(msa, 2),
            'subgrade_cbr_pct': cbr,
            'bc_mm': bc_mm,
            'dbm_mm': dbm_mm,
            'wmm_mm': wmm_mm,
            'gsb_mm': gsb_mm,
            'total_crust_mm': bc_mm + dbm_mm + wmm_mm + gsb_mm,
            'note': 'Preliminary IRC:37-2018 crust thickness range; verify horizontal tensile & vertical subgrade strains via elastic layer analysis.',
        },
        'warnings': warnings,
    }


# ── 4. Building Physics, Envelope U-Value & Ventilation ──────────────────────

def compute_building_physics(data: dict) -> dict:
    """ECBC/NBC-2016 Composite Wall U-Value, Window-to-Wall Ratio & Ventilation ACH check."""
    brick_mm = max(0.0, _num(data, 'wall_mm', 230.0)) / 1000.0
    plaster_mm = max(0.0, _num(data, 'plaster_mm', 24.0)) / 1000.0
    insul_mm = max(0.0, _num(data, 'insulation_mm', 25.0)) / 1000.0
    k_wall = max(0.08, float(data.get('wall_k_w_mk', 0.81) or 0.81))  # Clay brick ~0.81, AAC ~0.18
    k_insul = max(0.018, float(data.get('insul_k_w_mk', 0.035) or 0.035))

    floor_area_m2 = max(4.0, float(data.get('room_area_m2', 24.0) or 24.0))
    ceiling_h_m = max(2.4, float(data.get('ceiling_h_m', 3.0) or 3.0))
    window_area_m2 = max(0.0, float(data.get('window_area_m2', 4.5) or 4.5))
    facade_area_m2 = max(floor_area_m2 * 0.5, float(data.get('facade_area_m2', 18.0) or 18.0))
    ach = max(0.5, float(data.get('target_ach', 4.0) or 4.0))

    # R_si = 0.13, R_so = 0.04 m2K/W (ISO 6946 / ECBC)
    r_total = 0.13 + (plaster_mm / 0.72) + (brick_mm / k_wall) + (insul_mm / k_insul) + 0.04
    u_wall = 1.0 / r_total
    wwr_pct = (window_area_m2 / facade_area_m2) * 100.0
    openable_pct = (window_area_m2 * 0.65 / floor_area_m2) * 100.0  # Assume 65% sliding/openable
    vol_m3 = floor_area_m2 * ceiling_h_m
    mech_flow_m3_hr = vol_m3 * ach
    mech_flow_cfm = mech_flow_m3_hr * 0.58858

    warnings = []
    if u_wall > 0.44:
        warnings.append(f'Wall U-value {u_wall:.2f} W/m²K exceeds ECBC compliant benchmark (<= 0.44 W/m²K); consider AAC blocks or EPS/XPS insulation.')
    if wwr_pct > 40.0:
        warnings.append(f'Window-to-Wall Ratio {wwr_pct:.1f}% exceeds ECBC 40% limit for prescriptive envelope compliance.')
    if openable_pct < 10.0:
        warnings.append(f'Effective openable area ({openable_pct:.1f}% of floor area) is below NBC-2016 10% natural ventilation norm.')

    return {
        'r_total_m2k_w': round(r_total, 3),
        'wall_u_value_w_m2k': round(u_wall, 3),
        'ecbc_u_compliant': u_wall <= 0.44,
        'wwr_pct': round(wwr_pct, 1),
        'openable_floor_ratio_pct': round(openable_pct, 1),
        'nbc_ventilation_ok': openable_pct >= 10.0,
        'room_volume_m3': round(vol_m3, 1),
        'vent_flow_m3_hr': round(mech_flow_m3_hr, 1),
        'vent_flow_cfm': round(mech_flow_cfm, 1),
        'warnings': warnings,
    }


def generate_specialized_pdf_bytes(bundle: dict, project_name: str = 'ConstructAI Specialized Engineering') -> bytes:
    """Export ReportLab A4 Specialized Engineering Calculation Sheet (Geotech, Hydraulics, Highway, Physics)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>ConstructAI Pro — Specialized Engineering Calculation Sheet</b>", styles['Title']),
        Paragraph(f"Project: <b>{project_name}</b> &nbsp;|&nbsp; Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']),
        Spacer(1, 8),
    ]

    geo = bundle.get('geotech') or {}
    if geo:
        story.append(Paragraph("<b>1. Geotechnical Bearing Capacity (IS 6403:1981)</b>", styles['Heading3']))
        gt = Table([
            ['Net Ultimate qnu (kPa)', 'Net Safe qns (kPa)', 'Gross Safe (kPa)', 'Settlement (mm)', 'Nc / Nq / Nγ'],
            [f"{geo.get('q_net_ultimate_kpa', '-')}", f"{geo.get('q_net_safe_kpa', '-')}",
             f"{geo.get('q_gross_safe_kpa', '-')}", f"{geo.get('estimated_settlement_mm', '-')}",
             f"{geo.get('factors', {}).get('Nc', '-')} / {geo.get('factors', {}).get('Nq', '-')} / {geo.get('factors', {}).get('Ngamma', '-')}"],
        ], colWidths=[38 * mm, 36 * mm, 36 * mm, 34 * mm, 38 * mm])
        gt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f2942')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ]))
        story.extend([gt, Spacer(1, 8)])

    hyd = bundle.get('hydraulics') or {}
    if hyd.get('channel'):
        ch = hyd['channel']
        story.append(Paragraph("<b>2. Hydraulics &amp; Stormwater Drain Sizing (Manning / Rational / CPHEEO)</b>", styles['Heading3']))
        ht = Table([
            ['Flow Area (m²)', 'Velocity V (m/s)', 'Discharge Q (m³/s)', 'Froude Fr / Regime', 'Rational Q (m³/s)'],
            [f"{ch.get('area_m2', '-')}", f"{ch.get('velocity_m_s', '-')}", f"{ch.get('discharge_m3_s', '-')}",
             f"{ch.get('froude_number', '-')} ({ch.get('regime', '')})",
             f"{hyd.get('stormwater', {}).get('rational_peak_m3_s', '-')}"],
        ], colWidths=[32 * mm, 34 * mm, 36 * mm, 44 * mm, 36 * mm])
        ht.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f766e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ]))
        story.extend([ht, Spacer(1, 8)])

    hwy = bundle.get('highway') or {}
    if hwy.get('geometry'):
        gm = hwy['geometry']
        pv = hwy.get('pavement_irc37', {})
        story.append(Paragraph("<b>3. Highway Geometry &amp; IRC:37 Pavement Crust</b>", styles['Heading3']))
        wt = Table([
            ['Design Speed', 'Superelevation e', 'SSD Up / Down', 'Design Traffic MSA', 'Pavement Crust (BC+DBM+WMM+GSB)'],
            [f"{gm.get('speed_kmph', '-')} km/h", f"{gm.get('superelevation_design_pct', '-')}%",
             f"{gm.get('ssd_upgrade_m', '-')} / {gm.get('ssd_downgrade_m', '-')} m",
             f"{pv.get('design_msa', '-')} MSA",
             f"{pv.get('bc_mm', 0)}+{pv.get('dbm_mm', 0)}+{pv.get('wmm_mm', 0)}+{pv.get('gsb_mm', 0)} = {pv.get('total_crust_mm', 0)} mm"],
        ], colWidths=[28 * mm, 30 * mm, 36 * mm, 32 * mm, 56 * mm])
        wt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e4976')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ]))
        story.extend([wt, Spacer(1, 8)])

    phy = bundle.get('physics') or {}
    if phy:
        story.append(Paragraph(
            f"<b>4. Building Physics (ECBC / NBC-2016):</b> Wall U-Value = {phy.get('wall_u_value_w_m2k', '-')} W/m²K | WWR = {phy.get('wwr_pct', '-')}% | Openable Ratio = {phy.get('openable_floor_ratio_pct', '-')}% | Vent Flow = {phy.get('vent_flow_m3_hr', '-')} m³/hr",
            styles['Normal'],
        ))
        story.append(Spacer(1, 10))

    story.append(Paragraph(
        "<i>Engineering Note: Calculations use documented IS 6403:1981, Manning, Rational, IRC:73/IRC:37-2018, and ECBC/NBC-2016 models for preliminary design verification by a qualified civil engineer.</i>",
        styles['Italic'],
    ))
    doc.build(story)
    return buf.getvalue()
