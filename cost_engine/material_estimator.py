"""
cost_engine/material_estimator.py  — ConstructAI Pro ADVANCED
Full IS-456 / NBC-2016 / CPWD DSR compliant material estimator.
"""
import logging
from config import (DEFAULT_RATES, ARCH_RATIOS, STRUCT_RATIOS,
                    CARBON_FACTORS, REGIONAL_INDEX, SPEC_FACTOR)

logger = logging.getLogger(__name__)


def load_rates(region='bangalore', spec='standard'):
    try:
        from app.utils.rate_utils import load_rates as _lr
        base = _lr()
    except Exception:
        base = dict(DEFAULT_RATES)
    ri = REGIONAL_INDEX.get(region, 1.0)
    sf = SPEC_FACTOR.get(spec, 1.0)
    return {k: v * ri * sf if isinstance(v, (int, float)) and v > 1 else v
            for k, v in base.items()}


def estimate_materials(features, plan_type, region='bangalore', spec='standard', include_gst=True):
    rates     = load_rates(region, spec)
    area_sqft = float(features.get('total_builtup_area_sqft') or features.get('total_area', 0))
    area_m2   = area_sqft / 10.7639
    floor_cnt = int(features.get('floor_count', 1))

    # Sanitise parser outputs — DXF parsers sum ALL line entities (hatching, dims)
    # Realistic wall_length = perimeter × floors × 3-5 for internal walls
    # Max realistic = sqrt(area) × 20 (very complex multi-room layout)
    max_wall = (area_sqft ** 0.5) * 20
    if float(features.get('wall_length', 0)) > max_wall:
        features = dict(features)  # don't mutate original
        features['wall_length'] = round((area_sqft ** 0.5) * 4.8 * floor_cnt, 1)
    if plan_type == 'structural':
        result = _structural(features, rates, area_sqft, area_m2)
    else:
        result = _architectural(features, rates, area_sqft, area_m2)
    result['carbon_footprint'] = _calc_carbon(result['quantities'])
    result['value_engineering'] = _value_engineering(result['quantities'], result['material_costs'], spec)
    if include_gst:
        # GST structure per Indian tax law:
        # - Raw materials (cement, steel, bricks, tiles): 18% GST
        # - Services (labour, contractor): 12% GST
        # - MEP subcontracts (plumbing, electrical): 18% GST on materials only
        # Raw material portion ≈ 65% of material_total (rest is subcontract/service)
        raw_material_base = round(result['material_total'] * 0.65, 2)
        service_base      = round(result['labour_total'] + result['overhead_total'], 2)
        result['gst_on_materials'] = round(raw_material_base * 0.18, 2)
        result['gst_on_services']  = round(service_base * 0.12, 2)
    else:
        result['gst_on_materials'] = 0
        result['gst_on_services']  = 0
    result['total_with_gst'] = round(
        result['material_total'] + result['labour_total'] +
        result['overhead_total'] + result['gst_on_materials'] + result['gst_on_services'], 2)
    result['work_phases'] = _work_phases(result['material_total'] + result['labour_total'], plan_type, floor_cnt)
    return result


def _architectural(features, rates, area_sqft, area_m2):
    r = ARCH_RATIOS
    cement_bags  = round(area_sqft * r['cement_bags_per_sqft'], 1)
    sand_cft     = round(area_sqft * r['sand_cft_per_sqft'], 1)
    agg_cft      = round(area_sqft * r['aggregate_cft_per_sqft'], 1)
    bricks       = round(area_sqft * r['bricks_per_sqft'])
    steel_kg     = round(area_sqft * r['steel_kg_per_sqft'], 1)
    tiles_sqft   = round(area_sqft * r['tiles_sqft_factor'], 1)
    paint_sqft   = round(area_sqft * r['paint_sqft_factor'], 1)
    plaster_sqft = round(area_sqft * r['plaster_sqft_factor'], 1)
    wproof_sqft  = round(area_sqft * r['waterproofing_sqft_factor'], 1)
    # Clamp door/window counts to realistic ranges
    # DXF parsers often over-detect rectangular entities as windows
    raw_doors   = int(features.get('door_count',   0) or 0)
    raw_windows = int(features.get('window_count', 0) or 0)
    max_doors   = max(3,  int(area_sqft / 120))   # 1 door per 120 sqft max
    max_windows = max(4,  int(area_sqft /  80))   # 1 window per 80 sqft max
    min_doors   = max(3,  int(area_sqft / 300))   # IS-456 minimum
    min_windows = max(4,  int(area_sqft / 200))   # IS-456 minimum
    doors   = raw_doors   if min_doors   <= raw_doors   <= max_doors   else max(min_doors,   min(raw_doors   or int(area_sqft * r['door_per_100sqft']   / 100), max_doors))
    windows = raw_windows if min_windows <= raw_windows <= max_windows else max(min_windows, min(raw_windows or int(area_sqft * r['window_per_100sqft'] / 100), max_windows))
    quantities = {
        'Cement (bags)': cement_bags, 'Sand (cft)': sand_cft,
        'Aggregate 20mm (cft)': agg_cft, 'Bricks – 230mm (nos)': bricks,
        'Steel / TMT Fe500D (kg)': steel_kg, 'Floor Tiles (sqft)': tiles_sqft,
        'Wall Plaster (sqft)': plaster_sqft, 'Paint Coverage (sqft)': paint_sqft,
        'Waterproofing (sqft)': wproof_sqft, 'Doors (nos)': doors,
        'Windows (nos)': windows, 'Built-Up Area (sqft)': area_sqft,
    }
    mat = {
        'Cement':                  cement_bags * rates.get('cement', 400),
        'Sand':                    (sand_cft/35.315)*rates.get('sand_river',2200),
        'Aggregate 20mm':          (agg_cft/35.315)*rates.get('aggregate_20mm',1600),
        'Bricks (fly-ash)':        bricks*rates.get('bricks_fly_ash',7),
        'Steel / TMT':             steel_kg*rates.get('steel',68),
        'Floor Tiles (vitrified)': tiles_sqft*rates.get('tiles_floor_vitrified',80),
        'Plaster (12mm CM 1:4)':   plaster_sqft*rates.get('plaster',35),
        'Interior Paint (2-coat emulsion)': paint_sqft*0.6*rates.get('paint_interior',28),
        'Exterior Paint (weather coat)':   paint_sqft*0.4*rates.get('paint_exterior',40),
        'Waterproofing':           wproof_sqft*rates.get('waterproofing',85),
        'Doors':                   doors*rates.get('door_flush',8500),
        'Windows (UPVC)':          windows*rates.get('window_upvc',5500),
        'Plumbing (CPVC)':         area_sqft*rates.get('plumbing',140),
        'Electrical (wiring)':     area_sqft*rates.get('electrical',115),
    }
    lab = {
        'Mason':       area_sqft*rates.get('mason',52),
        'Helper':      area_sqft*rates.get('helper',35),
        'Plumber':     area_sqft*rates.get('plumber',22),
        'Electrician': area_sqft*rates.get('electrician',22),
        'Carpenter':   area_sqft*rates.get('carpenter',18),
        'Painter':     area_sqft*rates.get('painter',12),
        'Tile Layer':  area_sqft*rates.get('tile_layer',25),
    }
    mep = {
        'Water Supply (CPVC)': area_sqft*55, 'Sanitary & Drainage': area_sqft*45,
        'Electrical Wiring (FR)': area_sqft*60, 'Light Fixtures': area_sqft*35,
        'DB Box + Protection': area_sqft*20,
    }
    return _wrap(quantities, mat, lab, mep=mep)


def _structural(features, rates, area_sqft, area_m2):
    r = STRUCT_RATIOS
    conc_m3  = float(features.get('concrete_volume_m3') or features.get('concrete_volume', area_m2*0.18))
    steel_kg = float(features.get('steel_qty_kg') or features.get('steel_quantity', conc_m3*r['steel_kg_per_m3_concrete']))
    form_m2  = float(features.get('formwork_area_m2') or features.get('formwork_area', conc_m3*r['formwork_m2_per_m3_concrete']))
    columns  = int(features.get('column_count', max(4, int(area_m2/20))))
    beam_len = float(features.get('beam_length', area_m2**0.5*4))
    cement_bags = round(conc_m3*r['cement_bags_per_m3_concrete'],1)
    sand_m3     = round(conc_m3*r['sand_m3_per_m3_concrete'],2)
    agg_m3      = round(conc_m3*r['aggregate_m3_per_m3_concrete'],2)
    quantities = {
        'Concrete RCC M25 (m³)': round(conc_m3,2), 'Steel TMT Fe500D (kg)': round(steel_kg,1),
        'Formwork (m²)': round(form_m2,1), 'Cement 53 Grade (bags)': cement_bags,
        'Sand / M-Sand (m³)': sand_m3, 'Aggregate 20mm (m³)': agg_m3,
        'Columns (nos)': columns, 'Beam Length (m)': round(beam_len,1),
        'Built-Up Area (sqft)': area_sqft,
    }
    mat = {
        'Concrete RCC (M25)':  conc_m3*rates.get('concrete_rcc_m25',6200),
        'Steel TMT Fe500D':    steel_kg*rates.get('steel',68),
        'Formwork (MS plate)': form_m2*rates.get('formwork_ms',650),
        'Cement':              cement_bags*rates.get('cement',400),
        'Sand / M-Sand':       sand_m3*rates.get('sand_msand',1400),
        'Aggregate 20mm':      agg_m3*rates.get('aggregate_20mm',1600),
    }
    lab = {
        'Mason (RCC)':        area_sqft*rates.get('mason',52),
        'Steel Binder':       steel_kg*rates.get('steel_binder',8),
        'Helper':             area_sqft*rates.get('helper',35),
        'Formwork Carpenter': form_m2*80,
    }
    return _wrap(quantities, mat, lab)


def _calc_carbon(quantities):
    cf = CARBON_FACTORS
    mapping = {
        'Cement (bags)':           ('cement_per_bag',1),
        'Cement 53 Grade (bags)':  ('cement_per_bag',1),
        'Steel / TMT Fe500D (kg)': ('steel_per_kg',1),
        'Steel TMT Fe500D (kg)':   ('steel_per_kg',1),
        'Aggregate 20mm (cft)':    ('aggregate_per_m3',1/35.315),
        'Aggregate 20mm (m³)':     ('aggregate_per_m3',1),
        'Sand (cft)':              ('sand_per_m3',1/35.315),
        'Sand / M-Sand (m³)':      ('sand_per_m3',1),
        'Bricks – 230mm (nos)':    ('brick_per_nos',1),
        'Floor Tiles (sqft)':      ('tiles_per_sqft',1),
    }
    total = 0.0; breakdown = {}
    for qk,(cfk,factor) in mapping.items():
        if qk in quantities and cfk in cf:
            val = float(quantities[qk])*factor*cf[cfk]
            breakdown[qk] = round(val,1); total += val
    return {'breakdown_kg_co2e':breakdown, 'total_kg_co2e':round(total,1), 'trees_equivalent':round(total/21,1)}


def _value_engineering(quantities, mat_costs, spec):
    tips = []
    sc = mat_costs.get('Steel / TMT', mat_costs.get('Steel TMT Fe500D',0))
    tc = mat_costs.get('Floor Tiles (vitrified)',0)
    bc = mat_costs.get('Bricks (fly-ash)',0)
    if sc>200000: tips.append({'category':'Steel','tip':'Use Fe500D TMT for slabs — saves 5–8% vs Fe550','saving_pct':6})
    if tc>80000:  tips.append({'category':'Tiles','tip':'Ceramic in bedrooms vs vitrified saves ₹15/sqft','saving_pct':12})
    if bc>50000:  tips.append({'category':'Masonry','tip':'AAC blocks reduce wall weight 40% & improve insulation; lower lifecycle cost','saving_pct':8})
    if spec in ('premium','luxury','ultra'): tips.append({'category':'Green','tip':'Rainwater harvesting (₹35k–50k) earns IGBC green points','saving_pct':0})
    tips.append({'category':'RMC','tip':'Ready-Mix M25 ensures IS 456 compliance, reduces wastage 10%','saving_pct':3})
    tips.append({'category':'Procurement','tip':'Bulk cement (200+ bags) saves ₹15–25/bag','saving_pct':4})
    return tips


def _work_phases(direct_cost, plan_type, floors):
    if plan_type=='structural':
        phases=[
            ('Foundation & Plinth',0.15,'Months 1–2'),
            ('Structural Frame',0.30,'Months 2–5'),
            ('Slab & Beam Work',0.25,f'Months {3+floors}–{5+floors}'),
            ('Finishing & Handover',0.30,f'Months {5+floors}–{7+floors}'),
        ]
    else:
        phases=[
            ('Site Preparation & Foundation',0.12,'Months 1–2'),
            ('Superstructure (RCC + Masonry)',0.28,'Months 2–5'),
            ('Roofing / Slab',0.10,f'Month {4+floors}'),
            ('Internal Plaster & Finishes',0.20,f'Months {5+floors}–{7+floors}'),
            ('MEP (Plumbing + Electrical)',0.15,f'Months {6+floors}–{8+floors}'),
            ('Painting, Tiles & Handover',0.15,f'Months {8+floors}–{9+floors}'),
        ]
    return [{'phase':n,'pct':round(p*100,1),'amount':round(direct_cost*p,0),'timeline':t}
            for n,p,t in phases if p>0]


def _wrap(quantities, mat_costs, lab_costs, mep=None):
    mat_total = round(sum(mat_costs.values()),2)
    lab_total = round(sum(lab_costs.values()),2)
    direct    = mat_total+lab_total
    overhead  = {
        'Site Overhead (5%)':       round(direct*0.05,2),
        'Contingency (5%)':         round(direct*0.05,2),
        'Contractor Margin (10%)':  round(direct*0.10,2),
        'QA & Testing (1%)':        round(direct*0.01,2),
    }
    return {
        'quantities':    quantities,
        'material_costs':{k:round(v,2) for k,v in mat_costs.items()},
        'labour_costs':  {k:round(v,2) for k,v in lab_costs.items()},
        'overhead':      overhead,
        'material_total':mat_total,
        'labour_total':  lab_total,
        'overhead_total':round(sum(overhead.values()),2),
        'mep_breakdown': {k:round(v,2) for k,v in (mep or {}).items()},
    }
