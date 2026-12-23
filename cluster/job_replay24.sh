#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=240
#SBATCH --job-name=replay-ft09-v9e
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Issue #24, step 5: offline tests 1 and 2 (analysis/issue24_replay.py). No
# game is played. Test 1: the new extraction and E1 on #22's 120 saved outputs
# (120 extraction calls). Test 2: D, E and F on two inputs, 30 outputs each,
# through the real Validate step (60 new Meta LLM calls for F, the retries,
# and 2 extraction calls per output). Results in results/issue24/replay/.
# Submit from the repo root on TC1 (~/evo-harness-24):
#     mkdir -p logs
#     sbatch cluster/job_replay24.sh
# Resumable: a rerun asks only for what is not saved yet. The model is called
# over an API: no GPU. Secrets come from ~/.evo_harness_env.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, commit $(cat COMMIT), start $(date +%FT%T) ==="
python -m analysis.issue24_replay --test all --n 30 --workers 6 --out results/issue24/replay
RC=$?
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
