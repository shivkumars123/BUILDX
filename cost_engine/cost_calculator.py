"""
cost_engine/cost_calculator.py — ConstructAI Pro ADVANCED
Blended ML + Rule-based estimator with regional/spec/GST parameters,
cash flow projection, and benchmark comparison.
"""
import os, logging, pickle
from config import MODELS_DIR, ML_WEIGHT, RULE_WEIGHT
from cost_engine.material_estimator import estimate_materials

logger = logging.getLogger(__name__)

ARCH_FEATURES = [
    'total_builtup_area_sqft', 'carpet_area_sqft', 'num_rooms',
    'door_count', 'window_count', 'wall_length', 'perimeter',
    'wall_volume_m3', 'floor_area_ratio', 'complexity',
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'rooms_per_area', 'area_x_floors',
]
STRUCT_FEATURES = [
    'concrete_volume', 'steel_quantity', 'formwork_area',
    'column_count', 'beam_length', 'slab_area',
    'total_builtup_area_sqft', 'wall_length', 'perimeter',
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'area_x_floors',
]

CITY_INDEX = {
    'bangalore':1.00,'mumbai':1.18,'delhi':1.12,'hyderabad':0.96,
    'chennai':0.98,'pune':1.05,'ahmedabad':0.92,'kolkata':0.88,
    'tier2':0.85,'tier3':0.78,
}
SPEC_FACTOR = {
    'economy':0.75,'standard':1.00,'premium':1.35,'luxury':1.75,'ultra':2.20,
}
INFLATION_NOW = 1.00  # 2024 baseline

# Industry benchmarks 2024-25 (₹/sqft BUA, all-in including finishing)
BENCHMARKS = {
    'residential_economy':  1800,
    'residential_standard': 2400,
    'residential_premium':  3500,
    'residential_luxury':   5500,
    'commercial_standard':  3000,
    'commercial_premium':   4500,
    'industrial_basic':     1400,
}


class CostCalculator:
    def __init__(self):
        self._models = {}

    def _get_model(self, key, filename):
        if key not in self._models:
            self._models[key] = self._load_model(filename)
        return self._models[key]

    def estimate(self, features, plan_type,
                 region='bangalore', spec='standard', include_gst=True):
        mat_result = estimate_materials(features, plan_type, region, spec, include_gst)
        rule_cost  = (mat_result['material_total'] +
                      mat_result['labour_total'] +
                      mat_result['overhead_total'])

        ml_cost, method = self._ml_predict(features, plan_type, rule_cost, region, spec)

        if ml_cost and method == 'ML + Rule-Based (Blended)':
            blended = round(ml_cost * ML_WEIGHT + rule_cost * RULE_WEIGHT, 2)
            deviation = (blended - rule_cost) / rule_cost
            if deviation < -0.20:
                total_cost = round(rule_cost, 2)
                method = 'Rule-Based (ML overridden — prediction out of range)'
                ml_adjustment = 0
            else:
                total_cost = round(blended, 2)
                ml_adjustment = round(total_cost - rule_cost, 2)
        else:
            total_cost = round(rule_cost, 2)
            ml_adjustment = 0

        # Respect include_gst flag consistently with estimate_materials()
        if include_gst:
            raw_mat_base = mat_result['material_total'] * 0.65
            svc_base     = mat_result['labour_total'] + mat_result['overhead_total']
            mat_result['gst_on_materials'] = round(raw_mat_base * 0.18, 2)
            mat_result['gst_on_services']  = round(svc_base     * 0.12, 2)
        else:
            mat_result['gst_on_materials'] = 0.0
            mat_result['gst_on_services']  = 0.0
        mat_result['total_with_gst'] = round(
            total_cost + mat_result['gst_on_materials'] +
            mat_result['gst_on_services'], 2)

        area_sqft = float(features.get('total_builtup_area_sqft') or
                          features.get('total_area', 1))
        carpet    = float(features.get('carpet_area_sqft', area_sqft * 0.70))
        cost_psf  = round(total_cost / max(area_sqft, 1), 2)

        # Benchmark comparison
        bench_key = f'residential_{spec}'
        bench_psf = BENCHMARKS.get(bench_key, BENCHMARKS['residential_standard'])
        bench_total = round(bench_psf * area_sqft, 2)
        variance_pct = round((total_cost - bench_total) / bench_total * 100, 1) if bench_total else 0

        # Total with GST
        total_with_gst = mat_result.get('total_with_gst', total_cost)

        return {
            'total_cost':        total_cost,
            'total_with_gst':    total_with_gst,
            'material_total':    mat_result['material_total'],
            'labour_total':      mat_result['labour_total'],
            'overhead_total':    mat_result['overhead_total'],
            'gst_on_materials':  mat_result.get('gst_on_materials', 0),
            'gst_on_services':   mat_result.get('gst_on_services', 0),
            'rule_based_cost':   round(rule_cost, 2),
            'ml_predicted_cost': ml_cost,
            'ml_adjustment':     ml_adjustment,
            'cost_per_sqft':     cost_psf,
            'builtup_area_sqft': round(area_sqft, 2),
            'carpet_area_sqft':  round(carpet, 2),
            'material_costs':    mat_result['material_costs'],
            'labour_costs':      mat_result['labour_costs'],
            'overhead':          mat_result['overhead'],
            'quantities':        mat_result['quantities'],
            'mep_breakdown':     mat_result.get('mep_breakdown', {}),
            'carbon_footprint':  mat_result.get('carbon_footprint', {}),
            'value_engineering': mat_result.get('value_engineering', []),
            'work_phases':       mat_result.get('work_phases', []),
            'benchmark': {
                'spec':         spec,
                'benchmark_psf': bench_psf,
                'benchmark_total': bench_total,
                'your_psf':     cost_psf,
                'variance_pct': variance_pct,
                'rating':       _rate_vs_benchmark(variance_pct),
            },
            'plan_type':         plan_type,
            'region':            region,
            'spec':              spec,
            'include_gst':       bool(include_gst),
            'estimation_method': method,
            'features':          features,
        }

    def _ml_predict(self, features, plan_type, fallback, region='bangalore', spec='standard'):
        import numpy as np
        if plan_type == 'architectural':
            raw_model = self._get_model('arch', 'architectural_model.pkl')
            feat_list = ARCH_FEATURES
        else:
            raw_model = self._get_model('struct', 'structural_model.pkl')
            feat_list = STRUCT_FEATURES
        if raw_model is None:
            return None, 'Rule-Based (IS-456 Thumb Rules)'
        try:
            # support both old raw model and new dict format
            if isinstance(raw_model, dict):
                model      = raw_model['model']
                log_target = raw_model.get('log_target', False)
            else:
                model      = raw_model
                log_target = False

            # inject derived features the model was trained on
            area  = float(features.get('total_builtup_area_sqft') or features.get('total_area', 0))
            rooms = float(features.get('num_rooms') or features.get('room_count', 0))
            f = dict(features)
            f['city_index']      = CITY_INDEX.get(region, 1.00)
            f['spec_factor']     = SPEC_FACTOR.get(spec, 1.00)
            f['inflation_index'] = INFLATION_NOW
            f['area_x_floors']   = area
            f['rooms_per_area']  = round(rooms / area, 6) if area > 0 else 0
            f['floor_count']     = float(features.get('floor_count', 1))

            X        = [[float(f.get(k, 0) or 0) for k in feat_list]]
            raw_pred = float(model.predict(X)[0])
            pred     = float(np.expm1(raw_pred)) if log_target else raw_pred

            if fallback > 0 and not (fallback * 0.05 < pred < fallback * 20):
                logger.warning('ML out of range: %.0f vs rule %.0f', pred, fallback)
                return None, 'Rule-Based (IS-456 Thumb Rules)'
            return round(pred, 2), 'ML + Rule-Based (Blended)'
        except Exception as e:
            logger.warning('ML prediction failed: %s', e)
            return None, 'Rule-Based (IS-456 Thumb Rules)'

    @staticmethod
    def _load_model(filename):
        path = os.path.join(MODELS_DIR, filename)
        if not os.path.exists(path):
            return None
        try:
            with open(path, 'rb') as f:
                obj = pickle.load(f)
            m = obj.get('model') if isinstance(obj, dict) else obj
            # Clamp single-thread prediction to avoid OpenMP OOM inside constrained containers
            if hasattr(m, 'named_steps'):
                for step in m.named_steps.values():
                    if hasattr(step, 'set_params') and 'n_jobs' in getattr(step, 'get_params', lambda: {})():
                        try:
                            step.set_params(n_jobs=1)
                        except Exception:
                            pass
            elif hasattr(m, 'set_params') and 'n_jobs' in getattr(m, 'get_params', lambda: {})():
                try:
                    m.set_params(n_jobs=1)
                except Exception:
                    pass
            return obj
        except Exception:
            return None


def _rate_vs_benchmark(variance_pct):
    if variance_pct < -15: return '🟢 Significantly Below Market'
    if variance_pct < -5:  return '🟢 Below Market'
    if variance_pct <= 5:  return '🟡 At Market Rate'
    if variance_pct <= 15: return '🟠 Above Market'
    return '🔴 Significantly Above Market'
