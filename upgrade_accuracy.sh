#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  ConstructAI Pro  —  One-shot accuracy upgrade script
#  Run from the constructai_pro_advanced/ directory:
#      cd ~/Downloads/constructai_pro_advanced
#      bash upgrade_accuracy.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e
CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RESET='\033[0m'

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
echo -e "${CYAN}  ConstructAI Pro — Accuracy Upgrade  ${RESET}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"

# ── 1. Install / upgrade dependencies ─────────────────────────────────────
echo -e "\n${YELLOW}[1/5] Installing dependencies...${RESET}"
pip3 install --quiet --upgrade xgboost scikit-learn pandas numpy

# ── 2. Back up current dataset & models ───────────────────────────────────
echo -e "\n${YELLOW}[2/5] Backing up existing data & models...${RESET}"
BACKUP_DIR="data/backup_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"
[ -f "data/training_data/construction_data.csv" ] && \
    cp "data/training_data/construction_data.csv" "$BACKUP_DIR/"
[ -d "models" ] && cp -r models "$BACKUP_DIR/" 2>/dev/null || true
echo -e "   Backup saved → ${BACKUP_DIR}"

# ── 3. Copy updated files from Downloads (where Claude saved them) ─────────
#    If you're running this from inside constructai_pro_advanced/,
#    the two new files should already be here. Otherwise adjust paths.
echo -e "\n${YELLOW}[3/5] Deploying upgraded files...${RESET}"

# generate_dataset.py  → root of project
[ -f "../generate_dataset.py" ] && cp ../generate_dataset.py . && echo "   Copied generate_dataset.py from parent dir"

# model_training_v2.py → ml_pipeline/model_training.py
[ -f "../model_training_v2.py" ] && \
    cp ../model_training_v2.py ml_pipeline/model_training.py && \
    echo "   Replaced ml_pipeline/model_training.py"

# If they're already in the project root (user placed them here)
[ -f "model_training_v2.py" ] && \
    cp model_training_v2.py ml_pipeline/model_training.py && \
    echo "   Replaced ml_pipeline/model_training.py"

echo -e "   Done."

# ── 4. Generate 5 000-row dataset ─────────────────────────────────────────
echo -e "\n${YELLOW}[4/5] Generating 5 000-row dataset (IS-456 / CPWD rates)...${RESET}"
/usr/bin/python3 generate_dataset.py

# ── 5. Train all models ────────────────────────────────────────────────────
echo -e "\n${YELLOW}[5/5] Training upgraded models (RF + XGBoost + Ridge + Stacking)...${RESET}"
/usr/bin/python3 - <<'PYEOF'
import sys, os, logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s [%(levelname)s] %(message)s',
                    datefmt='%H:%M:%S')
sys.path.insert(0, os.getcwd())
from ml_pipeline.model_training import train_all_models

results = train_all_models()
print("\n" + "="*58)
print("  TRAINING COMPLETE")
print("="*58)
for tag, m in results.items():
    print(f"\n  {tag.upper()} MODEL")
    print(f"    Best       : {m['best_model']}")
    print(f"    R² (test)  : {m['r2']}")
    print(f"    CV-R²      : {m['cv_r2']}")
    print(f"    MAE        : ₹{m['mae']:,.0f}")
    print(f"    MAPE       : {m['mape']}%")
    print(f"    Samples    : {m['n_samples']}")
    if 'all_models' in m:
        print(f"    All models :")
        for k, v in m['all_models'].items():
            print(f"      {k:<14} R²={v['r2']:.3f}  CV-R²={v['cv_r2']:.3f}  MAPE={v['mape']:.1f}%")
print("="*58)
PYEOF

echo -e "\n${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
echo -e "${GREEN}  ✅  Upgrade complete!${RESET}"
echo -e "${GREEN}     Restart your Flask app and hit /ml-metrics to verify.${RESET}"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
