"""reports/excel_report.py — Professional Excel BOQ Report with charts."""
import os
from datetime import datetime
from config import REPORTS_DIR

def generate_excel_report(estimate, boq_rows, filename, project_name):
    try:
        import openpyxl
        from openpyxl.styles import (Font, Fill, PatternFill, Alignment,
                                      Border, Side, numbers)
        from openpyxl.utils import get_column_letter
        from openpyxl.chart import BarChart, PieChart, Reference

        path = os.path.join(REPORTS_DIR, filename)
        wb   = openpyxl.Workbook()

        BLUE  = 'FF1A3A5C'
        LBLUE = 'FF2980B9'
        LGREY = 'FFE8F4FD'
        ORNG  = 'FFE67E22'
        GREEN = 'FF27AE60'

        def hdr_fill(hex_color):
            return PatternFill('solid', fgColor=hex_color)

        def thin_border():
            s = Side(style='thin', color='FFCCCCCC')
            return Border(left=s, right=s, top=s, bottom=s)

        # ── Sheet 1: Summary ────────────────────────────────────────────────
        ws = wb.active
        ws.title = 'Cost Summary'
        ws.column_dimensions['A'].width = 32
        ws.column_dimensions['B'].width = 22

        # Title
        ws.merge_cells('A1:B1')
        ws['A1'] = '🏗️  ConstructAI Pro — Cost Estimate'
        ws['A1'].font = Font(bold=True, size=14, color='FFFFFFFF')
        ws['A1'].fill = hdr_fill(BLUE)
        ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 28

        info = [
            ('Project Name',    project_name),
            ('Date',            datetime.now().strftime('%d %b %Y')),
            ('Plan Type',       estimate.get('plan_type','').title()),
            ('Region',          estimate.get('region','Bangalore').title()),
            ('Specification',   estimate.get('spec','standard').title()),
            ('Estimation Method', estimate.get('estimation_method','')),
            ('Built-Up Area (sqft)', f"{estimate.get('builtup_area_sqft',0):,.1f}"),
            ('Carpet Area (sqft)',   f"{estimate.get('carpet_area_sqft',0):,.1f}"),
        ]
        for i, (k, v) in enumerate(info, start=2):
            ws[f'A{i}'] = k
            ws[f'B{i}'] = v
            ws[f'A{i}'].font = Font(bold=True, size=9)
            ws[f'B{i}'].font = Font(size=9)
            if i % 2 == 0:
                ws[f'A{i}'].fill = hdr_fill(LGREY)
                ws[f'B{i}'].fill = hdr_fill(LGREY)
            ws[f'A{i}'].border = thin_border()
            ws[f'B{i}'].border = thin_border()

        r = len(info) + 3
        ws[f'A{r}'] = 'COST BREAKDOWN'
        ws[f'A{r}'].font = Font(bold=True, size=11, color='FFFFFFFF')
        ws[f'A{r}'].fill = hdr_fill(LBLUE)
        ws.merge_cells(f'A{r}:B{r}')

        cost_rows = [
            ('Material Cost',           estimate.get('material_total', 0)),
            ('Labour Cost',             estimate.get('labour_total', 0)),
            ('Overhead & Contingency',  estimate.get('overhead_total', 0)),
            ('GST on Materials (18%)',  estimate.get('gst_on_materials', 0)),
            ('GST on Services (12%)',   estimate.get('gst_on_services', 0)),
            ('TOTAL COST (Excl. GST)',  estimate.get('total_cost', 0)),
            ('TOTAL COST (Incl. GST)',  estimate.get('total_with_gst', 0)),
            ('Cost per sqft (Excl. GST)', estimate.get('cost_per_sqft', 0)),
        ]
        for j, (label, val) in enumerate(cost_rows, start=r+1):
            ws[f'A{j}'] = label
            ws[f'B{j}'] = val
            ws[f'B{j}'].number_format = '₹ #,##0.00'
            if 'TOTAL' in label:
                clr = GREEN if 'Incl.' in label else '00C853'
                ws[f'A{j}'].font = Font(bold=True, size=10)
                ws[f'B{j}'].font = Font(bold=True, size=10)
                ws[f'A{j}'].fill = hdr_fill('FFD5F5E3')
                ws[f'B{j}'].fill = hdr_fill('FFD5F5E3')
            else:
                if j % 2 == 0:
                    ws[f'A{j}'].fill = hdr_fill(LGREY)
                    ws[f'B{j}'].fill = hdr_fill(LGREY)
            ws[f'A{j}'].border = thin_border()
            ws[f'B{j}'].border = thin_border()
            if not ws[f'A{j}'].font.bold:
                ws[f'A{j}'].font = Font(size=9)

        # Benchmark section
        bench = estimate.get('benchmark', {})
        if bench:
            br = r + len(cost_rows) + 2
            ws[f'A{br}'] = 'MARKET BENCHMARK'
            ws[f'A{br}'].font = Font(bold=True, size=11, color='FFFFFFFF')
            ws[f'A{br}'].fill = hdr_fill(ORNG)
            ws.merge_cells(f'A{br}:B{br}')
            bench_rows = [
                ('Benchmark Rate (₹/sqft)', bench.get('benchmark_psf', 0)),
                ('Your Rate (₹/sqft)',       bench.get('your_psf', 0)),
                ('Variance',                 f"{bench.get('variance_pct',0):+.1f}%"),
                ('Market Rating',            bench.get('rating', '')),
            ]
            for k, (bl, bv) in enumerate(bench_rows, start=br+1):
                ws[f'A{k}'] = bl
                ws[f'B{k}'] = bv
                ws[f'A{k}'].font = Font(bold=True, size=9)
                ws[f'B{k}'].font = Font(size=9)
                ws[f'A{k}'].border = thin_border()
                ws[f'B{k}'].border = thin_border()

        # ── Sheet 2: BOQ ────────────────────────────────────────────────────
        wb2 = wb.create_sheet('Bill of Quantities')
        wb2.column_dimensions['A'].width = 5
        wb2.column_dimensions['B'].width = 42
        wb2.column_dimensions['C'].width = 10
        wb2.column_dimensions['D'].width = 14
        wb2.column_dimensions['E'].width = 14
        wb2.column_dimensions['F'].width = 18

        wb2.merge_cells('A1:F1')
        wb2['A1'] = f'Bill of Quantities — {project_name}'
        wb2['A1'].font = Font(bold=True, size=13, color='FFFFFFFF')
        wb2['A1'].fill = hdr_fill(BLUE)
        wb2['A1'].alignment = Alignment(horizontal='center')
        wb2.row_dimensions[1].height = 26

        headers = ['#', 'Description', 'Unit', 'Quantity', 'Rate (₹)', 'Amount (₹)']
        for ci, h in enumerate(headers, 1):
            c = wb2.cell(row=2, column=ci, value=h)
            c.font = Font(bold=True, size=9, color='FFFFFFFF')
            c.fill = hdr_fill(LBLUE)
            c.alignment = Alignment(horizontal='center')
            c.border = thin_border()

        total_amount = 0
        for ri, row in enumerate(boq_rows, start=3):
            vals = [row['sl'], row['description'], row['unit'],
                    row['quantity'], row['rate'], row['amount']]
            for ci, v in enumerate(vals, 1):
                c = wb2.cell(row=ri, column=ci, value=v)
                c.font = Font(size=9)
                c.border = thin_border()
                if ri % 2 == 0:
                    c.fill = hdr_fill(LGREY)
                if ci in (4, 5, 6):
                    c.number_format = '#,##0.00'
                    c.alignment = Alignment(horizontal='right')
            total_amount += row.get('amount', 0)

        grand_r = len(boq_rows) + 3
        wb2.merge_cells(f'A{grand_r}:E{grand_r}')
        wb2[f'A{grand_r}'] = 'GRAND TOTAL'
        wb2[f'A{grand_r}'].font = Font(bold=True, size=10, color='FFFFFFFF')
        wb2[f'A{grand_r}'].fill = hdr_fill(BLUE)
        wb2[f'A{grand_r}'].alignment = Alignment(horizontal='center')
        wb2[f'F{grand_r}'] = total_amount
        wb2[f'F{grand_r}'].number_format = '₹ #,##0.00'
        wb2[f'F{grand_r}'].font = Font(bold=True, size=10)
        wb2[f'F{grand_r}'].fill = hdr_fill('FFD5F5E3')
        wb2[f'F{grand_r}'].border = thin_border()

        # ── Sheet 3: Quantities ─────────────────────────────────────────────
        wb3 = wb.create_sheet('Material Quantities')
        wb3.column_dimensions['A'].width = 35
        wb3.column_dimensions['B'].width = 20
        wb3.merge_cells('A1:B1')
        wb3['A1'] = 'Material Take-Off (MTO)'
        wb3['A1'].font = Font(bold=True, size=13, color='FFFFFFFF')
        wb3['A1'].fill = hdr_fill(BLUE)
        wb3['A1'].alignment = Alignment(horizontal='center')
        wb3.row_dimensions[1].height = 24
        for ci, h in enumerate(['Material / Item', 'Quantity'], 1):
            c = wb3.cell(row=2, column=ci, value=h)
            c.font = Font(bold=True, size=9, color='FFFFFFFF')
            c.fill = hdr_fill(LBLUE)
            c.border = thin_border()
        for ri, (k, v) in enumerate(estimate.get('quantities', {}).items(), start=3):
            wb3.cell(row=ri, column=1, value=k).border = thin_border()
            c = wb3.cell(row=ri, column=2, value=v)
            c.border = thin_border()
            if ri % 2 == 0:
                wb3.cell(row=ri, column=1).fill = hdr_fill(LGREY)
                c.fill = hdr_fill(LGREY)

        # ── Sheet 4: Work Phases ────────────────────────────────────────────
        wb4 = wb.create_sheet('Work Phases')
        wb4.column_dimensions['A'].width = 38
        wb4.column_dimensions['B'].width = 22
        wb4.column_dimensions['C'].width = 14
        wb4.column_dimensions['D'].width = 20
        wb4.merge_cells('A1:D1')
        wb4['A1'] = 'Construction Phase Payment Schedule'
        wb4['A1'].font = Font(bold=True, size=13, color='FFFFFFFF')
        wb4['A1'].fill = hdr_fill(BLUE)
        wb4['A1'].alignment = Alignment(horizontal='center')
        for ci, h in enumerate(['Phase','Timeline','% Cost','Amount (₹)'], 1):
            c = wb4.cell(row=2, column=ci, value=h)
            c.font = Font(bold=True, size=9, color='FFFFFFFF')
            c.fill = hdr_fill(LBLUE)
            c.border = thin_border()
        for ri, p in enumerate(estimate.get('work_phases',[]), start=3):
            vals = [p['phase'], p['timeline'], f"{p['pct']}%", p['amount']]
            for ci, v in enumerate(vals, 1):
                c = wb4.cell(row=ri, column=ci, value=v)
                c.border = thin_border()
                if ri % 2 == 0:
                    c.fill = hdr_fill(LGREY)

        # ── Sheet 5: Carbon Footprint ───────────────────────────────────────
        wb5 = wb.create_sheet('Carbon Footprint')
        wb5.column_dimensions['A'].width = 35
        wb5.column_dimensions['B'].width = 22
        wb5.merge_cells('A1:B1')
        wb5['A1'] = 'Embodied Carbon Footprint (ICE Database v3.0)'
        wb5['A1'].font = Font(bold=True, size=12, color='FFFFFFFF')
        wb5['A1'].fill = hdr_fill('FF27AE60')
        wb5['A1'].alignment = Alignment(horizontal='center')
        cf = estimate.get('carbon_footprint', {})
        wb5['A2'] = 'Material'
        wb5['B2'] = 'CO₂e (kg)'
        for ci in [1, 2]:
            wb5.cell(row=2, column=ci).font = Font(bold=True, size=9, color='FFFFFFFF')
            wb5.cell(row=2, column=ci).fill = hdr_fill('FF1E8449')
        for ri, (k, v) in enumerate(cf.get('breakdown_kg_co2e', {}).items(), start=3):
            wb5.cell(row=ri, column=1, value=k).border = thin_border()
            wb5.cell(row=ri, column=2, value=v).border = thin_border()
        total_r = len(cf.get('breakdown_kg_co2e', {})) + 3
        wb5[f'A{total_r}'] = 'TOTAL CO₂e (kg)'
        wb5[f'B{total_r}'] = cf.get('total_kg_co2e', 0)
        wb5[f'A{total_r}'].font = Font(bold=True)
        wb5[f'B{total_r}'].font = Font(bold=True)
        wb5[f'A{total_r+1}'] = 'Equivalent Trees to Offset'
        wb5[f'B{total_r+1}'] = cf.get('trees_equivalent', 0)

        wb.save(path)
        return path
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Excel generation failed: %s", e)
        return None
