"""blueprints/workspace_bp.py — Main Suite shell, Auth, Health & Project Persistence."""
from datetime import datetime
from flask import Blueprint, jsonify, render_template, request, session
from config import FIREBASE_WEB_CONFIG
from civil_suite.database import (
    authenticate_user,
    create_user,
    delete_project,
    get_project,
    get_user_by_id,
    list_projects,
    save_project,
)
from civil_suite.security import get_owner_key, rate_limiter

SERVER_BUILD = '20261210_v3.1'

workspace_bp = Blueprint('workspace_bp', __name__)


def _render_suite(initial_tab: str = 'estimation'):
    user = get_user_by_id(session.get('user_id'))
    return render_template(
        'index.html',
        server_build=SERVER_BUILD,
        current_user=user,
        initial_tab=initial_tab,
        firebase_config=FIREBASE_WEB_CONFIG,
    )


@workspace_bp.route('/')
def index():
    tab = (request.args.get('tab') or 'estimation').strip().lower()
    return _render_suite(initial_tab=tab)


@workspace_bp.route('/about')
@workspace_bp.route('/feedback')
def about_feedback_page():
    return _render_suite(initial_tab='about')


@workspace_bp.route('/api/firebase/config', methods=['GET'])
def api_firebase_config():
    return jsonify({'status': 'success', 'firebaseConfig': FIREBASE_WEB_CONFIG})


@workspace_bp.route('/health')
def health():
    return jsonify({
        'status': 'ok',
        'time': datetime.now().isoformat(),
        'version': 'BUILDX 3.1 Open Civil Engineering Suite',
        'build': SERVER_BUILD,
    })


# ── Free User Authentication ─────────────────────────────────────────────────

@workspace_bp.route('/api/auth/me', methods=['GET'])
def api_auth_me():
    user = get_user_by_id(session.get('user_id'))
    return jsonify({'status': 'success', 'user': user})


@workspace_bp.route('/api/auth/register', methods=['POST'])
def api_auth_register():
    ip = request.remote_addr or 'local'
    if not rate_limiter.allow(f'auth:{ip}', max_calls=15, window_sec=60):
        return jsonify({'status': 'error', 'error': 'Too many attempts. Wait a minute.'}), 429
    data = request.get_json(silent=True) or {}
    try:
        user = create_user(
            email=data.get('email', ''),
            name=data.get('name', ''),
            password=data.get('password', ''),
            role=data.get('role', 'engineer'),
        )
        session['user_id'] = user['id']
        return jsonify({'status': 'success', 'user': user}), 201
    except ValueError as exc:
        return jsonify({'status': 'error', 'error': str(exc)}), 400


@workspace_bp.route('/api/auth/login', methods=['POST'])
def api_auth_login():
    ip = request.remote_addr or 'local'
    if not rate_limiter.allow(f'auth:{ip}', max_calls=20, window_sec=60):
        return jsonify({'status': 'error', 'error': 'Too many login attempts. Wait a minute.'}), 429
    data = request.get_json(silent=True) or {}
    user = authenticate_user(data.get('email', ''), data.get('password', ''))
    if not user:
        return jsonify({'status': 'error', 'error': 'Invalid email or password.'}), 401
    session['user_id'] = user['id']
    return jsonify({'status': 'success', 'user': user})


@workspace_bp.route('/api/auth/logout', methods=['POST'])
def api_auth_logout():
    session.pop('user_id', None)
    return jsonify({'status': 'success'})


# ── Unified Project Save & Restore ───────────────────────────────────────────

@workspace_bp.route('/api/projects', methods=['GET'])
def api_projects_list():
    owner = get_owner_key(session)
    return jsonify({'status': 'success', 'projects': list_projects(owner)})


@workspace_bp.route('/api/projects', methods=['POST'])
def api_projects_save():
    data = request.get_json(silent=True) or {}
    owner = get_owner_key(session)
    proj = save_project(owner, data)
    return jsonify({'status': 'success', 'project': proj})


@workspace_bp.route('/api/projects/<int:project_id>', methods=['GET'])
def api_projects_get(project_id):
    owner = get_owner_key(session)
    proj = get_project(owner, project_id)
    if not proj:
        return jsonify({'status': 'error', 'error': 'Project not found'}), 404
    return jsonify({'status': 'success', 'project': proj})


@workspace_bp.route('/api/projects/<int:project_id>', methods=['DELETE'])
def api_projects_delete(project_id):
    owner = get_owner_key(session)
    ok = delete_project(owner, project_id)
    if not ok:
        return jsonify({'status': 'error', 'error': 'Project not found'}), 404
    return jsonify({'status': 'success'})
