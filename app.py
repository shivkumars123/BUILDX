"""
app.py — ConstructAI Pro ADVANCED
Industry-grade Flask application with:
  - DXF parsing & ML-blended estimation
  - Regional pricing, spec grades, GST
  - Carbon footprint & value engineering
  - JSON REST API with region/spec params
  - BIM / Procore / Revit / MS-Project exports
  - Material rate updater
  - Quick estimate (no DXF)
  - Construction schedule export
  - Benchmark comparison
"""
import os, socket, logging, traceback, json, uuid, secrets, gc, threading
from datetime import datetime
from flask import (Flask, request, render_template, jsonify,
                   send_file, send_from_directory, redirect, Response)
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
from config import DATA_DIR, MODELS_DIR, REPORTS_DIR
from parsers.dxf_svg_renderer import render_dxf_to_svg_data
from civil_suite.database import init_db
from civil_suite.security import cleanup_old_files
from blueprints.workspace_bp import workspace_bp
from blueprints.engineering_bp import engineering_bp
from blueprints.ai_bp import ai_bp
from blueprints.budget_bp import budget_bp
from blueprints.site_bp import site_bp
from blueprints.specialized_bp import specialized_bp


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get('FLASK_SECRET_KEY', '').strip()
    if env_key:
        return env_key
    key_file = os.path.join(DATA_DIR, '.secret_key')
    if os.path.exists(key_file):
        try:
            with open(key_file, 'r', encoding='utf-8') as f:
                val = f.read().strip()
                if val:
                    return val
        except OSError:
            pass
    val = secrets.token_hex(32)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(key_file, 'w', encoding='utf-8') as f:
            f.write(val)
    except OSError:
        pass
    return val


def _safe_upload_path(filename: str) -> str:
    """Return a unique, traversal-safe path inside DATA_DIR/uploads."""
    safe_name = secure_filename(filename or 'plan.dxf') or 'plan.dxf'
    unique_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}_{safe_name}"
    upload_path = os.path.join(DATA_DIR, 'uploads', unique_name)
    os.makedirs(os.path.dirname(upload_path), exist_ok=True)
    return upload_path

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)
app.secret_key = _load_or_create_secret_key()
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024 * 1024
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = bool(os.environ.get('RENDER'))

init_db()
cleanup_old_files(os.path.join(DATA_DIR, 'uploads'), max_age_hours=24, keep_latest=40)
cleanup_old_files(REPORTS_DIR, max_age_hours=24, keep_latest=40)

app.register_blueprint(workspace_bp)
app.register_blueprint(engineering_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(budget_bp)
app.register_blueprint(site_bp)
app.register_blueprint(specialized_bp)


@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def _api_json_errors(err):
    code = getattr(err, 'code', 500)
    if request.path.startswith('/api/'):
        return jsonify({'status': 'error', 'error': getattr(err, 'description', str(err))}), code
    return err

_cost_calc  = None
_boq_gen    = None
_dxf_parser = None
_plan_det   = None
_services_lock = threading.Lock()

def _get_services():
    global _cost_calc, _boq_gen, _dxf_parser, _plan_det
    if _cost_calc is None:
        with _services_lock:
            if _cost_calc is None:
                from parsers.dxf_parser import DXFParser, PlanTypeDetector
                from cost_engine.cost_calculator import CostCalculator
                from cost_engine.boq_generator import BOQGenerator
                _dxf_parser = DXFParser()
                _plan_det   = PlanTypeDetector()
                _cost_calc  = CostCalculator()
                _boq_gen    = BOQGenerator()
    return _dxf_parser, _plan_det, _cost_calc, _boq_gen


def _safe_int(val, default=1, lo=1, hi=100):
    try:
        return max(lo, min(hi, int(float(val))))
    except (TypeError, ValueError):
        return default


def _safe_float(val, default=0.0):
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _build_dxf_estimate(
    dxf_path,
    orig_filename,
    project_name,
    floor_count=1,
    plan_type_ov='auto',
    region='bangalore',
    spec='standard',
    include_gst=True,
    include_reports=True,
    confirmed_bua=0.0,
    confirmed_cp=0.0,
):
    """Shared DXF-to-BOQ pipeline using singleton services and bounded GC."""
    parser, detector, calc, boq_gen = _get_services()
    plan_type = plan_type_ov if plan_type_ov and plan_type_ov != 'auto' else detector.detect(dxf_path)
    features = parser.parse(dxf_path)

    if confirmed_bua > 0:
        features['total_builtup_area_sqft'] = confirmed_bua
        features['total_builtup_area_m2'] = round(confirmed_bua / 10.7639, 4)
        features['carpet_area_sqft'] = confirmed_cp if confirmed_cp > 0 else round(confirmed_bua * 0.70, 2)
        features['total_area'] = confirmed_bua
        features['_area_source'] = 'user-confirmed-viewer'

    if floor_count > 1:
        scale_keys = (
            ('total_area', 'total_builtup_area_sqft', 'carpet_area_sqft')
            if confirmed_bua > 0
            else (
                'total_area', 'total_builtup_area_sqft', 'carpet_area_sqft',
                'slab_area', 'slab_area_m2', 'concrete_volume', 'concrete_volume_m3',
                'steel_quantity', 'steel_qty_kg', 'formwork_area', 'formwork_area_m2',
            )
        )
        for k in scale_keys:
            if k in features:
                features[k] = round(features[k] * floor_count, 2)
        features['floor_count'] = floor_count

    estimate = calc.estimate(features, plan_type, region, spec, include_gst)
    estimate.update({
        'file_name': orig_filename,
        'project_name': project_name,
        'floor_count': floor_count,
    })

    boq_rows = boq_gen.generate(estimate)
    if include_reports:
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_nm = ''.join(c if c.isalnum() else '_' for c in project_name) or 'Project'
        pdf_name = f'{safe_nm}_{ts}.pdf'
        xls_name = f'{safe_nm}_{ts}.xlsx'
        try:
            from reports.pdf_report import generate_pdf_report
            from reports.excel_report import generate_excel_report
            generate_pdf_report(estimate, boq_rows, pdf_name, project_name)
            generate_excel_report(estimate, boq_rows, xls_name, project_name)
            estimate['pdf_report'] = pdf_name
            estimate['excel_report'] = xls_name
        except Exception as rep_err:
            logger.warning("Report gen error: %s", rep_err)

    estimate['boq_rows'] = boq_rows
    gc.collect()
    return estimate


# ── Core Secondary Estimation Pages ───────────────────────────────────────────

@app.route('/house-cost-calculator')
def house_cost_calculator():
    return render_template('house-cost-calculator.html')

@app.route('/ml-metrics')
def ml_metrics():
    import pickle, numpy as np, pandas as pd, json
    from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error
    from sklearn.model_selection import train_test_split
    from ml_pipeline.model_training import ARCH_FEATURES, STRUCT_FEATURES, TRAINING_CSV
    from config import MODELS_DIR, RANDOM_STATE, TEST_SIZE

    def load_metrics(tag, features):
        defaults = dict(best_model='N/A', r2=0.0, mae=0.0, rmse=0.0, cv_r2=0.0, mape=0.0,
                        n_samples=0, all_models=[], feat_importance=[], actual=[], predicted=[])
        try:
            model_path = os.path.join(MODELS_DIR, f'{tag}_model.pkl')
            if not os.path.exists(model_path):
                return defaults
            with open(model_path, 'rb') as f:
                obj = pickle.load(f)
            model      = obj['model'] if isinstance(obj, dict) else obj
            log_target = obj.get('log_target', False) if isinstance(obj, dict) else False

            if not os.path.exists(TRAINING_CSV):
                return defaults
            df = pd.read_csv(TRAINING_CSV)
            if 'file_type' in df.columns:
                df = df[df['file_type'] == tag].copy()

            for cat, mapping, out in [
                ('city', {'bangalore':1.00,'mumbai':1.18,'delhi':1.12,'hyderabad':0.96,
                          'chennai':0.98,'pune':1.05,'ahmedabad':0.92,'kolkata':0.88,
                          'tier2':0.85,'tier3':0.78}, 'city_index'),
                ('spec', {'economy':0.75,'standard':1.00,'premium':1.35,
                          'luxury':1.75,'ultra':2.20}, 'spec_factor'),
            ]:
                if cat in df.columns and out not in df.columns:
                    df[out] = df[cat].map(mapping).fillna(1.0)
            if 'year_built' in df.columns and 'inflation_index' not in df.columns:
                infl = {2019:0.69,2020:0.73,2021:0.80,2022:0.89,2023:0.96,2024:1.00,2025:1.07}
                df['inflation_index'] = df['year_built'].map(infl).fillna(1.0)
            if 'total_builtup_area_sqft' in df.columns:
                if 'area_x_floors' not in df.columns:
                    df['area_x_floors'] = df['total_builtup_area_sqft']
                if 'rooms_per_area' not in df.columns and 'num_rooms' in df.columns:
                    df['rooms_per_area'] = df['num_rooms'] / df['total_builtup_area_sqft'].replace(0, np.nan)
            for c in features:
                if c not in df.columns: df[c] = 0.0
            if 'total_cost' not in df.columns or len(df) < 5:
                return defaults

            q1, q3 = df['total_cost'].quantile(0.02), df['total_cost'].quantile(0.98)
            df = df[(df['total_cost'] >= q1) & (df['total_cost'] <= q3)]

            X = df[features].fillna(df[features].median()).values
            y_raw = df['total_cost'].values
            y = np.log1p(y_raw) if log_target else y_raw

            _, X_te, _, y_te_log = train_test_split(X, y, test_size=TEST_SIZE, random_state=RANDOM_STATE)
            yp_log = model.predict(X_te)
            y_pred = np.expm1(yp_log) if log_target else yp_log
            y_true = np.expm1(y_te_log) if log_target else y_te_log

            r2_v   = round(float(r2_score(y_te_log, yp_log)), 4)
            mae_v  = round(float(mean_absolute_error(y_true, y_pred)), 2)
            rmse_v = round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 2)
            mape_v = round(float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1))) * 100), 2)

            # load all models metrics from JSON
            json_path = os.path.join(MODELS_DIR, f'{tag}_all_metrics.json')
            all_models_list = []
            best_name = 'XGBoost'
            if os.path.exists(json_path):
                raw = json.load(open(json_path))
                best_name = max(raw, key=lambda k: raw[k]['cv_r2'])
                all_models_list = [
                    dict(name=k, r2=v['r2'], cv_r2=v['cv_r2'],
                         mae=v['mae'], rmse=v['rmse'], mape=v['mape'])
                    for k, v in sorted(raw.items(), key=lambda x: x[1]['cv_r2'], reverse=True)
                ]

            # cv_r2 from cache
            cv_cache = os.path.join(MODELS_DIR, f'{tag}_cv_r2.txt')
            cv_r2_v = round(float(open(cv_cache).read().strip()), 4) if os.path.exists(cv_cache) else r2_v

            # feature importance
            feat_imp = []
            try:
                base = model
                if hasattr(base, 'steps'): base = base.steps[-1][1]
                if hasattr(base, 'best_estimator_'):
                    base = base.best_estimator_
                    if hasattr(base, 'steps'): base = base.steps[-1][1]
                imps = None
                if hasattr(base, 'feature_importances_'):
                    imps = base.feature_importances_
                elif hasattr(base, 'coef_'):
                    imps = np.abs(base.coef_); imps = imps / (imps.sum() + 1e-9)
                if imps is not None:
                    feat_imp = sorted(
                        [dict(name=f.replace('_',' ').title(), importance=round(float(v),4))
                         for f,v in zip(features, imps)],
                        key=lambda x: x['importance'], reverse=True)
            except Exception:
                pass

            idx = np.random.RandomState(0).choice(len(y_true), min(40, len(y_true)), replace=False)
            actual_s    = [round(float(v)/1e5, 2) for v in y_true[idx]]
            predicted_s = [round(float(v)/1e5, 2) for v in y_pred[idx]]

            return dict(best_model=best_name, r2=r2_v, mae=mae_v, rmse=rmse_v,
                        cv_r2=cv_r2_v, mape=mape_v, n_samples=len(df),
                        all_models=all_models_list, feat_importance=feat_imp,
                        actual=actual_s, predicted=predicted_s)
        except Exception as e:
            logger.warning("ml_metrics error: %s", e)
            return defaults

    arch   = load_metrics('architectural', ARCH_FEATURES)
    struct = load_metrics('structural',    STRUCT_FEATURES)
    return render_template('ml_metrics.html', arch=arch, struct=struct)


# ── Main Prediction (DXF Upload) ──────────────────────────────────────────────

@app.route('/predict', methods=['POST'])
def predict():
    if 'file' not in request.files:
        return render_template('result.html', error='No file uploaded', estimate=None)
    file = request.files['file']
    if not file.filename:
        return render_template('result.html', error='No file selected', estimate=None)
    if not file.filename.lower().endswith('.dxf'):
        return render_template('result.html', error='Please upload a DXF file (.dxf)', estimate=None)

    project_name = (request.form.get('project_name') or file.filename.rsplit('.', 1)[0]).strip()
    floor_count  = _safe_int(request.form.get('floor_count', 1))
    plan_type_ov = request.form.get('plan_type', 'auto')
    region       = (request.form.get('region') or 'bangalore').lower()
    spec         = (request.form.get('spec') or 'standard').lower()
    include_gst  = request.form.get('include_gst', 'true') == 'true'

    upload_path = _safe_upload_path(file.filename)
    file.save(upload_path)

    try:
        estimate = _build_dxf_estimate(
            upload_path, file.filename, project_name,
            floor_count=floor_count, plan_type_ov=plan_type_ov,
            region=region, spec=spec, include_gst=include_gst, include_reports=True,
        )
        return render_template('result.html', estimate=estimate, error=None)
    except Exception as e:
        logger.error("Prediction error: %s\n%s", e, traceback.format_exc())
        return render_template('result.html',
                               error=f'Processing error: {str(e)}', estimate=None)


# ── JSON REST API ─────────────────────────────────────────────────────────────

@app.route('/api/v2/predict', methods=['POST'])
def api_predict_v2():
    """
    Full REST API endpoint with region, spec, GST parameters.
    Accepts: multipart/form-data with 'file' + optional params
    Returns: JSON estimate with BOQ, carbon, benchmark, value engineering
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    file = request.files['file']
    if not file.filename.lower().endswith('.dxf'):
        return jsonify({'error': 'DXF file required'}), 400

    region       = (request.form.get('region') or 'bangalore').lower()
    spec         = (request.form.get('spec') or 'standard').lower()
    floor_count  = _safe_int(request.form.get('floor_count', 1))
    plan_type_ov = request.form.get('plan_type', 'auto')
    include_gst  = request.form.get('include_gst', 'true') == 'true'
    project_name = (request.form.get('project_name') or file.filename.rsplit('.', 1)[0]).strip()

    upload_path = _safe_upload_path(file.filename)
    file.save(upload_path)

    try:
        estimate = _build_dxf_estimate(
            upload_path, file.filename, project_name,
            floor_count=floor_count, plan_type_ov=plan_type_ov,
            region=region, spec=spec, include_gst=include_gst, include_reports=False,
        )
        return jsonify({
            'status': 'success',
            'version': '2.0',
            'timestamp': datetime.now().isoformat(),
            'estimate': estimate
        })
    except Exception as e:
        return jsonify({'error': str(e), 'trace': traceback.format_exc()}), 500

# Keep legacy endpoint working
@app.route('/api/predict', methods=['POST'])
def api_predict():
    return api_predict_v2()


# ── Quick Estimate (No DXF required) ─────────────────────────────────────────

@app.route('/api/quick-estimate', methods=['POST'])
def quick_estimate():
    """
    Instant estimate using manual inputs — no DXF required.
    Body: {area_sqft, floors, plan_type, region, spec, include_gst}
    """
    data = request.get_json(silent=True) or {}
    area_sqft   = float(data.get('area_sqft', 1000))
    floors      = int(data.get('floors', 1))
    plan_type   = data.get('plan_type', 'architectural')
    region      = data.get('region', 'bangalore')
    spec        = data.get('spec', 'standard')
    include_gst = bool(data.get('include_gst', True))

    features = {
        'total_builtup_area_sqft': area_sqft * floors,
        'carpet_area_sqft':        area_sqft * floors * 0.70,
        'floor_count':             floors,
        'num_rooms':               max(2, int(area_sqft / 200)),
        'door_count':              max(3, int(area_sqft * floors / 250)),
        'window_count':            max(4, int(area_sqft * floors / 150)),
    }

    try:
        _, _, calc, boq_gen = _get_services()
        estimate = calc.estimate(features, plan_type, region, spec, include_gst)
        estimate['boq_rows'] = boq_gen.generate(estimate)
        return jsonify({'status': 'success', 'estimate': estimate})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/quick-estimate')
def quick_estimate_page():
    return render_template('quick_estimate.html')


# ── Export Endpoints ──────────────────────────────────────────────────────────

@app.route('/api/export/bim360', methods=['POST'])
def export_bim360():
    """Export estimate as IFC-compatible JSON for BIM 360 / Revit."""
    data         = request.get_json(silent=True) or {}
    estimate     = data.get('estimate', {})
    project_name = data.get('project_name', 'Untitled')
    try:
        from integrations.api_export import to_ifc_json
        ifc = to_ifc_json(estimate, project_name)
        return jsonify(ifc)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/procore', methods=['POST'])
def export_procore():
    """Export estimate in Procore Budget API format."""
    data         = request.get_json(silent=True) or {}
    estimate     = data.get('estimate', {})
    project_name = data.get('project_name', 'Untitled')
    try:
        from integrations.api_export import to_procore_json
        return jsonify(to_procore_json(estimate, project_name))
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/revit-csv', methods=['POST'])
def export_revit_csv():
    """Export quantities as Revit-compatible schedule CSV."""
    data     = request.get_json(silent=True) or {}
    estimate = data.get('estimate', {})
    try:
        from integrations.api_export import to_revit_schedule_csv
        csv_str = to_revit_schedule_csv(estimate)
        return Response(csv_str, mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=revit_schedule.csv'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/ms-project', methods=['POST'])
def export_ms_project():
    """Export work phases as MS Project XML."""
    data         = request.get_json(silent=True) or {}
    estimate     = data.get('estimate', {})
    project_name = data.get('project_name', 'Untitled')
    try:
        from integrations.api_export import to_ms_project_xml
        xml_str = to_ms_project_xml(estimate, project_name)
        return Response(xml_str, mimetype='application/xml',
                        headers={'Content-Disposition': 'attachment; filename=project_schedule.xml'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ── Rates Management ──────────────────────────────────────────────────────────

@app.route('/api/rates', methods=['GET'])
def get_rates():
    """Return current material rates."""
    try:
        from app.utils.rate_utils import load_rates
        return jsonify({'status': 'success', 'rates': load_rates()})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/rates', methods=['POST'])
def update_rates():
    """
    Update individual material rates (persisted to data/rates/custom_rates.json).
    Body: {cement: 420, steel: 72, ...}
    """
    data = request.get_json(silent=True) or {}
    try:
        from app.utils.rate_utils import save_custom_rates
        updated = save_custom_rates(data)
        return jsonify({'status': 'success', 'updated': updated})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/rates/reset', methods=['POST'])
def reset_rates_api():
    """Reset custom rate overrides back to defaults."""
    try:
        from app.utils.rate_utils import reset_custom_rates, load_rates
        reset_custom_rates()
        return jsonify({'status': 'success', 'rates': load_rates()})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/rates-manager')
def rates_manager():
    return render_template('rates_manager.html')


# ── Benchmarks ───────────────────────────────────────────────────────────────

@app.route('/api/benchmarks', methods=['GET'])
def get_benchmarks():
    """Return industry benchmark rates by spec/type."""
    from cost_engine.cost_calculator import BENCHMARKS
    from config import REGIONAL_INDEX, SPEC_FACTOR
    return jsonify({
        'benchmarks':     BENCHMARKS,
        'regional_index': REGIONAL_INDEX,
        'spec_factor':    SPEC_FACTOR,
        'note':           'Rates in ₹/sqft BUA, all-in including finishing. Source: CPWD DSR 2023.',
    })


# ── Carbon Calculator (standalone) ───────────────────────────────────────────

@app.route('/api/carbon', methods=['POST'])
def carbon_calculator():
    """
    Standalone carbon footprint calculator.
    Body: {cement_bags, steel_kg, aggregate_m3, sand_m3, bricks, tiles_sqft}
    """
    data = request.get_json(silent=True) or {}
    from config import CARBON_FACTORS as CF
    total = 0.0
    breakdown = {}
    for key, cf_key, unit in [
        ('cement_bags',   'cement_per_bag',    'bags'),
        ('steel_kg',      'steel_per_kg',       'kg'),
        ('aggregate_m3',  'aggregate_per_m3',   'm³'),
        ('sand_m3',       'sand_per_m3',        'm³'),
        ('bricks',        'brick_per_nos',      'nos'),
        ('tiles_sqft',    'tiles_per_sqft',     'sqft'),
    ]:
        qty = float(data.get(key, 0))
        if qty > 0 and cf_key in CF:
            val = round(qty * CF[cf_key], 2)
            breakdown[key] = {'qty': qty, 'unit': unit, 'co2e_kg': val}
            total += val
    return jsonify({
        'total_co2e_kg':   round(total, 2),
        'trees_equivalent': round(total / 21, 1),
        'breakdown':       breakdown,
    })


# ── Value Engineering Advisor ─────────────────────────────────────────────────

@app.route('/api/value-engineering', methods=['POST'])
def value_engineering():
    """
    Standalone value engineering suggestions.
    Body: {area_sqft, spec, material_budget}
    """
    data   = request.get_json(silent=True) or {}
    area   = float(data.get('area_sqft', 1000))
    spec   = data.get('spec', 'standard')
    budget = float(data.get('material_budget', area * 1500))
    tips = [
        {'category': 'Foundation', 'tip': 'Use isolated footing vs raft for stable soil — saves 15–20% on foundation cost', 'savings_inr': round(area * 50)},
        {'category': 'Masonry',    'tip': 'AAC blocks (200mm) vs clay bricks — 40% lighter, better insulation, 8% cost saving', 'savings_inr': round(area * 35)},
        {'category': 'Concrete',   'tip': 'Ready-Mix M25 with fly-ash replacement (25%) reduces cement by 20% and CO₂ by 15%', 'savings_inr': round(area * 25)},
        {'category': 'Steel',      'tip': 'TMT Fe500D optimised design per IS 456 Cl.26.5 — avoid over-specification', 'savings_inr': round(area * 40)},
        {'category': 'Finishes',   'tip': 'Ceramic tiles in secondary spaces vs vitrified everywhere — saves ₹15/sqft', 'savings_inr': round(area * 15 * 0.4)},
        {'category': 'MEP',        'tip': 'CPVC plumbing vs GI pipes — 30% cost saving, no corrosion, 50yr lifespan', 'savings_inr': round(area * 20)},
        {'category': 'Electrical', 'tip': 'LED fixtures throughout reduce power load, lower DB box rating needed', 'savings_inr': round(area * 8)},
        {'category': 'Waterproofing', 'tip': 'Crystalline waterproofing for basement vs conventional — single application, self-healing', 'savings_inr': 0},
    ]
    if spec in ('premium', 'luxury'):
        tips.append({'category': 'Green Building', 'tip': 'IGBC Green Homes certification increases resale by 8–12% and reduces energy bills 30%', 'savings_inr': 0})
    total_savings = sum(t['savings_inr'] for t in tips)
    return jsonify({'tips': tips, 'total_potential_savings_inr': total_savings,
                    'savings_pct_of_budget': round(total_savings / budget * 100, 1) if budget else 0})


# ── Training ──────────────────────────────────────────────────────────────────

@app.route('/train', methods=['POST'])
def train():
    admin_tok = os.environ.get('ADMIN_TOKEN', '').strip()
    if admin_tok:
        provided = request.headers.get('X-Admin-Token', '').strip()
        if provided != admin_tok:
            return jsonify({'status': 'error', 'message': 'Unauthorized: valid X-Admin-Token required'}), 403
    elif os.environ.get('RENDER'):
        return jsonify({'status': 'error', 'message': 'Public /train is disabled on hosted environment without ADMIN_TOKEN'}), 403
    try:
        from ml_pipeline.model_training import train_all_models
        results = train_all_models()
        return jsonify({'status': 'success', 'results': str(results)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# ── File Downloads ────────────────────────────────────────────────────────────

@app.route('/download/<path:filename>')
def download(filename):
    safe_name = os.path.basename(filename)
    fp = os.path.join(REPORTS_DIR, safe_name)
    if not os.path.exists(fp):
        return jsonify({'error': 'File not found'}), 404
    return send_from_directory(REPORTS_DIR, safe_name, as_attachment=True)


# ── Startup ───────────────────────────────────────────────────────────────────


@app.route('/view-dxf', methods=['POST'])
def view_dxf():
    """Upload DXF → show interactive SVG viewer before estimating."""
    if 'file' not in request.files:
        return render_template('result.html', error='No file uploaded', estimate=None)
    file = request.files['file']
    if not file.filename or not file.filename.lower().endswith('.dxf'):
        return render_template('result.html', error='Please upload a DXF file (.dxf)', estimate=None)

    project_name = (request.form.get('project_name') or file.filename.rsplit('.', 1)[0]).strip()
    floor_count  = _safe_int(request.form.get('floor_count', 1))
    plan_type_ov = request.form.get('plan_type', 'auto')
    region       = (request.form.get('region') or 'bangalore').lower()
    spec         = (request.form.get('spec') or 'standard').lower()
    include_gst  = request.form.get('include_gst', 'true') == 'true'

    upload_path = _safe_upload_path(file.filename)
    file.save(upload_path)

    try:
        svg_data = render_dxf_to_svg_data(upload_path)
        if not svg_data:
            # Direct in-process fallback (avoids fragile 307 POST file replays across proxies)
            estimate = _build_dxf_estimate(
                upload_path, file.filename, project_name,
                floor_count=floor_count, plan_type_ov=plan_type_ov,
                region=region, spec=spec, include_gst=include_gst, include_reports=True,
            )
            return render_template('result.html', estimate=estimate, error=None)

        parser, _, _, _ = _get_services()
        features = parser.parse(upload_path)
        area_sqft = features.get('total_builtup_area_sqft', 0)
        src_area  = features.get('_area_source', 'geometry')
        gc.collect()

        return render_template(
            'dxf_viewer.html',
            filename         = file.filename,
            dxf_path         = upload_path,
            project_name     = project_name,
            region           = region,
            spec             = spec,
            floor_count      = floor_count,
            lines_json       = json.dumps(svg_data['lines']),
            polys_json       = json.dumps(svg_data['polys']),
            arcs_json        = json.dumps(svg_data['arcs']),
            scale_m          = svg_data['scale_m'],
            bbox_json        = json.dumps(svg_data['bbox']),
            parser_area_sqft = round(area_sqft, 1),
            area_source      = src_area,
            counts           = svg_data['counts'],
        )
    except Exception as e:
        logger.error("DXF viewer error: %s\n%s", e, traceback.format_exc())
        return render_template('result.html', error=f'Viewer error: {e}', estimate=None)


@app.route('/predict-from-viewer', methods=['POST'])
def predict_from_viewer():
    """Run estimate using area confirmed by user in the DXF viewer."""
    dxf_path      = request.form.get('dxf_path')
    project_name  = (request.form.get('project_name') or 'Untitled').strip()
    region        = (request.form.get('region') or 'bangalore').lower()
    spec          = (request.form.get('spec') or 'standard').lower()
    floor_count   = _safe_int(request.form.get('floor_count', 1))
    confirmed_bua = _safe_float(request.form.get('confirmed_bua', 0))
    confirmed_cp  = _safe_float(request.form.get('confirmed_carpet', confirmed_bua * 0.70))

    if not dxf_path or not os.path.exists(dxf_path):
        return render_template('result.html', error='DXF file session expired — please re-upload your DXF.', estimate=None)

    try:
        estimate = _build_dxf_estimate(
            dxf_path,
            os.path.basename(dxf_path),
            project_name,
            floor_count=floor_count,
            plan_type_ov='auto',
            region=region,
            spec=spec,
            include_gst=True,
            include_reports=True,
            confirmed_bua=confirmed_bua,
            confirmed_cp=confirmed_cp,
        )
        return render_template('result.html', estimate=estimate, error=None)
    except Exception as e:
        logger.error("predict_from_viewer error: %s\n%s", e, traceback.format_exc())
        return render_template('result.html', error=f'Estimation error: {e}', estimate=None)



# ── Modular Blueprints registered above (workspace_bp, engineering_bp, ai_bp, budget_bp) ──


if __name__ == '__main__':
    requested_port = int(os.environ.get('PORT', 5000))
    host           = os.environ.get('HOST', '0.0.0.0')
    debug          = bool(int(os.environ.get('FLASK_DEBUG', '0')))

    def _free(h, p):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((h, p))
            return True
        except OSError:
            return False

    port = next((p for p in [requested_port]+list(range(5001,5011)) if _free('0.0.0.0',p)), None)
    if not port:
        raise RuntimeError('No free port 5000–5010')

    print(f'🚀 BUILDX (ConstructAI Pro ADVANCED) starting on http://localhost:{port} (bound {host}:{port})')
    print(f'   → Open in browser: http://localhost:{port}/  (or /about for Firebase Login)')
    print(f'   → API v2: POST /api/v2/predict')
    print(f'   → Quick:  POST /api/quick-estimate')
    print(f'   → Carbon: POST /api/carbon')
    print(f'   → BIM360: POST /api/export/bim360')
    print(f'   → Procore: POST /api/export/procore')
    app.run(debug=debug, port=port, host=host, use_reloader=False)