"""Tests for SQLite workspace persistence, user authentication, isolation, and security."""
import os
from civil_suite.security import SlidingWindowRateLimiter
from wsgi import app


def test_auth_and_project_isolation(tmp_path, monkeypatch):
    db_file = str(tmp_path / 'test_suite.db')
    monkeypatch.setenv('CONSTRUCTAI_DB_PATH', db_file)

    c1 = app.test_client()
    c2 = app.test_client()

    # Guest save works without account
    rg = c1.post('/api/projects', json={
        'name': 'Guest Bungalow',
        'drawing': {'entities': [{'type': 'room', 'x': 0, 'y': 0, 'w': 4, 'h': 4}]},
    })
    assert rg.status_code == 200 and rg.get_json()['project']['name'] == 'Guest Bungalow'
    guest_pid = rg.get_json()['project']['id']

    # Register User A
    r_reg = c1.post('/api/auth/register', json={
        'name': 'Er. Priya', 'email': 'priya@example.com', 'password': 'secret123',
    })
    assert r_reg.status_code == 201 and r_reg.get_json()['user']['name'] == 'Er. Priya'

    # Duplicate email blocked
    r_dup = c2.post('/api/auth/register', json={
        'name': 'Dup', 'email': 'priya@example.com', 'password': 'secret123',
    })
    assert r_dup.status_code == 400

    # User A saves a project
    rp = c1.post('/api/projects', json={
        'name': 'User A Tower',
        'modeling': {'length_m': 20, 'width_m': 14, 'floors': 5},
    })
    assert rp.status_code == 200
    pid_a = rp.get_json()['project']['id']

    # Register User B and verify User B cannot see or delete User A's project or guest project
    c2.post('/api/auth/register', json={
        'name': 'Er. Arjun', 'email': 'arjun@example.com', 'password': 'secret456',
    })
    assert c2.get(f'/api/projects/{pid_a}').status_code == 404
    assert c2.get(f'/api/projects/{guest_pid}').status_code == 404
    assert c2.delete(f'/api/projects/{pid_a}').status_code == 404

    # Logout & login back as User A
    c1.post('/api/auth/logout')
    assert c1.get('/api/auth/me').get_json()['user'] is None
    r_login = c1.post('/api/auth/login', json={'email': 'priya@example.com', 'password': 'secret123'})
    assert r_login.status_code == 200
    assert c1.get(f'/api/projects/{pid_a}').get_json()['project']['name'] == 'User A Tower'


def test_rate_limiter_and_admin_train_guard(monkeypatch):
    lim = SlidingWindowRateLimiter()
    assert lim.allow('k1', max_calls=2, window_sec=60) is True
    assert lim.allow('k1', max_calls=2, window_sec=60) is True
    assert lim.allow('k1', max_calls=2, window_sec=60) is False

    monkeypatch.setenv('ADMIN_TOKEN', 'topsecret')
    c = app.test_client()
    r = c.post('/train')
    assert r.status_code == 403
