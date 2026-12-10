"""
wsgi.py — Production WSGI entrypoint for Gunicorn / Render.
Loads app.py explicitly so it never collides with the app/ package directory.
"""
import importlib.util
import os

_app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
_spec = importlib.util.spec_from_file_location("constructai_server", _app_path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

app = _module.app
