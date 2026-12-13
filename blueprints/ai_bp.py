"""blueprints/ai_bp.py — Rate-limited 5-key Gemini AI Assistant routes."""
import json
import logging
from flask import Blueprint, jsonify, request
from civil_suite.security import rate_limiter

logger = logging.getLogger(__name__)
ai_bp = Blueprint('ai_bp', __name__)


def _check_ai_rate():
    ip = request.remote_addr or 'local'
    return rate_limiter.allow(f'ai:{ip}', max_calls=30, window_sec=60)


@ai_bp.route('/api/ai/status', methods=['GET'])
def api_ai_status():
    try:
        from civil_suite.ai_engine import get_ai_status
        return jsonify({'status': 'success', 'ai': get_ai_status()})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/api/ai/ask', methods=['POST'])
def api_ai_ask():
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    try:
        from civil_suite.ai_engine import ask_engineering_ai

        image_bytes = None
        image_mime = None
        if request.content_type and 'multipart/form-data' in request.content_type:
            prompt = request.form.get('prompt', '').strip()
            history_raw = request.form.get('history', '[]')
            ctx_raw = request.form.get('context', '')
            history = json.loads(history_raw) if history_raw else []
            context = json.loads(ctx_raw) if ctx_raw else None
            img = request.files.get('image')
            if img and img.filename:
                image_bytes = img.read()
                image_mime = img.mimetype or 'image/png'
        else:
            data = request.get_json(silent=True) or {}
            prompt = str(data.get('prompt', '')).strip()
            history = data.get('history', [])
            context = data.get('context')

        if not prompt and not image_bytes:
            return jsonify({'error': 'Prompt or image is required.'}), 400
        if not prompt and image_bytes:
            prompt = (
                "Inspect this civil engineering drawing or site photograph. "
                "Identify visible elements, dimensions/layout notes, potential IS-456/NBC/safety issues, "
                "and draft key quantities/checklist items. Clearly state assumptions."
            )

        result = ask_engineering_ai(
            prompt=prompt,
            history=history,
            context=context,
            image_bytes=image_bytes,
            image_mime=image_mime,
        )
        return jsonify({'status': 'success', **result})
    except Exception as e:
        logger.error("AI ask error: %s", e)
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/api/ai/analyze-context', methods=['POST'])
def api_ai_analyze_context():
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    data = request.get_json(silent=True) or {}
    module = data.get('module', 'estimation')
    ctx_data = data.get('data', {})
    question = data.get('question', '')
    try:
        from civil_suite.ai_engine import analyze_module_context
        result = analyze_module_context(module, ctx_data, question)
        return jsonify({'status': 'success', **result})
    except Exception as e:
        logger.error("AI context analysis error: %s", e)
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/api/ai/generate-cad', methods=['POST'])
def api_ai_generate_cad():
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    data = request.get_json(silent=True) or {}
    description = str(data.get('description', '')).strip()
    if not description:
        return jsonify({'error': 'Floor plan description is required.'}), 400
    existing_entities = data.get('existing_entities')
    mode = str(data.get('mode', 'auto')).strip().lower()
    project_name = data.get('project_name')
    try:
        from civil_suite.ai_engine import generate_cad_plan_json
        result = generate_cad_plan_json(
            description,
            existing_entities=existing_entities if isinstance(existing_entities, list) else None,
            mode=mode,
            project_name=str(project_name)[:60] if project_name else None,
        )
        return jsonify({'status': 'success', **result})
    except Exception as e:
        logger.error("AI CAD gen error: %s", e)
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/api/ai/bim-spec-form', methods=['POST'])
def api_ai_bim_spec_form():
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    data = request.get_json(silent=True) or {}
    description = str(data.get('description', '')).strip()
    has_2d = bool(data.get('has_2d', False))
    current_params = data.get('current_params') or {}
    cad_summary = data.get('cad_summary') if isinstance(data.get('cad_summary'), dict) else None
    try:
        from civil_suite.ai_engine import suggest_bim_spec_form
        result = suggest_bim_spec_form(description, has_2d=has_2d, current_params=current_params, cad_summary=cad_summary)
        return jsonify({'status': 'success', **result})
    except Exception as e:
        logger.error("AI BIM spec form error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 500


@ai_bp.route('/api/ai/bim-build', methods=['POST'])
def api_ai_bim_build():
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    data = request.get_json(silent=True) or {}
    prompt_text = str(data.get('prompt', '')).strip()
    try:
        from civil_suite.structural_engine import (
            analyze_building_structure,
            compute_bar_bending_schedule,
            detect_bim_clashes,
            generate_bim_elements,
            reconcile_analysis_with_bim,
        )
        from civil_suite.ai_engine import apply_bim_prompt_edits

        analysis = analyze_building_structure(data)
        bbs = compute_bar_bending_schedule(analysis)
        bim = generate_bim_elements(analysis, data)
        reconcile_analysis_with_bim(analysis, bim)
        ai_meta = {}
        if prompt_text:
            ai_edit = apply_bim_prompt_edits(prompt_text, bim['elements'], analysis['inputs'])
            bim['elements'] = ai_edit['elements']
            bim['element_counts']['total'] = len(bim['elements'])
            ai_meta = {
                'ai_summary': ai_edit['summary'],
                'ops_applied': ai_edit['ops_applied'],
                'key_slot': ai_edit.get('key_slot'),
                'pool_size': ai_edit.get('pool_size'),
                'model': ai_edit.get('model'),
            }
        clashes = detect_bim_clashes(bim, analysis)
        return jsonify({
            'status': 'success',
            'analysis': analysis,
            'bbs': bbs,
            'bim': bim,
            'clashes': clashes,
            **ai_meta,
        })
    except Exception as e:
        logger.error("AI BIM build error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 500


@ai_bp.route('/api/ai/site-draft', methods=['POST'])
def api_ai_site_draft():
    """Phase 6 grounded engineering draft generator (DPR / RFI / NCR / HIRA / CPM recovery)."""
    if not _check_ai_rate():
        return jsonify({'status': 'error', 'error': 'Rate limit exceeded (30 requests/min). Please wait.'}), 429
    data = request.get_json(silent=True) or {}
    draft_type = str(data.get('draft_type', 'dpr')).strip().lower()
    if draft_type not in ('dpr', 'rfi', 'ncr', 'hira', 'recovery'):
        return jsonify({'status': 'error', 'error': f'Unsupported draft_type: {draft_type}'}), 400
    notes = str(data.get('notes', '')).strip()
    ctx = data.get('context') if isinstance(data.get('context'), dict) else {}
    try:
        from civil_suite.ai_engine import generate_site_draft
        result = generate_site_draft(draft_type, ctx, notes=notes)
        return jsonify({'status': 'success', 'draft_type': draft_type, **result})
    except Exception as e:
        logger.error("AI site draft error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 500
