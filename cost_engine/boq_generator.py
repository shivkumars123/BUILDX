"""cost_engine/boq_generator.py — Advanced BOQ Generator (region/spec reconciled)."""
import logging
from cost_engine.material_estimator import load_rates as load_scaled_rates

logger = logging.getLogger(__name__)


class BOQGenerator:
    def generate(self, estimate):
        region     = estimate.get('region', 'bangalore')
        spec       = estimate.get('spec', 'standard')
        rates      = load_scaled_rates(region, spec)
        features   = estimate.get('features', {})
        plan       = estimate.get('plan_type', 'architectural')
        area       = float(features.get('total_builtup_area_sqft') or features.get('total_area', 0))
        quantities = estimate.get('quantities', {})
        rows = []
        sl = 1

        if plan == 'structural':
            items = [
                ('RCC Work M25 (Columns, Beams, Slabs)',  'm³',  quantities.get('Concrete RCC M25 (m³)', 0),   rates.get('concrete_rcc_m25', 6200)),
                ('Steel Reinforcement TMT Fe500D',         'kg',  quantities.get('Steel TMT Fe500D (kg)', 0),   rates.get('steel', 82)),
                ('Formwork / Shuttering (MS Plate)',       'm²',  quantities.get('Formwork (m²)', 0),           rates.get('formwork_ms', 650)),
                ('Cement 53 Grade',                        'bags',quantities.get('Cement 53 Grade (bags)', 0),  rates.get('cement', 400)),
                ('Sand / M-Sand',                          'm³',  quantities.get('Sand / M-Sand (m³)', 0),      rates.get('sand_msand', 1400)),
                ('Aggregate 20mm',                         'm³',  quantities.get('Aggregate 20mm (m³)', 0),     rates.get('aggregate_20mm', 1600)),
            ]
        else:
            paint_qty = float(quantities.get('Paint Coverage (sqft)', 0) or 0)
            items = [
                ('Cement OPC 53 (50 kg bags)',             'bags',quantities.get('Cement (bags)', 0),           rates.get('cement', 400)),
                ('Sand / M-Sand',                          'cft', quantities.get('Sand (cft)', 0),              rates.get('sand_river', 2200) / 35.315),
                ('Aggregate 20mm',                         'cft', quantities.get('Aggregate 20mm (cft)', 0),    rates.get('aggregate_20mm', 1600) / 35.315),
                ('Fly-Ash Bricks',                         'nos', quantities.get('Bricks – 230mm (nos)', 0),    rates.get('bricks_fly_ash', 9)),
                ('Steel TMT Fe500D',                       'kg',  quantities.get('Steel / TMT Fe500D (kg)', 0), rates.get('steel', 82)),
                ('Floor Tiles (Vitrified 600×600)',        'sqft',quantities.get('Floor Tiles (sqft)', 0),      rates.get('tiles_floor_vitrified', 80)),
                ('Plaster 12mm CM 1:4',                    'sqft',quantities.get('Wall Plaster (sqft)', 0),     rates.get('plaster', 35)),
                ('Interior Paint (2 coats emulsion)',      'sqft',round(paint_qty * 0.6, 2),                    rates.get('paint_interior', 28)),
                ('Exterior Paint (weather coat)',          'sqft',round(paint_qty * 0.4, 2),                    rates.get('paint_exterior', 40)),
                ('Waterproofing (4-course)',               'sqft',quantities.get('Waterproofing (sqft)', 0),    rates.get('waterproofing', 85)),
                ('Doors – Flush 35mm (supply & fix)',      'nos', quantities.get('Doors (nos)', 0),             rates.get('door_flush', 9500)),
                ('Windows – UPVC 1.2×1.2m (supply & fix)', 'nos', quantities.get('Windows (nos)', 0),           rates.get('window_upvc', 5500)),
                ('Plumbing – CPVC (complete)',             'sqft',area,                                         rates.get('plumbing', 140)),
                ('Electrical Wiring & Fixtures',           'sqft',area,                                         rates.get('electrical', 115)),
            ]

        for desc, unit, qty, rate in items:
            qty = float(qty) if qty else 0.0
            rate = float(rate)
            amount = round(qty * rate, 2)
            if qty > 0:
                rows.append({
                    'sl': sl, 'description': desc, 'unit': unit,
                    'quantity': round(qty, 2), 'rate': round(rate, 2), 'amount': amount,
                })
                sl += 1

        for label, cost in estimate.get('labour_costs', {}).items():
            if cost > 0:
                rows.append({
                    'sl': sl, 'description': f'Labour — {label}', 'unit': 'L.S.',
                    'quantity': 1, 'rate': round(cost, 2), 'amount': round(cost, 2),
                })
                sl += 1

        for label, cost in estimate.get('overhead', {}).items():
            if cost > 0:
                rows.append({
                    'sl': sl, 'description': label, 'unit': 'L.S.',
                    'quantity': 1, 'rate': round(cost, 2), 'amount': round(cost, 2),
                })
                sl += 1

        ml_adj = float(estimate.get('ml_adjustment', 0) or 0)
        if abs(ml_adj) >= 1.0:
            rows.append({
                'sl': sl,
                'description': 'ML Market Calibration Adjustment',
                'unit': 'L.S.',
                'quantity': 1,
                'rate': round(ml_adj, 2),
                'amount': round(ml_adj, 2),
            })

        logger.info("BOQ generated: %d items, total ₹%.0f", len(rows), sum(r['amount'] for r in rows))
        return rows
