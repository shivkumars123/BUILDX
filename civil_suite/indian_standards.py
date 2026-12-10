"""
civil_suite/indian_standards.py
Indian Construction Ecosystem Engine (Department J):
  - Version-tracked Indian Standard Code & MoRTH reference catalog
  - CPWD DSR Reference Item Rate Analysis (Material + Labour + Machinery + 15% CPOH) & State SOR Comparator + XLSX Export
  - Works Contract GST Calculator (18% / 12% HSN-SAC 9954) & Tender L1 / EMD / PG / RA Bill Evaluator
  - RERA Section 4(2)(l)(D) 70/30 Escrow Withdrawal & Quarterly Audit Compliance Calculator
"""
from datetime import datetime
import io
import openpyxl
from openpyxl.styles import Font, PatternFill


INDIAN_CODES_CATALOG = [
    {'code': 'IS 456:2000', 'edition': '4th Rev (Reaffirmed 2021)', 'scope': 'Plain and Reinforced Concrete — Limit state design, clear cover, durability & acceptance criteria (Cl. 15–16).'},
    {'code': 'IS 800:2007', 'edition': '3rd Rev (Reaffirmed 2022)', 'scope': 'General Construction in Steel — Limit state design for ISMB/ISMC/ISA rolled steel members & connections.'},
    {'code': 'IS 1893 (Part 1):2016', 'edition': '6th Rev', 'scope': 'Criteria for Earthquake Resistant Design of Structures — Zones II–V, response spectra & base shear.'},
    {'code': 'IS 875 (Parts 1–3)', 'edition': 'Part 1-2: 1987 | Part 3: 2015', 'scope': 'Design Loads (Dead, Imposed & Wind basic wind speeds Vb) for buildings and structures.'},
    {'code': 'IS 13920:2016', 'edition': '1st Rev', 'scope': 'Ductile Design and Detailing of Reinforced Concrete Structures Subjected to Seismic Forces.'},
    {'code': 'IS 2502:1963', 'edition': 'Reaffirmed 2019', 'scope': 'Code of Practice for Bending and Fixing of Bars for Concrete Reinforcement (BBS hook/bend formulas).'},
    {'code': 'IS 6403:1981', 'edition': 'Reaffirmed 2021', 'scope': 'Code of Practice for Determination of Bearing Capacity of Shallow Foundations.'},
    {'code': 'IS 10262:2019', 'edition': '2nd Rev', 'scope': 'Concrete Mix Proportioning — Guidelines (M10–M80 strength & w/c durability criteria).'},
    {'code': 'IRC:37-2018', 'edition': '4th Rev', 'scope': 'Guidelines for the Design of Flexible Pavements (cumulative MSA & subgrade CBR design).' },
    {'code': 'IRC:73-2023', 'edition': 'Latest Revision', 'scope': 'Geometric Design Standards for Non-Urban Highways (SSD, horizontal curves, superelevation).'},
    {'code': 'NBC 2016', 'edition': 'SP 7:2016 (Vol 1 & 2)', 'scope': 'National Building Code of India — Room sizes, egress, fire safety (Part 4), ventilation & MEP (Part 8).'},
]

MORTH_SPECS = [
    {'section': 'Cl. 305', 'item': 'Embankment Construction', 'requirement': 'Compaction >= 95% MDD (up to 97% in top 500mm subgrade per heavy compaction IS 2720 Part 8).'},
    {'section': 'Cl. 401', 'item': 'Granular Sub-Base (GSB)', 'requirement': 'Coarse-graded Grading I–V, Plasticity Index <= 6, Liquid Limit <= 25, minimum CBR 30% @ 98% MDD.'},
    {'section': 'Cl. 406', 'item': 'Wet Mix Macadam (WMM)', 'requirement': 'AIV <= 30%, Los Angeles Abrasion <= 40%, density >= 98% MDD, tolerance +-10mm.'},
    {'section': 'Cl. 505 / 507', 'item': 'DBM & Bituminous Concrete (BC)', 'requirement': 'VG-30/VG-40 binder, Marshall Stability >= 9.0 kN, Flow 2–4mm, Air Voids 3–5%, Compaction >= 92% Gmm.'},
]

CPWD_DSR_ITEMS = [
    {
        'dsr_code': 'DSR 2.8.1',
        'description': 'Earthwork in excavation in all soils by mechanical means (<=1.5m depth)',
        'unit': 'm³',
        'material_inr': 0.0,
        'labour_inr': 82.0,
        'machinery_inr': 142.0,
        'base_rate_inr': 257.60,
        'default_qty': 120.0,
    },
    {
        'dsr_code': 'DSR 4.1.8',
        'description': 'Providing & laying PCC 1:4:8 with 40mm graded stone aggregate under footings',
        'unit': 'm³',
        'material_inr': 4120.0,
        'labour_inr': 860.0,
        'machinery_inr': 220.0,
        'base_rate_inr': 5980.0,
        'default_qty': 28.0,
    },
    {
        'dsr_code': 'DSR 5.33.1',
        'description': 'Design Mix RCC M25 in columns, beams & slabs (excluding formwork & rebar)',
        'unit': 'm³',
        'material_inr': 5450.0,
        'labour_inr': 980.0,
        'machinery_inr': 490.0,
        'base_rate_inr': 7958.0,
        'default_qty': 95.0,
    },
    {
        'dsr_code': 'DSR 5.22.6',
        'description': 'TMT Fe-500D reinforcement steel cutting, bending, binding & placing in position',
        'unit': 'kg',
        'material_inr': 68.5,
        'labour_inr': 12.2,
        'machinery_inr': 1.8,
        'base_rate_inr': 94.88,
        'default_qty': 9200.0,
    },
    {
        'dsr_code': 'DSR 5.9.3',
        'description': 'Centering & shuttering with waterproof ply/steel props for suspended slabs/beams',
        'unit': 'm²',
        'material_inr': 265.0,
        'labour_inr': 290.0,
        'machinery_inr': 25.0,
        'base_rate_inr': 667.0,
        'default_qty': 420.0,
    },
    {
        'dsr_code': 'DSR 6.1.2',
        'description': 'Common burnt clay / fly-ash brick masonry in superstructure (CM 1:6)',
        'unit': 'm³',
        'material_inr': 4420.0,
        'labour_inr': 1680.0,
        'machinery_inr': 120.0,
        'base_rate_inr': 7153.0,
        'default_qty': 65.0,
    },
    {
        'dsr_code': 'DSR 13.1.2',
        'description': '12mm cement plaster of mix 1:6 finished smooth on interior walls',
        'unit': 'm²',
        'material_inr': 124.0,
        'labour_inr': 132.0,
        'machinery_inr': 9.0,
        'base_rate_inr': 304.75,
        'default_qty': 780.0,
    },
    {
        'dsr_code': 'DSR 11.41',
        'description': 'Vitrified floor tile 600x600mm laid over 20mm CM 1:4 bedding + grouting',
        'unit': 'm²',
        'material_inr': 860.0,
        'labour_inr': 345.0,
        'machinery_inr': 20.0,
        'base_rate_inr': 1408.75,
        'default_qty': 240.0,
    },
]

STATE_SOR_INDICES = {
    'cpwd_delhi': {'label': 'CPWD DSR (Delhi Base)', 'factor': 1.00},
    'karnataka_pwd': {'label': 'Karnataka PWD SOR (Bengaluru)', 'factor': 1.04},
    'maharashtra_ssr': {'label': 'Maharashtra PWD SSR (Mumbai)', 'factor': 1.16},
    'tamilnadu_pwd': {'label': 'Tamil Nadu PWD SOR (Chennai)', 'factor': 0.99},
    'telangana_ssr': {'label': 'Telangana SSR (Hyderabad)', 'factor': 0.97},
    'gujarat_sor': {'label': 'Gujarat R&B SOR (Ahmedabad)', 'factor': 0.94},
    'up_pwd': {'label': 'Uttar Pradesh PWD (Lucknow)', 'factor': 0.92},
    'wb_pwd': {'label': 'West Bengal PWD (Kolkata)', 'factor': 0.90},
}


def compute_dsr_rate_comparison(state_code: str = 'karnataka_pwd', custom_items: list = None, cost_index_pct: float = 0.0) -> dict:
    """
    Compute itemized CPWD DSR vs State SOR rates with 15% CPOH transparency and quantity totals.
    """
    sor = STATE_SOR_INDICES.get(state_code, STATE_SOR_INDICES['cpwd_delhi'])
    state_factor = sor['factor'] * (1.0 + float(cost_index_pct or 0.0) / 100.0)

    items_in = custom_items if isinstance(custom_items, list) and custom_items else CPWD_DSR_ITEMS
    rows = []
    cpwd_total = 0.0
    state_total = 0.0

    for item in items_in:
        qty = max(0.0, float(item.get('qty', item.get('default_qty', 0.0)) or 0.0))
        mat = float(item.get('material_inr', 0.0) or 0.0)
        lab = float(item.get('labour_inr', 0.0) or 0.0)
        mac = float(item.get('machinery_inr', 0.0) or 0.0)
        prime = mat + lab + mac
        if prime > 0:
            cpoh = round(0.15 * prime, 2)
            dsr_rate = round(prime + cpoh, 2)
        else:
            dsr_rate = float(item.get('base_rate_inr', 0.0) or 0.0)
            cpoh = round(dsr_rate * (0.15 / 1.15), 2)

        sor_rate = round(dsr_rate * state_factor, 2)
        dsr_amt = round(qty * dsr_rate, 2)
        sor_amt = round(qty * sor_rate, 2)
        cpwd_total += dsr_amt
        state_total += sor_amt

        rows.append({
            'dsr_code': str(item.get('dsr_code', 'DSR')),
            'description': str(item.get('description', '')),
            'unit': str(item.get('unit', 'unit')),
            'qty': qty,
            'material_inr': round(mat, 2),
            'labour_inr': round(lab, 2),
            'machinery_inr': round(mac, 2),
            'cpoh_15pct_inr': cpoh,
            'cpwd_dsr_rate': dsr_rate,
            'state_sor_rate': sor_rate,
            'cpwd_amount_inr': dsr_amt,
            'state_amount_inr': sor_amt,
        })

    return {
        'state_code': state_code,
        'state_label': sor['label'],
        'effective_multiplier': round(state_factor, 4),
        'cpwd_total_inr': round(cpwd_total, 2),
        'state_total_inr': round(state_total, 2),
        'variance_inr': round(state_total - cpwd_total, 2),
        'rows': rows,
        'disclaimer': 'Reference indicative rate-analysis schedule structured on standard CPWD DSR 2023 + 15% CPOH format; verify local State SOR cost index prior to formal NIT tender issue.',
    }


def generate_dsr_excel_bytes(comparison: dict) -> bytes:
    """Export CPWD DSR vs State SOR rate analysis table as formatted Excel .xlsx."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'DSR_Rate_Analysis'
    headers = ['DSR Code', 'Item Description', 'Unit', 'Qty', 'Material', 'Labour', 'Machinery', '15% CPOH', 'CPWD Rate', comparison['state_label'], 'CPWD Amount (INR)', 'State Amount (INR)']
    ws.append(headers)
    fill = PatternFill('solid', fgColor='0F2942')
    font = Font(bold=True, color='FFFFFF')
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font

    for r in comparison.get('rows', []):
        ws.append([
            r['dsr_code'], r['description'], r['unit'], r['qty'],
            r['material_inr'], r['labour_inr'], r['machinery_inr'],
            r['cpoh_15pct_inr'], r['cpwd_dsr_rate'], r['state_sor_rate'],
            r['cpwd_amount_inr'], r['state_amount_inr'],
        ])
    ws.append(['', 'TOTAL', '', '', '', '', '', '', '', '', comparison['cpwd_total_inr'], comparison['state_total_inr']])

    for col in ws.columns:
        width = max(len(str(c.value or '')) for c in col) + 3
        ws.column_dimensions[col[0].column_letter].width = min(46, width)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def compute_tender_gst_rera(data: dict) -> dict:
    """
    Calculate Indian Construction Tender L1/EMD/PG/RA Bill + Works Contract GST (18%/12%)
    and RERA Section 4(2)(l)(D) 70/30 Escrow withdrawal eligibility.
    """
    est_cost = max(1.0, float(data.get('engineer_estimate_inr', 10000000.0) or 10000000.0))
    bid_quote = max(1.0, float(data.get('bid_quote_inr', 9450000.0) or 9450000.0))
    gst_pct = float(data.get('gst_pct', 18.0) or 18.0)
    emd_pct = float(data.get('emd_pct', 2.0) or 2.0)
    pg_pct = float(data.get('pg_pct', 3.0) or 3.0)
    ra_gross = max(0.0, float(data.get('ra_bill_gross_inr', 2500000.0) or 2500000.0))
    retention_pct = float(data.get('retention_pct', 5.0) or 5.0)
    it_tds_pct = float(data.get('it_tds_pct', 2.0) or 2.0)

    variance_pct = ((bid_quote - est_cost) / est_cost) * 100.0
    if variance_pct < -15.0:
        bid_status = 'Abnormally Low Bid (<-15%) — Verify Rate Justification & Additional PG'
    elif variance_pct <= 5.0:
        bid_status = 'Reasonable / Competitive Bid Range (Within Par)'
    else:
        bid_status = 'Above Justified Estimate (>+5%) — Rate Negotiation / Re-tender Review'

    gst_amt = bid_quote * (gst_pct / 100.0)
    total_with_gst = bid_quote + gst_amt

    # RA Bill payment breakdown
    ra_gst = ra_gross * (gst_pct / 100.0)
    ra_retention = ra_gross * (retention_pct / 100.0)
    ra_it_tds = ra_gross * (it_tds_pct / 100.0)
    ra_gst_tds = ra_gross * 0.02 if bool(data.get('is_govt_employer', True)) else 0.0
    ra_labour_cess = ra_gross * 0.01  # BOCW 1% Labour Welfare Cess (Indian standard)
    ra_net_payable = (ra_gross + ra_gst) - ra_retention - ra_it_tds - ra_gst_tds - ra_labour_cess

    # RERA Section 4(2)(l)(D) 70% Escrow Withdrawal Compliance
    rera_collections = max(0.0, float(data.get('rera_collections_inr', 50000000.0) or 0.0))
    rera_est_project = max(1.0, float(data.get('rera_est_total_cost_inr', 80000000.0) or 80000000.0))
    rera_land_incurred = max(0.0, float(data.get('rera_land_cost_inr', 20000000.0) or 0.0))
    rera_completion_pct = min(100.0, max(0.0, float(data.get('rera_completion_pct', 45.0) or 0.0)))
    rera_already_withdrawn = max(0.0, float(data.get('rera_withdrawn_inr', 32000000.0) or 0.0))

    escrow_deposit = 0.70 * rera_collections
    free_30pct = 0.30 * rera_collections
    certified_ceiling = rera_land_incurred + (rera_est_project - rera_land_incurred) * (rera_completion_pct / 100.0)
    max_permissible_from_escrow = min(escrow_deposit, certified_ceiling)
    net_eligible_withdrawal = max(0.0, max_permissible_from_escrow - rera_already_withdrawn)
    overdrawn_flag = rera_already_withdrawn > max_permissible_from_escrow

    return {
        'tender': {
            'engineer_estimate_inr': round(est_cost, 2),
            'bid_quote_inr': round(bid_quote, 2),
            'variance_pct': round(variance_pct, 2),
            'bid_status': bid_status,
            'gst_pct': gst_pct,
            'gst_amount_inr': round(gst_amt, 2),
            'contract_value_incl_gst_inr': round(total_with_gst, 2),
            'emd_inr': round(est_cost * (emd_pct / 100.0), 2),
            'performance_guarantee_inr': round(bid_quote * (pg_pct / 100.0), 2),
        },
        'ra_bill': {
            'gross_work_inr': round(ra_gross, 2),
            'gst_added_inr': round(ra_gst, 2),
            'retention_deducted_inr': round(ra_retention, 2),
            'it_tds_194c_inr': round(ra_it_tds, 2),
            'gst_tds_2pct_inr': round(ra_gst_tds, 2),
            'bocw_cess_1pct_inr': round(ra_labour_cess, 2),
            'net_payable_inr': round(ra_net_payable, 2),
        },
        'rera_escrow': {
            'collections_inr': round(rera_collections, 2),
            'mandatory_70pct_escrow_inr': round(escrow_deposit, 2),
            'unrestricted_30pct_inr': round(free_30pct, 2),
            'certified_cost_ceiling_inr': round(certified_ceiling, 2),
            'max_permissible_withdrawal_inr': round(max_permissible_from_escrow, 2),
            'already_withdrawn_inr': round(rera_already_withdrawn, 2),
            'eligible_balance_to_withdraw_inr': round(net_eligible_withdrawal, 2),
            'compliant': not overdrawn_flag,
        },
    }
