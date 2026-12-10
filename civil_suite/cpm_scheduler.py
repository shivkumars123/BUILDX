"""
civil_suite/cpm_scheduler.py
MS Project & Asta Powerproject-grade Construction Planning Engine:
  - CPM forward/backward pass supporting FS, SS, FF, SF precedence links with +/- lag
  - 5/6/7-day working calendars (calendar end dates)
  - PERT 3-point probabilistic analysis (O, M, P, std_dev, normal CDF target probability)
  - Earned Value Management (PV, EV, AC, CV, SV, CPI, SPI, EAC, VAC, ETC)
  - Baseline comparison & delay variance tracking
  - Daily resource loading histogram & automatic greedy resource leveling
  - Line of Balance (zone/storey vs time) dataset, S-curve, MS Project XML & ReportLab PDF
"""
from datetime import datetime, timedelta
import io
import math
import re
from xml.sax.saxutils import escape

_PRED_RE = re.compile(r'^\s*([A-Za-z0-9_-]+?)\s*(FS|SS|FF|SF)?\s*([+-]\s*\d+)?\s*$', re.IGNORECASE)
_MS_LINK_TYPE = {'FF': 0, 'FS': 1, 'SF': 2, 'SS': 3}


def parse_predecessor_links(preds_input) -> list:
    """Parse ['1', '2SS+3', '3FF-1'] or list of dicts into normalized link dicts."""
    out = []
    if not preds_input:
        return out
    for raw in preds_input:
        if isinstance(raw, dict):
            pid = str(raw.get('id', '')).strip()
            rel = str(raw.get('type', 'FS')).upper()
            lag = int(raw.get('lag', 0) or 0)
            if pid:
                out.append({'id': pid, 'type': rel if rel in _MS_LINK_TYPE else 'FS', 'lag': lag})
        else:
            m = _PRED_RE.match(str(raw or ''))
            if m:
                pid = m.group(1).strip()
                rel = (m.group(2) or 'FS').upper()
                lag_s = (m.group(3) or '0').replace(' ', '')
                lag = int(lag_s)
                if pid:
                    out.append({'id': pid, 'type': rel, 'lag': lag})
    return out


def format_pred_links(links: list) -> str:
    parts = []
    for lk in links:
        t = lk.get('type', 'FS')
        lag = int(lk.get('lag', 0) or 0)
        if t == 'FS' and lag == 0:
            parts.append(str(lk['id']))
        elif lag > 0:
            parts.append(f"{lk['id']}{t}+{lag}")
        elif lag < 0:
            parts.append(f"{lk['id']}{t}{lag}")
        else:
            parts.append(f"{lk['id']}{t}")
    return ','.join(parts)


def _add_work_days(start_dt, work_days: int, work_days_per_week: int = 6):
    """Map elapsed working days to calendar date (supporting 5, 6, or 7-day site calendars)."""
    if work_days <= 0 or work_days_per_week >= 7:
        return start_dt + timedelta(days=max(0, work_days))
    off_weekdays = {6} if work_days_per_week == 6 else {5, 6}  # Sun off for 6-day; Sat+Sun off for 5-day
    cur = start_dt
    counted = 0
    while counted < work_days:
        cur += timedelta(days=1)
        if cur.weekday() not in off_weekdays:
            counted += 1
    return cur


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def compute_cpm(
    tasks: list,
    start_date_str: str = None,
    *,
    status_day: int = None,
    baseline_map: dict = None,
    max_workers: int = 0,
    level_resources: bool = False,
    work_days_per_week: int = 6,
    pert_target_days: int = None,
) -> dict:
    """
    Execute CPM with FS/SS/FF/SF+lag precedence links, PERT probabilities, EVM metrics,
    baseline delay variance, daily resource loading, and optional resource leveling.
    """
    if not start_date_str:
        start_dt = datetime.now().date()
    else:
        try:
            start_dt = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        except ValueError:
            start_dt = datetime.now().date()

    work_dpw = max(5, min(7, int(work_days_per_week or 6)))
    baseline_map = baseline_map or {}

    by_id = {}
    ordered = []
    for idx, t in enumerate(tasks or []):
        tid = str(t.get('id', idx + 1))
        dur = max(1, int(round(float(t.get('duration_days', 1) or 1))))
        links = parse_predecessor_links(t.get('predecessors') or [])
        cost = max(0.0, float(t.get('cost', 0) or 0))
        progress = max(0, min(100, int(round(float(t.get('progress', 0) or 0)))))
        actual_cost_raw = t.get('actual_cost')
        actual_cost = round(cost * (progress / 100.0), 2) if (actual_cost_raw is None or actual_cost_raw == '') else max(0.0, float(actual_cost_raw))

        opt_d = max(1.0, float(t.get('opt_days') or max(1, round(dur * 0.75))))
        ml_d = float(dur)
        pess_d = max(opt_d, float(t.get('pess_days') or max(dur, round(dur * 1.45))))
        pert_exp = round((opt_d + 4.0 * ml_d + pess_d) / 6.0, 2)
        pert_sd = round((pess_d - opt_d) / 6.0, 3)

        item = {
            'id': tid,
            'name': str(t.get('name', f'Task {tid}')),
            'phase': str(t.get('phase', 'General')),
            'line_group': str(t.get('line_group') or t.get('phase', 'General')),
            'zone': str(t.get('zone') or t.get('line_group') or 'General'),
            'duration_days': dur,
            'predecessors': [lk['id'] for lk in links],
            'pred_links': links,
            'pred_expr': format_pred_links(links),
            'cost': cost,
            'actual_cost': actual_cost,
            'progress': progress,
            'crew_size': max(0, int(t.get('crew_size', 6) or 0)),
            'opt_days': opt_d,
            'pess_days': pess_d,
            'pert_expected': pert_exp,
            'pert_sd': pert_sd,
            'es': 0,
            'ef': dur,
            'ls': 0,
            'lf': dur,
            'float_days': 0,
            'is_critical': False,
        }
        by_id[tid] = item
        ordered.append(item)

    # Forward pass supporting FS, SS, FF, SF with lag
    for _ in range(len(ordered) + 3):
        changed = False
        for item in ordered:
            es = 0
            for lk in item['pred_links']:
                pid = lk['id']
                if pid not in by_id or pid == item['id']:
                    continue
                p = by_id[pid]
                rel, lag = lk['type'], lk['lag']
                if rel == 'FS':
                    cand = p['ef'] + lag
                elif rel == 'SS':
                    cand = p['es'] + lag
                elif rel == 'FF':
                    cand = p['ef'] + lag - item['duration_days']
                else:  # SF
                    cand = p['es'] + lag - item['duration_days']
                if cand > es:
                    es = cand
            ef = es + item['duration_days']
            if es != item['es'] or ef != item['ef']:
                item['es'] = es
                item['ef'] = ef
                changed = True
        if not changed:
            break

    total_duration = max((t['ef'] for t in ordered), default=0)

    # Successor links adjacency (stores (succ_id, rel, lag))
    succs = {t['id']: [] for t in ordered}
    for t in ordered:
        for lk in t['pred_links']:
            pid = lk['id']
            if pid in succs and pid != t['id']:
                succs[pid].append((t['id'], lk['type'], lk['lag']))

    # Backward pass supporting FS, SS, FF, SF with lag
    for item in ordered:
        item['lf'] = total_duration
        item['ls'] = total_duration - item['duration_days']

    for _ in range(len(ordered) + 3):
        changed = False
        for item in reversed(ordered):
            lf = total_duration
            for sid, rel, lag in succs[item['id']]:
                s = by_id[sid]
                if rel == 'FS':
                    cand_lf = s['ls'] - lag
                elif rel == 'SS':
                    cand_lf = s['ls'] - lag + item['duration_days']
                elif rel == 'FF':
                    cand_lf = s['lf'] - lag
                else:  # SF
                    cand_lf = s['lf'] - lag + item['duration_days']
                if cand_lf < lf:
                    lf = cand_lf
            ls = lf - item['duration_days']
            if lf != item['lf'] or ls != item['ls']:
                item['lf'] = lf
                item['ls'] = ls
                changed = True
        if not changed:
            break

    # Resource Histogram BEFORE leveling
    pre_level_dur = total_duration
    unlevelled_peak = _peak_workers(ordered, total_duration)
    level_applied = False
    if level_resources and int(max_workers or 0) > 0 and ordered:
        total_duration, level_applied = _apply_resource_leveling(ordered, by_id, int(max_workers))

    critical_ids = []
    for item in ordered:
        item['float_days'] = max(0, item['ls'] - item['es'])
        item['is_critical'] = (item['float_days'] == 0)
        if item['is_critical']:
            critical_ids.append(item['id'])
        item['start_date'] = _add_work_days(start_dt, item['es'], work_dpw).isoformat()
        item['end_date'] = _add_work_days(start_dt, item['ef'], work_dpw).isoformat()

        bl = baseline_map.get(item['id'])
        if isinstance(bl, dict):
            item['bl_es'] = int(bl.get('es', item['es']))
            item['bl_ef'] = int(bl.get('ef', item['ef']))
            item['delay_days'] = item['ef'] - item['bl_ef']
        else:
            item['bl_es'] = None
            item['bl_ef'] = None
            item['delay_days'] = 0

    # Daily resource histogram after optional leveling
    res_hist, peak_workers, over_days = _build_resource_histogram(ordered, total_duration, int(max_workers or 0))

    # PERT project completion analysis using expected duration forward pass (handles SS/FF/SF overlaps)
    crit_items = [t for t in ordered if t['is_critical']]
    p_es = {t['id']: 0.0 for t in ordered}
    p_ef = {t['id']: t['pert_expected'] for t in ordered}
    for _ in range(len(ordered) + 3):
        changed_p = False
        for t in ordered:
            tid = t['id']
            d_exp = t['pert_expected']
            cand_es = 0.0
            for lk in t['pred_links']:
                pid = lk['id']
                if pid not in p_es or pid == tid:
                    continue
                rel, lag = lk['type'], float(lk['lag'])
                if rel == 'FS':
                    val = p_ef[pid] + lag
                elif rel == 'SS':
                    val = p_es[pid] + lag
                elif rel == 'FF':
                    val = p_ef[pid] + lag - d_exp
                else:
                    val = p_es[pid] + lag - d_exp
                if val > cand_es:
                    cand_es = val
            if cand_es != p_es[tid] or (cand_es + d_exp) != p_ef[tid]:
                p_es[tid] = cand_es
                p_ef[tid] = cand_es + d_exp
                changed_p = True
        if not changed_p:
            break
    pert_net_mean = max(p_ef.values(), default=float(total_duration))
    pert_mean = round(pert_net_mean + max(0, total_duration - pre_level_dur), 2)
    pert_var = sum(t['pert_sd'] ** 2 for t in crit_items)
    pert_sigma = round(math.sqrt(pert_var), 2)
    target_d = int(pert_target_days) if pert_target_days else max(1, total_duration)
    if pert_sigma > 0.05:
        z_val = (target_d - pert_mean) / pert_sigma
        prob_pct = round(_normal_cdf(z_val) * 100.0, 1)
    else:
        prob_pct = 100.0 if target_d >= total_duration else 0.0

    # Earned Value Management (EVM)
    total_cost = sum(t['cost'] for t in ordered)
    if status_day is None:
        # Derive effective status day from weighted schedule completion
        avg_prog = sum(t['progress'] * t['duration_days'] for t in ordered) / max(1, sum(t['duration_days'] for t in ordered))
        eff_status_day = max(0, round(total_duration * (avg_prog / 100.0)))
    else:
        eff_status_day = max(0, int(status_day))

    pv = 0.0
    ev = 0.0
    ac = 0.0
    for item in ordered:
        planned_frac = max(0.0, min(1.0, (eff_status_day - item['es']) / max(1, item['duration_days'])))
        pv += item['cost'] * planned_frac
        ev += item['cost'] * (item['progress'] / 100.0)
        ac += item['actual_cost']

    cpi = round(ev / ac, 3) if ac > 0 else (1.0 if ev == 0 else 1.0)
    spi = round(ev / pv, 3) if pv > 0 else (1.0 if ev == 0 else 1.2)
    cv = round(ev - ac, 2)
    sv = round(ev - pv, 2)
    eac = round(total_cost / cpi, 2) if cpi > 0.05 else total_cost
    etc = round(max(0.0, eac - ac), 2)
    vac = round(total_cost - eac, 2)

    # S-curve monthly cashflow (Planned vs Earned cumulative overlay)
    total_months = max(1, (total_duration + 29) // 30)
    monthly_spend = [0.0] * total_months
    monthly_actual = [0.0] * total_months
    for item in ordered:
        if item['duration_days'] <= 0:
            continue
        daily_cost = item['cost'] / item['duration_days']
        daily_ac = item['actual_cost'] / max(1.0, item['duration_days'] * max(0.05, item['progress'] / 100.0)) if item['progress'] > 0 else 0.0
        prog_end = item['es'] + round(item['duration_days'] * (item['progress'] / 100.0))
        for d in range(item['es'], item['ef']):
            m_idx = min(total_months - 1, d // 30)
            monthly_spend[m_idx] += daily_cost
            if item['progress'] > 0 and d < prog_end:
                monthly_actual[m_idx] += daily_ac

    scurve = []
    cum = 0.0
    cum_ac = 0.0
    for m_idx, spend in enumerate(monthly_spend):
        cum += spend
        cum_ac += monthly_actual[m_idx]
        scurve.append({
            'month': f'M{m_idx + 1}',
            'monthly_cost': round(spend, 0),
            'cumulative_cost': round(cum, 0),
            'actual_cum_cost': round(cum_ac, 0),
            'cumulative_pct': round((cum / total_cost * 100.0) if total_cost > 0 else 0.0, 1),
        })

    bl_finish = max((b.get('ef', 0) for b in baseline_map.values()), default=None) if baseline_map else None
    project_delay = (total_duration - bl_finish) if bl_finish is not None else 0

    return {
        'tasks': ordered,
        'total_duration_days': total_duration,
        'total_cost': round(total_cost, 2),
        'critical_path_ids': critical_ids,
        'project_start': start_dt.isoformat(),
        'project_end': _add_work_days(start_dt, total_duration, work_dpw).isoformat(),
        'work_days_per_week': work_dpw,
        'scurve': scurve,
        'pert': {
            'expected_days': pert_mean,
            'std_dev_days': pert_sigma,
            'target_days': target_d,
            'probability_pct': prob_pct,
        },
        'evm': {
            'status_day': eff_status_day,
            'bac': round(total_cost, 2),
            'pv': round(pv, 2),
            'ev': round(ev, 2),
            'ac': round(ac, 2),
            'cv': cv,
            'sv': sv,
            'cpi': cpi,
            'spi': spi,
            'eac': eac,
            'etc': etc,
            'vac': vac,
        },
        'baseline_summary': {
            'has_baseline': bool(baseline_map),
            'baseline_duration_days': bl_finish,
            'variance_days': project_delay,
        },
        'resources': {
            'max_workers_limit': int(max_workers or 0),
            'peak_workers': peak_workers,
            'unlevelled_peak': unlevelled_peak,
            'levelled': level_applied,
            'overallocated_days': over_days,
            'histogram': res_hist,
        },
    }


def _peak_workers(ordered: list, total_dur: int) -> int:
    if total_dur <= 0:
        return 0
    daily = [0] * total_dur
    for t in ordered:
        c = t.get('crew_size', 0)
        for d in range(max(0, t['es']), min(total_dur, t['ef'])):
            daily[d] += c
    return max(daily, default=0)


def _build_resource_histogram(ordered: list, total_dur: int, limit: int) -> tuple:
    if total_dur <= 0:
        return [], 0, 0
    daily = [0] * total_dur
    for t in ordered:
        c = t.get('crew_size', 0)
        for d in range(max(0, t['es']), min(total_dur, t['ef'])):
            daily[d] += c
    peak = max(daily, default=0)
    over = sum(1 for v in daily if limit > 0 and v > limit)
    # Bucket into readable bars if schedule is long
    step = 1 if total_dur <= 60 else (3 if total_dur <= 180 else 7)
    hist = []
    for d in range(0, total_dur, step):
        chunk = daily[d:d + step]
        hist.append({'day': d, 'workers': max(chunk), 'over': (limit > 0 and max(chunk) > limit)})
    return hist, peak, over


def _apply_resource_leveling(ordered: list, by_id: dict, limit: int) -> tuple:
    """
    Minimum-moment / serial heuristic resource leveling preserving precedence constraints.
    Shifts non-critical tasks first (highest float first), then earliest conflicted tasks if needed.
    """
    horizon = max(sum(t['duration_days'] for t in ordered), 60) + 120
    daily = [0] * horizon
    for t in ordered:
        for d in range(t['es'], t['ef']):
            daily[d] += t['crew_size']

    # Process tasks sorted by float descending (non-critical pushed before touching critical path)
    candidates = sorted(ordered, key=lambda x: (-x['float_days'], x['es']))
    changed = False
    for _ in range(3):
        for t in candidates:
            if t['crew_size'] <= 0 or t['crew_size'] > limit:
                continue
            # Earliest allowed start by predecessors
            min_es = 0
            for lk in t['pred_links']:
                if lk['id'] not in by_id or lk['id'] == t['id']:
                    continue
                p = by_id[lk['id']]
                rel, lag = lk['type'], lk['lag']
                if rel == 'FS':
                    min_es = max(min_es, p['ef'] + lag)
                elif rel == 'SS':
                    min_es = max(min_es, p['es'] + lag)
                elif rel == 'FF':
                    min_es = max(min_es, p['ef'] + lag - t['duration_days'])
                else:
                    min_es = max(min_es, p['es'] + lag - t['duration_days'])

            # Check if currently violating limit on any day of [es, ef)
            conflict = any(daily[d] > limit for d in range(t['es'], t['ef']))
            if not conflict and t['es'] >= min_es:
                continue

            # Remove current footprint
            for d in range(t['es'], t['ef']):
                daily[d] -= t['crew_size']

            # Find earliest slot >= min_es where adding crew_size <= limit
            new_es = min_es
            while new_es + t['duration_days'] < horizon:
                if all(daily[d] + t['crew_size'] <= limit for d in range(new_es, new_es + t['duration_days'])):
                    break
                new_es += 1

            if new_es != t['es']:
                changed = True
                t['es'] = new_es
                t['ef'] = new_es + t['duration_days']

            for d in range(t['es'], t['ef']):
                daily[d] += t['crew_size']

        # Propagate forward precedence feasibility after shifts
        for t in ordered:
            for lk in t['pred_links']:
                if lk['id'] not in by_id or lk['id'] == t['id']:
                    continue
                p = by_id[lk['id']]
                rel, lag = lk['type'], lk['lag']
                req_es = p['ef'] + lag if rel == 'FS' else (p['es'] + lag if rel == 'SS' else (p['ef'] + lag - t['duration_days'] if rel == 'FF' else p['es'] + lag - t['duration_days']))
                if t['es'] < req_es:
                    for d in range(t['es'], t['ef']):
                        daily[d] -= t['crew_size']
                    t['es'] = req_es
                    t['ef'] = req_es + t['duration_days']
                    for d in range(t['es'], t['ef']):
                        daily[d] += t['crew_size']
                    changed = True

    new_total = max((t['ef'] for t in ordered), default=0)
    # Recompute floats against levelled total duration
    for t in ordered:
        if t['ef'] > t['lf']:
            t['lf'] = new_total
            t['ls'] = new_total - t['duration_days']
        t['float_days'] = max(0, new_total - t['ef']) if t['ls'] < t['es'] else max(0, t['ls'] - t['es'])
    return new_total, changed


def export_ms_project_xml(cpm_result: dict, project_name: str = 'ConstructAI Project') -> str:
    """Export computed CPM tasks as MS Project 2019+ compatible XML with SS/FF/SF links & lags."""
    tasks_xml = []
    for idx, t in enumerate(cpm_result.get('tasks', []), start=1):
        links = t.get('pred_links') or [{'id': p, 'type': 'FS', 'lag': 0} for p in t.get('predecessors', [])]
        preds_xml = ''.join(
            f'<PredecessorLink><PredecessorUID>{escape(str(lk["id"]))}</PredecessorUID>'
            f'<Type>{_MS_LINK_TYPE.get(lk.get("type", "FS"), 1)}</Type>'
            f'<LinkLag>{int(lk.get("lag", 0) or 0) * 4800}</LinkLag></PredecessorLink>'
            for lk in links
        )
        tasks_xml.append(
            f'''    <Task>
      <UID>{escape(str(t['id']))}</UID>
      <ID>{idx}</ID>
      <Name>{escape(t['name'])}</Name>
      <Start>{t['start_date']}T08:00:00</Start>
      <Finish>{t['end_date']}T17:00:00</Finish>
      <Duration>PT{int(t['duration_days']) * 8}H0M0S</Duration>
      <PercentComplete>{int(t['progress'])}</PercentComplete>
      <Cost>{t['cost']:.2f}</Cost>
      <ActualCost>{t.get('actual_cost', 0):.2f}</ActualCost>
      <Critical>{1 if t['is_critical'] else 0}</Critical>
      <Notes>{escape(t['phase'])} | Crew: {t.get('crew_size', 0)} | Float: {t['float_days']}d</Notes>
      {preds_xml}
    </Task>'''
        )

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <Name>{escape(project_name)}</Name>
  <StartDate>{cpm_result.get('project_start', '')}T08:00:00</StartDate>
  <FinishDate>{cpm_result.get('project_end', '')}T17:00:00</FinishDate>
  <CurrencySymbol>₹</CurrencySymbol>
  <Tasks>
{chr(10).join(tasks_xml)}
  </Tasks>
</Project>'''


def generate_schedule_pdf_bytes(cpm_result: dict, project_name: str = 'ConstructAI Schedule') -> bytes:
    """Generate a printable A4 Landscape MS Project / EVM Schedule Report PDF via ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f'<b>{escape(project_name)} — Construction Schedule &amp; EVM Report</b>', styles['Title']))
    pert = cpm_result.get('pert') or {}
    evm = cpm_result.get('evm') or {}
    res = cpm_result.get('resources') or {}
    story.append(Paragraph(
        f"Start: {cpm_result.get('project_start')} | Finish: {cpm_result.get('project_end')} | "
        f"Duration: {cpm_result.get('total_duration_days')} days | PERT Expected: {pert.get('expected_days')}d ± {pert.get('std_dev_days')}d "
        f"| CPI: {evm.get('cpi', 1.0)} | SPI: {evm.get('spi', 1.0)} | Peak Crew: {res.get('peak_workers', 0)}",
        styles['Normal'],
    ))
    story.append(Spacer(1, 10))

    rows = [['ID', 'Activity', 'Zone / Line', 'Dur', 'Links', 'ES–EF', 'Float', 'Crew', 'Cost (INR)', '%', 'Status']]
    for t in cpm_result.get('tasks', [])[:50]:
        rows.append([
            t['id'], t['name'][:34], t.get('line_group', t['phase'])[:16],
            f"{t['duration_days']}d", t.get('pred_expr', '')[:12] or '—',
            f"{t['es']}–{t['ef']}d", f"{t['float_days']}d", str(t.get('crew_size', 0)),
            f"{t['cost']:,.0f}", f"{t['progress']}%", 'CRITICAL' if t['is_critical'] else 'OK',
        ])

    tbl = Table(rows, colWidths=[28, 175, 85, 36, 65, 58, 38, 34, 72, 34, 58])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
        ('FONTSIZE', (0, 0), (-1, -1), 7.5),
    ]))
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()
