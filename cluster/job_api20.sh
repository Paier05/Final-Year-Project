#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=360
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-ft09-v6c
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 6-hour part of the issue #20 run (Fix C): ft09 only, the issue's script A (the
# model is called over an API: one job per part, no GPU). Submit from the repo
# root on TC1 (~/evo-harness-20):
#     mkdir -p logs
#     sbatch cluster/job_api20.sh
# 10 CPUs, 30 GB, no GPU: within MaxTRESPU (20 CPUs, 64 GB, 1 GPU). The same
# script runs every part: --resume starts the run if it is new and continues
# it otherwise. Nothing is resubmitted automatically. The run directory is
# runs/ft09-v6c (#18 already used runs/ft09-v6); #16-#18's runs are not used.
#
# Secrets come from ~/.evo_harness_env (chmod 600), never from this file.

GAME="${GAME:-ft09}"

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
# The game runs from environment_files/; no ARC API call is needed.
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, game $GAME, commit $(cat COMMIT), start $(date +%FT%T) ==="
python evolve_run.py --config config_evolve_20.yaml --game "$GAME" --run-dir "runs/${GAME}-v6c" --resume &
PID=$!
# SLURM sends USR1 to this shell 15 minutes before the limit; pass it on.
trap 'kill -USR1 $PID' USR1
wait $PID; RC=$?
if [ $RC -gt 128 ]; then wait $PID; RC=$?; fi
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
