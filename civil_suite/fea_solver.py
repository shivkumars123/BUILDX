"""
civil_suite/fea_solver.py
STAAD.Pro & ETABS-style Structural Analysis Engine:
  1. 2D Frame Direct Stiffness Matrix FEA Solver (axial + shear + bending + UDL + load combos)
  2. Multi-storey ETABS-style Modal Eigenvalue, IS-1893:2016 Seismic, IS-875 Wind & Drift Analyzer
"""
import io
import math
import numpy as np


E_MODULUS_KPA = {
    'M20': 5000.0 * math.sqrt(20.0) * 1000.0,  # ~22.36e6 kPa
    'M25': 5000.0 * math.sqrt(25.0) * 1000.0,  # 25.0e6 kPa
    'M30': 5000.0 * math.sqrt(30.0) * 1000.0,  # ~27.39e6 kPa
    'M35': 5000.0 * math.sqrt(35.0) * 1000.0,  # ~29.58e6 kPa
    'STEEL': 200.0e6,
}

# Standard Indian Steel Rolled Sections (SP:6(1) / IS-808, yield fy=250 MPa)
IS_STEEL_PROFILES = {
    'ISMB-150': {'h_mm': 150, 'bf_mm': 80, 'tw_mm': 4.8, 'tf_mm': 7.6, 'area_cm2': 19.00, 'iz_cm4': 726.4, 'iy_cm4': 52.6, 'zpz_cm3': 110.5, 'wt_kg_m': 14.9},
    'ISMB-200': {'h_mm': 200, 'bf_mm': 100, 'tw_mm': 5.7, 'tf_mm': 10.8, 'area_cm2': 32.33, 'iz_cm4': 2235.4, 'iy_cm4': 150.0, 'zpz_cm3': 253.8, 'wt_kg_m': 25.4},
    'ISMB-250': {'h_mm': 250, 'bf_mm': 125, 'tw_mm': 6.9, 'tf_mm': 12.5, 'area_cm2': 47.55, 'iz_cm4': 5131.6, 'iy_cm4': 334.5, 'zpz_cm3': 465.7, 'wt_kg_m': 37.3},
    'ISMB-300': {'h_mm': 300, 'bf_mm': 140, 'tw_mm': 7.5, 'tf_mm': 12.4, 'area_cm2': 56.26, 'iz_cm4': 8603.6, 'iy_cm4': 453.9, 'zpz_cm3': 651.7, 'wt_kg_m': 44.2},
    'ISMB-350': {'h_mm': 350, 'bf_mm': 140, 'tw_mm': 8.1, 'tf_mm': 14.2, 'area_cm2': 66.71, 'iz_cm4': 13630.3, 'iy_cm4': 537.7, 'zpz_cm3': 889.6, 'wt_kg_m': 52.4},
    'ISMB-400': {'h_mm': 400, 'bf_mm': 140, 'tw_mm': 8.9, 'tf_mm': 16.0, 'area_cm2': 78.46, 'iz_cm4': 20458.4, 'iy_cm4': 622.1, 'zpz_cm3': 1176.2, 'wt_kg_m': 61.6},
    'ISMB-450': {'h_mm': 450, 'bf_mm': 150, 'tw_mm': 9.4, 'tf_mm': 17.4, 'area_cm2': 92.27, 'iz_cm4': 30390.8, 'iy_cm4': 834.0, 'zpz_cm3': 1533.4, 'wt_kg_m': 72.4},
    'ISMB-500': {'h_mm': 500, 'bf_mm': 180, 'tw_mm': 10.2, 'tf_mm': 17.2, 'area_cm2': 110.74, 'iz_cm4': 45218.3, 'iy_cm4': 1369.8, 'zpz_cm3': 2074.7, 'wt_kg_m': 86.9},
    'ISMC-200': {'h_mm': 200, 'bf_mm': 75, 'tw_mm': 6.1, 'tf_mm': 11.4, 'area_cm2': 28.21, 'iz_cm4': 1819.3, 'iy_cm4': 140.4, 'zpz_cm3': 208.0, 'wt_kg_m': 22.1},
    'ISA-100x100x10': {'h_mm': 100, 'bf_mm': 100, 'tw_mm': 10.0, 'tf_mm': 10.0, 'area_cm2': 19.03, 'iz_cm4': 177.0, 'iy_cm4': 177.0, 'zpz_cm3': 35.0, 'wt_kg_m': 14.9},
}

SEISMIC_ZONE_Z = {'II': 0.10, 'III': 0.16, 'IV': 0.24, 'V': 0.36}


def _transform_matrix(c: float, s: float) -> np.ndarray:
    return np.array([
        [c,  s, 0, 0,  0, 0],
        [-s, c, 0, 0,  0, 0],
        [0,  0, 1, 0,  0, 0],
        [0,  0, 0, c,  s, 0],
        [0,  0, 0, -s, c, 0],
        [0,  0, 0, 0,  0, 1],
    ], dtype=float)


def _local_stiffness(E: float, A: float, I: float, L: float) -> np.ndarray:
    ea_l = E * A / L
    ei = E * I
    l2 = L * L
    l3 = L * L * L
    return np.array([
        [ea_l,   0,            0,           -ea_l,   0,            0],
        [0,      12*ei/l3,     6*ei/l2,      0,     -12*ei/l3,     6*ei/l2],
        [0,      6*ei/l2,      4*ei/L,       0,     -6*ei/l2,      2*ei/L],
        [-ea_l,  0,            0,            ea_l,   0,            0],
        [0,     -12*ei/l3,    -6*ei/l2,      0,      12*ei/l3,    -6*ei/l2],
        [0,      6*ei/l2,      2*ei/L,       0,     -6*ei/l2,      4*ei/L],
    ], dtype=float)


def solve_frame_fea(payload: dict) -> dict:
    """
    Solve 2D structural frame via Direct Stiffness Method.
    Units: coordinates in m, section b/d in mm, UDL in kN/m (gravity downward +ve),
           nodal forces in kN, moments in kN-m.
    """
    nodes_in = payload.get('nodes', [])
    members_in = payload.get('members', [])
    nodal_loads = payload.get('nodal_loads', [])
    load_combo = str(payload.get('load_combo', '1.5(DL+LL)'))

    if not nodes_in or not members_in:
        raise ValueError('At least 2 nodes and 1 member are required.')

    # Load factor presets
    dl_ll_factor = 1.5
    lat_factor = 0.0
    if '1.2' in load_combo:
        dl_ll_factor = 1.2
        lat_factor = 1.2
    elif 'EQ' in load_combo.upper() or 'WL' in load_combo.upper():
        dl_ll_factor = 1.5 if '1.5' in load_combo else 1.2
        lat_factor = dl_ll_factor

    node_idx = {}
    nodes = []
    for i, n in enumerate(nodes_in):
        nid = str(n['id'])
        node_idx[nid] = i
        nodes.append({
            'id': nid,
            'x': float(n['x']),
            'y': float(n['y']),
            'restraint': str(n.get('restraint', 'free')).lower(),
        })

    n_nodes = len(nodes)
    ndof = 3 * n_nodes
    K_global = np.zeros((ndof, ndof), dtype=float)
    F_global = np.zeros(ndof, dtype=float)

    # Apply nodal loads & spring supports prep
    for nl in nodal_loads:
        nid = str(nl.get('node_id', ''))
        if nid not in node_idx:
            continue
        idx = node_idx[nid]
        fx = float(nl.get('fx', 0.0)) * (lat_factor if lat_factor > 0 else 1.0)
        fy = float(nl.get('fy', 0.0)) * dl_ll_factor
        mz = float(nl.get('mz', 0.0)) * dl_ll_factor
        F_global[3 * idx + 0] += fx
        F_global[3 * idx + 1] += fy
        F_global[3 * idx + 2] += mz

    # Elastic spring supports (restraint == 'spring')
    for i, node_raw in enumerate(nodes_in):
        if nodes[i]['restraint'] == 'spring':
            K_global[3*i, 3*i] += max(0.0, float(node_raw.get('kx_kn_m', 0.0)))
            K_global[3*i+1, 3*i+1] += max(0.0, float(node_raw.get('ky_kn_m', 50000.0)))
            K_global[3*i+2, 3*i+2] += max(0.0, float(node_raw.get('kz_knm_rad', 0.0)))

    elem_records = []
    for m in members_in:
        n1_id = str(m['n1'])
        n2_id = str(m['n2'])
        if n1_id not in node_idx or n2_id not in node_idx:
            continue
        i1, i2 = node_idx[n1_id], node_idx[n2_id]
        x1, y1 = nodes[i1]['x'], nodes[i1]['y']
        x2, y2 = nodes[i2]['x'], nodes[i2]['y']
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1e-4:
            continue
        c, s = dx / L, dy / L

        profile_name = str(m.get('profile', '')).upper()
        prof = IS_STEEL_PROFILES.get(profile_name)
        if prof:
            mat = 'STEEL'
            E = E_MODULUS_KPA['STEEL']
            A = prof['area_cm2'] * 1e-4
            I = prof['iz_cm4'] * 1e-8
            b_m = prof['bf_mm'] / 1000.0
            d_m = prof['h_mm'] / 1000.0
            sw_unfactored = prof['wt_kg_m'] * 9.81 / 1000.0
        else:
            b_m = max(0.05, float(m.get('b_mm', 300)) / 1000.0)
            d_m = max(0.05, float(m.get('d_mm', 450)) / 1000.0)
            mat = str(m.get('material', 'M25')).upper()
            E = E_MODULUS_KPA.get(mat, E_MODULUS_KPA['M25'])
            A = b_m * d_m
            I = (b_m * (d_m ** 3)) / 12.0
            sw_unfactored = 25.0 * A if mat != 'STEEL' else 78.5 * A

        include_sw = bool(m.get('include_sw', True))
        sw_kn_m = sw_unfactored if include_sw else 0.0

        # Gravity UDL / Trapezoidal UVL (kN/m downward in global -Y)
        w1_grav = (float(m.get('udl_kn_m', 0.0)) + sw_kn_m) * dl_ll_factor
        w2_raw = m.get('udl_end_kn_m')
        w2_grav = w1_grav if (w2_raw is None or w2_raw == '') else (float(w2_raw) + sw_kn_m) * dl_ll_factor

        wx1, wy1 = -w1_grav * s, -w1_grav * c
        wx2, wy2 = -w2_grav * s, -w2_grav * c
        wx_avg = 0.5 * (wx1 + wx2)
        dq_y = wy2 - wy1

        # Fixed-end force vector in local coords for linear load qy(x) = wy1 + dq_y*(x/L)
        f_eq_orig = np.array([
            -wx_avg * L / 2.0,
            -(wy1 * L / 2.0 + 3.0 * dq_y * L / 20.0),
            -(wy1 * (L ** 2) / 12.0 + dq_y * (L ** 2) / 30.0),
            -wx_avg * L / 2.0,
            -(wy1 * L / 2.0 + 7.0 * dq_y * L / 20.0),
            +(wy1 * (L ** 2) / 12.0 + dq_y * (L ** 2) / 20.0),
        ], dtype=float)

        # Optional point load along span (kN downward) at alpha = a/L
        pt_load_unfact = float(m.get('point_load_kn', 0.0) or 0.0)
        pt_ratio = max(0.05, min(0.95, float(m.get('point_load_ratio', 0.5) or 0.5)))
        pt_f = pt_load_unfact * dl_ll_factor
        pt_a = pt_ratio * L
        pt_b = L - pt_a
        px_loc = -pt_f * s
        py_loc = -pt_f * c
        if abs(pt_f) > 1e-6:
            f_eq_orig[0] += -px_loc * (pt_b / L)
            f_eq_orig[3] += -px_loc * (pt_a / L)
            f_eq_orig[1] += -py_loc * (pt_b ** 2) * (3.0 * pt_a + pt_b) / (L ** 3)
            f_eq_orig[2] += -py_loc * pt_a * (pt_b ** 2) / (L ** 2)
            f_eq_orig[4] += -py_loc * (pt_a ** 2) * (pt_a + 3.0 * pt_b) / (L ** 3)
            f_eq_orig[5] += +py_loc * (pt_a ** 2) * pt_b / (L ** 2)

        k_orig = _local_stiffness(E, A, I, L)

        # Optional Moment End Releases (static condensation on DOFs [2] start, [5] end)
        rel_s = str(m.get('release_start', 'none')).lower()
        rel_e = str(m.get('release_end', 'none')).lower()
        drop_dofs = []
        if rel_s in ('moment', 'pin', 'hinge', 'mz', 'true'):
            drop_dofs.append(2)
        if rel_e in ('moment', 'pin', 'hinge', 'mz', 'true'):
            drop_dofs.append(5)

        k_local = k_orig.copy()
        f_eq_local = f_eq_orig.copy()
        release_cond = None
        if drop_dofs:
            keep = [idx for idx in range(6) if idx not in drop_dofs]
            k_aa = k_orig[np.ix_(keep, keep)]
            k_ab = k_orig[np.ix_(keep, drop_dofs)]
            k_ba = k_orig[np.ix_(drop_dofs, keep)]
            k_bb = k_orig[np.ix_(drop_dofs, drop_dofs)]
            f_a = f_eq_orig[keep]
            f_b = f_eq_orig[drop_dofs]
            k_bb_inv_ba = np.linalg.solve(k_bb, k_ba)
            k_bb_inv_fb = np.linalg.solve(k_bb, f_b)
            k_local = np.zeros((6, 6), dtype=float)
            f_eq_local = np.zeros(6, dtype=float)
            k_local[np.ix_(keep, keep)] = k_aa - k_ab @ k_bb_inv_ba
            f_eq_local[keep] = f_a - k_ab @ k_bb_inv_fb
            release_cond = {'keep': keep, 'drop': drop_dofs, 'k_bb_inv_ba': k_bb_inv_ba, 'k_bb_inv_fb': k_bb_inv_fb}

        T = _transform_matrix(c, s)
        k_global_elem = T.T @ k_local @ T
        f_eq_global = T.T @ f_eq_local

        dofs = [3*i1, 3*i1+1, 3*i1+2, 3*i2, 3*i2+1, 3*i2+2]
        for r_i, dr in enumerate(dofs):
            F_global[dr] -= f_eq_global[r_i]
            for c_i, dc in enumerate(dofs):
                K_global[dr, dc] += k_global_elem[r_i, c_i]

        elem_records.append({
            'id': str(m.get('id', f'{n1_id}-{n2_id}')),
            'n1': n1_id,
            'n2': n2_id,
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2,
            'L': L, 'c': c, 's': s,
            'b_mm': round(b_m * 1000), 'd_mm': round(d_m * 1000),
            'material': mat,
            'profile': profile_name if prof else '',
            'prof_data': prof,
            'E': E, 'A': A, 'I': I,
            'wx1': wx1, 'wx2': wx2, 'wy1': wy1, 'dq_y': dq_y,
            'px_loc': px_loc, 'py_loc': py_loc, 'pt_a': pt_a, 'pt_f': pt_f,
            'rel_s': rel_s, 'rel_e': rel_e, 'release_cond': release_cond,
            'udl_factored': round(0.5 * (w1_grav + w2_grav), 2),
            'dofs': dofs,
            'T': T, 'k_orig': k_orig, 'f_eq_orig': f_eq_orig,
            'k_local': k_local, 'f_eq_local': f_eq_local,
        })

    # Boundary conditions
    fixed_dofs = set()
    for i, node in enumerate(nodes):
        r = node['restraint']
        if r == 'fixed':
            fixed_dofs.update([3*i, 3*i+1, 3*i+2])
        elif r == 'pinned':
            fixed_dofs.update([3*i, 3*i+1])
        elif r == 'roller':
            fixed_dofs.add(3*i+1)

    free_dofs = [d for d in range(ndof) if d not in fixed_dofs]
    u = np.zeros(ndof, dtype=float)
    if free_dofs:
        K_ff = K_global[np.ix_(free_dofs, free_dofs)]
        F_f = F_global[free_dofs]
        try:
            u_free = np.linalg.solve(K_ff, F_f)
        except np.linalg.LinAlgError:
            u_free = np.linalg.lstsq(K_ff, F_f, rcond=None)[0]
        for idx_f, dof in enumerate(free_dofs):
            u[dof] = u_free[idx_f]

    # Reactions: R = K*u - F_global (plus direct spring force for spring supports)
    R_global = K_global @ u - F_global

    node_results = []
    for i, node in enumerate(nodes):
        node_raw = nodes_in[i]
        ux_mm = round(float(u[3*i]) * 1000.0, 3)
        uy_mm = round(float(u[3*i+1]) * 1000.0, 3)
        rz_mrad = round(float(u[3*i+2]) * 1000.0, 3)
        if node['restraint'] == 'spring':
            rx = round(max(0.0, float(node_raw.get('kx_kn_m', 0.0))) * float(u[3*i]) * -1.0, 2)
            ry = round(max(0.0, float(node_raw.get('ky_kn_m', 50000.0))) * float(u[3*i+1]) * -1.0, 2)
            mz = round(max(0.0, float(node_raw.get('kz_knm_rad', 0.0))) * float(u[3*i+2]) * -1.0, 2)
        else:
            rx = round(float(R_global[3*i]), 2) if (3*i in fixed_dofs) else 0.0
            ry = round(float(R_global[3*i+1]), 2) if (3*i+1 in fixed_dofs) else 0.0
            mz = round(float(R_global[3*i+2]), 2) if (3*i+2 in fixed_dofs) else 0.0
        node_results.append({
            'id': node['id'], 'x': node['x'], 'y': node['y'],
            'restraint': node['restraint'],
            'ux_mm': ux_mm, 'uy_mm': uy_mm, 'rz_mrad': rz_mrad,
            'rx_kn': rx, 'ry_kn': ry, 'mz_knm': mz,
        })

    # Member end forces and sampled BMD/SFD/AFD/Deflection curves
    member_results = []
    max_moment_knm = 0.0
    max_shear_kn = 0.0
    max_disp_mm = 0.0

    for rec in elem_records:
        u_elem_global = u[rec['dofs']]
        u_local = rec['T'] @ u_elem_global
        rc = rec['release_cond']
        if rc:
            u_local_full = u_local.copy()
            u_local_full[rc['drop']] = -(rc['k_bb_inv_ba'] @ u_local[rc['keep']] + rc['k_bb_inv_fb'])
            u_local = u_local_full
        f_local = rec['k_orig'] @ u_local + rec['f_eq_orig']

        L = rec['L']
        n_pts = 17
        xs = np.linspace(0.0, L, n_pts)
        samples = []
        wx_avg = 0.5 * (rec['wx1'] + rec['wx2'])
        wy1, dq_y = rec['wy1'], rec['dq_y']
        px_loc, py_loc, pt_a, pt_f = rec['px_loc'], rec['py_loc'], rec['pt_a'], rec['pt_f']
        u1, v1, th1, u2, v2, th2 = u_local

        for x in xs:
            xi = x / L
            # Hermite shape functions for transverse deflection
            n1 = 1 - 3*xi*xi + 2*xi*xi*xi
            n2 = L * (xi - 2*xi*xi + xi*xi*xi)
            n3 = 3*xi*xi - 2*xi*xi*xi
            n4 = L * (-xi*xi + xi*xi*xi)
            v_loc = n1*v1 + n2*th1 + n3*v2 + n4*th2
            # Clamped-beam particular deflection for uniform + trapezoidal load + optional point load
            v_udl = ((wy1 + 0.5 * dq_y * xi) * (x**2) * ((L - x)**2)) / (24.0 * rec['E'] * rec['I'])
            v_pt = 0.0
            if abs(pt_f) > 1e-6:
                pt_b = L - pt_a
                if x <= pt_a:
                    v_pt = (py_loc * (x**2) / (6.0 * rec['E'] * rec['I'] * (L**3))) * (3.0 * pt_a * (pt_b**2) * L - (pt_b**2) * (3.0 * pt_a + pt_b) * x)
                else:
                    xr = L - x
                    v_pt = (py_loc * (xr**2) / (6.0 * rec['E'] * rec['I'] * (L**3))) * (3.0 * pt_b * (pt_a**2) * L - (pt_a**2) * (3.0 * pt_b + pt_a) * xr)
            v_tot = v_loc + v_udl + v_pt
            u_tot = (1 - xi)*u1 + xi*u2

            # Global displaced coordinate
            gx = rec['x1'] + (x + u_tot) * rec['c'] - v_tot * rec['s']
            gy = rec['y1'] + (x + u_tot) * rec['s'] + v_tot * rec['c']

            int_wx = wx_avg * x + (px_loc if (abs(pt_f) > 1e-6 and x >= pt_a) else 0.0)
            int_wy = wy1 * x + 0.5 * dq_y * (x ** 2) / L + (py_loc if (abs(pt_f) > 1e-6 and x >= pt_a) else 0.0)
            int_int_wy = 0.5 * wy1 * (x ** 2) + (1.0 / 6.0) * dq_y * (x ** 3) / L + (py_loc * (x - pt_a) if (abs(pt_f) > 1e-6 and x > pt_a) else 0.0)

            axial = -(f_local[0] + int_wx)  # +ve tension, -ve compression
            shear = f_local[1] + int_wy
            moment = -f_local[2] + f_local[1] * x + int_int_wy

            max_moment_knm = max(max_moment_knm, abs(moment))
            max_shear_kn = max(max_shear_kn, abs(shear))
            max_disp_mm = max(max_disp_mm, math.hypot(u_tot, v_tot) * 1000.0)

            samples.append({
                's': round(float(x), 3),
                'gx': round(float(gx), 4),
                'gy': round(float(gy), 4),
                'dx_mm': round(float((u_tot * rec['c'] - v_tot * rec['s']) * 1000.0), 3),
                'dy_mm': round(float((u_tot * rec['s'] + v_tot * rec['c']) * 1000.0), 3),
                'axial_kn': round(float(axial), 2),
                'shear_kn': round(float(shear), 2),
                'moment_knm': round(float(moment), 2),
            })

        peak_p = max(abs(s['axial_kn']) for s in samples)
        peak_v = max(abs(s['shear_kn']) for s in samples)
        peak_m = max(abs(s['moment_knm']) for s in samples)

        if rec['prof_data']:
            prof = rec['prof_data']
            fy_kpa = 250000.0
            md = (prof['zpz_cm3'] * 1e-6) * fy_kpa / 1.10
            vd = (prof['h_mm'] * prof['tw_mm'] * 1e-6) * fy_kpa / (math.sqrt(3.0) * 1.10)
            pd = (prof['area_cm2'] * 1e-4) * fy_kpa / 1.10
            util_ratio = round(max(peak_p / max(1.0, pd) + peak_m / max(0.5, md), peak_v / max(1.0, vd)), 2)
            sec_label = f"{rec['profile']} (IS-800)"
        else:
            fck = 25.0 if rec['material'] not in ('M20', 'M30', 'M35') else float(rec['material'][1:])
            eff_d = max(50.0, rec['d_mm'] - 35.0)
            mu_cap = 0.138 * fck * rec['b_mm'] * (eff_d ** 2) / 1e6 if rec['material'] != 'STEEL' else 180.0
            util_ratio = round(peak_m / max(1.0, mu_cap), 2)
            sec_label = f"{rec['b_mm']}×{rec['d_mm']}mm ({rec['material']})"

        member_results.append({
            'id': rec['id'],
            'n1': rec['n1'], 'n2': rec['n2'],
            'x1': rec['x1'], 'y1': rec['y1'], 'x2': rec['x2'], 'y2': rec['y2'],
            'length_m': round(L, 2),
            'section': sec_label,
            'profile': rec['profile'],
            'release_start': rec['rel_s'],
            'release_end': rec['rel_e'],
            'udl_kn_m': rec['udl_factored'],
            'axial_max_kn': round(peak_p, 2),
            'shear_max_kn': round(peak_v, 2),
            'moment_max_knm': round(peak_m, 2),
            'utilization': util_ratio,
            'status': 'PASS' if util_ratio <= 1.0 else 'OVERSTRESSED',
            'samples': samples,
        })

    return {
        'load_combo': load_combo,
        'summary': {
            'num_nodes': n_nodes,
            'num_members': len(member_results),
            'max_displacement_mm': round(max_disp_mm, 2),
            'max_moment_knm': round(max_moment_knm, 2),
            'max_shear_kn': round(max_shear_kn, 2),
            'total_vertical_reaction_kn': round(sum(n['ry_kn'] for n in node_results), 2),
        },
        'nodes': node_results,
        'members': member_results,
    }


def analyze_etabs_building(params: dict) -> dict:
    """
    ETABS-style Multi-Storey Modal Eigenvalue + IS-1893:2016 Seismic + IS-875 Part 3 Wind Analysis.
    """
    floors = max(2, min(25, int(params.get('floors', 6))))
    floor_h = max(2.7, min(5.0, float(params.get('floor_height_m', 3.2))))
    bay_x = max(3.0, min(9.0, float(params.get('bay_x_m', 4.5))))
    n_bays_x = max(1, min(8, int(params.get('bays_x', 3))))
    width_m = max(4.0, min(40.0, float(params.get('width_m', 12.0))))
    conc_grade = str(params.get('concrete_grade', 'M25')).upper()
    col_mm = max(230, min(900, int(params.get('col_size_mm', 350))))
    zone = str(params.get('seismic_zone', 'III')).upper()
    soil_type = str(params.get('soil_type', 'II')).upper()  # I (Rock), II (Medium), III (Soft)
    vb_wind = max(30.0, min(60.0, float(params.get('wind_speed_ms', 39.0))))
    importance_i = float(params.get('importance_factor', 1.2))
    response_r = float(params.get('response_reduction_r', 5.0))

    length_m = n_bays_x * bay_x
    floor_area = length_m * width_m
    num_cols = (n_bays_x + 1) * max(2, round(width_m / 4.0) + 1)

    E_kpa = E_MODULUS_KPA.get(conc_grade, E_MODULUS_KPA['M25'])
    col_m = col_mm / 1000.0
    I_col = (col_m ** 4) / 12.0
    # Effective storey lateral stiffness (12EI/h^3 per column * frame factor 0.65 for beam flexibility)
    k_storey = num_cols * (12.0 * E_kpa * I_col / (floor_h ** 3)) * 0.65  # kN/m

    # Seismic weight per floor (~11.5 kN/m2 DL + 25% of 3 kN/m2 LL = 12.25 kN/m2; roof ~9.5 kN/m2)
    w_typ = floor_area * 12.25
    w_roof = floor_area * 9.50
    weights_kn = [w_typ] * (floors - 1) + [w_roof]
    masses_t = [w / 9.81 for w in weights_kn]  # metric tonnes (kN*s^2/m)

    # Assemble Shear Building Stiffness & Mass matrices for Eigenvalue Modal Analysis
    K_mat = np.zeros((floors, floors), dtype=float)
    M_mat = np.diag(masses_t)
    for i in range(floors):
        k_below = k_storey
        k_above = k_storey if i < floors - 1 else 0.0
        K_mat[i, i] = k_below + k_above
        if i < floors - 1:
            K_mat[i, i + 1] = -k_storey
            K_mat[i + 1, i] = -k_storey

    # Solve generalized eigenvalue problem: M^-1/2 K M^-1/2 phi = omega^2 phi
    m_inv_sqrt = np.diag(1.0 / np.sqrt(masses_t))
    A_dyn = m_inv_sqrt @ K_mat @ m_inv_sqrt
    eigvals, eigvecs = np.linalg.eigh(A_dyn)
    eigvals = np.maximum(eigvals, 1e-6)
    omegas = np.sqrt(eigvals)
    periods_s = (2.0 * math.pi) / omegas

    modes = []
    for m_idx in range(min(3, floors)):
        phi = m_inv_sqrt @ eigvecs[:, m_idx]
        max_abs = np.max(np.abs(phi)) or 1.0
        phi_norm = [0.0] + [round(float(v / max_abs), 3) for v in phi]  # include base=0
        modes.append({
            'mode': m_idx + 1,
            'period_s': round(float(periods_s[m_idx]), 3),
            'frequency_hz': round(float(1.0 / periods_s[m_idx]), 2),
            'shape': phi_norm,
        })

    # IS-1893:2016 Equivalent Static Lateral Force
    H_total = floors * floor_h
    Ta = 0.075 * (H_total ** 0.75)  # bare RC frame period (IS-1893 Cl. 7.6.2)
    T1 = float(periods_s[0])

    # Spectral acceleration Sa/g per IS-1893 Cl. 6.4.2
    if soil_type == 'I':
        sa_g = 2.5 if Ta <= 0.40 else (1.0 / Ta if Ta <= 4.0 else 0.25)
    elif soil_type == 'III':
        sa_g = 2.5 if Ta <= 0.67 else (1.67 / Ta if Ta <= 4.0 else 0.42)
    else:  # Medium soil II
        sa_g = 2.5 if Ta <= 0.55 else (1.36 / Ta if Ta <= 4.0 else 0.34)

    Z = SEISMIC_ZONE_Z.get(zone, 0.16)
    Ah = (Z / 2.0) * (importance_i / response_r) * sa_g
    W_total = sum(weights_kn)
    Vb_seismic = Ah * W_total  # kN

    # Distribute Vb along height proportional to W_i * h_i^2
    elevations = [(i + 1) * floor_h for i in range(floors)]
    wh2 = [weights_kn[i] * (elevations[i] ** 2) for i in range(floors)]
    sum_wh2 = sum(wh2) or 1.0
    Qi_seismic = [Vb_seismic * (v / sum_wh2) for v in wh2]

    # IS-875 Part 3 Wind Force (approximate height factor k2 for Terrain Cat 2/3)
    wind_forces = []
    for h_i in elevations:
        k2 = 0.91 + 0.015 * min(h_i, 40.0)
        vz = vb_wind * k2
        pz_kpa = 0.6 * (vz ** 2) / 1000.0
        cf = 1.25
        area_exposed = width_m * floor_h
        wind_forces.append(pz_kpa * cf * area_exposed)

    # Storey shears, overturning moments, deflections & drifts
    storey_rows = []
    drift_limit_ratio = 0.004  # IS-1893 Cl. 7.11.1
    cum_disp_mm = 0.0
    max_drift_ratio = 0.0

    # Compute shear from top down first
    shears_eq = [0.0] * floors
    shears_wind = [0.0] * floors
    running_eq = 0.0
    running_wind = 0.0
    for i in range(floors - 1, -1, -1):
        running_eq += Qi_seismic[i]
        running_wind += wind_forces[i]
        shears_eq[i] = running_eq
        shears_wind[i] = running_wind

    for i in range(floors):
        v_eq = shears_eq[i]
        v_w = shears_wind[i]
        v_gov = max(v_eq, v_w)
        # Drift in mm under unfactored seismic shear (or governing)
        drift_m = v_eq / k_storey
        drift_mm = drift_m * 1000.0
        drift_ratio = drift_m / floor_h
        cum_disp_mm += drift_mm
        max_drift_ratio = max(max_drift_ratio, drift_ratio)

        ot_moment = sum(Qi_seismic[j] * (elevations[j] - (i * floor_h)) for j in range(i, floors))
        storey_rows.append({
            'storey': f'Story {i + 1}' + (' (Roof)' if i == floors - 1 else ''),
            'elevation_m': round(elevations[i], 2),
            'weight_kn': round(weights_kn[i], 1),
            'force_eq_kn': round(Qi_seismic[i], 1),
            'shear_eq_kn': round(v_eq, 1),
            'force_wind_kn': round(wind_forces[i], 1),
            'shear_wind_kn': round(v_w, 1),
            'overturning_knm': round(ot_moment, 1),
            'drift_mm': round(drift_mm, 2),
            'cum_disp_mm': round(cum_disp_mm, 2),
            'drift_ratio': round(drift_ratio, 5),
            'status': 'PASS' if drift_ratio <= drift_limit_ratio else 'EXCEEDS 0.004h',
        })

    return {
        'summary': {
            'floors': floors,
            'total_height_m': round(H_total, 2),
            'total_weight_kn': round(W_total, 1),
            'code_period_ta_s': round(Ta, 3),
            'modal_period_t1_s': round(T1, 3),
            'ah_factor': round(Ah, 4),
            'base_shear_eq_kn': round(Vb_seismic, 1),
            'base_shear_wind_kn': round(shears_wind[0], 1),
            'max_drift_ratio': round(max_drift_ratio, 5),
            'drift_limit_ratio': drift_limit_ratio,
            'drift_status': 'PASS' if max_drift_ratio <= drift_limit_ratio else 'WARN: Increase Column Size',
            'governing_lateral': 'Seismic (IS-1893)' if Vb_seismic >= shears_wind[0] else 'Wind (IS-875)',
        },
        'modes': modes,
        'storeys': storey_rows,
    }


def _local_stiffness_3d(E: float, G: float, A: float, Iy: float, Iz: float, J: float, L: float) -> np.ndarray:
    """12x12 local stiffness matrix for a 3D Euler-Bernoulli space frame element (6 DOFs/node)."""
    k = np.zeros((12, 12), dtype=float)
    ea = E * A / L
    gj = G * J / L
    l2 = L * L
    l3 = L * L * L

    # Axial (0, 6)
    k[0, 0] = k[6, 6] = ea
    k[0, 6] = k[6, 0] = -ea
    # Torsion (3, 9)
    k[3, 3] = k[9, 9] = gj
    k[3, 9] = k[9, 3] = -gj

    # Bending in local x-y plane (v1=1, rz1=5, v2=7, rz2=11) using Iz
    eiz = E * Iz
    k[1, 1] = k[7, 7] = 12 * eiz / l3
    k[1, 7] = k[7, 1] = -12 * eiz / l3
    k[1, 5] = k[5, 1] = k[1, 11] = k[11, 1] = 6 * eiz / l2
    k[7, 5] = k[5, 7] = k[7, 11] = k[11, 7] = -6 * eiz / l2
    k[5, 5] = k[11, 11] = 4 * eiz / L
    k[5, 11] = k[11, 5] = 2 * eiz / L

    # Bending in local x-z plane (w1=2, ry1=4, w2=8, ry2=10) using Iy; dw/dx = -theta_y
    eiy = E * Iy
    k[2, 2] = k[8, 8] = 12 * eiy / l3
    k[2, 8] = k[8, 2] = -12 * eiy / l3
    k[2, 4] = k[4, 2] = k[2, 10] = k[10, 2] = -6 * eiy / l2
    k[8, 4] = k[4, 8] = k[8, 10] = k[10, 8] = 6 * eiy / l2
    k[4, 4] = k[10, 10] = 4 * eiy / L
    k[4, 10] = k[10, 4] = 2 * eiy / L
    return k


def _rotation_matrix_3d(p1: np.ndarray, p2: np.ndarray) -> tuple:
    vec = p2 - p1
    L = float(np.linalg.norm(vec))
    x_loc = vec / max(L, 1e-9)
    if abs(x_loc[1]) > 0.99:
        v_ref = np.array([1.0, 0.0, 0.0], dtype=float)
    else:
        v_ref = np.array([0.0, 1.0, 0.0], dtype=float)
    z_loc = np.cross(x_loc, v_ref)
    z_loc /= max(float(np.linalg.norm(z_loc)), 1e-9)
    y_loc = np.cross(z_loc, x_loc)
    y_loc /= max(float(np.linalg.norm(y_loc)), 1e-9)
    R = np.vstack([x_loc, y_loc, z_loc])
    T = np.kron(np.eye(4), R)
    return R, T, L


def solve_3d_frame_fea(payload: dict) -> dict:
    """
    Full 3D Space Frame Direct Stiffness Solver (6 DOFs per node: ux, uy, uz, rx, ry, rz).
    Supports parametric building frame generation OR explicit nodes/members/nodal_loads.
    Y is vertical UP (STAAD.Pro coordinate convention).
    """
    nodes_in = payload.get('nodes')
    members_in = payload.get('members')
    nodal_loads = payload.get('nodal_loads') or []
    load_combo = str(payload.get('load_combo', '1.5(DL+LL)'))

    # Parametric 3D Frame Generator if nodes/members not explicitly passed
    if not nodes_in or not members_in:
        nx = max(1, min(5, int(payload.get('bays_x', 2))))
        nz = max(1, min(5, int(payload.get('bays_z', 2))))
        floors = max(1, min(6, int(payload.get('floors', 2))))
        bx = max(2.5, min(10.0, float(payload.get('bay_x_m', 5.0))))
        bz = max(2.5, min(10.0, float(payload.get('bay_z_m', 4.5))))
        fh = max(2.6, min(5.5, float(payload.get('floor_height_m', 3.2))))
        beam_udl = float(payload.get('beam_udl_kn_m', 22.0))
        lat_fx = float(payload.get('lat_fx_kn', 18.0))
        lat_fz = float(payload.get('lat_fz_kn', 10.0))
        col_b = int(payload.get('col_b_mm', 350))
        beam_b = int(payload.get('beam_b_mm', 250))
        beam_d = int(payload.get('beam_d_mm', 450))
        mat = str(payload.get('material', 'M25')).upper()

        nodes_in = []
        members_in = []
        nodal_loads = []
        nid_map = {}
        for fl in range(floors + 1):
            for i in range(nx + 1):
                for k in range(nz + 1):
                    nid = f'N{fl}_{i}_{k}'
                    nid_map[(fl, i, k)] = nid
                    nodes_in.append({
                        'id': nid,
                        'x': round(i * bx, 3),
                        'y': round(fl * fh, 3),
                        'z': round(k * bz, 3),
                        'restraint': 'fixed' if fl == 0 else 'free',
                    })
        for fl in range(1, floors + 1):
            # Columns from fl-1 to fl
            for i in range(nx + 1):
                for k in range(nz + 1):
                    members_in.append({
                        'id': f'C{fl}_{i}{k}', 'n1': nid_map[(fl - 1, i, k)], 'n2': nid_map[(fl, i, k)],
                        'b_mm': col_b, 'd_mm': col_b, 'material': mat, 'udl_kn_m': 0.0,
                    })
            # Beams along X and Z
            for k in range(nz + 1):
                for i in range(nx):
                    members_in.append({
                        'id': f'BX{fl}_{i}{k}', 'n1': nid_map[(fl, i, k)], 'n2': nid_map[(fl, i + 1, k)],
                        'b_mm': beam_b, 'd_mm': beam_d, 'material': mat, 'udl_kn_m': beam_udl,
                    })
            for i in range(nx + 1):
                for k in range(nz):
                    members_in.append({
                        'id': f'BZ{fl}_{i}{k}', 'n1': nid_map[(fl, i, k)], 'n2': nid_map[(fl, i, k + 1)],
                        'b_mm': beam_b, 'd_mm': beam_d, 'material': mat, 'udl_kn_m': beam_udl,
                    })
            # Apply lateral wind/EQ at windward corner nodes
            for k in range(nz + 1):
                nodal_loads.append({'node_id': nid_map[(fl, 0, k)], 'fx': round(lat_fx * (fl / floors) / (nz + 1), 2), 'fy': 0, 'fz': 0})
            for i in range(nx + 1):
                nodal_loads.append({'node_id': nid_map[(fl, i, 0)], 'fx': 0, 'fy': 0, 'fz': round(lat_fz * (fl / floors) / (nx + 1), 2)})

    dl_ll_factor = 1.5
    lat_factor = 0.0
    if '1.2' in load_combo:
        dl_ll_factor = 1.2
        lat_factor = 1.2
    elif 'EQ' in load_combo.upper() or 'WL' in load_combo.upper():
        dl_ll_factor = 1.5 if '1.5' in load_combo else 1.2
        lat_factor = dl_ll_factor

    node_idx = {}
    nodes = []
    for i, n in enumerate(nodes_in):
        nid = str(n['id'])
        node_idx[nid] = i
        nodes.append({
            'id': nid,
            'x': float(n['x']), 'y': float(n['y']), 'z': float(n.get('z', 0.0)),
            'restraint': str(n.get('restraint', 'free')).lower(),
        })

    n_nodes = len(nodes)
    ndof = 6 * n_nodes
    K_global = np.zeros((ndof, ndof), dtype=float)
    F_global = np.zeros(ndof, dtype=float)

    for nl in nodal_loads:
        nid = str(nl.get('node_id', ''))
        if nid not in node_idx:
            continue
        idx = node_idx[nid]
        lf = lat_factor if lat_factor > 0 else 1.0
        F_global[6*idx + 0] += float(nl.get('fx', 0.0)) * lf
        F_global[6*idx + 1] += float(nl.get('fy', 0.0)) * dl_ll_factor
        F_global[6*idx + 2] += float(nl.get('fz', 0.0)) * lf
        F_global[6*idx + 3] += float(nl.get('mx', 0.0)) * dl_ll_factor
        F_global[6*idx + 4] += float(nl.get('my', 0.0)) * lf
        F_global[6*idx + 5] += float(nl.get('mz', 0.0)) * dl_ll_factor

    elem_records = []
    for m in members_in:
        n1_id, n2_id = str(m['n1']), str(m['n2'])
        if n1_id not in node_idx or n2_id not in node_idx:
            continue
        i1, i2 = node_idx[n1_id], node_idx[n2_id]
        p1 = np.array([nodes[i1]['x'], nodes[i1]['y'], nodes[i1]['z']], dtype=float)
        p2 = np.array([nodes[i2]['x'], nodes[i2]['y'], nodes[i2]['z']], dtype=float)
        R, T, L = _rotation_matrix_3d(p1, p2)
        if L < 1e-4:
            continue

        profile_name = str(m.get('profile', '')).upper()
        prof = IS_STEEL_PROFILES.get(profile_name)
        if prof:
            mat = 'STEEL'
            E = E_MODULUS_KPA['STEEL']
            nu = 0.30
            A = prof['area_cm2'] * 1e-4
            Iz = prof['iz_cm4'] * 1e-8
            Iy = prof['iy_cm4'] * 1e-8
            J = max(1e-7, 0.15 * Iy)
            b_m, d_m = prof['bf_mm'] / 1000.0, prof['h_mm'] / 1000.0
            sw_unfact = prof['wt_kg_m'] * 9.81 / 1000.0
        else:
            b_m = max(0.05, float(m.get('b_mm', 300)) / 1000.0)
            d_m = max(0.05, float(m.get('d_mm', 450)) / 1000.0)
            mat = str(m.get('material', 'M25')).upper()
            E = E_MODULUS_KPA.get(mat, E_MODULUS_KPA['M25'])
            nu = 0.30 if mat == 'STEEL' else 0.20
            A = b_m * d_m
            Iz = (b_m * (d_m ** 3)) / 12.0
            Iy = (d_m * (b_m ** 3)) / 12.0
            s_dim, l_dim = min(b_m, d_m), max(b_m, d_m)
            J = ((s_dim ** 3) * l_dim / 3.0) * (1.0 - 0.63 * (s_dim / l_dim))
            sw_unfact = 25.0 * A if mat != 'STEEL' else 78.5 * A

        G = E / (2.0 * (1.0 + nu))
        include_sw = bool(m.get('include_sw', True))
        udl_grav = (float(m.get('udl_kn_m', 0.0)) + (sw_unfact if include_sw else 0.0)) * dl_ll_factor
        w_loc = R @ np.array([0.0, -udl_grav, 0.0], dtype=float)
        wx, wy, wz = float(w_loc[0]), float(w_loc[1]), float(w_loc[2])

        f_eq_local = np.array([
            -wx * L / 2.0, -wy * L / 2.0, -wz * L / 2.0,
            0.0, +wz * (L ** 2) / 12.0, -wy * (L ** 2) / 12.0,
            -wx * L / 2.0, -wy * L / 2.0, -wz * L / 2.0,
            0.0, -wz * (L ** 2) / 12.0, +wy * (L ** 2) / 12.0,
        ], dtype=float)

        k_local = _local_stiffness_3d(E, G, A, Iy, Iz, J, L)
        k_glob = T.T @ k_local @ T
        f_eq_glob = T.T @ f_eq_local

        dofs = [6*i1 + k for k in range(6)] + [6*i2 + k for k in range(6)]
        K_global[np.ix_(dofs, dofs)] += k_glob
        F_global[dofs] -= f_eq_glob

        elem_records.append({
            'id': str(m.get('id', f'{n1_id}-{n2_id}')),
            'n1': n1_id, 'n2': n2_id,
            'p1': p1.tolist(), 'p2': p2.tolist(),
            'L': L, 'material': mat, 'profile': profile_name if prof else '',
            'prof_data': prof,
            'b_mm': round(b_m * 1000), 'd_mm': round(d_m * 1000),
            'udl_factored': round(udl_grav, 2),
            'wx': wx, 'wy': wy, 'wz': wz,
            'dofs': dofs, 'T': T, 'k_local': k_local, 'f_eq_local': f_eq_local,
        })

    fixed_dofs = set()
    for i, node in enumerate(nodes):
        r = node['restraint']
        if r == 'fixed':
            fixed_dofs.update(range(6*i, 6*i + 6))
        elif r == 'pinned':
            fixed_dofs.update([6*i, 6*i + 1, 6*i + 2])
        elif r == 'roller':
            fixed_dofs.add(6*i + 1)

    free_dofs = [d for d in range(ndof) if d not in fixed_dofs]
    u = np.zeros(ndof, dtype=float)
    if free_dofs:
        K_ff = K_global[np.ix_(free_dofs, free_dofs)]
        F_f = F_global[free_dofs]
        try:
            u_free = np.linalg.solve(K_ff, F_f)
        except np.linalg.LinAlgError:
            u_free = np.linalg.lstsq(K_ff, F_f, rcond=None)[0]
        u[free_dofs] = u_free

    R_global = K_global @ u - F_global

    node_results = []
    max_disp_mm = 0.0
    for i, node in enumerate(nodes):
        ux_mm = round(float(u[6*i]) * 1000.0, 3)
        uy_mm = round(float(u[6*i+1]) * 1000.0, 3)
        uz_mm = round(float(u[6*i+2]) * 1000.0, 3)
        max_disp_mm = max(max_disp_mm, math.sqrt(ux_mm**2 + uy_mm**2 + uz_mm**2))
        node_results.append({
            'id': node['id'], 'x': node['x'], 'y': node['y'], 'z': node['z'],
            'restraint': node['restraint'],
            'ux_mm': ux_mm, 'uy_mm': uy_mm, 'uz_mm': uz_mm,
            'rx_kn': round(float(R_global[6*i]), 2) if (6*i in fixed_dofs) else 0.0,
            'ry_kn': round(float(R_global[6*i+1]), 2) if (6*i+1 in fixed_dofs) else 0.0,
            'rz_kn': round(float(R_global[6*i+2]), 2) if (6*i+2 in fixed_dofs) else 0.0,
            'mx_knm': round(float(R_global[6*i+3]), 2) if (6*i+3 in fixed_dofs) else 0.0,
            'my_knm': round(float(R_global[6*i+4]), 2) if (6*i+4 in fixed_dofs) else 0.0,
            'mz_knm': round(float(R_global[6*i+5]), 2) if (6*i+5 in fixed_dofs) else 0.0,
        })

    member_results = []
    max_mz = 0.0
    max_my = 0.0
    max_vy = 0.0
    for rec in elem_records:
        u_loc = rec['T'] @ u[rec['dofs']]
        f_loc = rec['k_local'] @ u_loc + rec['f_eq_local']
        L = rec['L']

        # Compute max bending along member at 9 stations
        xs = np.linspace(0.0, L, 9)
        mzs = [abs(-f_loc[5] + f_loc[1]*x + 0.5*rec['wy']*(x**2)) for x in xs]
        mys = [abs(f_loc[4] + f_loc[2]*x + 0.5*rec['wz']*(x**2)) for x in xs]
        vys = [abs(f_loc[1] + rec['wy']*x) for x in xs]
        fx_max = round(max(abs(f_loc[0]), abs(f_loc[6])), 2)
        mz_max = round(max(mzs), 2)
        my_max = round(max(mys), 2)
        vy_max = round(max(vys), 2)
        mx_tor = round(max(abs(f_loc[3]), abs(f_loc[9])), 2)
        max_mz = max(max_mz, mz_max)
        max_my = max(max_my, my_max)
        max_vy = max(max_vy, vy_max)

        if rec['prof_data']:
            prof = rec['prof_data']
            md = (prof['zpz_cm3'] * 1e-6) * 250000.0 / 1.10
            util = round((mz_max / max(0.5, md)) + (my_max / max(0.5, md * 0.35)), 2)
            sec_label = f"{rec['profile']} (IS-800)"
        else:
            fck = 25.0 if rec['material'] not in ('M20', 'M30', 'M35') else float(rec['material'][1:])
            eff_d = max(50.0, rec['d_mm'] - 35.0)
            mu_cap = 0.138 * fck * rec['b_mm'] * (eff_d ** 2) / 1e6 if rec['material'] != 'STEEL' else 180.0
            eff_b = max(50.0, rec['b_mm'] - 35.0)
            mu_cap_y = 0.138 * fck * rec['d_mm'] * (eff_b ** 2) / 1e6 if rec['material'] != 'STEEL' else 90.0
            util = round((mz_max / max(1.0, mu_cap)) + (my_max / max(1.0, mu_cap_y)), 2)
            sec_label = f"{rec['b_mm']}×{rec['d_mm']}mm ({rec['material']})"

        member_results.append({
            'id': rec['id'],
            'n1': rec['n1'], 'n2': rec['n2'],
            'p1': rec['p1'], 'p2': rec['p2'],
            'length_m': round(L, 2),
            'section': sec_label,
            'fx_kn': fx_max, 'vy_kn': vy_max, 'mz_knm': mz_max, 'my_knm': my_max, 'mx_torsion_knm': mx_tor,
            'utilization': util,
            'status': 'PASS' if util <= 1.0 else 'OVERSTRESSED',
        })

    return {
        'solver': '3D_SPACE_FRAME_6DOF',
        'load_combo': load_combo,
        'summary': {
            'num_nodes': n_nodes,
            'num_members': len(member_results),
            'total_dofs': ndof,
            'max_displacement_mm': round(max_disp_mm, 2),
            'max_mz_knm': round(max_mz, 2),
            'max_my_knm': round(max_my, 2),
            'max_vy_kn': round(max_vy, 2),
            'total_vertical_reaction_kn': round(sum(n['ry_kn'] for n in node_results), 2),
        },
        'nodes': node_results,
        'members': member_results,
    }


def generate_fea_pdf_report(data: dict) -> bytes:
    """
    Generate an A4 printable PDF Structural Calculation Sheet (STAAD 2D/3D FEA or ETABS) via ReportLab.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=32, rightMargin=32, topMargin=32, bottomMargin=32)
    styles = getSampleStyleSheet()
    story = []

    title = data.get('title') or 'ConstructAI Pro — Structural Analysis Calculation Report'
    mode = str(data.get('mode', '2D Frame FEA')).upper()
    story.append(Paragraph(f'<b>{title}</b>', styles['Title']))
    story.append(Paragraph(f'Solver Mode: {mode} | Load Combination: {data.get("load_combo", "1.5(DL+LL)")} | Codes: IS-456:2000, IS-800:2007, IS-1893:2016', styles['Normal']))
    story.append(Spacer(1, 10))

    summary = data.get('summary') or {}
    if summary:
        sum_rows = [['Metric', 'Computed Value']] + [[str(k).replace('_', ' ').title(), str(v)] for k, v in summary.items()]
        t = Table(sum_rows, colWidths=[220, 290])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
        ]))
        story.append(Paragraph('<b>1. Global Analysis Summary</b>', styles['Heading2']))
        story.append(t)
        story.append(Spacer(1, 12))

    nodes = [n for n in (data.get('nodes') or []) if n.get('restraint', 'free') != 'free']
    if nodes:
        n_rows = [['Support', 'Restraint', 'Rx (kN)', 'Ry (kN)', 'Mz (kN·m)', 'Disp (mm)']]
        for n in nodes[:35]:
            disp = f"{n.get('ux_mm', 0)}, {n.get('uy_mm', 0)}" + (f", {n['uz_mm']}" if 'uz_mm' in n else '')
            n_rows.append([n.get('id', ''), n.get('restraint', ''), str(n.get('rx_kn', 0)), str(n.get('ry_kn', 0)), str(n.get('mz_knm', 0)), disp])
        t2 = Table(n_rows, colWidths=[70, 75, 70, 70, 85, 140])
        t2.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f766e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(Paragraph('<b>2. Support Reactions &amp; Displacements</b>', styles['Heading2']))
        story.append(t2)
        story.append(Spacer(1, 12))

    members = data.get('members') or []
    if members:
        m_rows = [['Member', 'Conn.', 'Len (m)', 'Section / Code', 'Moment (kN·m)', 'Shear (kN)', 'Util.', 'Status']]
        for m in members[:50]:
            mom = m.get('moment_max_knm', m.get('mz_knm', 0))
            sh = m.get('shear_max_kn', m.get('vy_kn', 0))
            m_rows.append([
                m.get('id', ''), f"{m.get('n1', '')}->{m.get('n2', '')}", str(m.get('length_m', '')),
                str(m.get('section', ''))[:26], str(mom), str(sh), f"{m.get('utilization', 0)}x", m.get('status', ''),
            ])
        t3 = Table(m_rows, colWidths=[48, 56, 44, 130, 70, 56, 42, 64])
        t3.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 7.5),
        ]))
        story.append(Paragraph('<b>3. Member Forces &amp; Design Utilization</b>', styles['Heading2']))
        story.append(t3)
        story.append(Spacer(1, 12))

    storeys = data.get('storeys') or []
    if storeys:
        s_rows = [['Storey', 'Elev (m)', 'EQ Shear (kN)', 'Wind Shear (kN)', 'OT Moment', 'Drift Ratio', 'Check']]
        for s in storeys:
            s_rows.append([
                s.get('storey', ''), str(s.get('elevation_m', '')), str(s.get('shear_eq_kn', '')),
                str(s.get('shear_wind_kn', '')), str(s.get('overturning_knm', '')), str(s.get('drift_ratio', '')), s.get('status', ''),
            ])
        t4 = Table(s_rows, colWidths=[90, 55, 78, 82, 75, 70, 60])
        t4.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(Paragraph('<b>2. ETABS Multi-Storey Lateral Response</b>', styles['Heading2']))
        story.append(t4)
        story.append(Spacer(1, 12))

    story.append(Paragraph(
        '<i>Engineering Disclaimer: Direct stiffness / modal calculations generated by ConstructAI Pro independent FEA engine '
        'for engineering design assistance. Final structural certification must be reviewed and stamped by a licensed Structural Engineer.</i>',
        styles['Normal'],
    ))
    doc.build(story)
    return buf.getvalue()
