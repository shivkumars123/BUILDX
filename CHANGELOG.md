# BUILDX (ConstructAI Pro Core) — Engineering Changelog

## v3.3.0 — Phase 6: Deep Grounded AI Engineering Copilot Across All Departments (2026-12-10)
### Added & Improved
- **Cross-Module Grounded AI Verification (`civil_suite/ai_engine.py`, `blueprints/ai_bp.py`):**
  - Expanded `MODULE_PROMPTS` and deterministic `build_grounded_snapshot()` across all engineering departments (`estimation`, `drawing`, `modeling`, `structural`, `planning`, `site`, `survey`, `specialized`, `indian`).
  - Added deterministic verified engineering fallback (`_build_deterministic_audit`) when external API keys hit quota/offline limits, preserving formula checks, assumptions, and code-clause citations without inventing numerical outputs.
  - Added **Grounded Site & Recovery Document Drafter** (`POST /api/ai/site-draft`, `generate_site_draft()`) supporting `dpr`, `rfi`, `ncr`, `hira`, and `recovery` drafts.
- **Unified Studio AI Actions (`static/js/site-ops.js`, `static/js/surveying.js`, `static/js/specialized-indian.js`, `static/js/ai-assistant.js`, `templates/index.html`):**
  - Added live AI review triggers and context exporters to Site Ops (`#site-ai-review-btn`, `#site-ai-draft-btn`), Surveying (`#surv-ai-review-btn`), Specialized Engineering (`#spec-ai-review-btn`), and Indian Codes (`#ind-ai-review-btn`).
  - Added unified **All Studios Combined Snapshot (`all`)** plus per-department context attachments in `#ai-attach-context`.
- **DXF-to-Estimation Production Reliability (`Procfile`, `render.yaml`, `wsgi.py`, `app.py`, `cost_engine/cost_calculator.py`, `parsers/dxf_svg_renderer.py`):**
  - Configured single-worker multi-thread Gunicorn (`--workers 1 --threads 4 --timeout 180`), lazy ML model loading clamped to `n_jobs=1`, `OMP_NUM_THREADS=1`, linear CRLF-safe DXF preview splitting, and in-process fallback eliminating 307 POST proxy replays.

## v3.2.0 — Minimalist Directory Sidebar, Universal File Router & Typography System (2026-12-10)
- Added collapsible left category sidebar (`#jk-sidebar`), minimalist `#jk-home-hub` tool directory, `#jk-universal-drop` format router, pinned favorites / recent shelves (`localStorage`), `⌘K` Command Palette (`#cmd-palette-dialog`), and unified **Inter / JetBrains Mono** typography on `#f4f0e8` daylight paper.

## v3.1.0 — BUILDX Rebrand, About Page & Firebase Auth + Firestore Feedback Portal (2026-12-10)
### Added
- **Brand Upgrade (`BUILDX`):** Rebranded platform header, titles, workspace dialogs, health metadata, and secondary templates to **BUILDX — Open Civil Engineering Ecosystem** (`SERVER_BUILD = 20261210_v3.1`).
- **About BUILDX & Feedback Tab (`#tab-about`, `/about`, `/feedback`):**
  - Added dedicated **ℹ️ About & Feedback** workspace tab plus standalone `/about` and `/feedback` routes (`blueprints/workspace_bp.py`, `templates/index.html`, `static/js/suite-core.js`).
  - Integrated modular **Firebase Web SDK (`v11.10.0`)** connected to project **`buildx-32ba8`** (`config.py`, `/api/firebase/config`, `static/js/about-feedback.js`):
    - **Firebase Authentication (`firebase/auth`):** Google Sign-In (`signInWithPopup`), Email/Password Sign-In & Sign-Up (`updateProfile`), Password Reset (`sendPasswordResetEmail`), and per-user engineering discipline profile storage in Firestore `users/{uid}`.
    - **Cloud Firestore Feedback Portal (`firebase/firestore`):** Real-time `onSnapshot` query (`feedback` collection ordered by `createdAt desc`), category/module filters, star ratings (`1–5`), KPI summary strip, and author-owned Edit (`updateDoc`) / Delete (`deleteDoc`) controls.
  - Added `firebase.json` & `.firebaserc` targeting `buildx-32ba8`, with `firestore.rules` authored via our Firestore security specialist (`firestore-rules-author`).

## v3.0.0 — Phase 5: Open IFC STEP Engine, Specialized Engineering & Indian Construction Ecosystem (2026-12-10)
### Added
- **Open BIM `.IFC` STEP Parser/Exporter, 3D Measure, 4D Scrubber, 5D Cost Ledger & Revision Diff (`civil_suite/ifc_engine.py`, `static/js/modeling-3d.js`, `blueprints/engineering_bp.py`):**
  - Added ISO-10303-21 STEP parser (`parse_ifc_file` for `.ifc` + IFC4 `.json` with millimeter unit detection) and genuine STEP `.ifc` exporter (`export_ifc_step`, `POST /api/modeling/export-ifc-step`, `POST /api/modeling/import-ifc`).
  - Added **3D Measurement tool** (`#bim-tool-measure`), live **4D Timeline Sequence slider** (`#bim-4d-slider`), rate-linked **5D Cost Ledger** (`compute_bim_5d_ledger`, `POST /api/modeling/ledger-5d`), and **Model Revision Diff (`Rev A` vs `Rev B`)** (`compute_bim_revision_diff`, `POST /api/modeling/rev-diff`).
- **Specialized Engineering Suite (`🛣️ Specialized`, `civil_suite/specialized_engine.py`, `blueprints/specialized_bp.py`):**
  - **Geotechnical (`compute_bearing_capacity_is6403`, `compute_retaining_wall`):** IS 6403:1981 shape/depth/water-table bearing capacity ($q_{nu}, q_{ns}, q_{safe}$) + immediate settlement check and Rankine cantilever retaining wall overturning, sliding & middle-third checks.
  - **Hydraulics & Treatment (`compute_hydraulics`):** Manning's open-channel & circular pipe hydraulics, Froude regime, Rational stormwater peak runoff ($Q = CiA/360$), and CPHEEO WTP/STP unit sizing.
  - **Highway & Transportation (`compute_highway`):** IRC:73 SSD, superelevation ($e = V^2/225R$), simple horizontal curve geometry, and IRC:37-2018 cumulative MSA & preliminary flexible pavement layers.
  - **Building Physics (`compute_building_physics`):** ECBC wall U-value, WWR%, and NBC-2016 natural/mechanical ventilation ACH verification + ReportLab A4 **Specialized Engineering PDF Report** (`POST /api/specialized/export-pdf`).
- **Indian Construction Ecosystem (`🇮🇳 Indian Codes & DSR`, `civil_suite/indian_standards.py`, `static/js/specialized-indian.js`):**
  - Added CPWD DSR 2023 itemized rate analysis (Material + Labour + Machinery + 15% CPOH) vs State PWD/SSR multiplier comparator (`POST /api/indian/dsr-compare`) and Excel `.xlsx` export (`POST /api/indian/dsr-excel`).
  - Added Works Contract GST (18%/12% SAC `9954`), Tender Variance/EMD/PG/RA Bill calculator, **RERA Section 4(2)(l)(D) 70/30 Escrow Compliance** checker (`POST /api/indian/tender-gst-rera`), and version-tracked Indian Standard Code & MoRTH 5th Rev benchmark hub.

## v2.9.0 — Phase 4: Construction Site Management & Surveying Studio (2026-12-10)
### Added
- **Construction Site Management Engine & DB Register (`civil_suite/site_ops.py`, `civil_suite/database.py`, `blueprints/site_bp.py`):**
  - Added owner-isolated `site_records` SQLite persistence (`DPR`, `WIR`, `RFI`, `NCR`, `POUR`, `CHK`, `HIRA`, `MAS`) plus `site_json`/`survey_json` workspace snapshots.
  - Built **DPR & Manpower** evaluator (productivity per worker, man-hours, weather delay alerts, verified JPG/PNG/WebP photo upload `POST /api/site/upload-photo`), **WIR/RFI/NCR** workflow register, **IS-456:2000 Cl. 15.4 & Table 11** Concrete Pour Card & 7/28-day Cube Testing evaluator (`MPa` or 150mm `kN` input with ±15% outlier check), **HIRA Safety Risk Matrix ($L \times S$)** + Permit-to-Work gate, Indian QA Checklist templates, and ReportLab A4 **PDF Site Report** (`POST /api/site/export-pdf`).
- **Surveying & Geomatics Studio (`civil_suite/surveying_engine.py`, `static/js/surveying.js`):**
  - Built **Bowditch (Compass) & Transit Traverse Adjustment** (WCB or Interior Left/Right angles, linear/angular misclosure, relative precision `1:N`, Shoelace polygon area/acres) and interactive traverse canvas.
  - Built **Differential Levelling & RL Sheet** (Height of Collimation & Rise-and-Fall with compulsory $\Sigma BS - \Sigma FS = \text{Last} - \text{First RL}$ arithmetic check, closing BM tolerance check & L-section profile plot).
  - Built **Total Station Importer** (CSV/TXT, Sokkia `.sdr`, Leica `.gsi`), **Delaunay TIN + Marching-Squares Contour Plotter**, exact triangular **Cut & Fill Earthwork Volume Engine** (graded formation slopes + swell/shrinkage), **COGO Inverse / Polar Stadia Calculator**, Survey `.DXF` contour export, and ReportLab A4 Landscape **Survey PDF Report**.
- **2 New Workspace Tabs (`templates/index.html`, `static/js/site-ops.js`, `static/js/surveying.js`, `static/js/workspace-projects.js`):**
  - Added **👷 Site Ops** and **🧭 Surveying** tabs seamlessly into the unified workspace bar with full project save/restore integration.

## v2.8.0 — Phase 3D: MS Project & Asta Powerproject Planning Studio (2026-12-10)
### Added
- **Advanced CPM Precedence, PERT, EVM & Resource Leveling Engine (`civil_suite/cpm_scheduler.py`, `blueprints/engineering_bp.py`):**
  - Expanded `compute_cpm` to solve `FS`, `SS`, `FF`, and `SF` links with positive/negative lag (`1SS+4`, `2FF-2`), 5/6/7-day site working calendars, **PERT 3-point probabilistic completion** (`O`, `M`, `P`, critical $\sigma$, normal CDF target probability), **Baselines (`BL0`)** delay variance, and **Earned Value Management (`PV`, `EV`, `AC`, `CV`, `SV`, `CPI`, `SPI`, `EAC`, `ETC`, `VAC`)**.
  - Added daily resource crew histogram computation and automatic precedence-safe **Resource Leveling** (`_apply_resource_leveling`), plus updated **MS Project XML** (`<Type>` & `<LinkLag>`) and **PDF Schedule Report** (`generate_schedule_pdf_bytes`, `POST /api/planning/export-pdf`).
- **MS Project + Asta Powerproject Multi-View UI (`templates/index.html`, `static/js/planning-cpm.js`):**
  - Added 4 chart views: **MS Project Gantt + Dependency Arrows + Baseline Shadows + Status Line**, **Asta Multiple-Bars-Per-Row (grouped by Zone/Floor)**, **Asta Line of Balance (Zones vs Time flow)**, and **Daily Crew Resource Histogram**.
  - Added editable WBS spreadsheet columns (`Zone/Line Row`, `PERT O–P`, `Links`, `Crew`, `Actual Cost`), Baseline Snapshot (`BL0`), Level Resources toggle, and Planned PV vs Actual AC dual S-Curve.

## v2.7.1 — Drawing Vector PDF Plotter & Clean Print Blueprint Mode (2026-12-09)
### Added
- **Scaled Vector A3/A4 PDF Blueprint Plotter (`civil_suite/dxf_generator.py`, `blueprints/engineering_bp.py`):**
  - Added `generate_cad_pdf_bytes` and `POST /api/drawing/export-pdf` supporting A3/A4 Landscape blueprints with border, Title Block (project name, defined units, scale ratio `1:N`, entity count), and crisp ReportLab vector rendering for walls, polylines, rooms, columns, doors, windows, arcs, circles, dimensions, and text.
- **Drawing Toolbar PDF & Print Buttons (`templates/index.html`, `static/js/drawing-cad.js`, `static/css/suite.css`):**
  - Added `#cad-paper-size` (`A3`/`A4`), **📄 .PDF** (`#cad-export-pdf`), and **🖨️ Print** (`#cad-print`) with clean white-paper `@media print` `#cad-print-sheet` title-blocked output, plus auto-fit bounding `viewBox` on `.SVG` exports.

## v2.7.0 — Interactive 3D Push/Pull, 2D-to-3D Extruder & AI Essential Specs Modal (2026-12-09)
### Added
- **Full 2D Drawing / DXF-to-3D Extrusion (`civil_suite/structural_engine.py`):**
  - Expanded `infer_bim_params_from_cad` to extract doors and windows alongside wall centerlines.
  - Upgraded `generate_bim_elements` with configurable architectural specs: exterior/partition wall thickness (`wall_thickness_m`, `int_wall_thickness_m`), slab thickness, plinth base (`plinth_height_m`), roof parapet (`parapet_height_m`), pitched roof tiers (`roof_type`), and 3D extruded `IfcDoor` / glazed `IfcWindow` openings.
- **Interactive 3D Push/Pull & Direct DXF→3D Modeling (`static/js/modeling-3d.js`, `templates/index.html`):**
  - Added **🔨 Push / Pull** viewport tool to drag any 3D wall/slab/column/roof height or width directly on canvas (`Shift` toggles horizontal stretch), plus numeric `dx/dy/dz/y` & `+0.3m Push / -0.3m Pull` controls in BIM Properties, `+ 3D Block`, and `↶ Undo`.
  - Added **📂 Upload 2D .DXF→3D** directly inside Modeling alongside **📐 Sync 2D CAD→3D**.
- **AI Essential Parameters Pop-Up Modal (`civil_suite/ai_engine.py`, `blueprints/ai_bp.py`):**
  - Added `suggest_bim_spec_form` (`POST /api/ai/bim-spec-form`) & `apply_bim_prompt_edits` (`POST /api/ai/bim-build`) so AI first pops open `#bim-ai-spec-dialog` pre-filled with essential floor height, outer/inner wall widths, slab thickness, plinth, parapet, door/window dimensions, and roof type before building/editing the 3D BIM model.

## v2.6.1 — CAD DXF Unit Consistency, Extents Scaling & World-Scaled Text Fix (2026-12-09)
### Fixed
- **DXF Scaling & Extents Framing (`civil_suite/dxf_generator.py`, `static/js/drawing-cad.js`):**
  - Removed the `12 px/m` minimum zoom floor in `zoomExtents()` and `8–160 px/m` wheel-zoom clamp (now `0.05–450 px/m` fit / `0.05–800 px/m` wheel) plus 2%–98% trimmed extent fallback so large architectural/site DXFs frame cleanly without clipping.
  - Added `$MEASUREMENT`-aware unitless DXF detection, `INSERT`/`DIMENSION`/`POLYLINE` expansion, and dynamic DXF layer registration in CAD Layers.
- **World-Scaled Proportional CAD Text:**
  - Parsed real `TEXT` / `MTEXT` heights in world meters (`height`) and stripped AutoCAD MTEXT formatting tags (`_clean_dxf_text`).
  - Rendered text, room labels, and dimensions proportionally to `pxPerMeter * textScale` (with zoom-out LOD culling) instead of fixed overlapping `13px` bold labels.
- **Defined Units Across Import, Drafting & Export:**
  - Added **DXF Import Unit** selector (`#cad-import-unit`: `Auto`, `mm`, `cm`, `m`, `ft`, `in`), active **Drawing Units** switcher (`#cad-unit-select`), **Text Size Scale** (`#cad-text-scale`), editable `Text Height` in Properties Inspector, **Rescale Active Geometry** tool (`#cad-rescale-btn`), and matching `$INSUNITS` DXF export (`generate_dxf_bytes(..., unit=...)`).

## v2.6.0 — Phase 3C: STAAD.Pro 2D/3D Space Frame & ETABS Upgrade (2026-12-09)
### Added
- **2D FEA Solver Enhancements & IS-800 Profiles** (`civil_suite/fea_solver.py`):
  - Added static condensation for member end **Moment Releases** (`release_start`, `release_end`), spring supports, linear trapezoidal/UVL loads (`udl_end_kn_m`), and point-along-span loads (`point_load_kn` + `point_load_ratio`) with exact deflection & discontinuity curves.
  - Added rolled Indian Standard Steel Sections (`ISMB-150..500`, `ISMC-200`, `ISA-100x100x10`) with **IS-800:2007** plastic bending, web shear, and axial capacity checks, plus `Pratt` and `Warren` truss presets.
- **3D Space Frame Matrix FEA Solver (6 DOFs/Node)** (`solve_3d_frame_fea`, `POST /api/structural/frame-3d`):
  - Exact 12×12 Euler-Bernoulli space frame stiffness formulation (`EA/L`, St. Venant torsion `GJ/L`, biaxial `EIz`, `EIy`), 3D direction-cosine transforms, parametric 3D portal wizard, BIM-to-3D-Frame import, and interactive 3D orbit canvas with deflected shape & utilization map.
- **Printable PDF Calculation Sheets** (`generate_fea_pdf_report`, `POST /api/structural/export-pdf`):
  - ReportLab A4 engineering calculation reports for STAAD 2D, STAAD 3D, and ETABS dynamic results.

## v2.5.0 — Phase 3B: Revit-Style 3D BIM & IS-2502 Modeling Studio (2026-12-09)
### Added
- **Parametric BIM, IS-2502 BBS & 3D Clash Engine** (`civil_suite/structural_engine.py`, `blueprints/engineering_bp.py`):
  - `compute_bar_bending_schedule`: Calculates IS-2502 cutting lengths, HYSD development length $L_d/\phi$ (IS-456 Cl. 26.2.1.1), bend allowances, bar counts, and weights ($d^2/162.2$) across columns, ties, beams, stirrups, cranked slabs, and pad footings.
  - `generate_bim_elements`: Builds IFC4-aligned tagged 3D elements (`IfcFooting`, `IfcColumn`, `IfcBeam`, `IfcSlab`, `IfcWall`, `IfcStair`, `IfcDistributionFlowElement`), structural grid axes (`A..Z`, `1..N`), and datum level RLs.
  - `detect_bim_clashes`: Performs 3D AABB geometric intersection detection (footing overlaps, MEP shaft vs beams/columns, stair vs beams) plus NBC-2016 beam soffit headroom clearance verification.
  - `infer_bim_params_from_cad` & `POST /api/modeling/sync-cad`: Extrudes active/imported 2D CAD Drawing entities into parametric 3D BIM dimensions and interior/exterior walls.
  - Expanded `POST /api/modeling/export-ifc` with full `IfcGrid`, `IfcBuildingStorey`, `IfcElements`, `BarBendingSchedule`, and `ClashCoordination`.
- **Interactive 3D BIM Studio UI** (`templates/index.html`, `static/js/modeling-3d.js`):
  - Added Visual Styles (`3D BIM`, `Structural`, `Exploded`, `Wireframe`), Project Browser Level filter, live Z **Section Cut** slider, Structural Axis Bubbles, click-to-inspect **BIM Properties Palette**, interactive **3D Clash Locator**, filterable **Live Element Schedules**, CSV BBS export, and one-click **5D Cost Estimation** & **4D Storey Schedule** sync buttons.

## v2.4.1 — AI Prompt-Based CAD Drawing & Imported DXF Editing (2026-12-09)
### Added
- **AI Drawing & DXF Modification Engine** (`civil_suite/ai_engine.py`, `blueprints/ai_bp.py`):
  - Upgraded `_sanitize_cad_entities` to preserve all DXF/AutoCAD entities (`polyline` with `{x, y}` vertices, `circle`, `arc` in degrees, double-line `wall` thickness, `line`, `dim`, `room`, `column`, `door`, `window`, `text`).
  - Added `_apply_cad_ops` incremental patch engine (`add`, `update`, `delete` by indices/layer/type/label, `translate_all`, `scale_all`) so AI edits modify requested elements while keeping all untouched entities in imported `.dxf` or canvas drawings intact.
  - Updated `POST /api/ai/generate-cad` to accept `existing_entities`, `mode` (`edit` / `new`), and `project_name`.
- **Drawing Studio AI Mode Selector** (`templates/index.html`, `static/js/ai-assistant.js`, `static/js/drawing-cad.js`):
  - Added `#cad-ai-mode` (`✏️ Edit Current / Imported Drawing` vs `🆕 Generate New Floor Plan`), raised `window.getCADContext(5000)` capacity for full DXF preservation, and pushed AI edits onto the CAD undo stack (`Ctrl+Z`).

## v2.4.0 — Phase 3A: AutoCAD-Style 2D CAD Studio Upgrade (2026-12-09)
### Added
- **AutoCAD-Style 2D Drafting Tools** (`static/js/drawing-cad.js`, `templates/index.html`):
  - Selection (`select`) with live **Properties Inspector** (edit layer, label, dimensions, thickness, or Delete key).
  - Additional primitives: **Polyline** (`PL`, `C` to close), **Circle** (`C`), **Double-line Architectural Wall** (`W`), plus **Modify Commands**: **Move (`M`)**, **Copy (`CO`)**, **Offset (`O`)**, **Rotate 90° (`RO`)**, **Mirror (`MI`)**.
  - **Object Snap (`OSNAP F3`)** with visual Endpoint (square), Midpoint (triangle), and Center (circle) markers alongside Grid Snap (`F9`) and Ortho (`F8`).
  - **Command Line** (`#cad-cmd-input`): Supports aliases (`L, PL, W, REC, C, COL, DR, WIN, DIM, M, CO, O, RO, MI, E, ZE, U`), direct numeric distance entry, and `@dx,dy` relative coordinates.
- **Bidirectional DXF Import/Export & SVG Export** (`civil_suite/dxf_generator.py`, `blueprints/engineering_bp.py`):
  - Added `POST /api/drawing/import-dxf` (`parse_dxf_to_cad_entities`) to open existing `.dxf` files into editable canvas geometry with `$INSUNITS` auto-scaling, plus `.SVG` vector export and enhanced `polyline`/`circle`/`arc` DXF export.

## v2.3.0 — Phase 1 Modularization & Phase 2 Persistence, Auth, Security & Theme (2026-12-09)
### Added
- **Modular Flask Blueprints (`blueprints/`)**: Split `app.py` into `workspace_bp.py`, `engineering_bp.py`, `ai_bp.py`, and `budget_bp.py`.
- **SQLite Project Persistence & Free User Accounts** (`civil_suite/database.py`, `static/js/workspace-projects.js`):
  - WAL-enabled SQLite (`data/constructai.db`) saving/restoring snapshots across all 5 modules (Drawing, 3D Modeling, Structural FEA, Planning, Estimation).
  - Free optional user accounts (`POST /api/auth/register`, `login`, `logout`, `me`) using PBKDF2-HMAC-SHA256 password hashing (`260,000` iterations) plus Guest session isolation (`owner_key`).
- **Security Hardening** (`civil_suite/security.py`, `app.py`):
  - Sliding-window IP rate limiter on `/api/ai/*` (`30/min`) and `/api/auth/*`.
  - Protected `POST /train` with `X-Admin-Token` / `RENDER` guard.
  - Persistent random `app.secret_key` (`data/.secret_key` or `FLASK_SECRET_KEY`), `HttpOnly`/`SameSite=Lax` cookies, and automated 24h TTL cleanup for `data/uploads/` and `data/reports/`.
- **Light & Dark Theme + Workspace Bar** (`static/css/suite.css`, `templates/index.html`): Added `[data-theme="dark"]` toggle and persistent Project Save/Load/New/Delete bar.

### Fixed
- Fixed SQLite `save_project` uncommitted-read issue inside `get_conn()` context and macOS LibreSSL `hashlib.scrypt` compatibility by using `pbkdf2:sha256:260000`.
- Removed dead workspace clutter (`{app`, `parsers/dxf_parser.py.bak`, `parsers/dxf_parser.py.bak3`).

## v2.2.0 — Phase 1 Stabilization, Chrome Tab Fix & AI Integration (2026-12-09)
### Fixed
- **Chrome Tab Switching & Layout Fix**: Replaced `hidden="until-found"` + overlapping `grid-area: 1 / 1` stacking with deterministic `[hidden] { display: none !important; }` layout, explicit `role="tablist"`/`role="tab"`, delegated tab click handling, `ResizeObserver` canvas redraw triggers on all Drawing/3D/Planning/FEA viewports, and cache-busting asset URLs (`SEND_FILE_MAX_AGE_DEFAULT = 0`).
- **DXF Upload Validation**: Removed browser-blocked `required` attribute on hidden `#file-input`; added visible validation prompt on `#drop-zone`.
- **Rate & Cost Engine Bugs**:
  - Restored commented-out rate keys in `config.py` (`steel_high`, `door_panel`, `door_upvc`, `door`).
  - Fixed `CostCalculator.estimate()` so `include_gst=False` properly zeros GST amounts and exposes `include_gst`.
  - Updated `BOQGenerator.generate()` to apply regional/spec multipliers (`load_rates(region, spec)`) and include `ML Market Calibration Adjustment` so BOQ sums reconcile with `total_cost`.
  - Added persistent custom rate overrides (`data/rates/custom_rates.json`) and `POST /api/rates/reset`, and updated `templates/rates_manager.html` to load live rates from `/api/rates`.
  - Fixed Quick Estimate carbon, standalone Carbon, and Value Engineering JSON key mismatches in `static/js/suite-core.js`.
- **Automated Verification (`tests/`)**: Added 11 `pytest` tests verifying fixed-fixed beam statics, cantilever deflection, ETABS modal/drift limits, IS-456 bounds, GST toggling, BOQ reconciliation, CPM critical path, DXF round-trip parsing, and Flask routes/security.

### Added
- **5-Key Alternating Gemini AI Engine** (`civil_suite/ai_engine.py`): Thread-safe round-robin across `GEMINI_API_KEY_1..5` stored securely in `.env` with automatic failover and `/api/ai/status`, `/api/ai/ask` (with multimodal blueprint/site photo support), `/api/ai/analyze-context`, and `/api/ai/generate-cad`.
- **AI Assistant Tab & In-Module AI Reviews**: Added `🤖 AI Assistant` workspace plus contextual AI review buttons inside Estimation, Drawing (including Text-to-CAD generation), Modeling, Structural Analysis (STAAD & ETABS), and Planning.

## v2.1.0 — Unified Civil Suite & Structural FEA (2026-12-09)
- Unified Estimation hub + added 2D CAD Drawing (`drawing-cad.js`, `dxf_generator.py`), 3D BIM & Preliminary IS-456 Modeling (`modeling-3d.js`, `structural_engine.py`), Planning Gantt & CPM (`planning-cpm.js`, `cpm_scheduler.py`), and Structural Analysis (`structural-fea.js`, `fea_solver.py` Direct Stiffness 2D Frame FEA + ETABS modal/seismic/wind).
- Added Render deployment configuration (`wsgi.py`, `render.yaml`, `Procfile`, `.gitignore`) and upload/download path hardening.
