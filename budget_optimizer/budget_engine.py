"""
budget_engine.py — ConstructAI Pro Budget Optimiser
Core budget management, variance tracking, and spend forecasting.
"""
import json, os, logging
from datetime import datetime
from config import DATA_DIR

logger = logging.getLogger(__name__)
BUDGETS_FILE = os.path.join(DATA_DIR, 'budgets.json')


def _load_budgets():
    if os.path.exists(BUDGETS_FILE):
        with open(BUDGETS_FILE, 'r') as f:
            return json.load(f)
    return {}


def _save_budgets(data):
    os.makedirs(os.path.dirname(BUDGETS_FILE), exist_ok=True)
    with open(BUDGETS_FILE, 'w') as f:
        json.dump(data, f, indent=2)


CATEGORY_WEIGHTS = {
    'foundation':       0.10,
    'structure':        0.25,
    'masonry':          0.12,
    'roofing':          0.08,
    'flooring':         0.07,
    'doors_windows':    0.06,
    'electrical':       0.07,
    'plumbing':         0.06,
    'finishing':        0.09,
    'labour':           0.06,
    'contingency':      0.04,
}

PHASE_WEIGHTS = {
    'Site Preparation': 0.05,
    'Foundation':       0.12,
    'Structure':        0.28,
    'Envelope':         0.18,
    'MEP':              0.15,
    'Finishing':        0.14,
    'Handover':         0.08,
}


def create_budget_from_estimate(estimate: dict, project_name: str, duration_months: int = 12) -> dict:
    total = estimate.get('total_cost', 0)
    if not total:
        total = estimate.get('blended_cost', estimate.get('ml_cost', 0))

    categories = {
        cat: round(total * weight)
        for cat, weight in CATEGORY_WEIGHTS.items()
    }

    phases = []
    for phase, weight in PHASE_WEIGHTS.items():
        allocated_months = max(1, round(duration_months * weight))
        phases.append({
            'name': phase,
            'allocated': round(total * weight),
            'spent': 0,
            'duration_months': allocated_months,
            'status': 'pending'
        })

    cursor = 0
    for p in phases:
        p['start_month'] = cursor
        cursor += p['duration_months']

    budget = {
        'project_name': project_name,
        'total_budget': total,
        'contingency_pct': 10,
        'contingency_amount': round(total * 0.10),
        'base_budget': round(total * 0.90),
        'categories': categories,
        'phases': phases,
        'spend_log': [],
        'created_at': datetime.now().isoformat(),
        'duration_months': duration_months,
        'currency': 'INR',
        'status': 'active',
    }

    budgets = _load_budgets()
    budgets[project_name] = budget
    _save_budgets(budgets)
    return budget


def log_spend(project_name: str, category: str, amount: float, note: str = '') -> dict:
    budgets = _load_budgets()
    if project_name not in budgets:
        return {'error': 'Project not found'}

    b = budgets[project_name]
    entry = {
        'date': datetime.now().isoformat(),
        'category': category,
        'amount': amount,
        'note': note,
    }
    b['spend_log'].append(entry)
    _save_budgets(budgets)
    return _get_budget_summary(b)


def _get_budget_summary(b: dict) -> dict:
    total_spent = sum(e['amount'] for e in b.get('spend_log', []))
    total_budget = b['total_budget']
    remaining = total_budget - total_spent
    burn_pct = round((total_spent / total_budget * 100), 1) if total_budget else 0

    categories_spent = {}
    for e in b.get('spend_log', []):
        categories_spent[e['category']] = categories_spent.get(e['category'], 0) + e['amount']

    category_variance = {}
    for cat, allocated in b.get('categories', {}).items():
        spent = categories_spent.get(cat, 0)
        category_variance[cat] = {
            'allocated': allocated,
            'spent': spent,
            'variance': allocated - spent,
            'variance_pct': round(((allocated - spent) / allocated * 100) if allocated else 0, 1),
            'status': 'over' if spent > allocated else ('warning' if spent > allocated * 0.85 else 'ok')
        }

    log = b.get('spend_log', [])
    forecast_final = total_budget
    if len(log) >= 2:
        try:
            dates = [datetime.fromisoformat(e['date']) for e in log]
            days_elapsed = (max(dates) - min(dates)).days or 1
            daily_burn = total_spent / days_elapsed
            total_days = b.get('duration_months', 12) * 30
            remaining_days = max(0, total_days - days_elapsed)
            forecast_final = round(total_spent + daily_burn * remaining_days)
        except Exception:
            pass

    alerts = _generate_alerts(b, category_variance, burn_pct, forecast_final, total_budget)

    return {
        **b,
        'total_spent': round(total_spent),
        'remaining': round(remaining),
        'burn_pct': burn_pct,
        'category_variance': category_variance,
        'forecast_final': forecast_final,
        'forecast_overrun': max(0, forecast_final - total_budget),
        'health': 'critical' if burn_pct > 90 else ('warning' if burn_pct > 75 else 'good'),
        'alerts': alerts,
    }


def _generate_alerts(b, category_variance, burn_pct, forecast_final, total_budget):
    alerts = []
    if burn_pct > 90:
        alerts.append({'level': 'critical', 'msg': f'Budget {burn_pct}% consumed — immediate review needed'})
    elif burn_pct > 75:
        alerts.append({'level': 'warning', 'msg': f'Budget {burn_pct}% consumed — monitor closely'})

    for cat, v in category_variance.items():
        if v['status'] == 'over':
            ovr = abs(v['variance'])
            alerts.append({'level': 'critical', 'msg': f'{cat.replace("_"," ").title()} overspent by ₹{ovr:,.0f}'})
        elif v['status'] == 'warning':
            alerts.append({'level': 'warning', 'msg': f'{cat.replace("_"," ").title()} at 85%+ of allocation'})

    if forecast_final > total_budget * 1.05:
        overrun = forecast_final - total_budget
        alerts.append({'level': 'critical', 'msg': f'Forecast overrun of ₹{overrun:,.0f} at current burn rate'})

    return alerts


def get_budget(project_name: str) -> dict:
    budgets = _load_budgets()
    if project_name not in budgets:
        return {'error': 'Project not found'}
    return _get_budget_summary(budgets[project_name])


def list_budgets() -> list:
    budgets = _load_budgets()
    result = []
    for name, b in budgets.items():
        total_spent = sum(e['amount'] for e in b.get('spend_log', []))
        result.append({
            'project_name': name,
            'total_budget': b['total_budget'],
            'total_spent': round(total_spent),
            'burn_pct': round(total_spent / b['total_budget'] * 100, 1) if b['total_budget'] else 0,
            'status': b.get('status', 'active'),
            'created_at': b.get('created_at', ''),
        })
    return result
