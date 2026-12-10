"""reports/pdf_report.py — Professional PDF Report Generator."""
import os
from datetime import datetime
from config import REPORTS_DIR

def generate_pdf_report(estimate, boq_rows, filename, project_name):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                        Paragraph, Spacer, HRFlowable)
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT

        path = os.path.join(REPORTS_DIR, filename)
        doc  = SimpleDocTemplate(path, pagesize=A4,
                                  leftMargin=15*mm, rightMargin=15*mm,
                                  topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()
        BLUE   = colors.HexColor('#1a3a5c')
        LBLUE  = colors.HexColor('#2980b9')
        LIGHT  = colors.HexColor('#e8f4fd')
        ORANGE = colors.HexColor('#e67e22')
        GREEN  = colors.HexColor('#27ae60')

        h1 = ParagraphStyle('h1', fontSize=18, textColor=BLUE, fontName='Helvetica-Bold', spaceAfter=4)
        h2 = ParagraphStyle('h2', fontSize=13, textColor=BLUE, fontName='Helvetica-Bold', spaceAfter=4)
        h3 = ParagraphStyle('h3', fontSize=10, textColor=LBLUE, fontName='Helvetica-Bold', spaceAfter=2)
        body = ParagraphStyle('body', fontSize=9, spaceAfter=2)
        small = ParagraphStyle('small', fontSize=8, textColor=colors.grey)
        right = ParagraphStyle('right', fontSize=9, alignment=TA_RIGHT)
        center_s = ParagraphStyle('center_s', fontSize=9, alignment=TA_CENTER)

        story = []
        # Header
        story.append(Paragraph('🏗️ ConstructAI Pro — Cost Estimate Report', h1))
        story.append(HRFlowable(width='100%', thickness=2, color=ORANGE))
        story.append(Spacer(1, 4*mm))

        # Project info table
        info = [
            ['Project', project_name, 'Date', datetime.now().strftime('%d %b %Y')],
            ['Plan Type', estimate.get('plan_type','').title(), 'Region', estimate.get('region','Bangalore').title()],
            ['Specification', estimate.get('spec','standard').title(), 'Method', estimate.get('estimation_method','Rule-Based')],
            ['Built-Up Area', f"{estimate.get('builtup_area_sqft',0):,.1f} sqft",
             'Carpet Area', f"{estimate.get('carpet_area_sqft',0):,.1f} sqft"],
        ]
        t = Table(info, colWidths=[35*mm, 55*mm, 35*mm, 55*mm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0),(-1,-1), LIGHT),
            ('FONTNAME', (0,0),(0,-1), 'Helvetica-Bold'),
            ('FONTNAME', (2,0),(2,-1), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0),(-1,-1), 9),
            ('GRID', (0,0),(-1,-1), 0.5, colors.lightgrey),
            ('ROWBACKGROUNDS', (0,0),(-1,-1), [LIGHT, colors.white]),
        ]))
        story.append(t)
        story.append(Spacer(1, 6*mm))

        # Cost Summary Box
        story.append(Paragraph('COST SUMMARY', h2))
        tc = estimate.get('total_cost', 0)
        twgst = estimate.get('total_with_gst', tc)
        psf   = estimate.get('cost_per_sqft', 0)
        summary = [
            ['Item', 'Amount (₹)'],
            ['Material Cost', f"₹ {estimate.get('material_total',0):>12,.0f}"],
            ['Labour Cost',   f"₹ {estimate.get('labour_total',0):>12,.0f}"],
            ['Overhead & Contingency', f"₹ {estimate.get('overhead_total',0):>12,.0f}"],
            ['GST on Materials (18%)', f"₹ {estimate.get('gst_on_materials',0):>12,.0f}"],
            ['GST on Services (12%)', f"₹ {estimate.get('gst_on_services',0):>12,.0f}"],
            ['TOTAL COST (Excl. GST)', f"₹ {tc:>12,.0f}"],
            ['TOTAL COST (Incl. GST)', f"₹ {twgst:>12,.0f}"],
            ['Cost per sqft (Excl. GST)', f"₹ {psf:>12,.0f}"],
        ]
        ts = Table(summary, colWidths=[100*mm, 80*mm])
        ts.setStyle(TableStyle([
            ('BACKGROUND', (0,0),(-1,0), BLUE),
            ('TEXTCOLOR', (0,0),(-1,0), colors.white),
            ('FONTNAME', (0,0),(-1,0), 'Helvetica-Bold'),
            ('BACKGROUND', (0,6),(1,6), colors.HexColor('#d5f5e3')),
            ('BACKGROUND', (0,7),(1,7), GREEN),
            ('TEXTCOLOR', (0,7),(1,7), colors.white),
            ('FONTNAME', (0,6),(1,7), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0),(-1,-1), 9),
            ('GRID', (0,0),(-1,-1), 0.5, colors.lightgrey),
            ('ROWBACKGROUNDS', (0,1),(-1,5), [colors.white, LIGHT]),
        ]))
        story.append(ts)
        story.append(Spacer(1, 6*mm))

        # Benchmark
        bench = estimate.get('benchmark', {})
        if bench:
            story.append(Paragraph('MARKET BENCHMARK', h2))
            bd = [
                ['Specification', bench.get('spec','').title()],
                ['Market Rate (₹/sqft)', f"₹ {bench.get('benchmark_psf',0):,.0f}"],
                ['Your Rate (₹/sqft)',   f"₹ {bench.get('your_psf',0):,.0f}"],
                ['Variance',             f"{bench.get('variance_pct',0):+.1f}%"],
                ['Rating',               bench.get('rating','')],
            ]
            tb = Table(bd, colWidths=[80*mm, 100*mm])
            tb.setStyle(TableStyle([
                ('BACKGROUND', (0,0),(-1,0), LBLUE),
                ('TEXTCOLOR', (0,0),(-1,0), colors.white),
                ('FONTSIZE', (0,0),(-1,-1), 9),
                ('GRID', (0,0),(-1,-1), 0.5, colors.lightgrey),
                ('ROWBACKGROUNDS', (0,1),(-1,-1), [colors.white, LIGHT]),
            ]))
            story.append(tb)
            story.append(Spacer(1, 6*mm))

        # BOQ
        story.append(Paragraph('BILL OF QUANTITIES (BOQ)', h2))
        boq_data = [['#', 'Description', 'Unit', 'Qty', 'Rate (₹)', 'Amount (₹)']]
        for row in boq_rows:
            boq_data.append([
                str(row['sl']), row['description'], row['unit'],
                f"{row['quantity']:,.2f}", f"{row['rate']:,.2f}", f"{row['amount']:,.0f}"
            ])
        boq_data.append(['', 'GRAND TOTAL', '', '', '',
                          f"₹ {sum(r['amount'] for r in boq_rows):,.0f}"])
        tb2 = Table(boq_data, colWidths=[8*mm,70*mm,18*mm,22*mm,25*mm,27*mm])
        tb2.setStyle(TableStyle([
            ('BACKGROUND', (0,0),(-1,0), BLUE),
            ('TEXTCOLOR', (0,0),(-1,0), colors.white),
            ('FONTNAME', (0,0),(-1,0), 'Helvetica-Bold'),
            ('BACKGROUND', (0,-1),(-1,-1), colors.HexColor('#fef9e7')),
            ('FONTNAME', (0,-1),(-1,-1), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0),(-1,-1), 7.5),
            ('GRID', (0,0),(-1,-1), 0.3, colors.lightgrey),
            ('ROWBACKGROUNDS', (0,1),(-1,-2), [colors.white, LIGHT]),
            ('ALIGN', (3,0),(-1,-1), 'RIGHT'),
        ]))
        story.append(tb2)
        story.append(Spacer(1, 6*mm))

        # Carbon Footprint
        cf = estimate.get('carbon_footprint', {})
        if cf.get('total_kg_co2e'):
            story.append(Paragraph('CARBON FOOTPRINT', h2))
            story.append(Paragraph(
                f"Total embodied carbon: <b>{cf['total_kg_co2e']:,.0f} kg CO₂e</b> "
                f"≈ equivalent to planting <b>{cf['trees_equivalent']:,.0f} trees</b>.",
                body))
            story.append(Spacer(1, 4*mm))

        # Value Engineering
        ve = estimate.get('value_engineering', [])
        if ve:
            story.append(Paragraph('VALUE ENGINEERING SUGGESTIONS', h2))
            for tip in ve:
                saving_str = f" (saves ~{tip['saving_pct']}%)" if tip.get('saving_pct') else ''
                story.append(Paragraph(f"• <b>[{tip['category']}]</b> {tip['tip']}{saving_str}", body))
            story.append(Spacer(1, 4*mm))

        # Work Phases
        phases = estimate.get('work_phases', [])
        if phases:
            story.append(Paragraph('CONSTRUCTION PHASE PAYMENT SCHEDULE', h2))
            ph_data = [['Phase', 'Timeline', '% of Cost', 'Amount (₹)']]
            for p in phases:
                ph_data.append([p['phase'], p['timeline'], f"{p['pct']}%", f"₹ {p['amount']:,.0f}"])
            tp = Table(ph_data, colWidths=[70*mm, 40*mm, 22*mm, 38*mm])
            tp.setStyle(TableStyle([
                ('BACKGROUND', (0,0),(-1,0), BLUE),
                ('TEXTCOLOR', (0,0),(-1,0), colors.white),
                ('FONTSIZE', (0,0),(-1,-1), 8),
                ('GRID', (0,0),(-1,-1), 0.3, colors.lightgrey),
                ('ROWBACKGROUNDS', (0,1),(-1,-1), [colors.white, LIGHT]),
            ]))
            story.append(tp)

        story.append(Spacer(1, 8*mm))
        story.append(HRFlowable(width='100%', thickness=1, color=colors.lightgrey))
        story.append(Paragraph(
            'Disclaimer: Estimates based on IS-456:2000, NBC-2016, CPWD DSR 2023 thumb rules and Q4 2024 market rates. '
            'Actual costs may vary ±15%. Consult a licensed civil engineer before procurement.',
            small))

        doc.build(story)
        return path
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("PDF generation failed: %s", e)
        return None
