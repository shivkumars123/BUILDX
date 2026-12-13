"""blueprints/engineering_bp.py — Drawing DXF, 3D BIM Modeling, STAAD/ETABS FEA & CPM Planning."""
import logging
from datetime import datetime
from flask import Blueprint, Response, jsonify, request
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)
engineering_bp = Blueprint('engineering_bp', __name__)


@engineering_bp.route('/api/drawing/export-dxf', methods=['POST'])
def api_drawing_export_dxf():
    data = request.get_json(silent=True) or {}
    entities = data.get('entities', [])
    unit = str(data.get('unit', 'm') or 'm')
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Drawing')) or 'ConstructAI_Drawing'
    try:
        from civil_suite.dxf_generator import generate_dxf_bytes
        dxf_bytes = generate_dxf_bytes(entities, project_name, unit=unit)
        return Response(
            dxf_bytes,
            mimetype='application/dxf',
            headers={'Content-Disposition': f'attachment; filename={project_name}.dxf'},
        )
    except Exception as e:
        logger.error("DXF export error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/drawing/export-pdf', methods=['POST'])
def api_drawing_export_pdf():
    data = request.get_json(silent=True) or {}
    entities = data.get('entities', [])
    unit = str(data.get('unit', 'm') or 'm')
    paper_size = str(data.get('paper_size', 'A3') or 'A3')
    project_name = secure_filename(data.get('project_name', 'ConstructAI_Drawing')) or 'ConstructAI_Drawing'
    try:
        from civil_suite.dxf_generator import generate_cad_pdf_bytes
        pdf_bytes = generate_cad_pdf_bytes(entities, project_name, unit=unit, paper_size=paper_size)
        disp = 'inline' if request.args.get('inline') == '1' else 'attachment'
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'{disp}; filename={project_name}.pdf'},
        )
    except Exception as e:
        logger.error("CAD PDF export error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/drawing/import-dxf', methods=['POST'])
def api_drawing_import_dxf():
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'error': 'No DXF file uploaded'}), 400
    f = request.files['file']
    if not f.filename or not f.filename.lower().endswith('.dxf'):
        return jsonify({'status': 'error', 'error': 'Please upload a .dxf file'}), 400
    source_unit = str(request.form.get('unit', 'auto') or 'auto')
    try:
        from civil_suite.dxf_generator import parse_dxf_to_cad_entities
        result = parse_dxf_to_cad_entities(f.read(), source_unit=source_unit)
        return jsonify({
            'status': 'success',
            'project_name': secure_filename(f.filename.rsplit('.', 1)[0]) or 'Imported_DXF',
            **result,
        })
    except Exception as e:
        logger.error("DXF import error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 400


@engineering_bp.route('/api/modeling/analyze', methods=['POST'])
def api_modeling_analyze():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.structural_engine import (
            analyze_building_structure,
            compute_bar_bending_schedule,
            detect_bim_clashes,
            generate_bim_elements,
            reconcile_analysis_with_bim,
        )
        result = analyze_building_structure(data)
        bbs = compute_bar_bending_schedule(result)
        bim = generate_bim_elements(result, data)
        reconcile_analysis_with_bim(result, bim)
        clashes = detect_bim_clashes(bim, result)
        return jsonify({
            'status': 'success',
            'analysis': result,
            'bbs': bbs,
            'bim': bim,
            'clashes': clashes,
        })
    except Exception as e:
        logger.error("Structural analysis error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/modeling/sync-cad', methods=['POST'])
def api_modeling_sync_cad():
    data = request.get_json(silent=True) or {}
    entities = data.get('entities', [])
    try:
        from civil_suite.structural_engine import infer_bim_params_from_cad
        inferred = infer_bim_params_from_cad(entities)
        return jsonify({'status': 'success', 'inferred': inferred})
    except Exception as e:
        return jsonify({'status': 'error', 'error': str(e)}), 400


@engineering_bp.route('/api/modeling/export-ifc', methods=['POST'])
def api_modeling_export_ifc():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.structural_engine import (
            analyze_building_structure,
            compute_bar_bending_schedule,
            detect_bim_clashes,
            generate_bim_elements,
        )
        analysis = analyze_building_structure(data)
        bbs = compute_bar_bending_schedule(analysis)
        bim = generate_bim_elements(analysis, data)
        clashes = detect_bim_clashes(bim, analysis)
        inp = analysis['inputs']
        des = analysis['design']
        ifc = {
            'schema': 'IFC4_ADD2',
            'generator': 'ConstructAI Pro Open Civil Suite',
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'IfcProject': {
                'Name': data.get('project_name', 'Structural_BIM_Model'),
                'Building': {
                    'Length_m': inp['length_m'],
                    'Width_m': inp['width_m'],
                    'Storeys': inp['floors'],
                    'StoreyHeight_m': inp['floor_height_m'],
                    'GridBays': f"{inp['nx']} x {inp['ny']}",
                },
            },
            'IfcGrid': bim['grid_axes'],
            'IfcBuildingStorey': bim['levels'],
            'IfcElementsCount': bim['element_counts'],
            'IfcElements': bim['elements'],
            'StructuralDesign': des,
            'BarBendingSchedule': bbs,
            'ClashCoordination': clashes,
            'MaterialTakeoff': analysis['takeoff'],
        }
        return jsonify(ifc)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/modeling/export-ifc-step', methods=['POST'])
def api_modeling_export_ifc_step():
    data = request.get_json(silent=True) or {}
    project_name = secure_filename(data.get('project_name', 'ConstructAI_BIM')) or 'ConstructAI_BIM'
    try:
        from civil_suite.ifc_engine import export_ifc_step
        elements = data.get('elements')
        grade = str(data.get('concrete_grade', 'M25') or 'M25')
        if not isinstance(elements, list) or not elements:
            from civil_suite.structural_engine import analyze_building_structure, generate_bim_elements
            analysis = analyze_building_structure(data)
            bim = generate_bim_elements(analysis, data)
            elements = bim['elements']
            grade = analysis['inputs'].get('concrete_grade', 'M25')
        step_str = export_ifc_step(elements, project_name=project_name, concrete_grade=grade)
        return Response(
            step_str.encode('utf-8'),
            mimetype='application/x-step',
            headers={'Content-Disposition': f'attachment; filename={project_name}.ifc'},
        )
    except Exception as e:
        logger.error("IFC STEP export error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 500


@engineering_bp.route('/api/modeling/import-ifc', methods=['POST'])
def api_modeling_import_ifc():
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'error': 'No .ifc or .json BIM file uploaded'}), 400
    f = request.files['file']
    fname = secure_filename(f.filename or 'model.ifc') or 'model.ifc'
    if not fname.lower().endswith(('.ifc', '.json')):
        return jsonify({'status': 'error', 'error': 'Please upload a .ifc (STEP) or IFC4 .json file'}), 400
    try:
        from civil_suite.ifc_engine import parse_ifc_file
        parsed = parse_ifc_file(f.read(), filename=fname)
        return jsonify({'status': 'success', 'model': parsed})
    except Exception as e:
        logger.error("IFC import error: %s", e)
        return jsonify({'status': 'error', 'error': str(e)}), 400


@engineering_bp.route('/api/modeling/rev-diff', methods=['POST'])
def api_modeling_rev_diff():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.ifc_engine import compute_bim_revision_diff
        diff = compute_bim_revision_diff(data.get('rev_a', []), data.get('rev_b', []))
        return jsonify({'status': 'success', 'diff': diff})
    except Exception as e:
        return jsonify({'status': 'error', 'error': str(e)}), 400


@engineering_bp.route('/api/modeling/ledger-5d', methods=['POST'])
def api_modeling_ledger_5d():
    data = request.get_json(silent=True) or {}
    try:
        from app.utils.rate_utils import load_rates
        from civil_suite.ifc_engine import compute_bim_5d_ledger
        rates = load_rates()
        ledger = compute_bim_5d_ledger(data.get('elements', []), rates=rates)
        return jsonify({'status': 'success', 'ledger': ledger})
    except Exception as e:
        return jsonify({'status': 'error', 'error': str(e)}), 400


def _cpm_kwargs(data: dict) -> dict:
    def _opt_int(k):
        v = data.get(k)
        return None if (v is None or v == '') else int(v)
    return {
        'status_day': _opt_int('status_day'),
        'baseline_map': data.get('baseline') if isinstance(data.get('baseline'), dict) else None,
        'max_workers': int(data.get('max_workers', 0) or 0),
        'level_resources': bool(data.get('level_resources', False)),
        'work_days_per_week': int(data.get('work_days_per_week', 6) or 6),
        'pert_target_days': _opt_int('pert_target_days'),
    }


@engineering_bp.route('/api/planning/cpm', methods=['POST'])
def api_planning_cpm():
    data = request.get_json(silent=True) or {}
    tasks = data.get('tasks', [])
    start_date = data.get('start_date')
    try:
        from civil_suite.cpm_scheduler import compute_cpm
        result = compute_cpm(tasks, start_date, **_cpm_kwargs(data))
        return jsonify({'status': 'success', 'schedule': result})
    except Exception as e:
        logger.error("CPM schedule error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/planning/export-xml', methods=['POST'])
def api_planning_export_xml():
    data = request.get_json(silent=True) or {}
    tasks = data.get('tasks', [])
    start_date = data.get('start_date')
    project_name = data.get('project_name', 'ConstructAI Project')
    safe_name = secure_filename(project_name) or 'ConstructAI_Schedule'
    try:
        from civil_suite.cpm_scheduler import compute_cpm, export_ms_project_xml
        cpm = compute_cpm(tasks, start_date, **_cpm_kwargs(data))
        xml = export_ms_project_xml(cpm, project_name)
        return Response(
            xml,
            mimetype='application/xml',
            headers={'Content-Disposition': f'attachment; filename={safe_name}_schedule.xml'},
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/planning/export-pdf', methods=['POST'])
def api_planning_export_pdf():
    data = request.get_json(silent=True) or {}
    tasks = data.get('tasks', [])
    start_date = data.get('start_date')
    project_name = data.get('project_name', 'ConstructAI Project')
    safe_name = secure_filename(project_name) or 'ConstructAI_Schedule'
    try:
        from civil_suite.cpm_scheduler import compute_cpm, generate_schedule_pdf_bytes
        cpm = compute_cpm(tasks, start_date, **_cpm_kwargs(data))
        pdf_bytes = generate_schedule_pdf_bytes(cpm, project_name)
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'attachment; filename={safe_name}_schedule.pdf'},
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/structural/frame-fea', methods=['POST'])
def api_structural_frame_fea():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.fea_solver import solve_frame_fea
        result = solve_frame_fea(data)
        return jsonify({'status': 'success', 'fea': result})
    except Exception as e:
        logger.error("Frame FEA error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/structural/etabs-seismic', methods=['POST'])
def api_structural_etabs_seismic():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.fea_solver import analyze_etabs_building
        result = analyze_etabs_building(data)
        return jsonify({'status': 'success', 'etabs': result})
    except Exception as e:
        logger.error("ETABS seismic error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/structural/steel-sections', methods=['GET'])
def api_structural_steel_sections():
    from civil_suite.fea_solver import IS_STEEL_PROFILES
    return jsonify({'status': 'success', 'profiles': IS_STEEL_PROFILES})


@engineering_bp.route('/api/structural/frame-3d', methods=['POST'])
def api_structural_frame_3d():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.fea_solver import solve_3d_frame_fea
        result = solve_3d_frame_fea(data)
        return jsonify({'status': 'success', 'fea3d': result})
    except Exception as e:
        logger.error("3D Frame FEA error: %s", e)
        return jsonify({'error': str(e)}), 500


@engineering_bp.route('/api/structural/export-pdf', methods=['POST'])
def api_structural_export_pdf():
    data = request.get_json(silent=True) or {}
    try:
        from civil_suite.fea_solver import generate_fea_pdf_report
        pdf_bytes = generate_fea_pdf_report(data)
        safe_title = secure_filename(data.get('title', 'ConstructAI_Structural_Report')) or 'ConstructAI_Structural_Report'
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={'Content-Disposition': f'attachment; filename={safe_title}.pdf'},
        )
    except Exception as e:
        logger.error("PDF export error: %s", e)
        return jsonify({'error': str(e)}), 500
