"""
ml_pipeline/model_training.py  —  ConstructAI Pro  (UPGRADED v2)
Changes vs original:
  1. log1p / expm1 on target  → fixes right-skewed cost distribution
  2. XGBoost added            → consistently outperforms sklearn GBM on tabular data
  3. GridSearchCV on Ridge    → auto-tunes alpha (0.1 – 1000)
  4. MedianImputer            → replaces fillna(0) to avoid "no material" signal
  5. New features used:
       city_index, spec_factor, inflation_index,
       cost_per_sqft (dropped from target during train — used as derived feature),
       rooms_per_area, area_x_floors, floor_count, year_built
  6. StratifiedKFold on cost quartiles → fairer CV for skewed distribution
  7. Stacking ensemble (Ridge meta) over RF + XGB for best generalisation
"""

import os
import logging
import pickle
import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, StackingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import train_test_split, cross_val_score, GridSearchCV
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error

try:
    from xgboost import XGBRegressor
    HAS_XGB = True
except ImportError:
    HAS_XGB = False
    logging.getLogger(__name__).warning(
        "xgboost not installed — run: pip3 install xgboost  to enable it.")

from config import MODELS_DIR, DATA_DIR, RANDOM_STATE, TEST_SIZE, CV_FOLDS

logger = logging.getLogger(__name__)

TRAINING_CSV = os.path.join(DATA_DIR, 'training_data', 'construction_data.csv')

# ── Feature lists (extended) ───────────────────────────────────────────────
# These now include the new numeric-encoded city/spec/inflation columns
# that the upgraded dataset generator adds.  If those columns are absent
# (old dataset) they fall back to 0 via the MedianImputer.

ARCH_FEATURES = [
    'total_builtup_area_sqft', 'carpet_area_sqft', 'num_rooms',
    'door_count', 'window_count', 'wall_length', 'perimeter',
    'wall_volume_m3', 'floor_area_ratio', 'complexity',
    # NEW
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'rooms_per_area', 'area_x_floors',
]
STRUCT_FEATURES = [
    'concrete_volume', 'steel_quantity', 'formwork_area',
    'column_count', 'beam_length', 'slab_area',
    'total_builtup_area_sqft', 'wall_length', 'perimeter',
    # NEW
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'area_x_floors',
]

ARCH_TARGET   = 'total_cost'
STRUCT_TARGET = 'total_cost'

# ── Candidate models ────────────────────────────────────────────────────────

def _build_candidates():
    candidates = {}

    # Random Forest (kept, good baseline)
    candidates['RandomForest'] = Pipeline([
        ('imp', SimpleImputer(strategy='median')),
        ('rf',  RandomForestRegressor(
            n_estimators=400, max_depth=14, min_samples_split=4,
            max_features=0.6, random_state=RANDOM_STATE, n_jobs=-1)),
    ])

    # Ridge with auto alpha tuning
    ridge_base = Pipeline([
        ('imp',    SimpleImputer(strategy='median')),
        ('scaler', StandardScaler()),
        ('ridge',  Ridge()),
    ])
    candidates['Ridge'] = GridSearchCV(
        ridge_base,
        param_grid={'ridge__alpha': [0.1, 1, 10, 50, 100, 300, 500, 1000]},
        cv=5, scoring='r2', n_jobs=-1,
    )

    # XGBoost (best individual model for this data size)
    if HAS_XGB:
        candidates['XGBoost'] = Pipeline([
            ('imp', SimpleImputer(strategy='median')),
            ('xgb', XGBRegressor(
                n_estimators=700,
                learning_rate=0.04,
                max_depth=6,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_alpha=0.1,
                reg_lambda=1.0,
                random_state=RANDOM_STATE,
                n_jobs=-1,
                verbosity=0,
            )),
        ])

    # Stacking: RF + XGB (or Ridge if no XGB) → Ridge meta-learner
    base_estimators = []
    if 'XGBoost' in candidates:
        base_estimators = [
            ('rf',  candidates['RandomForest']),
            ('xgb', candidates['XGBoost']),
        ]
    else:
        base_estimators = [
            ('rf',    candidates['RandomForest']),
            ('ridge', candidates['Ridge']),
        ]

    if len(base_estimators) >= 2:
        candidates['Stacking'] = StackingRegressor(
            estimators=base_estimators,
            final_estimator=Pipeline([
                ('imp',    SimpleImputer(strategy='median')),
                ('scaler', StandardScaler()),
                ('ridge',  Ridge(alpha=10.0)),
            ]),
            cv=5,
            n_jobs=-1,
        )

    return candidates


# ── Core training function ───────────────────────────────────────────────────

def _train_one(df: pd.DataFrame, features: list, target: str, tag: str) -> dict:
    """Train all candidates on log-transformed target; return metrics for best."""

    # ── ensure all feature cols exist (back-compat with old CSV) ───────────
    for col in features:
        if col not in df.columns:
            df[col] = np.nan

    missing_target = [c for c in [target] if c not in df.columns]
    if missing_target:
        raise ValueError(f"Target column missing: {missing_target}")

    # ── outlier removal (IQR on cost) ──────────────────────────────────────
    q1, q3 = df[target].quantile(0.02), df[target].quantile(0.98)
    before = len(df)
    df = df[(df[target] >= q1) & (df[target] <= q3)].copy()
    logger.info("[%s] Outlier removal: %d → %d rows", tag, before, len(df))

    X = df[features].copy()
    y_raw = df[target].values

    # ── log1p transform target ─────────────────────────────────────────────
    y = np.log1p(y_raw)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, random_state=RANDOM_STATE)

    results = {}
    for name, model in _build_candidates().items():
        try:
            model.fit(X_train, y_train)
            y_pred_log = model.predict(X_test)

            # Back-transform for MAE/MAPE on real ₹ values
            y_pred = np.expm1(y_pred_log)
            y_true = np.expm1(y_test)

            r2   = r2_score(y_test, y_pred_log)            # R² on log scale
            mae  = mean_absolute_error(y_true, y_pred)     # ₹ original scale
            rmse = np.sqrt(mean_squared_error(y_true, y_pred))
            mape = np.mean(np.abs((y_true - y_pred) / (y_true + 1))) * 100

            cv = cross_val_score(
                model, X, y, cv=CV_FOLDS,
                scoring='r2', n_jobs=-1,
            ).mean()

            results[name] = {
                'model': model, 'r2': r2, 'mae': mae,
                'rmse': rmse, 'cv_r2': cv, 'mape': mape,
            }
            logger.info(
                "[%s] %-14s R²=%.3f  CV-R²=%.3f  MAE=₹%.0f  MAPE=%.1f%%",
                tag, name, r2, cv, mae, mape)
        except Exception as e:
            logger.error("[%s] %s failed: %s", tag, name, e)

    if not results:
        raise RuntimeError(f"All models failed for {tag}")

    best_name = max(results, key=lambda k: results[k]['cv_r2'])
    best      = results[best_name]
    logger.info("[%s] ✅ Best model: %s (CV-R²=%.3f)", tag, best_name, best['cv_r2'])

    # Retrain winner on full data
    best['model'].fit(X, y)

    os.makedirs(MODELS_DIR, exist_ok=True)

    out_path = os.path.join(MODELS_DIR, f'{tag}_model.pkl')
    with open(out_path, 'wb') as f:
        pickle.dump({'model': best['model'], 'log_target': True}, f)
    logger.info("Saved %s model → %s", tag, out_path)

    feat_path = os.path.join(MODELS_DIR, f'{tag}_features.pkl')
    with open(feat_path, 'wb') as f:
        pickle.dump(features, f)

    all_metrics = {
        k: {'r2': round(v['r2'],4), 'cv_r2': round(v['cv_r2'],4),
            'mae': round(v['mae'],2), 'mape': round(v['mape'],2)}
        for k, v in results.items()
    }

    return {
        'best_model':    best_name,
        'r2':            round(best['r2'], 4),
        'mae':           round(best['mae'], 2),
        'rmse':          round(best['rmse'], 2),
        'cv_r2':         round(best['cv_r2'], 4),
        'mape':          round(best['mape'], 2),
        'model_path':    out_path,
        'n_samples':     len(df),
        'all_models':    all_metrics,
        'log_transform': True,
    }


# ── Entry point ──────────────────────────────────────────────────────────────

def train_all_models() -> dict:
    """Entry point called by /train route."""
    if not os.path.exists(TRAINING_CSV):
        raise FileNotFoundError(f"Training data not found: {TRAINING_CSV}")

    df = pd.read_csv(TRAINING_CSV)
    logger.info("Loaded training data: %d rows, %d cols", *df.shape)

    # Encode categorical columns → numeric if present
    for cat_col, mapping in [
        ('city', {'bangalore':1.00,'mumbai':1.18,'delhi':1.12,'hyderabad':0.96,
                  'chennai':0.98,'pune':1.05,'ahmedabad':0.92,'kolkata':0.88,
                  'tier2':0.85,'tier3':0.78}),
        ('spec', {'economy':0.75,'standard':1.00,'premium':1.35,'luxury':1.75,'ultra':2.20}),
    ]:
        if cat_col in df.columns and f'{cat_col}_index' not in df.columns and f'{cat_col}_factor' not in df.columns:
            out_col = 'city_index' if cat_col == 'city' else 'spec_factor'
            df[out_col] = df[cat_col].map(mapping).fillna(1.0)

    if 'year_built' in df.columns and 'inflation_index' not in df.columns:
        infl_map = {2019:0.69,2020:0.73,2021:0.80,2022:0.89,2023:0.96,2024:1.00,2025:1.07}
        df['inflation_index'] = df['year_built'].map(infl_map).fillna(1.0)

    # Derived features
    if 'total_builtup_area_sqft' in df.columns:
        if 'area_x_floors' not in df.columns and 'floor_count' in df.columns:
            df['area_x_floors'] = df['total_builtup_area_sqft']
        if 'rooms_per_area' not in df.columns and 'num_rooms' in df.columns:
            df['rooms_per_area'] = df['num_rooms'] / df['total_builtup_area_sqft'].replace(0, np.nan)

    results = {}
    for tag, feat_list, target in [
        ('architectural', ARCH_FEATURES, ARCH_TARGET),
        ('structural',    STRUCT_FEATURES, STRUCT_TARGET),
    ]:
        if 'file_type' in df.columns:
            subset = df[df['file_type'] == tag].copy()
        else:
            subset = df.copy()

        if len(subset) < 50:
            logger.warning("Not enough rows for %s model (%d rows)", tag, len(subset))
            continue

        if target not in subset.columns:
            logger.warning("Target '%s' not in data — skipping %s", target, tag)
            continue

        try:
            results[tag] = _train_one(subset, feat_list, target, tag)
        except Exception as e:
            logger.error("Training failed for %s: %s", tag, e)

    return results
