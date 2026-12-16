#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=120
#SBATCH --job-name=replay-ft09-v7d
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Issue #22, step 5: the offline replay test (analysis/issue22_replay.py). No
# game is played: #16's round-5 and #20's round-3 Meta inputs, each as #20
# (C) and #22 (D, + Fix D) build them, 30 Meta LLM calls each (120) with the
# live run's model and temperature (config_evolve_22.yaml), then the
# fact-check labels and the automatic counts in results/issue22/replay/.
# Submit from the repo root on TC1 (~/evo-harness-22):
#     mkdir -p logs
#     sbatch cluster/job_replay22.sh
# Resumable: a rerun requests only the outputs not saved yet. The model is
# called over an API: no GPU. Secrets come from ~/.evo_harness_env.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, commit $(cat COMMIT), start $(date +%FT%T) ==="
python -m analysis.issue22_replay --n 30 --workers 5 --out results/issue22/replay
RC=$?
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
