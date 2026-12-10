"""
ml_pipeline/model_training.py  —  ConstructAI Pro (v2)
4 algorithms: RandomForest, Ridge (auto-tuned), XGBoost, Stacking
log1p target transform, MedianImputer, IQR outlier removal
Saves all_metrics JSON for dashboard display
"""

import os, logging, pickle, json, warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, StackingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import train_test_split, cross_val_score, GridSearchCV
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error

try:
    from xgboost import XGBRegressor
    HAS_XGB = True
except Exception:
    HAS_XGB = False

from config import MODELS_DIR, DATA_DIR, RANDOM_STATE, TEST_SIZE, CV_FOLDS

logger = logging.getLogger(__name__)
TRAINING_CSV = os.path.join(DATA_DIR, 'training_data', 'construction_data.csv')

ARCH_FEATURES = [
    'total_builtup_area_sqft', 'carpet_area_sqft', 'num_rooms',
    'door_count', 'window_count', 'wall_length', 'perimeter',
    'wall_volume_m3', 'floor_area_ratio', 'complexity',
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'rooms_per_area', 'area_x_floors',
]
STRUCT_FEATURES = [
    'concrete_volume', 'steel_quantity', 'formwork_area',
    'column_count', 'beam_length', 'slab_area',
    'total_builtup_area_sqft', 'wall_length', 'perimeter',
    'floor_count', 'city_index', 'spec_factor', 'inflation_index',
    'area_x_floors',
]

ARCH_TARGET   = 'total_cost'
STRUCT_TARGET = 'total_cost'


def _build_candidates():
    candidates = {}

    candidates['RandomForest'] = Pipeline([
        ('imp', SimpleImputer(strategy='median')),
        ('rf',  RandomForestRegressor(
            n_estimators=300, max_depth=12, min_samples_split=4,
            max_features=0.6, random_state=RANDOM_STATE, n_jobs=-1)),
    ])

    candidates['Ridge'] = GridSearchCV(
        Pipeline([
            ('imp',    SimpleImputer(strategy='median')),
            ('scaler', StandardScaler()),
            ('ridge',  Ridge()),
        ]),
        param_grid={'ridge__alpha': [0.1, 1, 10, 100, 500, 1000]},
        cv=5, scoring='r2', n_jobs=-1,
    )

    if HAS_XGB:
        candidates['XGBoost'] = Pipeline([
            ('imp', SimpleImputer(strategy='median')),
            ('xgb', XGBRegressor(
                n_estimators=500, learning_rate=0.05, max_depth=6,
                subsample=0.8, colsample_bytree=0.8,
                reg_alpha=0.1, reg_lambda=1.0,
                random_state=RANDOM_STATE, n_jobs=-1, verbosity=0,
            )),
        ])

        candidates['Stacking'] = StackingRegressor(
            estimators=[
                ('rf',  candidates['RandomForest']),
                ('xgb', candidates['XGBoost']),
            ],
            final_estimator=Pipeline([
                ('imp',    SimpleImputer(strategy='median')),
                ('scaler', StandardScaler()),
                ('ridge',  Ridge(alpha=10.0)),
            ]),
            cv=5, n_jobs=-1,
        )

    return candidates


def _train_one(df, features, target, tag):
    for col in features:
        if col not in df.columns:
            df[col] = np.nan

    q1, q3 = df[target].quantile(0.02), df[target].quantile(0.98)
    df = df[(df[target] >= q1) & (df[target] <= q3)].copy()
    logger.info("[%s] %d rows after outlier removal", tag, len(df))

    X = df[features].copy()
    y = np.log1p(df[target].values)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, random_state=RANDOM_STATE)

    results = {}
    for name, model in _build_candidates().items():
        try:
            model.fit(X_train, y_train)
            yp_log = model.predict(X_test)
            y_pred = np.expm1(yp_log)
            y_true = np.expm1(y_test)

            r2   = float(r2_score(y_test, yp_log))
            mae  = float(mean_absolute_error(y_true, y_pred))
            rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
            mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1))) * 100)
            cv   = float(cross_val_score(model, X, y, cv=CV_FOLDS, scoring='r2', n_jobs=-1).mean())

            results[name] = dict(model=model, r2=r2, mae=mae, rmse=rmse, mape=mape, cv_r2=cv)
            logger.info("[%s] %-14s R2=%.3f  CV-R2=%.3f  MAE=%.0f  MAPE=%.1f%%",
                        tag, name, r2, cv, mae, mape)
        except Exception as e:
            logger.error("[%s] %s failed: %s", tag, name, e)

    if not results:
        raise RuntimeError(f"All models failed for {tag}")

    best_name = max(results, key=lambda k: results[k]['cv_r2'])
    best = results[best_name]
    logger.info("[%s] Best: %s (CV-R2=%.3f)", tag, best_name, best['cv_r2'])

    best['model'].fit(X, y)

    os.makedirs(MODELS_DIR, exist_ok=True)

    out_path = os.path.join(MODELS_DIR, f'{tag}_model.pkl')
    with open(out_path, 'wb') as f:
        pickle.dump({'model': best['model'], 'log_target': True}, f)

    with open(os.path.join(MODELS_DIR, f'{tag}_features.pkl'), 'wb') as f:
        pickle.dump(features, f)

    with open(os.path.join(MODELS_DIR, f'{tag}_cv_r2.txt'), 'w') as f:
        f.write(str(round(best['cv_r2'], 4)))

    all_metrics = {
        k: {
            'r2':    round(v['r2'], 4),
            'cv_r2': round(v['cv_r2'], 4),
            'mae':   round(v['mae'], 2),
            'rmse':  round(v['rmse'], 2),
            'mape':  round(v['mape'], 2),
        }
        for k, v in results.items()
    }
    with open(os.path.join(MODELS_DIR, f'{tag}_all_metrics.json'), 'w') as f:
        json.dump(all_metrics, f, indent=2)

    logger.info("Saved %s → %s", tag, out_path)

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


def train_all_models():
    if not os.path.exists(TRAINING_CSV):
        raise FileNotFoundError(f"Training data not found: {TRAINING_CSV}")

    df = pd.read_csv(TRAINING_CSV)
    logger.info("Loaded training data: %d rows, %d cols", *df.shape)

    for cat, mapping, out in [
        ('city', {'bangalore':1.00,'mumbai':1.18,'delhi':1.12,'hyderabad':0.96,
                  'chennai':0.98,'pune':1.05,'ahmedabad':0.92,'kolkata':0.88,
                  'tier2':0.85,'tier3':0.78}, 'city_index'),
        ('spec', {'economy':0.75,'standard':1.00,'premium':1.35,
                  'luxury':1.75,'ultra':2.20}, 'spec_factor'),
    ]:
        if cat in df.columns and out not in df.columns:
            df[out] = df[cat].map(mapping).fillna(1.0)

    if 'year_built' in df.columns and 'inflation_index' not in df.columns:
        infl = {2019:0.69,2020:0.73,2021:0.80,2022:0.89,2023:0.96,2024:1.00,2025:1.07}
        df['inflation_index'] = df['year_built'].map(infl).fillna(1.0)

    if 'total_builtup_area_sqft' in df.columns:
        if 'area_x_floors' not in df.columns:
            df['area_x_floors'] = df['total_builtup_area_sqft']
        if 'rooms_per_area' not in df.columns and 'num_rooms' in df.columns:
            df['rooms_per_area'] = df['num_rooms'] / df['total_builtup_area_sqft'].replace(0, np.nan)

    results = {}
    for tag, feat_list, target in [
        ('architectural', ARCH_FEATURES, ARCH_TARGET),
        ('structural',    STRUCT_FEATURES, STRUCT_TARGET),
    ]:
        subset = df[df['file_type'] == tag].copy() if 'file_type' in df.columns else df.copy()
        if len(subset) < 50 or target not in subset.columns:
            logger.warning("Skipping %s", tag)
            continue
        try:
            results[tag] = _train_one(subset, feat_list, target, tag)
        except Exception as e:
            logger.error("Training failed for %s: %s", tag, e)

    return results
