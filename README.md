# BUILDX

BUILDX is an integrated engineering platform combining CAD drafting, 3D modelling, structural analysis, project planning and AI-powered drawing analysis. Built to simplify engineering workflows, encourage practical learning and make engineering technology accessible to everyone.

## Core Modules

1. **Estimation & Quantity Surveying** — AutoCAD `.dxf` parsing with ML + IS-456 blended costing, Quick Estimate (no DXF), BOQ generation, ICE v3.0 Embodied Carbon, Budget Optimizer, Market Rate Manager, PDF & 5-sheet Excel export.
2. **2D CAD Drafting Studio** — Interactive browser CAD workspace with AutoCAD command aliases (`L`, `PL`, `W`, `REC`, `C`, `O`, `M`, `CO`, `RO`, `MI`, `ZE`), grid/OSNAP/Ortho snapping, layer visibility, bidirectional `.dxf` import/export (explicit unit handling), SVG/PNG/A3/A4 PDF & Print sheet export, and AI Text-to-CAD / prompt-based editing.
3. **3D BIM & Open `.IFC`** — Parametric multi-storey building modeler with Push/Pull editing, 2D DXF→3D extrusion (with AI-suggested essential specifications form), IS-456 beam/column/slab/footing sizing, IS-2502 Bar Bending Schedule, 3D clash detection, STEP `.ifc` import/export, 4D sequencing, 5D ledger, and revision diffing.
4. **Structural Analysis (STAAD & ETABS)** — Independent direct-stiffness 2D frame/truss solver, 3D 6-DOF space frame solver, SFD/BMD/AFD/deflection diagrams, end releases, point loads, IS-800/IS-456 utilization checks, and ETABS-style modal/seismic/wind response spectrum & storey drift analysis.
5. **Construction Planning & Scheduling** — CPM network scheduling (`FS`/`SS`/`FF` + lags), PERT 3-point estimates, Gantt charts, resource levelling, baseline tracking, Earned Value Management (`CPI`/`SPI`/`EAC`), and MS Project XML / PDF exports.
6. **Site Ops, QA & Safety** — Daily Progress Reports (DPR) with photo attachments, WIR/RFI/NCR logs, Concrete Pour Cards (IS-456 cube acceptance), QA checklists, and HIRA risk matrix.
7. **Surveying & Geomatics** — COGO inverse/polar/area reductions, Bowditch & Transit traverse adjustment, HI/Rise-and-Fall levelling, Delaunay/grid contours, earthwork cut/fill volumes, and CSV/SDR/GSI/DXF/PDF import/export.
8. **Specialized Civil Engineering** — IS-6403 shallow foundation bearing capacity, Rankine cantilever retaining walls, Manning drain sizing & CPHEEO WTP/STP hydraulics, IRC:73/IRC:37 highway pavement design, and ECBC/NBC-2016 thermal & ventilation checks.
9. **Indian Codes & CPWD DSR** — Reference tables, GST works contract breakdown, tender variance, RA bill generator, and RERA 70/30 escrow splits.
10. **AI Civil Engineering Copilot** — Multi-turn Gemini AI assistant with 5-key alternating pool, attached workspace context, blueprint/site photo inspection, and AI module audits.
11. **About, Firebase Auth & Cloud Datastore** — Multi-provider Firebase Authentication (Google, Apple, Email/Password, Phone SMS OTP) and Cloud Firestore per-user storage for AI chats, uploads, activity history, cloud workspaces, and community feedback.

## Local Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Add your Gemini API keys to .env (kept private & server-side)
python3 app.py
```

Open `http://localhost:5001/` in your browser (PC or Mobile).

## Firebase Configuration

- Client configuration is loaded cleanly via `FIREBASE_WEB_CONFIG` in `config.py` (or environment variables `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_PROJECT_ID`, etc.).
- Deploy Cloud Firestore Security Rules before production traffic:
  ```bash
  npx -y firebase-tools@latest deploy --only firestore:rules --project buildx-32ba8
  ```

## Running Tests

```bash
python3 -m pytest -v tests/
```

## License

Licensed under the [MIT License](LICENSE).
