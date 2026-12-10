"""
civil_suite/database.py
Zero-dependency SQLite persistence (WAL-enabled) for ConstructAI Pro:
  - Free user accounts (scrypt/pbkdf2 salted password hashing via Werkzeug)
  - Project-based workspace snapshots across Estimation, Drawing, Modeling, Structural, Planning
  - Strict owner_key isolation (signed-in user:<id> or guest:<session_id>)
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from werkzeug.security import check_password_hash, generate_password_hash
from config import DATA_DIR

DEFAULT_DB_PATH = os.path.join(DATA_DIR, 'constructai.db')


def _db_path() -> str:
    return os.environ.get('CONSTRUCTAI_DB_PATH') or DEFAULT_DB_PATH


@contextmanager
def get_conn():
    path = _db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA journal_mode=WAL;')
        conn.execute('PRAGMA foreign_keys=ON;')
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn, table: str, column: str, definition: str):
    cols = {r['name'] for r in conn.execute(f'PRAGMA table_info({table})').fetchall()}
    if column not in cols:
        conn.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')


def init_db():
    with get_conn() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'engineer',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_key TEXT NOT NULL,
                name TEXT NOT NULL,
                region TEXT DEFAULT 'bangalore',
                spec TEXT DEFAULT 'standard',
                drawing_json TEXT NOT NULL DEFAULT '{}',
                modeling_json TEXT NOT NULL DEFAULT '{}',
                structural_json TEXT NOT NULL DEFAULT '{}',
                planning_json TEXT NOT NULL DEFAULT '{}',
                estimation_json TEXT NOT NULL DEFAULT '{}',
                site_json TEXT NOT NULL DEFAULT '{}',
                survey_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS site_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_key TEXT NOT NULL,
                project_id INTEGER NULL,
                category TEXT NOT NULL,
                ref_no TEXT NOT NULL,
                record_date TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                payload_json TEXT NOT NULL DEFAULT '{}',
                photo_filename TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_key);
            CREATE INDEX IF NOT EXISTS idx_site_records_owner ON site_records(owner_key, category);
        ''')
        _ensure_column(conn, 'projects', 'site_json', "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(conn, 'projects', 'survey_json', "TEXT NOT NULL DEFAULT '{}'")


def create_user(email: str, name: str, password: str, role: str = 'engineer') -> dict:
    init_db()
    clean_email = (email or '').strip().lower()
    clean_name = (name or '').strip()
    if not clean_email or '@' not in clean_email:
        raise ValueError('Valid email address is required.')
    if not clean_name:
        raise ValueError('Full name is required.')
    if not password or len(password) < 6:
        raise ValueError('Password must be at least 6 characters.')

    now = datetime.utcnow().isoformat() + 'Z'
    pw_hash = generate_password_hash(password, method='pbkdf2:sha256:260000')
    with get_conn() as conn:
        existing = conn.execute('SELECT id FROM users WHERE email = ?', (clean_email,)).fetchone()
        if existing:
            raise ValueError('An account with this email already exists.')
        cur = conn.execute(
            'INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)',
            (clean_email, clean_name[:80], role[:40], pw_hash, now),
        )
        return {
            'id': cur.lastrowid,
            'email': clean_email,
            'name': clean_name[:80],
            'role': role[:40],
        }


def authenticate_user(email: str, password: str) -> dict:
    init_db()
    clean_email = (email or '').strip().lower()
    if not clean_email or not password:
        return None
    with get_conn() as conn:
        row = conn.execute(
            'SELECT id, email, name, role, password_hash FROM users WHERE email = ?',
            (clean_email,),
        ).fetchone()
    if not row or not check_password_hash(row['password_hash'], password):
        return None
    return {
        'id': row['id'],
        'email': row['email'],
        'name': row['name'],
        'role': row['role'],
    }


def get_user_by_id(user_id: int) -> dict:
    if not user_id:
        return None
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            'SELECT id, email, name, role, created_at FROM users WHERE id = ?',
            (int(user_id),),
        ).fetchone()
    return dict(row) if row else None


def save_project(owner_key: str, payload: dict) -> dict:
    init_db()
    name = str(payload.get('name', 'Untitled Project')).strip()[:120] or 'Untitled Project'
    project_id = payload.get('id')
    region = str(payload.get('region', 'bangalore'))[:40]
    spec = str(payload.get('spec', 'standard'))[:40]

    drawing_s = json.dumps(payload.get('drawing') or {})
    modeling_s = json.dumps(payload.get('modeling') or {})
    structural_s = json.dumps(payload.get('structural') or {})
    planning_s = json.dumps(payload.get('planning') or {})
    estimation_s = json.dumps(payload.get('estimation') or {})
    site_s = json.dumps(payload.get('site') or {})
    survey_s = json.dumps(payload.get('survey') or {})
    now = datetime.utcnow().isoformat() + 'Z'

    target_id = None
    with get_conn() as conn:
        if project_id:
            existing = conn.execute(
                'SELECT id FROM projects WHERE id = ? AND owner_key = ?',
                (int(project_id), owner_key),
            ).fetchone()
            if existing:
                conn.execute(
                    '''UPDATE projects
                       SET name=?, region=?, spec=?,
                           drawing_json=?, modeling_json=?, structural_json=?,
                           planning_json=?, estimation_json=?, site_json=?, survey_json=?, updated_at=?
                       WHERE id=? AND owner_key=?''',
                    (
                        name, region, spec,
                        drawing_s, modeling_s, structural_s, planning_s, estimation_s,
                        site_s, survey_s, now, int(project_id), owner_key,
                    ),
                )
                target_id = int(project_id)

        if target_id is None:
            cur = conn.execute(
                '''INSERT INTO projects
                   (owner_key, name, region, spec,
                    drawing_json, modeling_json, structural_json, planning_json, estimation_json,
                    site_json, survey_json, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (
                    owner_key, name, region, spec,
                    drawing_s, modeling_s, structural_s, planning_s, estimation_s,
                    site_s, survey_s, now, now,
                ),
            )
            target_id = cur.lastrowid

    return get_project(owner_key, target_id)


def list_projects(owner_key: str) -> list:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            '''SELECT id, name, region, spec, created_at, updated_at
               FROM projects WHERE owner_key = ?
               ORDER BY updated_at DESC LIMIT 100''',
            (owner_key,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_project(owner_key: str, project_id: int) -> dict:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            'SELECT * FROM projects WHERE id = ? AND owner_key = ?',
            (int(project_id), owner_key),
        ).fetchone()
    if not row:
        return None
    return {
        'id': row['id'],
        'name': row['name'],
        'region': row['region'],
        'spec': row['spec'],
        'drawing': json.loads(row['drawing_json']),
        'modeling': json.loads(row['modeling_json']),
        'structural': json.loads(row['structural_json']),
        'planning': json.loads(row['planning_json']),
        'estimation': json.loads(row['estimation_json']),
        'site': json.loads(row['site_json'] or '{}'),
        'survey': json.loads(row['survey_json'] or '{}'),
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def delete_project(owner_key: str, project_id: int) -> bool:
    init_db()
    with get_conn() as conn:
        cur = conn.execute(
            'DELETE FROM projects WHERE id = ? AND owner_key = ?',
            (int(project_id), owner_key),
        )
    return cur.rowcount > 0


# ── Site Operations Register Persistence (DPR, WIR, RFI, NCR, Pour, Checklist, HIRA, MAS) ──

_SITE_PREFIX = {
    'dpr': 'DPR',
    'wir': 'WIR',
    'rfi': 'RFI',
    'ncr': 'NCR',
    'pour': 'POUR',
    'checklist': 'CHK',
    'hira': 'HIRA',
    'material': 'MAS',
}


def _row_to_site_record(row) -> dict:
    return {
        'id': row['id'],
        'project_id': row['project_id'],
        'category': row['category'],
        'ref_no': row['ref_no'],
        'record_date': row['record_date'],
        'title': row['title'],
        'status': row['status'],
        'payload': json.loads(row['payload_json'] or '{}'),
        'photo_filename': row['photo_filename'] or '',
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def list_site_records(owner_key: str, category: str = None, project_id: int = None) -> list:
    init_db()
    clauses = ['owner_key = ?']
    params = [owner_key]
    if category:
        clauses.append('category = ?')
        params.append(str(category).lower()[:24])
    if project_id is not None:
        clauses.append('project_id = ?')
        params.append(int(project_id))
    sql = f"SELECT * FROM site_records WHERE {' AND '.join(clauses)} ORDER BY record_date DESC, id DESC LIMIT 300"
    with get_conn() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [_row_to_site_record(r) for r in rows]


def save_site_record(owner_key: str, data: dict) -> dict:
    init_db()
    cat = str(data.get('category', 'dpr')).lower().strip()[:24]
    if cat not in _SITE_PREFIX:
        raise ValueError(f'Unsupported site record category: {cat}')
    title = str(data.get('title', 'Site Entry')).strip()[:160] or 'Site Entry'
    record_date = str(data.get('record_date') or datetime.utcnow().strftime('%Y-%m-%d'))[:20]
    status = str(data.get('status') or 'Open').strip()[:40]
    photo_filename = str(data.get('photo_filename') or '').strip()[:200]
    proj_id = data.get('project_id')
    proj_id = int(proj_id) if proj_id not in (None, '', 0, '0') else None
    payload = data.get('payload') if isinstance(data.get('payload'), dict) else {}
    now = datetime.utcnow().isoformat() + 'Z'

    with get_conn() as conn:
        cnt_row = conn.execute(
            'SELECT COUNT(*) AS n FROM site_records WHERE owner_key = ? AND category = ?',
            (owner_key, cat),
        ).fetchone()
        seq = (cnt_row['n'] if cnt_row else 0) + 1
        ref_no = str(data.get('ref_no') or f"{_SITE_PREFIX[cat]}-{seq:03d}")[:32]
        cur = conn.execute(
            '''INSERT INTO site_records
               (owner_key, project_id, category, ref_no, record_date, title, status, payload_json, photo_filename, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (
                owner_key, proj_id, cat, ref_no, record_date, title,
                status, json.dumps(payload), photo_filename, now, now,
            ),
        )
        new_id = cur.lastrowid
        row = conn.execute('SELECT * FROM site_records WHERE id = ? AND owner_key = ?', (new_id, owner_key)).fetchone()
    return _row_to_site_record(row)


def update_site_record(owner_key: str, record_id: int, patch: dict) -> dict:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            'SELECT * FROM site_records WHERE id = ? AND owner_key = ?',
            (int(record_id), owner_key),
        ).fetchone()
        if not row:
            return None
        current_payload = json.loads(row['payload_json'] or '{}')
        if isinstance(patch.get('payload'), dict):
            current_payload.update(patch['payload'])
        title = str(patch.get('title', row['title'])).strip()[:160] or row['title']
        status = str(patch.get('status', row['status'])).strip()[:40] or row['status']
        photo = str(patch.get('photo_filename', row['photo_filename'])).strip()[:200]
        now = datetime.utcnow().isoformat() + 'Z'
        conn.execute(
            '''UPDATE site_records
               SET title=?, status=?, payload_json=?, photo_filename=?, updated_at=?
               WHERE id=? AND owner_key=?''',
            (title, status, json.dumps(current_payload), photo, now, int(record_id), owner_key),
        )
        updated = conn.execute('SELECT * FROM site_records WHERE id = ? AND owner_key = ?', (int(record_id), owner_key)).fetchone()
    return _row_to_site_record(updated)


def delete_site_record(owner_key: str, record_id: int) -> bool:
    init_db()
    with get_conn() as conn:
        cur = conn.execute(
            'DELETE FROM site_records WHERE id = ? AND owner_key = ?',
            (int(record_id), owner_key),
        )
    return cur.rowcount > 0
