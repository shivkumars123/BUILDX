"""
wsgi.py — Production WSGI entrypoint for Gunicorn / Render.
Sets thread and memory guards BEFORE importing ML/CAD libraries, then
loads app.py explicitly so it never collides with app/ package.
"""
import importlib.util
import os

for _env_k, _env_v in (
    ("OMP_NUM_THREADS", "1"),
    ("OPENBLAS_NUM_THREADS", "1"),
    ("MKL_NUM_THREADS", "1"),
    ("NUMEXPR_NUM_THREADS", "1"),
    ("VECLIB_MAXIMUM_THREADS", "1"),
    ("XGBOOST_NUM_THREADS", "1"),
    ("EZDXF_DISABLE_FONT_MANAGER", "1"),
):
    os.environ.setdefault(_env_k, _env_v)

_app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
_spec = importlib.util.spec_from_file_location("constructai_server", _app_path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

app = _module.app
