"""app/utils/rate_utils.py — Rate loader & persistent custom overrides."""
import json
import logging
import os
import threading
from config import DATA_DIR, DEFAULT_RATES, RATES_FILE

logger = logging.getLogger(__name__)
CUSTOM_RATES_FILE = os.path.join(DATA_DIR, 'rates', 'custom_rates.json')
_RATE_LOCK = threading.Lock()


def load_rates():
    rates = dict(DEFAULT_RATES)
    if os.path.exists(RATES_FILE):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(RATES_FILE, data_only=True)
            ws = wb.active
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row[0] and row[1] is not None:
                    try:
                        rates[str(row[0]).strip().lower().replace(' ', '_')] = float(row[1])
                    except (ValueError, TypeError):
                        pass
        except Exception as e:
            logger.warning("Excel rate load failed: %s — using defaults", e)

    if os.path.exists(CUSTOM_RATES_FILE):
        try:
            with _RATE_LOCK:
                with open(CUSTOM_RATES_FILE, 'r', encoding='utf-8') as f:
                    custom = json.load(f)
            for k, v in (custom or {}).items():
                try:
                    rates[str(k)] = float(v)
                except (ValueError, TypeError):
                    pass
        except Exception as e:
            logger.warning("Custom rate JSON load failed: %s", e)

    return rates


def save_custom_rates(updates: dict) -> list:
    """Validate and persist rate overrides to custom_rates.json."""
    os.makedirs(os.path.dirname(CUSTOM_RATES_FILE), exist_ok=True)
    with _RATE_LOCK:
        existing = {}
        if os.path.exists(CUSTOM_RATES_FILE):
            try:
                with open(CUSTOM_RATES_FILE, 'r', encoding='utf-8') as f:
                    existing = json.load(f) or {}
            except Exception:
                existing = {}
        updated_keys = []
        for k, v in (updates or {}).items():
            if k in DEFAULT_RATES:
                val = float(v)
                if val >= 0:
                    existing[k] = val
                    updated_keys.append(k)
        with open(CUSTOM_RATES_FILE, 'w', encoding='utf-8') as f:
            json.dump(existing, f, indent=2)
    return updated_keys


def reset_custom_rates():
    with _RATE_LOCK:
        if os.path.exists(CUSTOM_RATES_FILE):
            os.remove(CUSTOM_RATES_FILE)
