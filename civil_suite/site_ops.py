"""
civil_suite/site_ops.py
Construction Site Management Engine (Department F):
  - Daily Progress Reports (DPR) with labour productivity & equipment hours
  - WIR / RFI / NCR workflow evaluations
  - Concrete Pour Cards & Cube Compressive Strength acceptance (IS 456:2000 Cl. 15.4 / 16.1, IS 516)
  - HIRA Safety Risk Matrix (Likelihood x Severity, Permit-to-Work gates, residual risk)
  - Indian Construction Quality Checklists (IS 456 stripping times, rebar cover, masonry)
  - Printable A4 PDF Site Operations & QA/Safety Report (ReportLab)
"""
from datetime import datetime
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


CONCRETE_GRADES = {
    'M15': {'fck': 15.0, 'assumed_sd': 3.5},
    'M20': {'fck': 20.0, 'assumed_sd': 4.0},
    'M25': {'fck': 25.0, 'assumed_sd': 4.0},
    'M30': {'fck': 30.0, 'assumed_sd': 5.0},
    'M35': {'fck': 35.0, 'assumed_sd': 5.0},
    'M40': {'fck': 40.0, 'assumed_sd': 5.0},
    'M45': {'fck': 45.0, 'assumed_sd': 5.0},
    'M50': {'fck': 50.0, 'assumed_sd': 5.0},
}

QA_CHECKLIST_TEMPLATES = {
    'footing_rebar': {
        'label': 'RCC Footing / Raft Reinforcement & Cover (IS 456 Cl. 26.4)',
        'items': [
            'PCC blinding bed level & cleanliness verified',
            'Minimum 50mm nominal concrete cover blocks placed firmly (75mm if in earth)',
            'Bar diameter, spacing & lap/development length Ld checked per drawing',
            'Column starter bars aligned and plumbed with dowel chairs',
            'Shuttering side supports & anti-termite treatment verified',
        ],
    },
    'slab_pour': {
        'label': 'Beam & Slab Formwork + Pre-Pour Clearance (IS 456 Cl. 11.3)',
        'items': [
            'Prop verticality, bracings & sole plates verified on firm base',
            'Clear cover: 20mm slab / 25–30mm beams using cement mortar spacer blocks',
            'Crank bars, negative top steel & concealed electrical conduits secured',
            'Formwork joints taped & release agent applied prior to rebar placement',
            'Needle vibrators (main + standby) & finishing screeds staged on slab',
        ],
    },
    'brickwork_plaster': {
        'label': 'Brick / AAC Masonry & Plaster QA (IS 2212 / CPWD)',
        'items': [
            'Bricks/blocks pre-wetted and mortar proportion verified (1:4 or 1:6)',
            'Plumb bob & line dori checked every 600mm vertical course',
            'RCC-to-masonry joints fitted with 150mm chicken mesh / fiberglass tape',
            '7-day wet curing maintained on masonry and plastered surfaces',
        ],
    },
}


def evaluate_dpr(payload: dict) -> dict:
    """Compute labour productivity, man-hours, and planned vs actual progress."""
    skilled = max(0, int(payload.get('skilled_workers', 0) or 0))
    unskilled = max(0, int(payload.get('unskilled_workers', 0) or 0))
    shift_hrs = max(1.0, float(payload.get('shift_hours', 8.0) or 8.0))
    planned_qty = max(0.0, float(payload.get('planned_qty', 0.0) or 0.0))
    actual_qty = max(0.0, float(payload.get('actual_qty', 0.0) or 0.0))
    hindrance_hrs = max(0.0, float(payload.get('hindrance_hrs', 0.0) or 0.0))
    machine_hrs = max(0.0, float(payload.get('machine_hrs', 0.0) or 0.0))
    weather = str(payload.get('weather', 'Clear') or 'Clear')

    total_workers = skilled + unskilled
    total_manhours = round(total_workers * shift_hrs, 1)
    effective_hrs = max(0.0, round(shift_hrs - hindrance_hrs, 2))
    productivity = round(actual_qty / total_workers, 3) if total_workers > 0 else 0.0
    progress_pct = round((actual_qty / planned_qty) * 100.0, 1) if planned_qty > 0 else 0.0

    warnings = []
    if weather.lower() in ('rain delay', 'heavy rain', 'storm') and hindrance_hrs == 0:
        warnings.append('Weather delay logged without hindrance hours — record productive hours lost.')
    if planned_qty > 0 and progress_pct < 70.0:
        warnings.append(f'Daily output is {progress_pct}% of target (<70%) — verify gang allocation or bottleneck.')
    if total_workers == 0 and actual_qty > 0:
        warnings.append('Actual output entered with 0 workers logged.')

    return {
        'total_workers': total_workers,
        'skilled_workers': skilled,
        'unskilled_workers': unskilled,
        'total_manhours': total_manhours,
        'effective_shift_hours': effective_hrs,
        'machine_hours': machine_hrs,
        'planned_qty': planned_qty,
        'actual_qty': actual_qty,
        'qty_unit': str(payload.get('qty_unit', 'm³') or 'm³'),
        'productivity_per_worker': productivity,
        'target_achievement_pct': progress_pct,
        'warnings': warnings,
    }


def evaluate_concrete_pour(payload: dict) -> dict:
    """
    Evaluate concrete slump & 7/28-day compressive cube strength per IS 456:2000 Cl. 15.4 & 16.1.
    Supports either direct cube strength in MPa (`cubes_mpa`) or failure load in kN (`cubes_kn`)
    for standard 150 mm x 150 mm cubes (area = 22,500 mm^2).
    """
    grade = str(payload.get('grade', 'M25') or 'M25').upper().strip()
    spec = CONCRETE_GRADES.get(grade, CONCRETE_GRADES['M25'])
    fck = spec['fck']
    sd = spec['assumed_sd']

    age_days = int(payload.get('test_age_days', 28) or 28)
    slump_mm = float(payload.get('slump_mm', 100.0) or 100.0)
    wc_ratio = float(payload.get('wc_ratio', 0.45) or 0.45)
    volume_m3 = max(0.0, float(payload.get('volume_m3', 0.0) or 0.0))

    raw_mpa = payload.get('cubes_mpa') or []
    raw_kn = payload.get('cubes_kn') or []
    cubes_mpa = []
    if isinstance(raw_mpa, (list, tuple)) and any(v not in (None, '', 0, '0') for v in raw_mpa):
        for v in raw_mpa:
            if v not in (None, ''):
                fv = float(v)
                if fv > 0:
                    cubes_mpa.append(round(fv, 2))
    elif isinstance(raw_kn, (list, tuple)) and any(v not in (None, '', 0, '0') for v in raw_kn):
        for k in raw_kn:
            if k not in (None, ''):
                kn = float(k)
                if kn > 0:
                    # 150x150 mm standard cube => 22,500 mm^2; stress (MPa) = kN * 1000 / 22500
                    cubes_mpa.append(round((kn * 1000.0) / 22500.0, 2))

    warnings = []
    if slump_mm < 25:
        warnings.append(f'Measured slump {slump_mm:.0f} mm is very stiff (<25 mm); verify compaction with needle vibrator.')
    elif slump_mm > 175:
        warnings.append(f'Measured slump {slump_mm:.0f} mm exceeds 175 mm; inspect for bleeding/segregation.')
    if wc_ratio > 0.55:
        warnings.append(f'Water-cement ratio {wc_ratio:.2f} exceeds 0.55 IS 456 mild/moderate exposure guidance.')

    checklist = payload.get('checklist') or {}
    unchecked = [k for k, v in checklist.items() if not v] if isinstance(checklist, dict) else []
    if unchecked:
        warnings.append(f'Pre-pour checklist has {len(unchecked)} unverified item(s).')

    if not cubes_mpa:
        return {
            'grade': grade,
            'fck_mpa': fck,
            'age_days': age_days,
            'volume_m3': volume_m3,
            'slump_mm': slump_mm,
            'wc_ratio': wc_ratio,
            'cubes_mpa': [],
            'mean_mpa': None,
            'min_mpa': None,
            'max_variation_pct': None,
            'required_mean_mpa': round(max(fck + 0.825 * sd, fck + 3.0), 2),
            'required_ind_min_mpa': round(fck - 3.0, 2),
            'variation_valid': None,
            'verdict': 'Awaiting Cube Test',
            'reference': 'IS 456:2000 Cl. 15.4 & Table 11 / IS 516',
            'warnings': warnings,
        }

    mean_mpa = round(sum(cubes_mpa) / len(cubes_mpa), 2)
    min_mpa = round(min(cubes_mpa), 2)
    max_var_pct = round(max(abs(c - mean_mpa) / mean_mpa * 100.0 for c in cubes_mpa), 2) if mean_mpa > 0 else 0.0
    variation_valid = max_var_pct <= 15.0

    req_mean_28 = round(max(fck + 0.825 * sd, fck + 3.0), 2)
    req_ind_min_28 = round(fck - 3.0, 2)
    req_mean_7 = round(0.65 * fck, 2)

    if not variation_valid:
        warnings.append(
            f'IS 456 Cl. 15.4 violation: individual cube variation ({max_var_pct:.1f}%) exceeds ±15% of sample mean; test sample is invalid.'
        )

    if age_days < 28:
        verdict = 'Pass (7-Day Indicative)' if (mean_mpa >= req_mean_7 and variation_valid) else 'Warning — Low Early Strength'
        if not variation_valid:
            verdict = 'Invalid Sample (±15% Variation)'
        warnings.append('7-day cube test is indicative only; final structural acceptance requires 28-day test per IS 456 Cl. 16.')
    else:
        if not variation_valid:
            verdict = 'Invalid Sample (±15% Variation)'
        elif mean_mpa >= req_mean_28 and min_mpa >= req_ind_min_28:
            verdict = 'Pass (IS 456 Compliant)'
        else:
            verdict = 'Fail — NDT / Core Test Required'
            if mean_mpa < req_mean_28:
                warnings.append(f'28-day mean {mean_mpa:.2f} MPa < IS 456 Table 11 target {req_mean_28:.2f} MPa.')
            if min_mpa < req_ind_min_28:
                warnings.append(f'Minimum single cube {min_mpa:.2f} MPa < required {req_ind_min_28:.2f} MPa (fck - 3).')

    return {
        'grade': grade,
        'fck_mpa': fck,
        'age_days': age_days,
        'volume_m3': volume_m3,
        'slump_mm': slump_mm,
        'wc_ratio': wc_ratio,
        'cubes_mpa': cubes_mpa,
        'mean_mpa': mean_mpa,
        'min_mpa': min_mpa,
        'max_variation_pct': max_var_pct,
        'variation_valid': variation_valid,
        'required_mean_mpa': req_mean_7 if age_days < 28 else req_mean_28,
        'required_ind_min_mpa': round(req_mean_7 * 0.85, 2) if age_days < 28 else req_ind_min_28,
        'verdict': verdict,
        'reference': 'IS 456:2000 Cl. 15.4 & Table 11 / IS 516',
        'warnings': warnings,
    }


def _risk_band(score: int) -> tuple:
    if score >= 16:
        return 'Critical', True
    if score >= 10:
        return 'High', True
    if score >= 5:
        return 'Medium', False
    return 'Low', False


def evaluate_hira(payload: dict) -> dict:
    """Compute Initial & Residual HIRA Risk Scores (Likelihood 1-5 x Severity 1-5)."""
    likelihood = max(1, min(5, int(payload.get('likelihood', 3) or 3)))
    severity = max(1, min(5, int(payload.get('severity', 4) or 4)))
    res_l = max(1, min(5, int(payload.get('residual_likelihood', max(1, likelihood - 2)) or 1)))
    res_s = max(1, min(5, int(payload.get('residual_severity', severity) or severity)))

    initial_score = likelihood * severity
    residual_score = res_l * res_s
    init_band, ptw_required = _risk_band(initial_score)
    res_band, res_ptw = _risk_band(residual_score)

    return {
        'likelihood': likelihood,
        'severity': severity,
        'initial_score': initial_score,
        'initial_band': init_band,
        'permit_to_work_required': ptw_required,
        'residual_likelihood': res_l,
        'residual_severity': res_s,
        'residual_score': residual_score,
        'residual_band': res_band,
        'residual_acceptable': residual_score <= 6 and not res_ptw,
        'matrix_note': 'Score = Likelihood (1..5) x Severity (1..5); >=10 requires formal Permit-to-Work & Supervisor Sign-Off.',
    }


def get_default_site_samples() -> list:
    """Starter engineering site entries loaded only when the user clicks 'Load Sample Logs'."""
    today = datetime.utcnow().strftime('%Y-%m-%d')
    return [
        {
            'category': 'dpr',
            'record_date': today,
            'title': 'GF Slab Formwork & Column C1–C8 Concreting',
            'status': 'Submitted',
            'payload': {
                'weather': 'Clear',
                'skilled_workers': 14,
                'unskilled_workers': 18,
                'shift_hours': 8,
                'machine_hrs': 6.5,
                'hindrance_hrs': 0.5,
                'planned_qty': 24.0,
                'actual_qty': 22.5,
                'qty_unit': 'm³',
                'materials': 'M25 RMC 22.5 m³, Fe500D 2.4 MT',
                'remarks': 'Needle vibrator & curing pond staged',
            },
        },
        {
            'category': 'wir',
            'record_date': today,
            'title': 'Grid A–C First Floor Beam Rebar & Clear Cover Inspection',
            'status': 'Approved',
            'payload': {
                'discipline': 'Structural',
                'location': 'Level +3.2m Grid A1–C3',
                'inspector': 'Resident QA Engineer',
                'remarks': '25mm cover blocks & shear stirrup hooks 135° verified per IS 456',
            },
        },
        {
            'category': 'rfi',
            'record_date': today,
            'title': 'Clarification on Staircase Mid-Landing Beam Sleeve Location',
            'status': 'Open',
            'payload': {
                'discipline': 'MEP / Structural',
                'location': 'Stair Core Grid B2',
                'question': 'Confirm if 110mm rainwater pipe sleeve avoids tension zone of B-14.',
                'target_date': today,
            },
        },
        {
            'category': 'ncr',
            'record_date': today,
            'title': 'Honeycombing Observed on Column C4 Base Joint (120x80mm)',
            'status': 'Open',
            'payload': {
                'severity': 'Minor',
                'location': 'Ground Floor C4',
                'root_cause': 'Incomplete vibrator compaction near starter bar lap',
                'corrective_action': 'Chip loose aggregate, apply bonding agent & GP2 non-shrink grout',
            },
        },
        {
            'category': 'pour',
            'record_date': today,
            'title': 'Pour #04 — GF Columns Grid 1–3 (M25 RMC)',
            'status': 'Pass (IS 456 Compliant)',
            'payload': evaluate_concrete_pour({
                'grade': 'M25',
                'test_age_days': 28,
                'slump_mm': 110,
                'wc_ratio': 0.44,
                'volume_m3': 18.5,
                'cubes_mpa': [29.4, 30.8, 28.9],
                'checklist': {'shutter_oil': True, 'cover_blocks': True, 'rebar_ok': True, 'vibrator_ready': True},
            }),
        },
        {
            'category': 'hira',
            'record_date': today,
            'title': 'External Scaffolding & Edge Barricading (>2m Work at Height)',
            'status': 'Mitigated',
            'payload': evaluate_hira({
                'likelihood': 4,
                'severity': 5,
                'residual_likelihood': 1,
                'residual_severity': 4,
                'controls': 'Double guardrail + toe board, full-body harness 100% tie-off, PTW issued',
            }),
        },
    ]


def generate_site_ops_pdf_bytes(records: list, project_name: str = 'ConstructAI Site Project') -> bytes:
    """Generate a structured A4 Construction Site Operations, QA & HIRA PDF Report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>ConstructAI Pro — Construction Site Operations & QA Report</b>", styles['Title']),
        Paragraph(
            f"Project: <b>{project_name}</b> &nbsp;|&nbsp; Total Entries: {len(records)} &nbsp;|&nbsp; Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            styles['Normal'],
        ),
        Spacer(1, 8),
    ]

    counts = {}
    for r in records:
        c = str(r.get('category', 'other')).upper()
        counts[c] = counts.get(c, 0) + 1
    summary_text = ' &nbsp;|&nbsp; '.join(f"<b>{k}:</b> {v}" for k, v in sorted(counts.items())) or 'No records submitted.'
    story.append(Paragraph(f"Register Summary — {summary_text}", styles['Normal']))
    story.append(Spacer(1, 10))

    rows = [['Ref', 'Category', 'Date', 'Title / Work Area', 'Status', 'Key Metrics']]
    for r in records[:80]:
        p = r.get('payload') or {}
        cat = str(r.get('category', '')).lower()
        metric = ''
        if cat == 'dpr':
            metric = f"Crew: {p.get('total_workers', int(p.get('skilled_workers', 0) or 0) + int(p.get('unskilled_workers', 0) or 0))} | Out: {p.get('actual_qty', 0)} {p.get('qty_unit', '')}"
        elif cat == 'pour':
            metric = f"{p.get('grade', '')} | {p.get('volume_m3', 0)} m3 | Mean: {p.get('mean_mpa') or '-'} MPa"
        elif cat == 'hira':
            metric = f"Init: {p.get('initial_score', '-')} -> Res: {p.get('residual_score', '-')}"
        else:
            metric = str(p.get('location') or p.get('discipline') or p.get('severity') or '')[:36]

        rows.append([
            str(r.get('ref_no', '')),
            cat.upper(),
            str(r.get('record_date', ''))[:10],
            Paragraph(str(r.get('title', ''))[:90], styles['Normal']),
            str(r.get('status', ''))[:24],
            Paragraph(metric, styles['Normal']),
        ])

    tbl = Table(rows, colWidths=[22 * mm, 18 * mm, 22 * mm, 64 * mm, 26 * mm, 30 * mm], repeatRows=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f2942')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "<i>Note: Concrete acceptance follows IS 456:2000 Cl. 15.4 (+/-15% variation) & Table 11. Final engineering release remains with the Qualified Site/Structural Engineer.</i>",
        styles['Italic'],
    ))
    doc.build(story)
    return buf.getvalue()
