"""
generate_dataset.py  —  ConstructAI Pro  |  Drop-in dataset generator
Run from inside the constructai_pro_advanced/ folder:
    python3 generate_dataset.py

Generates 5000 realistic Indian construction rows using:
  - CPWD DSR 2023 / Q4-2024 market rates
  - IS-456 / NBC-2016 material ratios
  - City-wise regional cost index (matches config.py)
  - Spec grade multipliers  (matches config.py)
  - Year-of-build inflation (2019-2025, ~9% CAGR)
  - Realistic DXF-parsed feature columns matching ARCH + STRUCT feature lists
  - Log-normal noise on cost (~12% CV) to simulate real survey scatter

Output:  data/training_data/construction_data.csv  (overwrites existing)
"""

import os, sys
import numpy as np
import pandas as pd

np.random.seed(42)
N = 5000

# ── city distribution  ─────────────────────────────────────────────────────
CITIES = {
    'bangalore': {'idx': 1.00, 'n': 1100},
    'mumbai':    {'idx': 1.18, 'n':  700},
    'delhi':     {'idx': 1.12, 'n':  700},
    'hyderabad': {'idx': 0.96, 'n':  500},
    'chennai':   {'idx': 0.98, 'n':  450},
    'pune':      {'idx': 1.05, 'n':  450},
    'ahmedabad': {'idx': 0.92, 'n':  350},
    'kolkata':   {'idx': 0.88, 'n':  350},
    'tier2':     {'idx': 0.85, 'n':  200},   # Coimbatore, Nagpur, Surat…
    'tier3':     {'idx': 0.78, 'n':  200},   # Mysore, Hubli, Vizag…
}
SPEC = {
    'economy':  {'sf': 0.75, 'n': 800},
    'standard': {'sf': 1.00, 'n': 2200},
    'premium':  {'sf': 1.35, 'n': 1200},
    'luxury':   {'sf': 1.75, 'n':  600},
    'ultra':    {'sf': 2.20, 'n':  200},
}
FLOOR_DIST   = [1]*45 + [2]*35 + [3]*15 + [4]*4 + [5]*1  # % weights

# ── base construction cost per sqft (Bangalore, standard, 2024) ────────────
# Material ~₹1 750/sqft + Labour ~₹550/sqft + OH+GST ~₹550/sqft ≈ ₹2 850/sqft
BASE_COST_PER_SQFT = 2850   # INR, Bangalore standard 2024

# ── inflation index by year (compound ~9%/yr on material costs) ───────────
YEAR_INFLATION = {2019: 0.69, 2020: 0.73, 2021: 0.80, 2022: 0.89, 2023: 0.96, 2024: 1.00, 2025: 1.07}

# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────
def weighted_choice(d, size):
    keys   = list(d.keys())
    counts = np.array([d[k]['n'] for k in keys], dtype=float)
    probs  = counts / counts.sum()
    return np.random.choice(keys, size=size, p=probs)

def lognorm(mean, cv, size):
    """Log-normal with given mean & coefficient of variation."""
    sigma2 = np.log(1 + cv**2)
    mu     = np.log(mean) - sigma2 / 2
    return np.random.lognormal(mu, np.sqrt(sigma2), size)

# ─────────────────────────────────────────────────────────────────────────────
# generate rows
# ─────────────────────────────────────────────────────────────────────────────
rows = []

city_arr  = weighted_choice(CITIES, N)
spec_arr  = weighted_choice(SPEC,   N)
floor_arr = np.random.choice(FLOOR_DIST, N)
year_arr  = np.random.choice(list(YEAR_INFLATION.keys()), N,
                              p=[0.06,0.08,0.12,0.18,0.22,0.22,0.12])

for i in range(N):
    city     = city_arr[i]
    spec     = spec_arr[i]
    floors   = int(floor_arr[i])
    year     = int(year_arr[i])
    city_idx = CITIES[city]['idx']
    spec_fac = SPEC[spec]['sf']
    infl     = YEAR_INFLATION[year]

    # ── area  ──────────────────────────────────────────────────────────────
    if spec in ('economy', 'standard'):
        area_sqft = float(np.random.triangular(600, 1400, 3500))
    elif spec == 'premium':
        area_sqft = float(np.random.triangular(1200, 2400, 5500))
    else:                                           # luxury / ultra
        area_sqft = float(np.random.triangular(2000, 4000, 9000))
    area_sqft = round(area_sqft, 2)

    total_area = area_sqft * floors
    carpet_area = round(area_sqft * np.random.uniform(0.70, 0.82), 2)

    # ── room / opening counts  ─────────────────────────────────────────────
    rooms_per_floor = max(2, int(area_sqft / np.random.uniform(180, 280)))
    num_rooms       = rooms_per_floor * floors
    door_count      = max(3, int(num_rooms * np.random.uniform(0.9, 1.3)))
    window_count    = max(4, int(num_rooms * np.random.uniform(1.2, 1.8)))

    # ── geometry  ──────────────────────────────────────────────────────────
    aspect      = np.random.uniform(1.1, 2.5)
    width_m     = np.sqrt(area_sqft / 10.764 / aspect)
    length_m    = width_m * aspect
    perimeter   = round(2 * (width_m + length_m) * floors, 2)
    wall_length = round(perimeter * np.random.uniform(2.5, 4.5), 2)
    wall_height = 3.0
    wall_vol    = round(wall_length * wall_height * 0.23, 3)   # 230mm wall
    far         = round(total_area / (area_sqft / 10.764), 4)  # floor area ratio
    complexity  = round(np.random.uniform(0.8, 2.5), 3)        # shape complexity index

    # ── structural quantities  ─────────────────────────────────────────────
    area_m2          = area_sqft / 10.764
    slab_area        = round(area_m2 * floors, 2)
    slab_thick       = 0.125                               # 125 mm
    column_spacing   = np.random.uniform(3.5, 5.5)
    column_count     = max(4, int((width_m * length_m) / (column_spacing**2)))
    beam_length      = round(column_count * column_spacing * 1.4, 2)
    concrete_vol     = round(slab_area * slab_thick + column_count * 0.23*0.23*3*floors
                             + beam_length * 0.23*0.45, 3)
    formwork_area    = round(concrete_vol * 5.2, 2)

    # ── material quantities (IS-456 / CPWD ratios) ─────────────────────────
    steel_kg    = round(total_area * np.random.uniform(3.4, 4.2), 1)   # 3.4–4.2 kg/sqft
    cement_bags = round(total_area * np.random.uniform(0.38, 0.46), 1) # 0.38–0.46 bags/sqft
    sand_cft    = round(total_area * np.random.uniform(1.15, 1.35), 1)
    agg_cft     = round(total_area * np.random.uniform(0.78, 0.92), 1)
    bricks      = int(total_area  * np.random.uniform(7.5, 9.5))
    tiles_sqft  = round(total_area * np.random.uniform(1.05, 1.20), 1)
    paint_sqft  = round(total_area * np.random.uniform(2.4, 2.8), 1)

    # ── total cost (base × area × region × spec × inflation + noise) ───────
    effective_cost_psf = (BASE_COST_PER_SQFT
                          * city_idx * spec_fac * infl
                          * np.random.lognormal(0, 0.10))  # ±10% project-level noise
    total_cost = round(effective_cost_psf * total_area, 2)

    # ── cost per sqft (derived — very useful feature) ──────────────────────
    cost_per_sqft = round(total_cost / total_area, 4)

    # ── floor count bins  ──────────────────────────────────────────────────
    if floors == 1:
        floor_bin = 'G'
    elif floors == 2:
        floor_bin = 'G+1'
    elif floors == 3:
        floor_bin = 'G+2'
    else:
        floor_bin = 'G+3plus'

    rows.append({
        # ---- identifiers ----
        'city':             city,
        'spec':             spec,
        'year_built':       year,
        'floor_bin':        floor_bin,

        # ---- arch features (match ARCH_FEATURES in model_training.py) ----
        'total_builtup_area_sqft': total_area,
        'carpet_area_sqft':        carpet_area,
        'num_rooms':               num_rooms,
        'door_count':              door_count,
        'window_count':            window_count,
        'wall_length':             wall_length,
        'perimeter':               perimeter,
        'wall_volume_m3':          wall_vol,
        'floor_area_ratio':        far,
        'complexity':              complexity,

        # ---- struct features (match STRUCT_FEATURES in model_training.py) ----
        'concrete_volume':         concrete_vol,
        'steel_quantity':          steel_kg,
        'formwork_area':           formwork_area,
        'column_count':            column_count,
        'beam_length':             beam_length,
        'slab_area':               slab_area,

        # ---- extra columns used by app / estimator ----
        'floor_count':             floors,
        'area_sqft':               area_sqft,
        'steel_kg':                steel_kg,
        'cement_bags':             cement_bags,
        'sand_cft':                sand_cft,
        'aggregate_cft':           agg_cft,
        'bricks':                  bricks,
        'tiles_sqft':              tiles_sqft,
        'paint_sqft':              paint_sqft,
        'room_count':              num_rooms,

        # ---- derived features ----
        'cost_per_sqft':           cost_per_sqft,
        'rooms_per_area':          round(num_rooms / total_area, 6),
        'area_x_floors':           round(total_area, 2),

        # ---- regional / spec encoded (numeric) ----
        'city_index':              city_idx,
        'spec_factor':             spec_fac,
        'inflation_index':         infl,

        # ---- target ----
        'total_cost':              total_cost,
    })

df = pd.DataFrame(rows)

# ── sanity checks ─────────────────────────────────────────────────────────
assert df['total_cost'].isna().sum() == 0, "NaN in total_cost!"
assert (df['total_cost'] > 0).all(),       "Non-positive costs found!"
print(f"Generated {len(df)} rows  |  columns: {len(df.columns)}")
print(f"Cost range: ₹{df['total_cost'].min()/1e5:.1f}L – ₹{df['total_cost'].max()/1e5:.1f}L")
print(f"Area range: {df['total_builtup_area_sqft'].min():.0f} – {df['total_builtup_area_sqft'].max():.0f} sqft")
print(f"Cities: {df['city'].value_counts().to_dict()}")
print(f"Specs:  {df['spec'].value_counts().to_dict()}")

# ── write out ──────────────────────────────────────────────────────────────
out_path = os.path.join(os.path.dirname(__file__),
                        'data', 'training_data', 'construction_data.csv')
os.makedirs(os.path.dirname(out_path), exist_ok=True)
df.to_csv(out_path, index=False)
print(f"\n✅  Saved → {out_path}")
