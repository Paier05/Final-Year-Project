#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=360
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-ft09-v9e
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 6-hour part of an issue #24 run (Fix E): ft09 only, script A (the model
# is called over an API: no GPU). Two runs, one job each, at the same time
# (2 jobs x 10 CPUs x 30 GB: within MaxTRESPU 20 CPUs, 64 GB). #23 uses the
# same two job slots: do not submit while it has a job, unless the owner says
# so. Submit from the repo root on TC1 (~/evo-harness-24):
#     mkdir -p logs
#     sbatch --export=ALL,RUN=A --job-name=evo-ft09-v9e cluster/job_api24.sh
#     sbatch --export=ALL,RUN=B --job-name=evo-ft09-v9e-c3 cluster/job_api24.sh
# Run A: Fix E, C3 off (runs/ft09-v9e). Run B: Fix E and C3
# (runs/ft09-v9e-c3), only if the owner confirmed it. Both start from v0.
# The same script runs every part: --resume starts a run if it is new and
# continues it otherwise. Nothing is resubmitted automatically. No earlier
# issue's run directory is used.
#
# Secrets come from ~/.evo_harness_env (chmod 600), never from this file.

GAME=ft09
RUN="${RUN:-A}"
case "$RUN" in
  A) DIR="runs/ft09-v9e"; CONFIG=config_evolve_24.yaml ;;
  B) DIR="runs/ft09-v9e-c3"; CONFIG=config_evolve_24_c3.yaml ;;
  *) echo "RUN must be A or B, not '$RUN'"; exit 2 ;;
esac

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
# The game runs from environment_files/; no ARC API call is needed.
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, run $RUN ($DIR, $CONFIG), commit $(cat COMMIT), start $(date +%FT%T) ==="
python evolve_run.py --config "$CONFIG" --game "$GAME" --run-dir "$DIR" --resume &
PID=$!
# SLURM sends USR1 to this shell 15 minutes before the limit; pass it on.
trap 'kill -USR1 $PID' USR1
wait $PID; RC=$?
if [ $RC -gt 128 ]; then wait $PID; RC=$?; fi
echo "=== end $(date +%FT%T), exit code $RC ==="
exit $RC
