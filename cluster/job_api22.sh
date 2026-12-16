#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=360
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-ft09-v7d
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 6-hour part of an issue #22 run (Fix D): ft09 only, script A (the model
# is called over an API: no GPU). Two runs, one job each, at the same time
# (2 jobs x 10 CPUs x 30 GB: within MaxTRESPU 20 CPUs, 64 GB). Submit from the
# repo root on TC1 (~/evo-harness-22):
#     mkdir -p logs
#     sbatch --export=ALL,RUN=A --job-name=evo-ft09-v7d cluster/job_api22.sh
#     sbatch --export=ALL,RUN=B --job-name=evo-ft09-v7d-b cluster/job_api22.sh
# Run A starts from v0 (runs/ft09-v7d). Run B starts from #16's final parent
# v4 (runs/ft09-v7d-from16v4, --start-harness baselines/issue16_ft09_v4).
# The same script runs every part: --resume starts a run if it is new and
# continues it otherwise. Nothing is resubmitted automatically. #16's, #17's,
# #18's and #20's run directories are not used.
#
# Secrets come from ~/.evo_harness_env (chmod 600), never from this file.

GAME=ft09
RUN="${RUN:-A}"
case "$RUN" in
  A) DIR="runs/ft09-v7d"; START=() ;;
  B) DIR="runs/ft09-v7d-from16v4"; START=(--start-harness baselines/issue16_ft09_v4) ;;
  *) echo "RUN must be A or B, not '$RUN'"; exit 2 ;;
esac

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
# The game runs from environment_files/; no ARC API call is needed.
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, run $RUN ($DIR), commit $(cat COMMIT), start $(date +%FT%T) ==="
python evolve_run.py --config config_evolve_22.yaml --game "$GAME" --run-dir "$DIR" "${START[@]}" --resume &
PID=$!
# SLURM sends USR1 to this shell 15 minutes before the limit; pass it on.
trap 'kill -USR1 $PID' USR1
wait $PID; RC=$?
if [ $RC -gt 128 ]; then wait $PID; RC=$?; fi
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
