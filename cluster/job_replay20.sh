#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=180
#SBATCH --job-name=replay-ft09-v6c
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Issue #20, step 5: the offline replay test (analysis/issue20_replay.py). No
# game is played: #16's round-5 Meta input as #16 (A), #17 (B, Fix B) and
# #20 (C, Fix B + Fix C) built it, 10 Meta LLM calls each with the live
# run's model and temperature (config_evolve_20.yaml), then the fact-check
# labels and the 3 x 3 table in results/issue20/replay/. Submit from the repo
# root on TC1 (~/evo-harness-20):
#     mkdir -p logs
#     sbatch cluster/job_replay20.sh
# Resumable: a rerun requests only the outputs not saved yet. The model is
# called over an API: no GPU. Secrets come from ~/.evo_harness_env.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, commit $(cat COMMIT), start $(date +%FT%T) ==="
python -m analysis.issue20_replay --n 10 --workers 5 --out results/issue20/replay
RC=$?
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
