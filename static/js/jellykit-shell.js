/* BUILDX JellyKit-Style Unified Directory, Category Sidebar, Cmd+K Palette & Universal File Drop */
(() => {
  'use strict';

  const FAVORITES_KEY = 'buildx_favorites_v1';
  const RECENT_KEY = 'buildx_recent_v1';
  const HUB_COLLAPSED_KEY = 'buildx_hub_collapsed_v1';
  const SIDEBAR_COLLAPSED_KEY = 'buildx_sidebar_collapsed_v1';

  const CATEGORY_META = {
    all: { label: 'All Tools', accent: '#1d4ed8' },
    estimation: { label: 'Estimation & BOQ', tabId: 'tab-estimation', accent: '#2563eb' },
    drawing: { label: '2D CAD Drafting', tabId: 'tab-drawing', accent: '#0284c7' },
    modeling: { label: '3D BIM & IFC', tabId: 'tab-modeling', accent: '#7c3aed' },
    structural: { label: 'STAAD & ETABS', tabId: 'tab-structural', accent: '#dc2626' },
    planning: { label: 'Planning & CPM', tabId: 'tab-planning', accent: '#059669' },
    site: { label: 'Site Ops & QA', tabId: 'tab-site', accent: '#d97706' },
    survey: { label: 'Surveying', tabId: 'tab-survey', accent: '#0d9488' },
    specialized: { label: 'Geo · Water · Roads', tabId: 'tab-specialized', accent: '#0f766e' },
    indian: { label: 'Indian Codes & DSR', tabId: 'tab-indian-codes', accent: '#c2410c' },
    ai: { label: 'AI & Cloud', tabId: 'tab-ai', accent: '#4f46e5' },
    about: { label: 'About & Feedback', tabId: 'tab-about', accent: '#334155' }
  };

  /**
   * Complete catalog of BUILDX capabilities mapped to live UI targets.
   * Every item launches an implemented feature inside the unified dashboard.
   */
  const BUILDX_CATALOG = [
    // Estimation & BOQ
    { id: 'est-dxf', num: '01', cat: 'estimation', icon: '📊', title: 'DXF Auto-Takeoff & BOQ', desc: 'Parse AutoCAD DXF plans into ML + IS-456 quantities, rates & Excel/PDF BOQ.', tabId: 'tab-estimation', subSelector: '[data-est-sub="dxf"]', keywords: 'dxf boq quantity takeoff estimate excel pdf ml' },
    { id: 'est-quick', num: '02', cat: 'estimation', icon: '⚡', title: 'Quick Cost Estimator', desc: 'Instant plinth-area building cost & material breakup without uploading a DXF.', tabId: 'tab-estimation', subSelector: '[data-est-sub="quick"]', keywords: 'quick cost estimate plinth area cement steel bricks' },
    { id: 'est-carbon', num: '03', cat: 'estimation', icon: '🌱', title: 'Embodied Carbon (ICE v3.0)', desc: 'Calculate tCO2e emissions across cement, reinforcement, brickwork & finishes.', tabId: 'tab-estimation', subSelector: '[data-est-sub="carbon"]', keywords: 'carbon footprint co2 ice sustainable value engineering' },
    { id: 'est-ve', num: '04', cat: 'estimation', icon: '💡', title: 'Value Engineering Advisor', desc: 'Compare alternative mixes, fly-ash blends & structural optimizations for savings.', tabId: 'tab-estimation', subSelector: '[data-est-sub="carbon"]', keywords: 'value engineering cost saving alternatives' },
    { id: 'est-budget', num: '05', cat: 'estimation', icon: '💰', title: 'Budget & AI Optimiser', desc: 'Track target budget variance and generate AI-driven cost optimization plans.', tabId: 'tab-estimation', subSelector: '[data-est-sub="budget"]', keywords: 'budget variance cost control ai optimiser' },
    { id: 'est-house-calc', num: '06', cat: 'estimation', icon: '🏠', title: 'Interactive House Cost Calc', desc: 'Room-by-room residential construction cost breakdown by quality finish.', tabId: 'tab-estimation', subSelector: '[data-est-sub="budget"]', keywords: 'house cost calculator residential finishing' },
    { id: 'est-rates', num: '07', cat: 'estimation', icon: '🛠️', title: 'Rate Manager & Benchmarks', desc: 'Edit live cement/steel/labour rates, view ML accuracy & CPWD benchmarks API.', tabId: 'tab-estimation', subSelector: '[data-est-sub="tools"]', keywords: 'market rates price list ml accuracy benchmarks api' },
    { id: 'est-erp', num: '08', cat: 'estimation', icon: '🔗', title: 'ERP / BIM Integrations', desc: 'REST hooks & UltraTech, Revit/BIM360, MS Project XML and ICE Carbon APIs.', tabId: 'tab-estimation', subSelector: '[data-est-sub="integrations"]', keywords: 'integrations revit rest api ultratech ms project' },

    // 2D CAD Drafting
    { id: 'cad-draft', num: '09', cat: 'drawing', icon: '📐', title: '2D Parametric CAD Canvas', desc: 'AutoCAD-style walls, polylines, columns, doors, OSNAP (F3) & Ortho (F8).', tabId: 'tab-drawing', focusSelector: '#cad-cmd-input', keywords: '2d cad draw wall pline rec column door osnap ortho' },
    { id: 'cad-ai', num: '10', cat: 'drawing', icon: '✨', title: 'AI Text-to-CAD & Plan Edit', desc: 'Generate or modify 2D floor plans using natural language prompts.', tabId: 'tab-drawing', focusSelector: '#cad-ai-prompt', keywords: 'ai text to cad generate floor plan edit prompt 2bhk 3bhk' },
    { id: 'cad-dxf-in', num: '11', cat: 'drawing', icon: '📂', title: 'Smart .DXF Importer', desc: 'Import external DXF drawings with $INSUNITS detection and text scaling.', tabId: 'tab-drawing', focusSelector: '#cad-import-dxf', keywords: 'import dxf units scale autocad drawing' },
    { id: 'cad-plot-pdf', num: '12', cat: 'drawing', icon: '🖨️', title: 'CAD Titleblock .PDF & Print', desc: 'Plot scaled architectural drawings to A4/A3/A1 PDF, .DXF, .SVG or .PNG.', tabId: 'tab-drawing', focusSelector: '#cad-export-pdf', keywords: 'export pdf print plot svg png dxf titleblock' },
    { id: 'cad-presets', num: '13', cat: 'drawing', icon: '🗂️', title: 'Architectural Plan Presets', desc: 'Load instant residential & commercial 2D CAD templates for rapid editing.', tabId: 'tab-drawing', focusSelector: '#cad-preset-select', keywords: 'presets floor plan template studio sample' },
    { id: 'cad-layers', num: '14', cat: 'drawing', icon: '🎛️', title: 'CAD Layers & Properties', desc: 'Toggle wall/furniture/dimension visibility, rescale and inspect entities.', tabId: 'tab-drawing', focusSelector: '#cad-layers-list', keywords: 'layers properties rescale entity inspector' },

    // 3D BIM & IFC
    { id: 'bim-orbit', num: '15', cat: 'modeling', icon: '🏗️', title: '3D BIM Viewport & Push/Pull', desc: 'Orbit 3D buildings, push/pull element heights & toggle storeys or sections.', tabId: 'tab-modeling', focusSelector: '#bim-tool-pushpull', keywords: '3d bim viewport push pull height section cut orbit' },
    { id: 'bim-ai-3d', num: '16', cat: 'modeling', icon: '🪄', title: 'AI 2D→3D Building Builder', desc: 'Interactive G+N extrusion wizard for storey height, wall width, plinth & parapet.', tabId: 'tab-modeling', clickSelector: '#bim-ai-open-btn', keywords: 'ai convert 2d to 3d bim wizard plinth parapet slab' },
    { id: 'bim-dxf-3d', num: '17', cat: 'modeling', icon: '🧱', title: '.DXF & Active CAD to 3D', desc: 'Extrude the active 2D CAD plan or an uploaded .DXF straight into 3D walls.', tabId: 'tab-modeling', focusSelector: '#bim-sync-cad', keywords: 'sync cad dxf to 3d extrude walls' },
    { id: 'bim-ifc', num: '18', cat: 'modeling', icon: '🌐', title: 'Open & Export ISO .IFC / .OBJ', desc: 'Load external STEP .IFC / JSON models and export ISO-10303-21 STEP IFC.', tabId: 'tab-modeling', focusSelector: '#bim-upload-ifc-btn', keywords: 'ifc step obj open export interoperability' },
    { id: 'bim-design', num: '19', cat: 'modeling', icon: '🧮', title: 'IS-456 Member Design', desc: 'Automated RCC beam, column, slab & isolated footing design calculations.', tabId: 'tab-modeling', subSelector: '[data-bim-sub="design"]', keywords: 'is456 rcc beam column slab footing design' },
    { id: 'bim-bbs', num: '20', cat: 'modeling', icon: '📏', title: 'Bar Bending Schedule (IS-2502)', desc: 'Cutting lengths, lap allowances, cranked bars and steel tonnage schedules.', tabId: 'tab-modeling', subSelector: '[data-bim-sub="bbs"]', keywords: 'bbs bar bending schedule is2502 rebar steel' },
    { id: 'bim-clash', num: '21', cat: 'modeling', icon: '⚠️', title: 'Clash Detection & 4D/5D', desc: 'Detect beam-column-MEP interferences, simulate 4D sequence & 5D cost.', tabId: 'tab-modeling', subSelector: '[data-bim-sub="clashes"]', keywords: 'clash detection 4d sequence 5d cost schedule' },

    // Structural FEA (STAAD & ETABS)
    { id: 'str-fea2d', num: '22', cat: 'structural', icon: '🔬', title: 'STAAD 2D Frame & Truss FEA', desc: 'Direct stiffness matrix solver for BMD, SFD, axial force & deflected shape.', tabId: 'tab-structural', subSelector: '[data-str-sub="fea"]', keywords: 'staad 2d frame truss fea bmd sfd stiffness matrix' },
    { id: 'str-fea3d', num: '23', cat: 'structural', icon: '🧊', title: 'STAAD 3D Space Frame (6-DOF)', desc: '6-DOF/node 3D matrix analysis with biaxial Mz/My moments & base reactions.', tabId: 'tab-structural', subSelector: '[data-str-sub="fea3d"]', keywords: 'staad 3d space frame 6dof biaxial reactions' },
    { id: 'str-etabs', num: '24', cat: 'structural', icon: '🏢', title: 'ETABS Seismic, Wind & Modal', desc: 'Multi-storey IS-1893 response spectrum, IS-875 wind drift & mode shapes.', tabId: 'tab-structural', subSelector: '[data-str-sub="etabs"]', keywords: 'etabs modal seismic is1893 wind is875 drift storey' },
    { id: 'str-pdf', num: '25', cat: 'structural', icon: '📄', title: 'FEA PDF Calc Sheet', desc: 'Export solved structural reactions, member forces & utilization ratios to PDF.', tabId: 'tab-structural', subSelector: '[data-str-sub="fea"]', focusSelector: '#fea-export-pdf', keywords: 'structural report pdf calc sheet' },

    // Planning & CPM
    { id: 'plan-gantt', num: '26', cat: 'planning', icon: '📅', title: 'CPM Network & Gantt Studio', desc: 'MS Project / Asta schedule with FS/SS/FF/SF lags & red critical path.', tabId: 'tab-planning', focusSelector: '#plan-preset', keywords: 'cpm gantt critical path ms project asta schedule wbs' },
    { id: 'plan-pert', num: '27', cat: 'planning', icon: '🎯', title: 'PERT Probability Analyzer', desc: 'Optimistic / Most Likely / Pessimistic duration target confidence check.', tabId: 'tab-planning', focusSelector: '#plan-pert-target', keywords: 'pert three point estimate completion probability' },
    { id: 'plan-evm', num: '28', cat: 'planning', icon: '📈', title: 'Baseline BL0 & EVM (CPI/SPI)', desc: 'Save project baselines, track slip variance and compute PV/EV/AC curves.', tabId: 'tab-planning', focusSelector: '#plan-set-baseline', keywords: 'evm earned value cpi spi baseline delay s curve' },
    { id: 'plan-res', num: '29', cat: 'planning', icon: '⚖️', title: 'Crew Levelling & .XML Export', desc: 'Auto-level non-critical activities to crew caps and export MS Project .XML.', tabId: 'tab-planning', focusSelector: '#plan-level-btn', keywords: 'resource levelling crew xml csv pdf planning' },

    // Site Ops & QA
    { id: 'site-dpr', num: '30', cat: 'site', icon: '📋', title: 'Daily Progress Report (DPR)', desc: 'Log site manpower, machinery hours, daily progress & attach site photos.', tabId: 'tab-site', subSelector: '[data-site-sub="dpr"]', keywords: 'dpr daily progress report manpower site photo' },
    { id: 'site-qalog', num: '31', cat: 'site', icon: '📝', title: 'WIR / RFI / NCR Tracker', desc: 'Manage Work Inspection Requests, RFIs and Non-Conformance closeouts.', tabId: 'tab-site', subSelector: '[data-site-sub="qalog"]', keywords: 'wir rfi ncr non conformance qa inspection' },
    { id: 'site-pour', num: '32', cat: 'site', icon: '🧱', title: 'Pour Cards & Cube Tests', desc: 'Record concrete batch grades, slump tests, pour checks & 7/28-day MPa.', tabId: 'tab-site', subSelector: '[data-site-sub="pour"]', keywords: 'pour card concrete cube strength slump grade' },
    { id: 'site-hira', num: '33', cat: 'site', icon: '🦺', title: 'QA Checklists & HIRA Safety', desc: 'Run pre-pour checklists & Hazard Identification / Risk Assessment logs.', tabId: 'tab-site', subSelector: '[data-site-sub="hira"]', keywords: 'hira risk safety checklist quality inspection' },

    // Surveying & Geomatics
    { id: 'surv-trav', num: '34', cat: 'survey', icon: '🧭', title: 'Traverse Adjustment', desc: 'Compute Bowditch & Transit linear closure adjustments with live traverse plot.', tabId: 'tab-survey', subSelector: '[data-surv-sub="traverse"]', keywords: 'traverse bowditch transit survey bearing closure' },
    { id: 'surv-lvl', num: '35', cat: 'survey', icon: '📏', title: 'Levelling & RL Sheet', desc: 'Rise & Fall / Height of Instrument reduced levels with arithmetic checks.', tabId: 'tab-survey', subSelector: '[data-surv-sub="levelling"]', keywords: 'levelling reduced level rl backsight foresight' },
    { id: 'surv-ew', num: '36', cat: 'survey', icon: '⛰️', title: 'Contours & Cut/Fill Earthwork', desc: 'Spot-level contour plot and prismoidal / grid excavation & fill volumes.', tabId: 'tab-survey', subSelector: '[data-surv-sub="earthwork"]', keywords: 'contour cut fill earthwork volume excavation' },
    { id: 'surv-cogo', num: '37', cat: 'survey', icon: '🧮', title: 'COGO & Stadia Tacheometry', desc: 'Forward/inverse coordinates, stadia distance-RL and polygon area math.', tabId: 'tab-survey', subSelector: '[data-surv-sub="cogo"]', keywords: 'cogo stadia coordinates bearing polygon' },
    { id: 'surv-ts', num: '38', cat: 'survey', icon: '📂', title: 'Total Station .CSV/.SDR/.GSI', desc: 'Upload field Total Station files and export coordinated survey .DXF & .PDF.', tabId: 'tab-survey', subSelector: '[data-surv-sub="traverse"]', focusSelector: '#surv-export-dxf', keywords: 'total station csv sdr gsi xyz import export dxf' },

    // Specialized Engineering
    { id: 'spec-geo', num: '39', cat: 'specialized', icon: '🪨', title: 'Geotech & Retaining Wall', desc: 'Terzaghi safe bearing capacity & overturning/sliding checks for walls.', tabId: 'tab-specialized', subSelector: '[data-spec-sub="geotech"]', keywords: 'geotech bearing capacity terzaghi retaining wall soil' },
    { id: 'spec-hyd', num: '40', cat: 'specialized', icon: '💧', title: 'Hydraulics & WTP/STP Sizing', desc: 'Manning open channel, Darcy/Hazen pipe velocity & treatment tank sizing.', tabId: 'tab-specialized', subSelector: '[data-spec-sub="hydraulics"]', keywords: 'hydraulics manning pipe flow wtp stp sewerage' },
    { id: 'spec-hwy', num: '41', cat: 'specialized', icon: '🛣️', title: 'Highway Curves & IRC:37', desc: 'Vertical/horizontal stopping sight curves & IRC:37 flexible pavement MSA.', tabId: 'tab-specialized', subSelector: '[data-spec-sub="highway"]', keywords: 'highway irc 37 pavement curves msa road' },
    { id: 'spec-phy', num: '42', cat: 'specialized', icon: '🌬️', title: 'Building Physics & Ventilation', desc: 'Composite wall U-value, thermal transmittance & air-changes-per-hour check.', tabId: 'tab-specialized', subSelector: '[data-spec-sub="physics"]', keywords: 'building physics u value energy ventilation thermal' },

    // Indian Construction Ecosystem
    { id: 'ind-dsr', num: '43', cat: 'indian', icon: '📊', title: 'CPWD DSR & State SOR', desc: 'Compare CPWD DSR 2023 rates against State PWD schedules and export .XLSX.', tabId: 'tab-indian-codes', subSelector: '[data-ind-sub="dsr"]', keywords: 'cpwd dsr state sor pwd schedule rates xlsx' },
    { id: 'ind-tender', num: '44', cat: 'indian', icon: '🧾', title: 'GST, Tendering & RERA', desc: 'Works contract GST splits, BOQ tendering summaries & RERA escrow stages.', tabId: 'tab-indian-codes', subSelector: '[data-ind-sub="tender"]', keywords: 'gst tendering rera construction bill india' },
    { id: 'ind-codes', num: '45', cat: 'indian', icon: '📚', title: 'IS Code & MoRTH Register', desc: 'Curated index of IS-456, 800, 1893, 875, 2502 and MoRTH highway clauses.', tabId: 'tab-indian-codes', subSelector: '[data-ind-sub="codes"]', keywords: 'is codes morth editions standards reference' },
    { id: 'ind-cost-idx', num: '46', cat: 'indian', icon: '📈', title: 'Regional Cost Index Adj.', desc: 'Apply city/district cost index multipliers across BOQ schedule line items.', tabId: 'tab-indian-codes', subSelector: '[data-ind-sub="dsr"]', focusSelector: '#ind-cost-index', keywords: 'cost index city multiplier dsr variance' },

    // AI Copilot & Cloud Vault
    { id: 'ai-chat', num: '47', cat: 'ai', icon: '🤖', title: 'Gemini 5-Key Engineering Chat', desc: 'Context-aware civil engineering assistant using your active CAD, BIM & FEA.', tabId: 'tab-ai', focusSelector: '#ai-prompt-input', keywords: 'ai copilot gemini assistant chat context' },
    { id: 'ai-vision', num: '48', cat: 'ai', icon: '👁️', title: 'Blueprint & Photo Vision AI', desc: 'Upload floor plan snapshots or site photos for instant AI inspection.', tabId: 'tab-ai', focusSelector: '#ai-image-input', keywords: 'ai vision image blueprint photo inspect' },
    { id: 'ai-presets', num: '49', cat: 'ai', icon: '⚡', title: 'IS-456 / M25 / NBC Prompts', desc: 'One-tap reference prompts for IS-456 detailing, IS-10262 M25 & NBC-2016.', tabId: 'tab-ai', focusSelector: '#ai-balancer-strip', keywords: 'm25 is10262 nbc 2016 is456 mix design' },
    { id: 'ai-vault', num: '50', cat: 'ai', icon: '☁️', title: 'Firebase Cloud History Vault', desc: 'Review synced AI chats, DXF/IFC/photo uploads, tool runs & cloud projects.', action: () => document.getElementById('open-cloud-history-btn')?.click(), keywords: 'firebase cloud history uploads sessions firestore' },
    { id: 'ai-new-chat', num: '51', cat: 'ai', icon: '💬', title: 'Saved AI Chat Sessions', desc: 'Switch between or start new cloud-persisted engineering conversations.', tabId: 'tab-ai', focusSelector: '#ai-session-select', keywords: 'saved chats session history firestore' },
    { id: 'ai-site-draft', num: '52', cat: 'ai', icon: '✍️', title: 'AI Site & Recovery Drafter', desc: 'Generate grounded DPR, RFI, NCR, HIRA safety & CPM delay recovery drafts.', action: () => window.runAIDraftGenerator?.('dpr', window.getSiteAIContext?.(), 'AI Site Document Drafter'), keywords: 'ai draft dpr rfi ncr hira recovery method statement' },

    // About & Community
    { id: 'abt-mission', num: '53', cat: 'about', icon: 'ℹ️', title: 'About BUILDX Mission', desc: 'Learn the free-for-all civil software philosophy and engineering roadmap.', tabId: 'tab-about', keywords: 'about mission free civil software buildx' },
    { id: 'abt-auth', num: '54', cat: 'about', icon: '🔐', title: 'Sign In (Google / Apple / SMS)', desc: 'Connect Email, Google, Apple, or Phone OTP for cross-device Firebase sync.', action: () => document.getElementById('auth-open-btn')?.click(), keywords: 'login sign in account google apple phone otp firebase' },
    { id: 'abt-feedback', num: '55', cat: 'about', icon: '🚀', title: 'Feedback & Feature Board', desc: 'Vote on upcoming civil tools or submit bug reports straight to Firestore.', tabId: 'tab-about', focusSelector: '#fb-title', keywords: 'feedback bug report feature request board' }
  ];

  const state = {
    category: 'all',
    query: '',
    favorites: new Set(),
    recent: [],
    cmdActiveIdx: 0,
    cmdFiltered: BUILDX_CATALOG.slice()
  };

  function readStorageArray(key) {
    try {
      const parsed = JSON.parse(localStorage.getItem(key) || '[]');
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  }

  function saveStorageArray(key, arr) {
    try { localStorage.setItem(key, JSON.stringify(arr)); } catch (_) {}
  }

  function findTool(id) {
    return BUILDX_CATALOG.find((t) => t.id === id);
  }

  function isMobileViewport() {
    return window.matchMedia('(max-width: 1079px)').matches;
  }

  /* ── Sidebar Drawer & Collapse ───────────────────────────────────────── */
  const appShell = document.getElementById('app-shell');
  const workspaceCol = document.querySelector('.app-workspace-col');
  const sidebar = document.getElementById('jk-sidebar');
  const backdrop = document.getElementById('jk-sidebar-backdrop');
  const sidebarToggleBtn = document.getElementById('jk-sidebar-toggle');
  const sidebarCloseBtn = document.getElementById('jk-sidebar-close-btn');

  function setMobileDrawer(open) {
    if (!sidebar || !backdrop) return;
    const isOpen = !!open && isMobileViewport();
    sidebar.classList.toggle('open', isOpen);
    backdrop.hidden = !isOpen;
    if (workspaceCol) workspaceCol.inert = isOpen;
    if (sidebarToggleBtn) sidebarToggleBtn.setAttribute('aria-expanded', String(isOpen));
    if (isOpen && sidebarCloseBtn) sidebarCloseBtn.focus({ preventScroll: true });
  }

  function toggleSidebar() {
    if (isMobileViewport()) {
      setMobileDrawer(!sidebar?.classList.contains('open'));
      return;
    }
    if (!appShell) return;
    const collapsed = appShell.classList.toggle('sidebar-collapsed');
    try { localStorage.setItem(SIDEBAR_COLLAPSED_KEY, collapsed ? '1' : '0'); } catch (_) {}
    if (sidebarToggleBtn) sidebarToggleBtn.setAttribute('aria-expanded', String(!collapsed));
  }

  try {
    if (!isMobileViewport() && localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1' && appShell) {
      appShell.classList.add('sidebar-collapsed');
      if (sidebarToggleBtn) sidebarToggleBtn.setAttribute('aria-expanded', 'false');
    }
  } catch (_) {}

  sidebarToggleBtn?.addEventListener('click', toggleSidebar);
  sidebarCloseBtn?.addEventListener('click', () => setMobileDrawer(false));
  backdrop?.addEventListener('click', () => setMobileDrawer(false));

  window.addEventListener('resize', () => {
    if (!isMobileViewport()) {
      sidebar?.classList.remove('open');
      if (backdrop) backdrop.hidden = true;
      if (workspaceCol) workspaceCol.inert = false;
    }
  }, { passive: true });

  /* ── Hub Collapse & Mode Sync ────────────────────────────────────────── */
  const homeHub = document.getElementById('jk-home-hub');
  const hubToggleBtn = document.getElementById('jk-hub-toggle-btn');
  const focusBtn = document.getElementById('jk-focus-btn');

  function setHubCollapsed(collapsed, persist = true) {
    if (!homeHub) return;
    homeHub.classList.toggle('is-collapsed', !!collapsed);
    if (hubToggleBtn) {
      hubToggleBtn.setAttribute('aria-expanded', String(!collapsed));
      hubToggleBtn.textContent = collapsed ? '▸ Show Directory' : '▾ Hide Directory';
    }
    if (persist) {
      try { localStorage.setItem(HUB_COLLAPSED_KEY, collapsed ? '1' : '0'); } catch (_) {}
    }
  }

  function syncFocusBtnLabel() {
    if (!focusBtn) return;
    const isScroll = document.body.classList.contains('vertical-scroll-mode');
    focusBtn.textContent = isScroll ? '🎯 Focus Studio' : '📜 Scroll All View';
  }

  hubToggleBtn?.addEventListener('click', () => {
    setHubCollapsed(!homeHub?.classList.contains('is-collapsed'));
  });

  focusBtn?.addEventListener('click', () => {
    const isScroll = document.body.classList.contains('vertical-scroll-mode');
    window.setSuiteLayoutMode?.(isScroll ? 'tabs' : 'scroll');
    syncFocusBtnLabel();
  });

  window.addEventListener('suite:layoutmode', syncFocusBtnLabel);

  /* ── Favorites & Recent Persistence ──────────────────────────────────── */
  function loadPersonalLists() {
    readStorageArray(FAVORITES_KEY).forEach((id) => {
      if (findTool(id)) state.favorites.add(id);
    });
    if (state.favorites.size === 0) {
      ['est-dxf', 'cad-ai', 'bim-ai-3d', 'str-fea2d', 'plan-gantt'].forEach((id) => state.favorites.add(id));
    }
    state.recent = readStorageArray(RECENT_KEY).filter((id) => !!findTool(id)).slice(0, 8);
    updatePersonalBadges();
  }

  function recordRecent(id) {
    if (!findTool(id)) return;
    state.recent = [id, ...state.recent.filter((x) => x !== id)].slice(0, 8);
    saveStorageArray(RECENT_KEY, state.recent);
    updatePersonalBadges();
    renderPersonalShelves();
  }

  function toggleFavorite(id) {
    if (!findTool(id)) return;
    if (state.favorites.has(id)) state.favorites.delete(id);
    else state.favorites.add(id);
    saveStorageArray(FAVORITES_KEY, Array.from(state.favorites));
    updatePersonalBadges();
    renderPersonalShelves();
    renderDirectoryGrid();
  }

  function updatePersonalBadges() {
    const countAll = document.getElementById('jk-count-all');
    const countRec = document.getElementById('jk-count-recent');
    const countFav = document.getElementById('jk-count-favs');
    if (countAll) countAll.textContent = String(BUILDX_CATALOG.length);
    if (countRec) countRec.textContent = String(state.recent.length);
    if (countFav) countFav.textContent = String(state.favorites.size);
    document.querySelectorAll('#jk-sidebar .jk-nav-item[data-jk-tab]').forEach((btn) => {
      const tabId = btn.dataset.jkTab;
      const badge = btn.querySelector('.jk-nav-count');
      const catEntry = Object.values(CATEGORY_META).find((m) => m.tabId === tabId);
      if (badge && catEntry) {
        const catKey = Object.keys(CATEGORY_META).find((k) => CATEGORY_META[k] === catEntry);
        const cnt = BUILDX_CATALOG.filter((t) => t.cat === catKey).length;
        badge.textContent = String(cnt);
      }
    });
  }

  /* ── Launching Any BUILDX Tool Cleanly ───────────────────────────────── */
  function launchTool(toolOrId) {
    const tool = typeof toolOrId === 'string' ? findTool(toolOrId) : toolOrId;
    if (!tool) return;
    recordRecent(tool.id);
    setMobileDrawer(false);
    markSidebarActive(null, tool.tabId);

    if (typeof tool.action === 'function') {
      tool.action();
      return;
    }

    if (tool.tabId) {
      window.selectSuiteTab?.(tool.tabId, { focusTab: false, updateHash: true });
      const panelId = tool.tabId.replace(/^tab-/, 'panel-');
      const panelEl = document.getElementById(panelId);

      if (tool.subSelector && panelEl) {
        const subBtn = panelEl.querySelector(tool.subSelector);
        if (subBtn) subBtn.click();
      }
      if (tool.clickSelector) {
        setTimeout(() => document.querySelector(tool.clickSelector)?.click(), 80);
      }
      if (tool.focusSelector) {
        setTimeout(() => {
          const target = document.querySelector(tool.focusSelector);
          if (target) {
            target.scrollIntoView({ behavior: 'smooth', block: 'center' });
            if (typeof target.focus === 'function') target.focus({ preventScroll: true });
          }
        }, 120);
      }
    }
  }

  /* ── Sidebar Highlight & Overview Jumps ──────────────────────────────── */
  function markSidebarActive(viewName, tabId) {
    document.querySelectorAll('#jk-sidebar .jk-nav-item').forEach((btn) => {
      const matchView = viewName && btn.dataset.jkView === viewName;
      const matchTab = !viewName && tabId && btn.dataset.jkTab === tabId;
      btn.classList.toggle('active', Boolean(matchView || matchTab));
    });
  }

  document.querySelectorAll('#jk-sidebar .jk-nav-item[data-jk-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.jkView || 'home';
      state.category = view === 'recent' ? 'recent' : view === 'favorites' ? 'favorites' : 'all';
      markSidebarActive(view, null);
      setHubCollapsed(false);
      renderCategoryPills();
      renderDirectoryGrid();
      setMobileDrawer(false);
      if (homeHub) {
        homeHub.hidden = false;
        homeHub.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
  });

  document.querySelectorAll('#jk-sidebar .jk-nav-item[data-jk-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tabId = btn.dataset.jkTab;
      if (!tabId) return;
      markSidebarActive(null, tabId);
      setMobileDrawer(false);
      window.selectSuiteTab?.(tabId, { focusTab: false, updateHash: true });
    });
  });

  window.addEventListener('suite:tabchange', (e) => {
    const tabId = e?.detail?.tabId;
    if (tabId) markSidebarActive(null, tabId);
  });

  /* ── Directory Rendering (Personal Shelves, Pills & Grid) ──────────────── */
  function renderPersonalShelves() {
    const wrap = document.getElementById('jk-pinned-recent-wrap');
    const favSec = document.getElementById('jk-favorites-section');
    const favRow = document.getElementById('jk-favorites-row');
    const recSec = document.getElementById('jk-recent-section');
    const recRow = document.getElementById('jk-recent-row');
    if (!wrap || !favRow || !recRow || !favSec || !recSec) return;

    const favTools = Array.from(state.favorites).map(findTool).filter(Boolean);
    const recTools = state.recent.map(findTool).filter(Boolean);

    favRow.replaceChildren();
    favTools.slice(0, 8).forEach((t) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'jk-mini-pill';
      btn.innerHTML = `<span aria-hidden="true">${t.icon}</span><span>${escapeHtml(t.title)}</span>`;
      btn.addEventListener('click', () => launchTool(t));
      favRow.appendChild(btn);
    });
    favSec.hidden = favTools.length === 0;

    recRow.replaceChildren();
    recTools.forEach((t) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'jk-mini-pill';
      btn.innerHTML = `<span aria-hidden="true">${t.icon}</span><span>${escapeHtml(t.title)}</span>`;
      btn.addEventListener('click', () => launchTool(t));
      recRow.appendChild(btn);
    });
    recSec.hidden = recTools.length === 0;
    wrap.hidden = favSec.hidden && recSec.hidden;
  }

  function renderCategoryPills() {
    const host = document.getElementById('jk-cat-pills');
    if (!host) return;
    host.replaceChildren();

    const filters = [
      { key: 'all', label: `All (${BUILDX_CATALOG.length})` },
      { key: 'favorites', label: `★ Pinned (${state.favorites.size})` },
      { key: 'recent', label: `🕘 Recent (${state.recent.length})` },
      ...Object.keys(CATEGORY_META)
        .filter((k) => k !== 'all')
        .map((k) => {
          const cnt = BUILDX_CATALOG.filter((t) => t.cat === k).length;
          return { key: k, label: `${CATEGORY_META[k].label} (${cnt})` };
        })
    ];

    filters.forEach((f) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'jk-cat-pill' + (state.category === f.key ? ' active' : '');
      btn.textContent = f.label;
      btn.addEventListener('click', () => {
        state.category = f.key;
        renderCategoryPills();
        renderDirectoryGrid();
      });
      host.appendChild(btn);
    });
  }

  function filterCatalog(cat, queryText) {
    const q = (queryText || '').trim().toLowerCase();
    const terms = q ? q.split(/\s+/).filter(Boolean) : [];
    return BUILDX_CATALOG.filter((tool) => {
      if (cat === 'favorites' && !state.favorites.has(tool.id)) return false;
      else if (cat === 'recent' && !state.recent.includes(tool.id)) return false;
      else if (cat && !['all', 'favorites', 'recent'].includes(cat) && tool.cat !== cat) return false;

      if (!terms.length) return true;
      const catLabel = CATEGORY_META[tool.cat]?.label || '';
      const hay = `${tool.title} ${tool.desc} ${tool.keywords} ${catLabel} ${tool.num}`.toLowerCase();
      return terms.every((term) => hay.includes(term));
    });
  }

  function renderDirectoryGrid() {
    const grid = document.getElementById('jk-catalog-grid');
    if (!grid) return;
    const list = filterCatalog(state.category, state.query);
    grid.replaceChildren();

    if (!list.length) {
      const empty = document.createElement('div');
      empty.className = 'jk-cmd-empty';
      empty.style.gridColumn = '1 / -1';
      empty.textContent = 'No matching BUILDX tools found. Try clearing the search filter or pressing ⌘K.';
      grid.appendChild(empty);
      return;
    }

    list.forEach((tool) => {
      const card = document.createElement('article');
      card.className = 'jk-tool-card';
      card.tabIndex = 0;
      const meta = CATEGORY_META[tool.cat] || { label: tool.cat, accent: '#2563eb' };
      card.style.setProperty('--jk-card-accent', meta.accent);
      const isFav = state.favorites.has(tool.id);

      card.innerHTML = `
        <div class="jk-card-top">
          <span class="jk-card-num">${tool.num}</span>
          <span class="jk-card-icon" aria-hidden="true">${tool.icon}</span>
          <h3 class="jk-card-title">${escapeHtml(tool.title)}</h3>
          <button type="button" class="jk-star-btn" aria-pressed="${isFav}" title="${isFav ? 'Unpin from Favorites' : 'Pin to Favorites'}">${isFav ? '★' : '☆'}</button>
        </div>
        <p class="jk-card-desc">${escapeHtml(tool.desc)}</p>
        <div class="jk-card-foot">
          <span class="jk-card-cat">${escapeHtml(meta.label)}</span>
          <span class="jk-card-open">Open →</span>
        </div>`;

      const starBtn = card.querySelector('.jk-star-btn');
      starBtn?.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleFavorite(tool.id);
        renderCategoryPills();
      });

      card.addEventListener('click', () => launchTool(tool));
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          launchTool(tool);
        }
      });

      grid.appendChild(card);
    });
  }

  document.getElementById('jk-hub-filter-input')?.addEventListener('input', (e) => {
    state.query = e.target.value || '';
    renderDirectoryGrid();
  });

  /* ── Command Palette (⌘K / Ctrl+K) ───────────────────────────────────── */
  const cmdDialog = document.getElementById('cmd-palette-dialog');
  const cmdInput = document.getElementById('cmd-palette-input');
  const cmdResults = document.getElementById('cmd-palette-results');

  function renderCmdResults() {
    if (!cmdResults) return;
    state.cmdFiltered = filterCatalog('all', cmdInput?.value || '');
    if (state.cmdActiveIdx >= state.cmdFiltered.length) state.cmdActiveIdx = 0;
    cmdResults.replaceChildren();

    if (!state.cmdFiltered.length) {
      const empty = document.createElement('div');
      empty.className = 'jk-cmd-empty';
      empty.textContent = 'No engineering tools matched that query.';
      cmdResults.appendChild(empty);
      return;
    }

    state.cmdFiltered.forEach((tool, idx) => {
      const row = document.createElement('button');
      row.type = 'button';
      row.role = 'option';
      const active = idx === state.cmdActiveIdx;
      row.className = 'jk-cmd-item' + (active ? ' active' : '');
      row.setAttribute('aria-selected', String(active));
      const meta = CATEGORY_META[tool.cat] || { label: tool.cat };
      row.innerHTML = `
        <div class="jk-cmd-item-main">
          <span aria-hidden="true">${tool.icon}</span>
          <div class="jk-cmd-item-text">
            <strong>${escapeHtml(tool.title)}</strong>
            <span>${escapeHtml(tool.desc)}</span>
          </div>
        </div>
        <span class="jk-card-cat">${escapeHtml(meta.label)}</span>`;
      row.addEventListener('click', () => {
        cmdDialog?.close();
        launchTool(tool);
      });
      cmdResults.appendChild(row);
    });
  }

  function openCmdPalette() {
    if (!cmdDialog) return;
    state.cmdActiveIdx = 0;
    if (cmdInput) cmdInput.value = '';
    renderCmdResults();
    if (!cmdDialog.open) {
      if (typeof cmdDialog.showModal === 'function') cmdDialog.showModal();
      else cmdDialog.setAttribute('open', '');
    }
    setTimeout(() => cmdInput?.focus(), 20);
  }

  document.getElementById('open-cmd-palette-btn')?.addEventListener('click', openCmdPalette);
  document.getElementById('jk-sidebar-search-btn')?.addEventListener('click', () => {
    setMobileDrawer(false);
    openCmdPalette();
  });

  cmdInput?.addEventListener('input', () => {
    state.cmdActiveIdx = 0;
    renderCmdResults();
  });

  cmdInput?.addEventListener('keydown', (e) => {
    const max = state.cmdFiltered.length - 1;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      state.cmdActiveIdx = state.cmdActiveIdx >= max ? 0 : state.cmdActiveIdx + 1;
      renderCmdResults();
      cmdResults?.querySelector('.jk-cmd-item.active')?.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      state.cmdActiveIdx = state.cmdActiveIdx <= 0 ? Math.max(0, max) : state.cmdActiveIdx - 1;
      renderCmdResults();
      cmdResults?.querySelector('.jk-cmd-item.active')?.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter' && state.cmdFiltered.length) {
      e.preventDefault();
      const chosen = state.cmdFiltered[state.cmdActiveIdx] || state.cmdFiltered[0];
      cmdDialog?.close();
      launchTool(chosen);
    }
  });

  document.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      if (cmdDialog?.open) cmdDialog.close();
      else openCmdPalette();
      return;
    }
    if (e.key === 'Escape' && sidebar?.classList.contains('open')) {
      setMobileDrawer(false);
      return;
    }
    if (e.key === '/' && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (!['input', 'textarea', 'select'].includes(tag) && !document.activeElement?.isContentEditable) {
        e.preventDefault();
        openCmdPalette();
      }
    }
  });

  /* ── Universal File Drop & Smart Router ──────────────────────────────── */
  const dropZone = document.getElementById('jk-universal-drop');
  const dropInput = document.getElementById('jk-universal-file-input');
  const dropPickBtn = document.getElementById('jk-drop-pick-btn');
  const routeBar = document.getElementById('jk-drop-route-bar');

  function assignFileToInput(inputSelector, file) {
    const inp = document.querySelector(inputSelector);
    if (!inp || !file) return false;
    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      inp.files = dt.files;
      inp.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    } catch (_) {
      return false;
    }
  }

  function showRouteOptions(message, actions) {
    if (!routeBar) return;
    routeBar.replaceChildren();
    const msg = document.createElement('span');
    msg.className = 'jk-drop-route-msg';
    msg.textContent = message;
    routeBar.appendChild(msg);

    actions.forEach((act) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = act.primary ? 'btn btn-primary btn-sm' : 'btn btn-outline btn-sm';
      btn.textContent = act.label;
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        routeBar.hidden = true;
        act.onRun();
      });
      routeBar.appendChild(btn);
    });

    const dismiss = document.createElement('button');
    dismiss.type = 'button';
    dismiss.className = 'dialog-close';
    dismiss.textContent = '×';
    dismiss.setAttribute('aria-label', 'Dismiss file action bar');
    dismiss.addEventListener('click', (e) => {
      e.stopPropagation();
      routeBar.hidden = true;
    });
    routeBar.appendChild(dismiss);
    routeBar.hidden = false;
  }

  function routeDroppedFile(file) {
    if (!file) return;
    const ext = (file.name.split('.').pop() || '').toLowerCase();

    if (ext === 'dxf') {
      showRouteOptions(`Detected AutoCAD .DXF (${file.name}) — Choose BUILDX studio:`, [
        {
          label: '📐 Open in 2D CAD Editor',
          primary: true,
          onRun: () => {
            launchTool('cad-dxf-in');
            setTimeout(() => assignFileToInput('#cad-dxf-import-inp', file), 80);
          }
        },
        {
          label: '📊 Estimate BOQ & Cost',
          onRun: () => {
            launchTool('est-dxf');
            setTimeout(() => {
              const pn = document.getElementById('project_name');
              if (pn && !pn.value.trim()) pn.value = file.name.replace(/\.dxf$/i, '');
              assignFileToInput('#file-input', file);
              document.getElementById('upload-form')?.requestSubmit?.();
            }, 80);
          }
        },
        {
          label: '🏗️ Extrude to 3D BIM',
          onRun: () => {
            launchTool('bim-dxf-3d');
            setTimeout(() => assignFileToInput('#bim-dxf-inp', file), 80);
          }
        }
      ]);
      return;
    }

    if (ext === 'ifc' || ext === 'json') {
      launchTool('bim-ifc');
      setTimeout(() => assignFileToInput('#bim-ifc-inp', file), 80);
      showRouteOptions(`Loaded ${file.name} into 3D BIM Viewport (#bim-ifc-inp).`, []);
      return;
    }

    if (['csv', 'txt', 'sdr', 'gsi', 'xyz', 'pts'].includes(ext)) {
      launchTool('surv-ts');
      setTimeout(() => assignFileToInput('#surv-file-input', file), 80);
      showRouteOptions(`Loaded survey file ${file.name} into Surveying Studio.`, []);
      return;
    }

    if (['png', 'jpg', 'jpeg', 'webp'].includes(ext) || file.type.startsWith('image/')) {
      showRouteOptions(`Detected image (${file.name}) — Route to AI Vision or Site Log:`, [
        {
          label: '🤖 Inspect Blueprint in AI Copilot',
          primary: true,
          onRun: () => {
            launchTool('ai-vision');
            setTimeout(() => assignFileToInput('#ai-image-input', file), 80);
          }
        },
        {
          label: '👷 Attach to Site DPR Log',
          onRun: () => {
            launchTool('site-dpr');
            setTimeout(() => assignFileToInput('#dpr-photo', file), 80);
          }
        }
      ]);
      return;
    }

    showRouteOptions(`Unsupported file type ".${ext || 'unknown'}". Supported: .dxf, .ifc, .json, .csv, .sdr, .gsi, .png, .jpg`, []);
  }

  dropPickBtn?.addEventListener('click', (e) => {
    e.stopPropagation();
    dropInput?.click();
  });

  dropZone?.addEventListener('click', (e) => {
    if (e.target.closest('button, a, input, #jk-drop-route-bar')) return;
    dropInput?.click();
  });

  dropZone?.addEventListener('keydown', (e) => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target === dropZone) {
      e.preventDefault();
      dropInput?.click();
    }
  });

  dropInput?.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (file) routeDroppedFile(file);
    e.target.value = '';
  });

  ['dragenter', 'dragover'].forEach((evName) => {
    dropZone?.addEventListener(evName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropZone.classList.add('is-dragover');
    });
  });

  ['dragleave', 'drop'].forEach((evName) => {
    dropZone?.addEventListener(evName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropZone.classList.remove('is-dragover');
    });
  });

  dropZone?.addEventListener('drop', (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) routeDroppedFile(file);
  });

  document.addEventListener('paste', (e) => {
    const tag = (document.activeElement?.tagName || '').toLowerCase();
    if (['input', 'textarea'].includes(tag)) return;
    const files = e.clipboardData?.files;
    if (files && files.length > 0) {
      routeDroppedFile(files[0]);
    }
  });

  function escapeHtml(str) {
    return String(str)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  /* ── Boot ────────────────────────────────────────────────────────────── */
  function initJellyKitShell() {
    loadPersonalLists();
    renderPersonalShelves();
    renderCategoryPills();
    renderDirectoryGrid();
    syncFocusBtnLabel();

    if (document.body.dataset.initialTab === 'about') {
      setHubCollapsed(true, false);
      markSidebarActive(null, 'tab-about');
    } else {
      try {
        if (localStorage.getItem(HUB_COLLAPSED_KEY) === '1') setHubCollapsed(true, false);
      } catch (_) {}
      markSidebarActive('home', null);
    }
  }

  window.buildxShell = {
    catalog: BUILDX_CATALOG,
    launchTool,
    openCmdPalette,
    routeDroppedFile
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initJellyKitShell, { once: true });
  } else {
    initJellyKitShell();
  }
})();
