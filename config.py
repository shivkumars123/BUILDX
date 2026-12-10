"""
config.py — ConstructAI Pro ADVANCED
Central configuration: paths, IS-code-based thumb rules, market rates 2024-25,
regional factors, integration keys, and all engineering constants.
"""
import os

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
DATA_DIR    = os.path.join(BASE_DIR, 'data')
MODELS_DIR  = os.path.join(BASE_DIR, 'models')
REPORTS_DIR = os.path.join(BASE_DIR, 'data', 'reports')
RATES_FILE  = os.path.join(DATA_DIR, 'rates', 'Rates.xlsx')

for _d in (DATA_DIR, MODELS_DIR, REPORTS_DIR,
           os.path.join(DATA_DIR, 'uploads'),
           os.path.join(DATA_DIR, 'rates')):
    os.makedirs(_d, exist_ok=True)

WALL_HEIGHT_M = 3.0

UNIT_TO_METER = {
    0: 1.0, 1: 0.0254, 2: 0.3048, 3: 1609.344,
    4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0,
    13: 0.001, 14: 2.54e-5, 15: 1852.0,
    16: 1.0, 17: 1e-9, 18: 1e-6, 19: 0.1,
    20: 10.0, 21: 100.0, 22: 1e9,
}

# Market Rates 2024-25 (INR) — CPWD DSR 2023 + Karnataka PWD + Q4-2024 survey
DEFAULT_RATES = {
    'cement': 400, 'ppc_cement': 380,
    'steel': 82,  # TMT Fe500D Q4-2024 Bangalore
    'steel_high': 75,
    'sand_river': 2200, 'sand_msand': 1400,
    'aggregate_20mm': 1600, 'aggregate_40mm': 1400,
    'concrete_rcc_m20': 5800, 'concrete_rcc_m25': 6200, 'concrete_rcc_m30': 6800,
    'formwork_timber': 480, 'formwork_ms': 650,
    'bricks_clay': 9, 'bricks_fly_ash': 9, 'aac_block': 4200, 'mortar': 3800,
    'tiles_floor_vitrified': 80, 'tiles_floor_ceramic': 55,
    'tiles_wall': 60, 'tiles_floor': 65,
    'paint_interior': 28, 'paint_exterior': 40, 'plaster': 35, 'waterproofing': 85,
    'door_flush': 9500,   # Flush door 35mm 2024 market rate
    'door_panel': 12000, 'door_upvc': 9500, 'door': 8500,
    'window_upvc': 5500, 'window_aluminium': 4800, 'window': 5000,
    'plumbing': 140, 'electrical': 115, 'electrical_heavy': 180,
    'hvac': 250, 'fire_fighting': 80, 'lift': 1800000,
    # CPWD DSR 2023 Q4 rates (₹/sqft) — totals ~₹400/sqft for Bangalore standard
    'mason': 105, 'helper': 72, 'plumber': 55, 'electrician': 55,
    'carpenter': 48, 'painter': 35, 'tile_layer': 55, 'steel_binder': 12,
    'site_overhead': 0.05, 'contingency': 0.05, 'profit_margin': 0.10,
    'gst_material': 0.18, 'gst_service': 0.12,
    # aliases
    'sand': 1800, 'aggregate': 1500, 'concrete_rcc': 5800,
    'formwork': 480, 'bricks': 9,
}

REGIONAL_INDEX = {
    'bangalore': 1.00, 'mumbai': 1.18, 'delhi': 1.12,
    'hyderabad': 0.96, 'chennai': 0.98, 'pune': 1.05,
    'ahmedabad': 0.92, 'kolkata': 0.88, 'tier2': 0.85, 'tier3': 0.78,
}

SPEC_FACTOR = {
    'economy': 0.75, 'standard': 1.00, 'premium': 1.35, 'luxury': 1.75, 'ultra': 2.20,
}

# IS-456, NBC-2016, CPWD norms — per sqft BUA
ARCH_RATIOS = {
    'cement_bags_per_sqft': 0.42,
    'sand_cft_per_sqft': 1.25,
    'aggregate_cft_per_sqft': 0.85,
    'bricks_per_sqft': 8.5,
    'mortar_vol_per_sqft': 0.012,
    'steel_kg_per_sqft': 3.8,
    'steel_high_strength_factor': 1.10,
    'tiles_sqft_factor': 1.12,
    'paint_sqft_factor': 2.60,
    'plaster_sqft_factor': 1.85,
    'plumbing_point_per_100': 2.5,
    'electrical_point_per_100': 3.5,
    'waterproofing_sqft_factor': 0.35,
    'door_per_100sqft': 1.0,
    'window_per_100sqft': 1.5,
}

STRUCT_RATIOS = {
    'cement_bags_per_m3_concrete': 7.6,
    'sand_m3_per_m3_concrete': 0.42,
    'aggregate_m3_per_m3_concrete': 0.84,
    'steel_kg_per_m3_concrete': 85.0,
    'formwork_m2_per_m3_concrete': 5.2,
    'min_column_size_mm': 230,
    'typical_column_spacing_m': 4.5,
    'slab_thickness_mm': 125,
    'beam_depth_span_ratio': 0.083,
}

# ICE Database v3.0 carbon factors (kg CO2e)
CARBON_FACTORS = {
    'cement_per_bag': 24.0, 'steel_per_kg': 1.85,
    'aggregate_per_m3': 28.0, 'sand_per_m3': 5.0,
    'brick_per_nos': 0.45, 'tiles_per_sqft': 1.2,
}

ML_WEIGHT   = 0.55
RULE_WEIGHT = 0.45
CONTINGENCY = 0.05
RANDOM_STATE = 42
TEST_SIZE    = 0.20
CV_FOLDS     = 5

INTEGRATIONS = {
    'ultratech':  'https://www.ultratechcement.com/for-homebuilders/homebuilding-explained/home-planning-tools/cost-calculator',
    'cpwd_dsr':   'https://cpwd.gov.in/publication/dsr.htm',
    'nbm_cw':     'https://www.nbmcw.com/construction-material-price-index/',
    'bim360':     'https://construction.autodesk.com/',
    'procore':    'https://app.procore.com/',
}

# Public Firebase Web SDK configuration for BUILDX (client auth & Firestore feedback)
FIREBASE_WEB_CONFIG = {
    'apiKey': os.environ.get('FIREBASE_API_KEY', 'AIzaSyApaMWAbIOrQ32cz9cRuKnsLI6eqHt60Z8'),
    'authDomain': os.environ.get('FIREBASE_AUTH_DOMAIN', 'buildx-32ba8.firebaseapp.com'),
    'projectId': os.environ.get('FIREBASE_PROJECT_ID', 'buildx-32ba8'),
    'storageBucket': os.environ.get('FIREBASE_STORAGE_BUCKET', 'buildx-32ba8.firebasestorage.app'),
    'messagingSenderId': os.environ.get('FIREBASE_MESSAGING_SENDER_ID', '572467396911'),
    'appId': os.environ.get('FIREBASE_APP_ID', '1:572467396911:web:1ed6012a9bbe4bb0e0e1da'),
    'measurementId': os.environ.get('FIREBASE_MEASUREMENT_ID', 'G-TQ6VW7V29L'),
}
