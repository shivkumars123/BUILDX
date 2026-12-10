"""
integrations/api_export.py — ConstructAI Pro ADVANCED
Provides export functions for Revit/BIM 360, Procore, and generic REST integrations.
"""
import json, logging
from datetime import datetime

logger = logging.getLogger(__name__)


def to_ifc_json(estimate: dict, project_name: str) -> dict:
    """Export estimate in IFC-compatible JSON for BIM integration."""
    return {
        'schema': 'IFC4_ADD2',
        'generator': 'ConstructAI Pro',
        'timestamp': datetime.utcnow().isoformat() + 'Z',
        'project': {
            'name': project_name,
            'description': f"Cost estimate - {estimate.get('plan_type','').title()}",
            'site_address': estimate.get('region', 'India'),
        },
        'quantities': {
            'IfcQuantityArea': {
                'GrossFloorArea': {'value': estimate.get('builtup_area_sqft', 0), 'unit': 'ft²'},
                'NetFloorArea':   {'value': estimate.get('carpet_area_sqft', 0),  'unit': 'ft²'},
            }
        },
        'cost_schedule': {
            'IfcCostSchedule': {
                'name': 'ConstructAI Cost Estimate',
                'submitted_by': 'ConstructAI Pro',
                'total_cost': {'value': estimate.get('total_cost', 0), 'currency': 'INR'},
                'breakdown': {
                    'material': estimate.get('material_total', 0),
                    'labour':   estimate.get('labour_total', 0),
                    'overhead': estimate.get('overhead_total', 0),
                }
            }
        },
        'boq_line_items': estimate.get('boq_rows', []),
    }


def to_procore_json(estimate: dict, project_name: str) -> dict:
    """Export estimate in Procore Budget API format."""
    line_items = []
    for row in estimate.get('boq_rows', []):
        line_items.append({
            'wbs_code': {'flat_code': f"DIV{row['sl']:02d}"},
            'description': row['description'],
            'quantity':    row['quantity'],
            'unit_of_measure': row['unit'],
            'unit_cost':   row['rate'],
            'estimated_amount': row['amount'],
        })
    return {
        'project': {'name': project_name},
        'budget': {
            'name': f'ConstructAI Estimate — {datetime.now().strftime("%Y-%m-%d")}',
            'currency': 'INR',
            'total': estimate.get('total_cost', 0),
        },
        'budget_line_items': line_items,
    }


def to_revit_schedule_csv(estimate: dict) -> str:
    """Export quantities as Revit-compatible schedule CSV."""
    lines = ['Category,Parameter,Value,Unit']
    for k, v in estimate.get('quantities', {}).items():
        lines.append(f'Material,"{k}",{v},-')
    lines.append(f'Cost,Total Estimated Cost,{estimate.get("total_cost",0)},INR')
    lines.append(f'Cost,Cost per sqft,{estimate.get("cost_per_sqft",0)},INR/sqft')
    return '\n'.join(lines)


def to_ms_project_xml(estimate: dict, project_name: str) -> str:
    """Export work phases as MS Project XML tasks."""
    phases = estimate.get('work_phases', [])
    tasks_xml = ''
    for i, p in enumerate(phases, start=1):
        tasks_xml += f'''
    <Task>
      <UID>{i}</UID>
      <Name>{p["phase"]}</Name>
      <Duration>PT{max(30, int(p["pct"]*2))}D</Duration>
      <Cost>{p["amount"]}</Cost>
      <Notes>{p["timeline"]}</Notes>
    </Task>'''
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <Name>{project_name}</Name>
  <CurrencySymbol>₹</CurrencySymbol>
  <Tasks>{tasks_xml}
  </Tasks>
</Project>'''
