"""blueprints/specialized_bp.py — Geotech, Hydraulics, Highway, Physics & Indian Ecosystem APIs."""
import logging
from flask import Blueprint, Response, jsonify, request
from werkzeug.utils import secure_filename

from civil_suite.indian_standards import (
    CPWD_DSR_ITEMS,
    INDIAN_CODES_CATALOG,
    MORTH_SPECS,
    STATE_SOR_INDICES,
    compute_dsr_rate_comparison,
    compute_tender_gst_rera,
    generate_dsr_excel_bytes,
)
from civil_suite.specialized_engine import (
    compute_bearing_capacity_is6403,
    compute_building_physics,
    compute_highway,
    compute_hydraulics,
    compute_retaining_wall,
    generate_specialized_pdf_bytes,
)

logger = logging.getLogger(__name__)
specialized_bp = Blueprint('specialized_bp', __name__)


# ── Department I: Specialized Engineering ────────────────────────────────────

@specialized_bp.route('/api/specialized/geotech', methods=['POST'])
def api_specialized_geotech():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'geotech': compute_bearing_capacity_is6403(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/specialized/retaining-wall', methods=['POST'])
def api_specialized_retaining_wall():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'retaining_wall': compute_retaining_wall(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/specialized/hydraulics', methods=['POST'])
def api_specialized_hydraulics():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'hydraulics': compute_hydraulics(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/specialized/highway', methods=['POST'])
def api_specialized_highway():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'highway': compute_highway(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/specialized/physics', methods=['POST'])
def api_specialized_physics():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'physics': compute_building_physics(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/specialized/export-pdf', methods=['POST'])
def api_specialized_export_pdf():
    data = request.get_json(silent=True) or {}
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Specialized')) or 'ConstructAI_Specialized'
    try:
        pdf_bytes = generate_specialized_pdf_bytes(data, project_name=data.get('project_name', 'ConstructAI Specialized Engineering'))
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'attachment; filename={project_name}_Calculations.pdf'},
        )
    except Exception as exc:
        logger.error("Specialized PDF error: %s", exc)
        return jsonify({'status': 'error', 'error': str(exc)}), 500


# ── Department J: Indian Construction Ecosystem ──────────────────────────────

@specialized_bp.route('/api/indian/catalog', methods=['GET'])
def api_indian_catalog():
    return jsonify({
        'status': 'success',
        'codes': INDIAN_CODES_CATALOG,
        'morth_specs': MORTH_SPECS,
        'states': STATE_SOR_INDICES,
        'dsr_items': CPWD_DSR_ITEMS,
    })


@specialized_bp.route('/api/indian/dsr-compare', methods=['POST'])
def api_indian_dsr_compare():
    data = request.get_json(silent=True) or {}
    try:
        res = compute_dsr_rate_comparison(
            state_code=str(data.get('state_code', 'karnataka_pwd')),
            custom_items=data.get('items'),
            cost_index_pct=float(data.get('cost_index_pct', 0.0) or 0.0),
        )
        return jsonify({'status': 'success', 'comparison': res})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@specialized_bp.route('/api/indian/dsr-excel', methods=['POST'])
def api_indian_dsr_excel():
    data = request.get_json(silent=True) or {}
    try:
        comp = compute_dsr_rate_comparison(
            state_code=str(data.get('state_code', 'karnataka_pwd')),
            custom_items=data.get('items'),
            cost_index_pct=float(data.get('cost_index_pct', 0.0) or 0.0),
        )
        xlsx = generate_dsr_excel_bytes(comp)
        return Response(
            xlsx,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f"attachment; filename=DSR_SOR_{comp['state_code']}.xlsx"},
        )
    except Exception as exc:
        logger.error("DSR Excel error: %s", exc)
        return jsonify({'status': 'error', 'error': str(exc)}), 500


@specialized_bp.route('/api/indian/tender-gst-rera', methods=['POST'])
def api_indian_tender_gst_rera():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'status': 'success', 'evaluation': compute_tender_gst_rera(data)})
    except Exception as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400
