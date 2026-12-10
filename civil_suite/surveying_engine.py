"""
civil_suite/surveying_engine.py
Surveying & Geomatics Engine (Department G):
  - COGO: DMS <-> Deg conversion, Inverse Bearing/Distance, Polar Total Station Stadia Reduction, Shoelace Polygon Area
  - Traverse Adjustment: Bowditch (Compass) & Transit rules, Interior Angles or WCB input, Angular & Linear Misclosure
  - Levelling & RL Sheets: Height of Collimation (HI) & Rise-and-Fall methods with compulsory Sum(BS)-Sum(FS) checks
  - Total Station Importer: CSV, TXT, Sokkia SDR33, Leica GSI text files
  - Contours & Earthwork Volumes: IDW surface interpolation, Marching-Squares contour polylines, Cut/Fill + Daylight volumes
  - Exports: R2010 Survey .DXF (points + contours + traverse) & ReportLab A4 Landscape Survey PDF Report
"""
from datetime import datetime
import csv
import io
import math
import re
import numpy as np
import ezdxf
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


# ── Angle & DMS Helpers ──────────────────────────────────────────────────────

def parse_angle_deg(val) -> float:
    """Parse decimal degrees or DMS strings like '124°15\'30"', '124 15 30', or '124.2583'."""
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or '0').strip()
    if not s:
        return 0.0
    sign = -1.0 if s.startswith('-') else 1.0
    nums = re.findall(r'\d+(?:\.\d+)?', s)
    if not nums:
        return 0.0
    if len(nums) == 1 and '°' not in s and "'" not in s and '"' not in s:
        return sign * float(nums[0])
    d = float(nums[0])
    m = float(nums[1]) if len(nums) > 1 else 0.0
    sec = float(nums[2]) if len(nums) > 2 else 0.0
    return sign * (d + m / 60.0 + sec / 3600.0)


def deg_to_dms(deg: float) -> str:
    """Format decimal degrees as DD°MM'SS.S\" with carry-over rounding safety."""
    sign = '-' if deg < 0 else ''
    v = abs(float(deg))
    d = int(v)
    m_float = (v - d) * 60.0
    m = int(m_float)
    s = round((m_float - m) * 60.0, 1)
    if s >= 60.0:
        s -= 60.0
        m += 1
    if m >= 60:
        m -= 60
        d += 1
    return f"{sign}{d:03d}°{m:02d}'{s:04.1f}\""


def wcb_to_quadrant(wcb_deg: float) -> str:
    """Convert Whole Circle Bearing (0..360 deg from North clockwise) to Quadrant Bearing."""
    b = float(wcb_deg) % 360.0
    if b <= 90.0:
        return f"N {deg_to_dms(b)} E"
    if b <= 180.0:
        return f"S {deg_to_dms(180.0 - b)} E"
    if b <= 270.0:
        return f"S {deg_to_dms(b - 180.0)} W"
    return f"N {deg_to_dms(360.0 - b)} W"


# ── COGO & Polygon Area ──────────────────────────────────────────────────────

def compute_cogo_inverse(e1: float, n1: float, e2: float, n2: float, rl1: float = 0.0, rl2: float = 0.0) -> dict:
    """Compute Horizontal Distance, Whole Circle Bearing, Slope Distance & Grade from P1(E,N,RL) to P2."""
    de = float(e2) - float(e1)
    dn = float(n2) - float(n1)
    dz = float(rl2) - float(rl1)
    h_dist = math.hypot(de, dn)
    s_dist = math.sqrt(h_dist * h_dist + dz * dz)
    wcb = (math.degrees(math.atan2(de, dn))) % 360.0 if h_dist > 1e-12 else 0.0
    grade_pct = (dz / h_dist * 100.0) if h_dist > 1e-9 else 0.0
    return {
        'dE': round(de, 4),
        'dN': round(dn, 4),
        'dZ': round(dz, 4),
        'horizontal_dist_m': round(h_dist, 4),
        'slope_dist_m': round(s_dist, 4),
        'wcb_deg': round(wcb, 6),
        'wcb_dms': deg_to_dms(wcb),
        'quadrant_bearing': wcb_to_quadrant(wcb),
        'grade_pct': round(grade_pct, 3),
        'formula': 'WCB = atan2(dE, dN) mod 360; H = sqrt(dE^2 + dN^2)',
    }


def compute_polar_radiation(
    station_e: float,
    station_n: float,
    station_rl: float,
    slope_dist: float,
    bearing_deg,
    vert_angle_deg=0.0,
    angle_type: str = 'vertical',
    hi: float = 1.5,
    ht: float = 1.5,
    curvature_refraction: bool = False,
) -> dict:
    """Reduce Total Station polar observations (Azimuth, Slope Distance, Vertical/Zenith Angle) to (E, N, RL)."""
    b = parse_angle_deg(bearing_deg) % 360.0
    va = parse_angle_deg(vert_angle_deg)
    s = max(0.0, float(slope_dist))
    elev_rad = math.radians(90.0 - va) if str(angle_type).lower() == 'zenith' else math.radians(va)
    az_rad = math.radians(b)

    h_dist = s * math.cos(elev_rad)
    v_comp = s * math.sin(elev_rad)
    ccr = (0.06728 * ((h_dist / 1000.0) ** 2)) if curvature_refraction else 0.0

    de = h_dist * math.sin(az_rad)
    dn = h_dist * math.cos(az_rad)
    target_e = float(station_e) + de
    target_n = float(station_n) + dn
    target_rl = float(station_rl) + float(hi) + v_comp - float(ht) + ccr

    return {
        'easting': round(target_e, 4),
        'northing': round(target_n, 4),
        'rl': round(target_rl, 4),
        'horizontal_dist_m': round(h_dist, 4),
        'vertical_comp_m': round(v_comp, 4),
        'curvature_refraction_m': round(ccr, 5),
        'wcb_deg': round(b, 6),
        'wcb_dms': deg_to_dms(b),
    }


def compute_polygon_area(points: list) -> dict:
    """Gauss Shoelace area & perimeter on closed polygon vertices [(e, n), ...]."""
    pts = []
    for p in points:
        if isinstance(p, dict):
            e_v = float(p.get('easting', p.get('e', p.get('x', 0))))
            n_v = float(p.get('northing', p.get('n', p.get('y', 0))))
            pts.append((e_v, n_v))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            pts.append((float(p[0]), float(p[1])))
    if len(pts) < 3:
        return {'area_sqm': 0.0, 'area_sqft': 0.0, 'area_acres': 0.0, 'area_hectares': 0.0, 'perimeter_m': 0.0}

    # Drop explicit repeated closing point if same as start
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6 and len(pts) > 3:
        pts = pts[:-1]

    n = len(pts)
    twice_area = 0.0
    perim = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        twice_area += x1 * y2 - x2 * y1
        perim += math.hypot(x2 - x1, y2 - y1)
    area_sqm = abs(twice_area) * 0.5
    return {
        'area_sqm': round(area_sqm, 3),
        'area_sqft': round(area_sqm * 10.7639104, 2),
        'area_acres': round(area_sqm / 4046.85642, 4),
        'area_hectares': round(area_sqm / 10000.0, 4),
        'perimeter_m': round(perim, 3),
    }


# ── Traverse Computation & Adjustment (Bowditch / Transit) ───────────────────

def compute_traverse(
    legs: list,
    start_e: float = 1000.0,
    start_n: float = 1000.0,
    method: str = 'bowditch',
    angle_mode: str = 'bearings',
    opening_bearing=0.0,
    closed_loop: bool = True,
    close_e: float = None,
    close_n: float = None,
) -> dict:
    """
    Solve open or closed traverse via Bowditch (Compass) or Transit rule.
    Each leg accepts `from_pt`, `to_pt`, `distance_m`, and either `bearing` (WCB) or `angle` (included angle).
    """
    if not legs:
        raise ValueError('At least one traverse leg is required.')

    n_legs = len(legs)
    mode = str(angle_mode or 'bearings').lower()
    adj_method = 'transit' if str(method or '').lower() == 'transit' else 'bowditch'

    bearings = []
    angular_misclosure_deg = 0.0
    if mode in ('interior_left', 'interior_right'):
        raw_angles = [parse_angle_deg(leg.get('angle', leg.get('bearing', 90.0))) for leg in legs]
        if closed_loop and n_legs >= 3:
            theoretical_sum = (n_legs - 2) * 180.0
            angular_misclosure_deg = sum(raw_angles) - theoretical_sum
            ang_corr = -angular_misclosure_deg / n_legs
            angles = [a + ang_corr for a in raw_angles]
        else:
            angles = list(raw_angles)

        cur_b = parse_angle_deg(opening_bearing) % 360.0
        for i in range(n_legs):
            if i == 0:
                bearings.append(cur_b)
            else:
                back = (cur_b + 180.0) % 360.0
                if mode == 'interior_left':
                    cur_b = (back - angles[i]) % 360.0
                else:
                    cur_b = (back + angles[i]) % 360.0
                bearings.append(cur_b)
    else:
        bearings = [parse_angle_deg(leg.get('bearing', 0.0)) % 360.0 for leg in legs]

    raw_rows = []
    total_len = 0.0
    sum_de = 0.0
    sum_dn = 0.0
    sum_abs_de = 0.0
    sum_abs_dn = 0.0

    for i, leg in enumerate(legs):
        dist = max(0.0, float(leg.get('distance_m', 0.0) or 0.0))
        b = bearings[i]
        rad = math.radians(b)
        de = dist * math.sin(rad)
        dn = dist * math.cos(rad)
        total_len += dist
        sum_de += de
        sum_dn += dn
        sum_abs_de += abs(de)
        sum_abs_dn += abs(dn)
        raw_rows.append({
            'from_pt': str(leg.get('from_pt', f'S{i+1}')),
            'to_pt': str(leg.get('to_pt', f'S{i+2}' if (not closed_loop or i < n_legs - 1) else 'S1')),
            'distance_m': dist,
            'bearing_deg': b,
            'bearing_dms': deg_to_dms(b),
            'raw_de': de,
            'raw_dn': dn,
        })

    if closed_loop:
        target_e = float(start_e) if close_e is None else float(close_e)
        target_n = float(start_n) if close_n is None else float(close_n)
    else:
        target_e = float(close_e) if close_e is not None else float(start_e) + sum_de
        target_n = float(close_n) if close_n is not None else float(start_n) + sum_dn

    err_e = sum_de - (target_e - float(start_e))
    err_n = sum_dn - (target_n - float(start_n))
    linear_error = math.hypot(err_e, err_n)
    closing_bearing = (math.degrees(math.atan2(err_e, err_n))) % 360.0 if linear_error > 1e-9 else 0.0
    rel_precision = round(total_len / linear_error, 0) if linear_error > 1e-6 else float('inf')

    cur_e = float(start_e)
    cur_n = float(start_n)
    unadj_e = float(start_e)
    unadj_n = float(start_n)
    coord_poly = [(cur_e, cur_n)]
    stations_out = []

    for r in raw_rows:
        if linear_error > 1e-12 and (closed_loop or (close_e is not None and close_n is not None)):
            if adj_method == 'transit':
                ce = -err_e * (abs(r['raw_de']) / sum_abs_de) if sum_abs_de > 1e-12 else 0.0
                cn = -err_n * (abs(r['raw_dn']) / sum_abs_dn) if sum_abs_dn > 1e-12 else 0.0
            else:
                ce = -err_e * (r['distance_m'] / total_len) if total_len > 1e-12 else 0.0
                cn = -err_n * (r['distance_m'] / total_len) if total_len > 1e-12 else 0.0
        else:
            ce, cn = 0.0, 0.0

        adj_de = r['raw_de'] + ce
        adj_dn = r['raw_dn'] + cn
        unadj_e += r['raw_de']
        unadj_n += r['raw_dn']
        cur_e += adj_de
        cur_n += adj_dn
        coord_poly.append((cur_e, cur_n))

        stations_out.append({
            'from_pt': r['from_pt'],
            'to_pt': r['to_pt'],
            'distance_m': round(r['distance_m'], 4),
            'bearing_deg': round(r['bearing_deg'], 6),
            'bearing_dms': r['bearing_dms'],
            'quadrant_bearing': wcb_to_quadrant(r['bearing_deg']),
            'raw_de': round(r['raw_de'], 4),
            'raw_dn': round(r['raw_dn'], 4),
            'corr_e': round(ce, 4),
            'corr_n': round(cn, 4),
            'adj_de': round(adj_de, 4),
            'adj_dn': round(adj_dn, 4),
            'unadj_e': round(unadj_e, 4),
            'unadj_n': round(unadj_n, 4),
            'easting': round(cur_e, 4),
            'northing': round(cur_n, 4),
        })

    area_info = compute_polygon_area(coord_poly) if closed_loop and len(coord_poly) >= 4 else {
        'area_sqm': 0.0, 'area_sqft': 0.0, 'area_acres': 0.0, 'area_hectares': 0.0,
        'perimeter_m': round(total_len, 3),
    }

    post_err = math.hypot(cur_e - target_e, cur_n - target_n) if (closed_loop or (close_e is not None and close_n is not None)) else 0.0
    precision_str = 'Exact (0.000m)' if rel_precision == float('inf') else f"1 : {int(rel_precision):,}"

    warnings = []
    if rel_precision != float('inf') and rel_precision < 1000:
        warnings.append(f'Linear precision {precision_str} is coarse (< 1:1,000); inspect field measurements.')

    return {
        'method': adj_method,
        'angle_mode': mode,
        'closed_loop': closed_loop,
        'start_coord': {'easting': round(float(start_e), 4), 'northing': round(float(start_n), 4)},
        'total_length_m': round(total_len, 4),
        'sum_raw_de': round(sum_de, 4),
        'sum_raw_dn': round(sum_dn, 4),
        'angular_misclosure_deg': round(angular_misclosure_deg, 5),
        'angular_misclosure_dms': deg_to_dms(angular_misclosure_deg),
        'misclosure_e_m': round(err_e, 4),
        'misclosure_n_m': round(err_n, 4),
        'linear_misclosure_m': round(linear_error, 4),
        'closing_bearing_dms': deg_to_dms(closing_bearing),
        'relative_precision': precision_str,
        'post_adjust_closure_m': round(post_err, 6),
        'polygon': area_info,
        'legs': stations_out,
        'points': [{'id': s['to_pt'], 'e': s['easting'], 'n': s['northing']} for s in stations_out],
        'warnings': warnings,
    }


# ── Differential Levelling & RL Sheet ────────────────────────────────────────

def compute_levelling(
    rows: list,
    benchmark_rl: float = 100.0,
    method: str = 'hi',
    closing_bm: float = None,
    route_km: float = 1.0,
) -> dict:
    """
    Compute Reduced Levels (RL) via Height of Collimation (HI) and Rise & Fall checks.
    Enforces compulsory textbook arithmetic checks: Sum(BS) - Sum(FS) == Last RL - First RL == Sum(Rise) - Sum(Fall).
    """
    if not rows:
        raise ValueError('At least one levelling observation row is required.')

    def _opt(v):
        if v in (None, '', '-'):
            return None
        return float(v)

    cur_rl = float(benchmark_rl)
    hi = None
    prev_staff_in_setup = None

    sum_bs = 0.0
    sum_fs = 0.0
    sum_rise = 0.0
    sum_fall = 0.0
    computed_rows = []
    setup_idx = 0

    for idx, row in enumerate(rows):
        bs = _opt(row.get('bs'))
        is_r = _opt(row.get('is_reading', row.get('is')))
        fs = _opt(row.get('fs'))
        ch = row.get('chainage_m', '')
        station = str(row.get('station', f'BM{idx}' if idx == 0 else f'TP/Pt {idx}'))
        remarks = str(row.get('remarks', ''))

        rise = None
        fall = None

        # Close prior setup on FS or IS before changing instrument
        target_staff = fs if fs is not None else is_r
        if target_staff is not None and prev_staff_in_setup is not None:
            diff = prev_staff_in_setup - target_staff
            if diff >= 0:
                rise = diff
                sum_rise += rise
            else:
                fall = abs(diff)
                sum_fall += fall
            if hi is not None:
                cur_rl = hi - target_staff
            prev_staff_in_setup = target_staff

        if fs is not None:
            sum_fs += fs

        # Open new setup if BS present
        if bs is not None:
            sum_bs += bs
            hi = cur_rl + bs
            prev_staff_in_setup = bs
            setup_idx += 1

        computed_rows.append({
            'station': station,
            'chainage_m': '' if ch in (None, '') else round(float(ch), 3),
            'bs': round(bs, 4) if bs is not None else None,
            'is_reading': round(is_r, 4) if is_r is not None else None,
            'fs': round(fs, 4) if fs is not None else None,
            'hi': round(hi, 4) if (bs is not None and hi is not None) else None,
            'rise': round(rise, 4) if rise is not None else None,
            'fall': round(fall, 4) if fall is not None else None,
            'raw_rl': round(cur_rl, 4),
            'adj_rl': round(cur_rl, 4),
            'setup_index': setup_idx,
            'remarks': remarks,
        })

    first_rl = computed_rows[0]['raw_rl']
    last_rl = computed_rows[-1]['raw_rl']
    diff_bs_fs = sum_bs - sum_fs
    diff_rl = last_rl - first_rl
    diff_rf = sum_rise - sum_fall
    arith_ok = abs(diff_bs_fs - diff_rl) < 1e-4 and abs(diff_rf - diff_rl) < 1e-4

    misclosure_m = 0.0
    allowable_mm = round(12.0 * math.sqrt(max(0.05, float(route_km or 1.0))), 2)
    within_tol = True
    if closing_bm not in (None, ''):
        closing_target = float(closing_bm)
        misclosure_m = last_rl - closing_target
        misclosure_mm = abs(misclosure_m) * 1000.0
        within_tol = misclosure_mm <= allowable_mm
        max_setup = max(1, setup_idx)
        for cr in computed_rows:
            corr = -misclosure_m * ((cr['setup_index'] - 1) / max_setup) if cr['setup_index'] > 0 else 0.0
            # Apply proportional adjustment up to final station
            if cr is computed_rows[-1]:
                corr = -misclosure_m
            cr['adj_rl'] = round(cr['raw_rl'] + corr, 4)

    return {
        'method': 'rise_fall' if str(method).lower() == 'rise_fall' else 'hi',
        'benchmark_rl': round(float(benchmark_rl), 4),
        'first_rl': round(first_rl, 4),
        'last_rl': round(last_rl, 4),
        'sum_bs': round(sum_bs, 4),
        'sum_fs': round(sum_fs, 4),
        'sum_bs_minus_fs': round(diff_bs_fs, 4),
        'sum_rise': round(sum_rise, 4),
        'sum_fall': round(sum_fall, 4),
        'sum_rise_minus_fall': round(diff_rf, 4),
        'last_minus_first_rl': round(diff_rl, 4),
        'arithmetic_check_passed': arith_ok,
        'misclosure_mm': round(misclosure_m * 1000.0, 2),
        'allowable_mm': allowable_mm,
        'within_tolerance': within_tol,
        'rows': computed_rows,
    }


# ── Total Station Import (CSV / TXT / Sokkia SDR / Leica GSI) ────────────────

def parse_survey_file(raw_bytes: bytes, filename: str = 'survey.csv') -> dict:
    """Parse Total Station survey exports (CSV/TXT with headers or Sokkia SDR33 / Leica GSI text)."""
    text = raw_bytes.decode('utf-8', errors='replace')
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    fname = (filename or 'survey.csv').lower()
    points = []
    fmt = 'csv'

    if fname.endswith('.sdr') or any(ln.startswith(('08TP', '09F1', '08KI')) for ln in lines[:12]):
        fmt = 'sokkia_sdr'
        for idx, ln in enumerate(lines):
            if ln.startswith('08TP') or ln.startswith('08KI'):
                # Try delimited tokens first, else fixed-width Sokkia SDR fields
                parts = re.split(r'[,\s]+', ln[4:].strip())
                nums = [p for p in parts if re.match(r'^-?\d+(?:\.\d+)?$', p)]
                if len(nums) >= 3:
                    n, e, z = float(nums[0]), float(nums[1]), float(nums[2])
                    pt_id = parts[0] if not re.match(r'^-?\d+(?:\.\d+)?$', parts[0]) else f'PT{idx+1}'
                    points.append({'id': pt_id[:16], 'e': e, 'n': n, 'z': z, 'code': parts[-1] if len(parts) > 4 else 'TOPO'})
    elif fname.endswith('.gsi') or any(ln.startswith(('11', '*11')) for ln in lines[:8]):
        fmt = 'leica_gsi'
        for idx, ln in enumerate(lines):
            m_e = re.search(r'81[.\d]*\+([+-]?\d+)', ln)
            m_n = re.search(r'82[.\d]*\+([+-]?\d+)', ln)
            m_z = re.search(r'83[.\d]*\+([+-]?\d+)', ln)
            m_id = re.search(r'(?:\*?11)[.\d]*\+([^\s]+)', ln)
            if m_e and m_n:
                points.append({
                    'id': (m_id.group(1).lstrip('0') or f'P{idx+1}')[:16] if m_id else f'P{idx+1}',
                    'e': float(m_e.group(1)) / 1000.0,
                    'n': float(m_n.group(1)) / 1000.0,
                    'z': float(m_z.group(1)) / 1000.0 if m_z else 100.0,
                    'code': 'GSI',
                })

    if not points:
        fmt = 'csv'
        reader = csv.reader(io.StringIO(text))
        rows = [r for r in reader if r and any(c.strip() for c in r)]
        if rows:
            first_low = [c.strip().lower() for c in rows[0]]
            has_header = any(any(k in c for k in ('east', 'north', 'pt', 'point', 'rl', 'elev', 'z', 'x', 'y')) for c in first_low)
            start_i = 1 if has_header else 0
            # Identify column order (PENZ vs PNEZ)
            idx_pt, idx_e, idx_n, idx_z, idx_c = 0, 1, 2, 3, 4
            if has_header:
                for ci, col in enumerate(first_low):
                    if col in ('pt', 'point', 'id', 'station'):
                        idx_pt = ci
                    elif col in ('e', 'easting', 'x'):
                        idx_e = ci
                    elif col in ('n', 'northing', 'y'):
                        idx_n = ci
                    elif col in ('z', 'rl', 'elev', 'elevation'):
                        idx_z = ci
                    elif col in ('code', 'desc', 'remarks'):
                        idx_c = ci
            for ridx, r in enumerate(rows[start_i:], start=1):
                try:
                    # Handle space-delimited if only 1 column
                    if len(r) == 1:
                        r = re.split(r'[\s;\t]+', r[0].strip())
                    e_val = float(r[idx_e])
                    n_val = float(r[idx_n])
                    z_val = float(r[idx_z]) if idx_z < len(r) and r[idx_z].strip() else 100.0
                    pt_id = str(r[idx_pt]).strip() if idx_pt < len(r) else f'P{ridx}'
                    code = str(r[idx_c]).strip() if idx_c < len(r) else 'SPOT'
                    points.append({'id': pt_id[:16], 'e': round(e_val, 4), 'n': round(n_val, 4), 'z': round(z_val, 4), 'code': code[:24]})
                except (ValueError, IndexError):
                    continue

    return {
        'format': fmt,
        'count': len(points),
        'points': points[:2000],
    }


# ── IDW Surface, Marching Squares Contours & Exact Cut/Fill Volume ───────────

def _triangle_cut_fill(p1, p2, p3) -> tuple:
    """
    Exact linear Cut (>0) and Fill (<0) prism volume over a single triangle with vertices
    (x, y, h), where h = Z_ground - Z_design.
    """
    x1, y1, h1 = p1
    x2, y2, h2 = p2
    x3, y3, h3 = p3
    area = 0.5 * abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))
    if area <= 1e-12:
        return 0.0, 0.0

    # All positive or zero
    if h1 >= 0 and h2 >= 0 and h3 >= 0:
        return area * (h1 + h2 + h3) / 3.0, 0.0
    # All negative or zero
    if h1 <= 0 and h2 <= 0 and h3 <= 0:
        return 0.0, area * abs(h1 + h2 + h3) / 3.0

    # Mixed signs: sort vertices by sign (single opposite vertex vs two same-sign vertices)
    pts = [(x1, y1, h1), (x2, y2, h2), (x3, y3, h3)]
    pos = [p for p in pts if p[2] > 0]
    neg = [p for p in pts if p[2] < 0]
    zero = [p for p in pts if p[2] == 0]

    # Flip if single vertex is negative instead of positive so we only write one clean split formula
    flipped = False
    if len(pos) == 1:
        v0 = pos[0]
        others = neg + zero
    elif len(neg) == 1:
        flipped = True
        v0 = (neg[0][0], neg[0][1], -neg[0][2])
        others = [(p[0], p[1], -p[2]) for p in (pos + zero)]
    else:
        # Fallback if zeros make counts 0
        avg = (h1 + h2 + h3) / 3.0
        return (area * avg, 0.0) if avg >= 0 else (0.0, area * abs(avg))

    # v0 has h0 > 0; others a, b have ha <= 0, hb <= 0
    va, vb = others[0], others[1]

    def _zero_cross(vp, vq):
        t = vp[2] / (vp[2] - vq[2])
        return (vp[0] + t * (vq[0] - vp[0]), vp[1] + t * (vq[1] - vp[1]), 0.0)

    pa = _zero_cross(v0, va)
    pb = _zero_cross(v0, vb)
    area_tip = 0.5 * abs((pa[0] - v0[0]) * (pb[1] - v0[1]) - (pb[0] - v0[0]) * (pa[1] - v0[1]))
    vol_pos = area_tip * (v0[2] / 3.0)
    # Remaining quadrilateral (pa, va, vb, pb) has strictly <=0 heights
    area_rem = max(0.0, area - area_tip)
    area_t1 = 0.5 * abs((va[0] - pa[0]) * (vb[1] - pa[1]) - (vb[0] - pa[0]) * (va[1] - pa[1]))
    area_t2 = max(0.0, area_rem - area_t1)
    vol_neg = area_t1 * abs(va[2] + vb[2]) / 3.0 + area_t2 * abs(vb[2]) / 3.0

    return (vol_neg, vol_pos) if flipped else (vol_pos, vol_neg)


def _marching_squares_segments(grid_z: np.ndarray, xs: np.ndarray, ys: np.ndarray, level: float) -> list:
    """Extract contour line segments [((x1,y1),(x2,y2)), ...] at elevation `level`."""
    ny, nx = grid_z.shape
    segs = []

    def _interp(x1, y1, z1, x2, y2, z2):
        dz = z2 - z1
        t = 0.5 if abs(dz) < 1e-12 else (level - z1) / dz
        t = max(0.0, min(1.0, t))
        return (round(float(x1 + t * (x2 - x1)), 3), round(float(y1 + t * (y2 - y1)), 3))

    for j in range(ny - 1):
        y0, y1 = ys[j], ys[j + 1]
        for i in range(nx - 1):
            x0, x1 = xs[i], xs[i + 1]
            # Corners: BL(0), BR(1), TR(2), TL(3)
            z0 = float(grid_z[j, i])
            z1 = float(grid_z[j, i + 1])
            z2 = float(grid_z[j + 1, i + 1])
            z3 = float(grid_z[j + 1, i])
            pts = []
            edges = [
                ((z0 >= level) != (z1 >= level), (x0, y0, z0, x1, y0, z1)),  # bottom
                ((z1 >= level) != (z2 >= level), (x1, y0, z1, x1, y1, z2)),  # right
                ((z2 >= level) != (z3 >= level), (x1, y1, z2, x0, y1, z3)),  # top
                ((z3 >= level) != (z0 >= level), (x0, y1, z3, x0, y0, z0)),  # left
            ]
            for crossed, args in edges:
                if crossed:
                    pts.append(_interp(*args))
            if len(pts) == 2:
                segs.append([pts[0], pts[1]])
            elif len(pts) == 4:
                center = 0.25 * (z0 + z1 + z2 + z3)
                if (center >= level) == (z0 >= level):
                    segs.append([pts[0], pts[1]])
                    segs.append([pts[2], pts[3]])
                else:
                    segs.append([pts[0], pts[3]])
                    segs.append([pts[1], pts[2]])
    return segs


def compute_contours_and_earthwork(
    points: list,
    contour_interval: float = 0.5,
    design_rl: float = None,
    slope_x: float = 0.0,
    slope_y: float = 0.0,
    grid_n: int = 24,
    swell_factor: float = 1.15,
    shrinkage_factor: float = 0.90,
) -> dict:
    """
    Build IDW elevation grid from survey spot levels, extract Marching-Squares contours,
    and integrate exact Cut & Fill volumes against flat or graded formation plane.
    """
    clean_pts = []
    for idx, p in enumerate(points or []):
        e = float(p.get('e', p.get('easting', p.get('x', 0.0))))
        n = float(p.get('n', p.get('northing', p.get('y', 0.0))))
        z = float(p.get('z', p.get('rl', 100.0)))
        clean_pts.append({'id': str(p.get('id', f'P{idx+1}')), 'e': e, 'n': n, 'z': z, 'code': str(p.get('code', ''))})

    if len(clean_pts) < 3:
        raise ValueError('At least 3 survey spot-level points are required to build a terrain surface.')

    arr_e = np.array([p['e'] for p in clean_pts], dtype=float)
    arr_n = np.array([p['n'] for p in clean_pts], dtype=float)
    arr_z = np.array([p['z'] for p in clean_pts], dtype=float)

    min_e, max_e = float(arr_e.min()), float(arr_e.max())
    min_n, max_n = float(arr_n.min()), float(arr_n.max())
    if max_e - min_e < 1e-4:
        max_e += 1.0
    if max_n - min_n < 1e-4:
        max_n += 1.0

    gn = max(8, min(48, int(grid_n or 24)))
    xs = np.linspace(min_e, max_e, gn)
    ys = np.linspace(min_n, max_n, gn)
    gx, gy = np.meshgrid(xs, ys)

    # Vectorized IDW (power=2) baseline + fallback outside Delaunay TIN convex hull
    de = gx[..., None] - arr_e[None, None, :]
    dn = gy[..., None] - arr_n[None, None, :]
    dist2 = de * de + dn * dn
    exact = dist2 < 1e-12
    safe_d2 = np.where(exact, 1.0, dist2)
    weights = 1.0 / safe_d2
    idw_z = np.sum(weights * arr_z[None, None, :], axis=-1) / np.sum(weights, axis=-1)
    if np.any(exact):
        first_exact_idx = np.argmax(exact, axis=-1)
        exact_mask = np.any(exact, axis=-1)
        idw_z = np.where(exact_mask, arr_z[first_exact_idx], idw_z)

    # Prefer piecewise-linear Delaunay TIN surface inside convex hull (exact on planar slopes/ramps)
    surf_z = idw_z
    try:
        from scipy.interpolate import LinearNDInterpolator
        tin = LinearNDInterpolator(np.column_stack([arr_e, arr_n]), arr_z)
        tin_z = tin(gx, gy)
        surf_z = np.where(np.isnan(tin_z), idw_z, tin_z)
    except Exception:
        pass

    mean_z = float(arr_z.mean())
    base_design_rl = mean_z if design_rl in (None, '') else float(design_rl)
    cx, cy = 0.5 * (min_e + max_e), 0.5 * (min_n + max_n)
    sx = float(slope_x or 0.0)
    sy = float(slope_y or 0.0)

    design_grid = base_design_rl + sx * (gx - cx) + sy * (gy - cy)
    diff_grid = surf_z - design_grid

    cut_vol = 0.0
    fill_vol = 0.0
    for j in range(gn - 1):
        for i in range(gn - 1):
            p00 = (float(xs[i]), float(ys[j]), float(diff_grid[j, i]))
            p10 = (float(xs[i + 1]), float(ys[j]), float(diff_grid[j, i + 1]))
            p11 = (float(xs[i + 1]), float(ys[j + 1]), float(diff_grid[j + 1, i + 1]))
            p01 = (float(xs[i]), float(ys[j + 1]), float(diff_grid[j + 1, i]))
            c1, f1 = _triangle_cut_fill(p00, p10, p11)
            c2, f2 = _triangle_cut_fill(p00, p11, p01)
            cut_vol += c1 + c2
            fill_vol += f1 + f2

    # Contour extraction
    z_min_g, z_max_g = float(surf_z.min()), float(surf_z.max())
    ci = max(0.05, float(contour_interval or 0.5))
    while (z_max_g - z_min_g) / ci > 45:
        ci *= 2.0

    start_lvl = math.ceil(z_min_g / ci) * ci
    contours = []
    lvl = start_lvl
    idx_c = 0
    while lvl <= z_max_g + 1e-6 and idx_c < 60:
        segs = _marching_squares_segments(surf_z, xs, ys, lvl)
        if segs:
            is_major = abs((lvl / (ci * 5.0)) - round(lvl / (ci * 5.0))) < 1e-4 or idx_c % 5 == 0
            contours.append({
                'elevation': round(lvl, 3),
                'major': is_major,
                'segments': segs,
            })
        lvl += ci
        idx_c += 1

    swell = max(0.5, float(swell_factor or 1.0))
    shrink = max(0.5, float(shrinkage_factor or 1.0))
    plan_area = (max_e - min_e) * (max_n - min_n)

    return {
        'bounds': {'min_e': round(min_e, 3), 'max_e': round(max_e, 3), 'min_n': round(min_n, 3), 'max_n': round(max_n, 3)},
        'plan_area_sqm': round(plan_area, 2),
        'elevation_stats': {
            'min_rl': round(float(arr_z.min()), 3),
            'max_rl': round(float(arr_z.max()), 3),
            'mean_rl': round(mean_z, 3),
            'design_rl': round(base_design_rl, 3),
        },
        'earthwork': {
            'cut_bank_m3': round(cut_vol, 3),
            'fill_compacted_m3': round(fill_vol, 3),
            'cut_loose_haul_m3': round(cut_vol * swell, 3),
            'fill_bank_needed_m3': round(fill_vol / shrink, 3),
            'net_balance_m3': round(cut_vol - (fill_vol / shrink), 3),
            'max_cut_depth_m': round(max(0.0, float(diff_grid.max())), 3),
            'max_fill_depth_m': round(max(0.0, float(-diff_grid.min())), 3),
        },
        'contour_interval_m': round(ci, 3),
        'contours': contours,
        'grid': {
            'nx': gn,
            'ny': gn,
            'xs': [round(float(x), 3) for x in xs],
            'ys': [round(float(y), 3) for y in ys],
            'diff_z': [[round(float(v), 3) for v in row] for row in diff_grid],
        },
        'points': clean_pts,
    }


def generate_survey_dxf_bytes(survey_data: dict, project_name: str = 'ConstructAI_Survey') -> bytes:
    """Export spot levels, traverse lines, and extracted contours to R2010 AutoCAD DXF."""
    doc = ezdxf.new('R2010')
    doc.header['$INSUNITS'] = 6  # Meters
    doc.header['$MEASUREMENT'] = 1
    msp = doc.modelspace()

    for name, color in [
        ('SURV-POINTS', 3),
        ('SURV-LABELS', 7),
        ('SURV-TRAVERSE', 1),
        ('SURV-CONTOUR-MAJOR', 30),
        ('SURV-CONTOUR-MINOR', 8),
    ]:
        if name not in doc.layers:
            doc.layers.add(name, color=color)

    for p in survey_data.get('points', []):
        e = float(p.get('e', p.get('easting', 0.0)))
        n = float(p.get('n', p.get('northing', 0.0)))
        z = float(p.get('z', p.get('rl', 0.0)))
        msp.add_point((e, n, z), dxfattribs={'layer': 'SURV-POINTS'})
        lbl = f"{p.get('id', '')} ({z:.2f})"
        msp.add_text(lbl, dxfattribs={'layer': 'SURV-LABELS', 'height': 0.6}).set_placement((e + 0.3, n + 0.3))

    trav_pts = survey_data.get('traverse_points', [])
    if len(trav_pts) >= 2:
        pts_xy = [(float(p['e']), float(p['n'])) for p in trav_pts]
        msp.add_lwpolyline(pts_xy, dxfattribs={'layer': 'SURV-TRAVERSE'})

    for c in survey_data.get('contours', []):
        layer = 'SURV-CONTOUR-MAJOR' if c.get('major') else 'SURV-CONTOUR-MINOR'
        elev = float(c.get('elevation', 0.0))
        for seg in c.get('segments', []):
            if len(seg) == 2:
                msp.add_line(
                    (float(seg[0][0]), float(seg[0][1]), elev),
                    (float(seg[1][0]), float(seg[1][1]), elev),
                    dxfattribs={'layer': layer},
                )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode('utf-8')


def generate_survey_pdf_bytes(report: dict, project_name: str = 'ConstructAI_Survey') -> bytes:
    """Generate ReportLab A4 Landscape Surveying, Traverse, RL & Earthwork Cut/Fill PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>ConstructAI Pro — Surveying, Geomatics &amp; Earthwork Computation Report</b>", styles['Title']),
        Paragraph(f"Project: <b>{project_name}</b> &nbsp;|&nbsp; Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']),
        Spacer(1, 8),
    ]

    ew = report.get('earthwork') or {}
    if ew:
        stats = report.get('elevation_stats') or {}
        story.append(Paragraph("<b>1. Earthwork Cut &amp; Fill Surface Summary</b>", styles['Heading3']))
        ew_tbl = Table([
            ['Plan Area (m²)', 'Ground RL Range (m)', 'Design Formation RL', 'Cut Bank (m³)', 'Fill Compacted (m³)', 'Net Balance (m³)'],
            [
                f"{report.get('plan_area_sqm', 0):,.1f}",
                f"{stats.get('min_rl', '-')} to {stats.get('max_rl', '-')}",
                f"{stats.get('design_rl', '-')} m",
                f"{ew.get('cut_bank_m3', 0):,.2f}",
                f"{ew.get('fill_compacted_m3', 0):,.2f}",
                f"{ew.get('net_balance_m3', 0):+,.2f}",
            ],
        ], colWidths=[38 * mm, 48 * mm, 42 * mm, 42 * mm, 44 * mm, 44 * mm])
        ew_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f2942')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ]))
        story.extend([ew_tbl, Spacer(1, 10)])

    trav = report.get('traverse') or {}
    if trav.get('legs'):
        story.append(Paragraph(
            f"<b>2. Traverse Adjustment ({str(trav.get('method', '')).title()})</b> — Closure Error: {trav.get('linear_misclosure_m', 0)} m ({trav.get('relative_precision', '')}) | Area: {trav.get('polygon', {}).get('area_sqm', 0):,.2f} m²",
            styles['Heading3'],
        ))
        t_rows = [['Leg', 'Dist (m)', 'WCB (DMS)', 'Raw dE', 'Raw dN', 'Corr E/N', 'Adj Easting (m)', 'Adj Northing (m)']]
        for lg in trav['legs'][:35]:
            t_rows.append([
                f"{lg['from_pt']}->{lg['to_pt']}",
                f"{lg['distance_m']:.3f}",
                lg['bearing_dms'],
                f"{lg['raw_de']:+.3f}",
                f"{lg['raw_dn']:+.3f}",
                f"{lg['corr_e']:+.3f} / {lg['corr_n']:+.3f}",
                f"{lg['easting']:.3f}",
                f"{lg['northing']:.3f}",
            ])
        tt = Table(t_rows, colWidths=[28 * mm, 24 * mm, 32 * mm, 24 * mm, 24 * mm, 34 * mm, 40 * mm, 40 * mm], repeatRows=1)
        tt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e4976')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ]))
        story.extend([tt, Spacer(1, 10)])

    lvl = report.get('levelling') or {}
    if lvl.get('rows'):
        chk = 'PASSED' if lvl.get('arithmetic_check_passed') else 'CHECK FAILED'
        story.append(Paragraph(
            f"<b>3. Differential Levelling &amp; RL Sheet</b> — Sum(BS)-Sum(FS): {lvl.get('sum_bs_minus_fs', 0):+.4f} m | Last-First RL: {lvl.get('last_minus_first_rl', 0):+.4f} m ({chk})",
            styles['Heading3'],
        ))
        l_rows = [['Station', 'Chainage', 'BS (m)', 'IS (m)', 'FS (m)', 'HI (m)', 'Rise / Fall', 'Adjusted RL (m)', 'Remarks']]
        for r in lvl['rows'][:35]:
            rf = f"+{r['rise']:.3f}" if r['rise'] is not None else (f"-{r['fall']:.3f}" if r['fall'] is not None else '-')
            l_rows.append([
                r['station'], str(r['chainage_m']),
                f"{r['bs']:.3f}" if r['bs'] is not None else '-',
                f"{r['is_reading']:.3f}" if r['is_reading'] is not None else '-',
                f"{r['fs']:.3f}" if r['fs'] is not None else '-',
                f"{r['hi']:.3f}" if r['hi'] is not None else '-',
                rf,
                f"{r['adj_rl']:.4f}",
                r['remarks'][:28],
            ])
        lt = Table(l_rows, colWidths=[26 * mm, 20 * mm, 20 * mm, 20 * mm, 20 * mm, 24 * mm, 24 * mm, 32 * mm, 64 * mm], repeatRows=1)
        lt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f766e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ]))
        story.append(lt)

    doc.build(story)
    return buf.getvalue()
