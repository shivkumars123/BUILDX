"""
scenario_engine.py — What-if budget scenario planning
"""
import logging
from .budget_engine import CATEGORY_WEIGHTS

logger = logging.getLogger(__name__)

OPTIMIZATION_STRATEGIES = {
    'value_engineering': {
        'label': 'Value Engineering',
        'description': 'Substitute materials & methods for equal performance at lower cost',
        'savings_pct': {'finishing': 0.15, 'doors_windows': 0.12, 'flooring': 0.18},
        'risk': 'low',
        'quality_impact': 'none',
    },
    'phased_construction': {
        'label': 'Phased Construction',
        'description': 'Delay non-critical work to spread cash flow',
        'savings_pct': {'finishing': 0.20, 'electrical': 0.10, 'plumbing': 0.10},
        'risk': 'low',
        'quality_impact': 'none',
    },
    'bulk_procurement': {
        'label': 'Bulk Procurement',
        'description': 'Early bulk purchase of materials to lock in prices',
        'savings_pct': {'structure': 0.08, 'masonry': 0.10, 'roofing': 0.07},
        'risk': 'medium',
        'quality_impact': 'none',
    },
    'labour_optimization': {
        'label': 'Labour Optimisation',
        'description': 'Renegotiate contracts & adjust crew sizes',
        'savings_pct': {'labour': 0.15, 'finishing': 0.10},
        'risk': 'medium',
        'quality_impact': 'minor',
    },
    'design_simplification': {
        'label': 'Design Simplification',
        'description': 'Reduce architectural complexity in non-visible areas',
        'savings_pct': {'structure': 0.05, 'masonry': 0.08, 'roofing': 0.12},
        'risk': 'low',
        'quality_impact': 'minor',
    },
    'contingency_reduction': {
        'label': 'Reduce Contingency',
        'description': 'Lower contingency from 10% to 5% (higher risk)',
        'savings_pct': {'contingency': 0.50},
        'risk': 'high',
        'quality_impact': 'none',
    },
}


def run_scenario(total_cost: float, strategies: list, custom_cuts: dict = None) -> dict:
    original_categories = {
        cat: round(total_cost * w) for cat, w in CATEGORY_WEIGHTS.items()
    }

    savings_by_category = {cat: 0 for cat in CATEGORY_WEIGHTS}

    for strat_key in strategies:
        strat = OPTIMIZATION_STRATEGIES.get(strat_key)
        if not strat:
            continue
        for cat, pct in strat['savings_pct'].items():
            if cat in original_categories:
                savings_by_category[cat] += original_categories[cat] * pct

    if custom_cuts:
        for cat, cut_pct in custom_cuts.items():
            if cat in savings_by_category:
                savings_by_category[cat] += original_categories.get(cat, 0) * (cut_pct / 100)

    optimised_categories = {
        cat: max(0, round(original_categories[cat] - savings_by_category[cat]))
        for cat in CATEGORY_WEIGHTS
    }

    total_savings = sum(savings_by_category.values())
    optimised_total = total_cost - total_savings
    savings_pct = round((total_savings / total_cost * 100), 1) if total_cost else 0

    risks = []
    for strat_key in strategies:
        strat = OPTIMIZATION_STRATEGIES.get(strat_key, {})
        if strat.get('risk') == 'high':
            risks.append(f"⚠️ {strat['label']}: High risk — {strat['description']}")
        elif strat.get('risk') == 'medium':
            risks.append(f"⚡ {strat['label']}: Medium risk")
        if strat.get('quality_impact') not in (None, 'none'):
            risks.append(f"🔍 {strat['label']}: {strat['quality_impact'].title()} quality impact possible")

    return {
        'original_total': round(total_cost),
        'optimised_total': round(optimised_total),
        'total_savings': round(total_savings),
        'savings_pct': savings_pct,
        'original_categories': original_categories,
        'optimised_categories': optimised_categories,
        'savings_by_category': {k: round(v) for k, v in savings_by_category.items()},
        'strategies_applied': strategies,
        'risks': risks,
        'recommended': savings_pct >= 5 and not any(
            OPTIMIZATION_STRATEGIES.get(s, {}).get('risk') == 'high' for s in strategies
        ),
    }


def cashflow_projection(total_cost: float, duration_months: int, contingency_pct: float = 10) -> list:
    import math
    months = []
    cumulative = 0
    for m in range(1, duration_months + 1):
        progress = m / duration_months
        s_curve = (1 / (1 + math.exp(-10 * (progress - 0.5))))
        prev_progress = (m - 1) / duration_months
        s_prev = (1 / (1 + math.exp(-10 * (prev_progress - 0.5))))
        monthly_pct = s_curve - s_prev
        monthly_amount = round(total_cost * monthly_pct)
        cumulative += monthly_amount
        months.append({
            'month': m,
            'monthly': monthly_amount,
            'cumulative': cumulative,
            'pct_complete': round(cumulative / total_cost * 100, 1),
        })
    return months


def get_all_strategies() -> dict:
    return OPTIMIZATION_STRATEGIES
