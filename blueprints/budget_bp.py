"""blueprints/budget_bp.py — Budget Dashboard & What-If Scenario Optimiser routes."""
import logging
from flask import Blueprint, jsonify, render_template, request

logger = logging.getLogger(__name__)
budget_bp = Blueprint('budget_bp', __name__)


@budget_bp.route('/budget-dashboard')
def budget_dashboard():
    return render_template('budget_dashboard.html')


@budget_bp.route('/budget-optimizer')
def budget_optimizer_page():
    return render_template('budget_optimizer.html')


@budget_bp.route('/api/budget/create', methods=['POST'])
def api_budget_create():
    try:
        from budget_optimizer import create_budget_from_estimate
        data         = request.get_json(force=True)
        estimate     = data.get('estimate', {})
        project_name = data.get('project_name', 'Unnamed Project')
        duration     = int(data.get('duration_months', 12))
        budget       = create_budget_from_estimate(estimate, project_name, duration)
        return jsonify({'success': True, 'budget': budget})
    except Exception as e:
        logger.error('budget_create error: %s', e)
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/list', methods=['GET'])
def api_budget_list():
    try:
        from budget_optimizer import list_budgets
        return jsonify({'success': True, 'budgets': list_budgets()})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/<project_name>', methods=['GET'])
def api_budget_get(project_name):
    try:
        from budget_optimizer import get_budget
        result = get_budget(project_name)
        if 'error' in result:
            return jsonify({'success': False, **result}), 404
        return jsonify({'success': True, 'budget': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/spend', methods=['POST'])
def api_budget_log_spend():
    try:
        from budget_optimizer import log_spend
        data         = request.get_json(force=True)
        project_name = data.get('project_name')
        category     = data.get('category')
        amount       = float(data.get('amount', 0))
        note         = data.get('note', '')
        result       = log_spend(project_name, category, amount, note)
        return jsonify({'success': True, 'budget': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/scenario', methods=['POST'])
def api_budget_scenario():
    try:
        from budget_optimizer import run_scenario, cashflow_projection
        data          = request.get_json(force=True)
        total_cost    = float(data.get('total_cost', 0))
        strategies    = data.get('strategies', [])
        custom_cuts   = data.get('custom_cuts', {})
        duration      = int(data.get('duration_months', 12))
        scenario      = run_scenario(total_cost, strategies, custom_cuts)
        cashflow      = cashflow_projection(scenario['optimised_total'], duration)
        orig_cashflow = cashflow_projection(total_cost, duration)
        return jsonify({'success': True, 'scenario': scenario,
                        'cashflow': cashflow, 'original_cashflow': orig_cashflow})
    except Exception as e:
        logger.error('scenario error: %s', e)
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/strategies', methods=['GET'])
def api_budget_strategies():
    try:
        from budget_optimizer import get_all_strategies
        return jsonify({'success': True, 'strategies': get_all_strategies()})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@budget_bp.route('/api/budget/cashflow', methods=['POST'])
def api_budget_cashflow():
    try:
        from budget_optimizer import cashflow_projection
        data        = request.get_json(force=True)
        total_cost  = float(data.get('total_cost', 0))
        duration    = int(data.get('duration_months', 12))
        contingency = float(data.get('contingency_pct', 10))
        cashflow    = cashflow_projection(total_cost, duration, contingency)
        return jsonify({'success': True, 'cashflow': cashflow})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
