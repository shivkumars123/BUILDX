"""blueprints/site_bp.py — Construction Site Management & Surveying / Geomatics APIs."""
import logging
import os
import uuid
from datetime import datetime
from flask import Blueprint, Response, jsonify, request, send_from_directory, session
from werkzeug.utils import secure_filename

from config import DATA_DIR
from civil_suite.database import (
    delete_site_record,
    list_site_records,
    save_site_record,
    update_site_record,
)
from civil_suite.security import get_owner_key
from civil_suite.site_ops import (
    QA_CHECKLIST_TEMPLATES,
    evaluate_concrete_pour,
    evaluate_dpr,
    evaluate_hira,
    generate_site_ops_pdf_bytes,
    get_default_site_samples,
)
from civil_suite.surveying_engine import (
    compute_cogo_inverse,
    compute_contours_and_earthwork,
    compute_levelling,
    compute_polar_radiation,
    compute_polygon_area,
    compute_traverse,
    generate_survey_dxf_bytes,
    generate_survey_pdf_bytes,
    parse_survey_file,
)

logger = logging.getLogger(__name__)
site_bp = Blueprint('site_bp', __name__)

SITE_PHOTOS_DIR = os.path.join(DATA_DIR, 'site_photos')
ALLOWED_IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB per photo


# ── Site Management CRUD, Engineering Checks, Photos & PDF ───────────────────

@site_bp.route('/api/site/checklists', methods=['GET'])
def api_site_checklists():
    return jsonify({'status': 'success', 'templates': QA_CHECKLIST_TEMPLATES})


@site_bp.route('/api/site/records', methods=['GET'])
def api_site_records_list():
    owner = get_owner_key(session)
    category = request.args.get('category') or None
    proj_raw = request.args.get('project_id')
    project_id = int(proj_raw) if proj_raw and proj_raw.isdigit() else None
    records = list_site_records(owner, category=category, project_id=project_id)
    return jsonify({'status': 'success', 'records': records})


@site_bp.route('/api/site/records', methods=['POST'])
def api_site_records_create():
    owner = get_owner_key(session)
    data = request.get_json(silent=True) or {}
    cat = str(data.get('category', 'dpr')).lower().strip()
    payload = dict(data.get('payload') or {})

    # Enrich engineering evaluation on server before persisting
    if cat == 'dpr':
        eval_res = evaluate_dpr(payload)
        payload.update(eval_res)
    elif cat == 'pour':
        eval_res = evaluate_concrete_pour(payload)
        payload.update(eval_res)
        if not data.get('status'):
            data['status'] = eval_res['verdict']
    elif cat == 'hira':
        eval_res = evaluate_hira(payload)
        payload.update(eval_res)
        if not data.get('status'):
            data['status'] = 'PTW Required' if eval_res['permit_to_work_required'] else 'Controlled'

    data['payload'] = payload
    try:
        rec = save_site_record(owner, data)
        return jsonify({'status': 'success', 'record': rec}), 201
    except ValueError as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/site/records/<int:record_id>', methods=['PATCH'])
def api_site_records_patch(record_id):
    owner = get_owner_key(session)
    patch = request.get_json(silent=True) or {}
    rec = update_site_record(owner, record_id, patch)
    if not rec:
        return jsonify({'status': 'error', 'error': 'Site record not found'}), 404
    return jsonify({'status': 'success', 'record': rec})


@site_bp.route('/api/site/records/<int:record_id>', methods=['DELETE'])
def api_site_records_delete(record_id):
    owner = get_owner_key(session)
    ok = delete_site_record(owner, record_id)
    if not ok:
        return jsonify({'status': 'error', 'error': 'Site record not found'}), 404
    return jsonify({'status': 'success'})


@site_bp.route('/api/site/seed-samples', methods=['POST'])
def api_site_seed_samples():
    owner = get_owner_key(session)
    data = request.get_json(silent=True) or {}
    proj_id = data.get('project_id')
    created = []
    for item in get_default_site_samples():
        item_copy = dict(item)
        if proj_id:
            item_copy['project_id'] = proj_id
        created.append(save_site_record(owner, item_copy))
    return jsonify({'status': 'success', 'created': created})


@site_bp.route('/api/site/evaluate-pour', methods=['POST'])
def api_site_evaluate_pour():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'evaluation': evaluate_concrete_pour(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/site/evaluate-hira', methods=['POST'])
def api_site_evaluate_hira():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'evaluation': evaluate_hira(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/site/upload-photo', methods=['POST'])
def api_site_upload_photo():
    if 'photo' not in request.files:
        return jsonify({'status': 'error', 'error': 'No photo uploaded'}), 400
    f = request.files['photo']
    raw_name = secure_filename(f.filename or 'site.jpg') or 'site.jpg'
    ext = os.path.splitext(raw_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXT:
        return jsonify({'status': 'error', 'error': 'Supported photo formats: .jpg, .jpeg, .png, .webp'}), 400
    raw_bytes = f.read(MAX_PHOTO_BYTES + 1)
    if len(raw_bytes) > MAX_PHOTO_BYTES:
        return jsonify({'status': 'error', 'error': 'Photo exceeds 5 MB limit'}), 400
    os.makedirs(SITE_PHOTOS_DIR, exist_ok=True)
    saved_name = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}_{raw_name}"
    out_path = os.path.join(SITE_PHOTOS_DIR, saved_name)
    with open(out_path, 'wb') as out_f:
        out_f.write(raw_bytes)
    return jsonify({
        'status': 'success',
        'filename': saved_name,
        'url': f'/api/site/photo/{saved_name}',
    })


@site_bp.route('/api/site/photo/<path:filename>', methods=['GET'])
def api_site_photo_get(filename):
    safe = secure_filename(filename)
    if not safe or not os.path.exists(os.path.join(SITE_PHOTOS_DIR, safe)):
        return jsonify({'status': 'error', 'error': 'Photo not found'}), 404
    return send_from_directory(SITE_PHOTOS_DIR, safe)


@site_bp.route('/api/site/export-pdf', methods=['POST'])
def api_site_export_pdf():
    owner = get_owner_key(session)
    data = request.get_json(silent=True) or {}
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Site')) or 'ConstructAI_Site'
    records = data.get('records')
    if not isinstance(records, list):
        records = list_site_records(owner)
    try:
        pdf_bytes = generate_site_ops_pdf_bytes(records, project_name=data.get('project_name', 'ConstructAI Site Project'))
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'attachment; filename={project_name}_SiteReport.pdf'},
        )
    except Exception as exc:
        logger.error("Site Ops PDF error: %s", exc)
        return jsonify({'status': 'error', 'error': str(exc)}), 500


# ── Surveying & Geomatics APIs ───────────────────────────────────────────────

@site_bp.route('/api/survey/cogo', methods=['POST'])
def api_survey_cogo():
    data = request.get_json(silent=True) or {}
    mode = str(data.get('mode', 'inverse')).lower()
    try:
        if mode == 'polar':
            res = compute_polar_radiation(
                station_e=float(data.get('station_e', 1000.0)),
                station_n=float(data.get('station_n', 1000.0)),
                station_rl=float(data.get('station_rl', 100.0)),
                slope_dist=float(data.get('slope_dist', 50.0)),
                bearing_deg=data.get('bearing', 45.0),
                vert_angle_deg=data.get('vert_angle', 0.0),
                angle_type=str(data.get('angle_type', 'vertical')),
                hi=float(data.get('hi', 1.5)),
                ht=float(data.get('ht', 1.5)),
                curvature_refraction=bool(data.get('curvature_refraction', False)),
            )
            return jsonify({'status': 'success', 'cogo': res})
        if mode == 'area':
            res = compute_polygon_area(data.get('points', []))
            return jsonify({'status': 'success', 'cogo': res})
        res = compute_cogo_inverse(
            e1=float(data.get('e1', 1000.0)),
            n1=float(data.get('n1', 1000.0)),
            e2=float(data.get('e2', 1050.0)),
            n2=float(data.get('n2', 1030.0)),
            rl1=float(data.get('rl1', 100.0)),
            rl2=float(data.get('rl2', 101.2)),
        )
        return jsonify({'status': 'success', 'cogo': res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/survey/traverse', methods=['POST'])
def api_survey_traverse():
    data = request.get_json(silent=True) or {}
    try:
        close_e = data.get('close_e')
        close_n = data.get('close_n')
        res = compute_traverse(
            legs=data.get('legs', []),
            start_e=float(data.get('start_e', 1000.0)),
            start_n=float(data.get('start_n', 1000.0)),
            method=str(data.get('method', 'bowditch')),
            angle_mode=str(data.get('angle_mode', 'bearings')),
            opening_bearing=data.get('opening_bearing', 0.0),
            closed_loop=bool(data.get('closed_loop', True)),
            close_e=float(close_e) if close_e not in (None, '') else None,
            close_n=float(close_n) if close_n not in (None, '') else None,
        )
        return jsonify({'status': 'success', 'traverse': res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/survey/levelling', methods=['POST'])
def api_survey_levelling():
    data = request.get_json(silent=True) or {}
    try:
        cbm = data.get('closing_bm')
        res = compute_levelling(
            rows=data.get('rows', []),
            benchmark_rl=float(data.get('benchmark_rl', 100.0)),
            method=str(data.get('method', 'hi')),
            closing_bm=float(cbm) if cbm not in (None, '') else None,
            route_km=float(data.get('route_km', 1.0) or 1.0),
        )
        return jsonify({'status': 'success', 'levelling': res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/survey/contours-earthwork', methods=['POST'])
def api_survey_contours_earthwork():
    data = request.get_json(silent=True) or {}
    try:
        drl = data.get('design_rl')
        res = compute_contours_and_earthwork(
            points=data.get('points', []),
            contour_interval=float(data.get('contour_interval', 0.5) or 0.5),
            design_rl=float(drl) if drl not in (None, '') else None,
            slope_x=float(data.get('slope_x', 0.0) or 0.0),
            slope_y=float(data.get('slope_y', 0.0) or 0.0),
            grid_n=int(data.get('grid_n', 24) or 24),
            swell_factor=float(data.get('swell_factor', 1.15) or 1.15),
            shrinkage_factor=float(data.get('shrinkage_factor', 0.90) or 0.90),
        )
        return jsonify({'status': 'success', 'surface': res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/survey/import', methods=['POST'])
def api_survey_import():
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'error': 'No survey file uploaded'}), 400
    f = request.files['file']
    fname = secure_filename(f.filename or 'survey.csv') or 'survey.csv'
    ext = os.path.splitext(fname)[1].lower()
    if ext not in {'.csv', '.txt', '.sdr', '.gsi', '.xyz', '.pts'}:
        return jsonify({'status': 'error', 'error': 'Allowed survey formats: .csv, .txt, .sdr, .gsi, .xyz, .pts'}), 400
    try:
        res = parse_survey_file(f.read(), fname)
        if res['count'] == 0:
            return jsonify({'status': 'error', 'error': 'No valid coordinate points detected in file.'}), 400
        return jsonify({'status': 'success', **res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@site_bp.route('/api/survey/export-dxf', methods=['POST'])
def api_survey_export_dxf():
    data = request.get_json(silent=True) or {}
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Survey')) or 'ConstructAI_Survey'
    try:
        dxf_bytes = generate_survey_dxf_bytes(data, project_name=project_name)
        return Response(
            dxf_bytes,
            mimetype='application/dxf',
            headers={'Content-Disposition': f'attachment; filename={project_name}_Survey.dxf'},
        )
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 500


@site_bp.route('/api/survey/export-pdf', methods=['POST'])
def api_survey_export_pdf():
    data = request.get_json(silent=True) or {}
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Survey')) or 'ConstructAI_Survey'
    try:
        pdf_bytes = generate_survey_pdf_bytes(data, project_name=data.get('project_name', 'ConstructAI_Survey'))
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'attachment; filename={project_name}_SurveyReport.pdf'},
        )
    except Exception as exc:
        logger.error("Survey PDF error: %s", exc)
        return jsonify({'status': 'error', 'error': str(exc)}), 500
