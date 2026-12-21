#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=360
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-v6
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 6-hour part of the issue #18 run: ls20, ft09 and vc33, each its own
# runner process and run directory (runs/<game>-v6), all in this one job
# (TC1 allows 2 jobs; this one uses 18 CPUs and 60 GB of the 20 / 64 GB
# MaxTRESPU, so nothing else may run beside it). Submit from the repo root on
# TC1 (~/evo-harness-18):
#     mkdir -p logs
#     sbatch cluster/job_v6.sh                                  # every game
#     sbatch --export=ALL,GAMES=ft09:vc33 cluster/job_v6.sh     # some games
#     sbatch --export=ALL,MODE=final_check cluster/job_v6.sh    # after round 10
# The same script runs every part: --resume starts a run if it is new and
# continues it otherwise; a game that has finished round 10 exits at once.
# The job's exit code does not say how each game ended: read each game's
# runs/<game>-v6/run_state.json and logs/<game>-v6_<job>.log. Nothing is
# resubmitted automatically.
#
# The model is called over an API (as in #16): no GPU, no model server.
# Secrets come from ~/.evo_harness_env (chmod 600), never from this file.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
# The games run from environment_files/; no ARC API call is needed.
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

GAMES=${GAMES:-"ls20:ft09:vc33"}
GAMES=${GAMES//:/ }
MODE=${MODE:-run}

if [ "${SERVE_MODEL:-0}" = 1 ]; then
  echo "SERVE_MODEL=1: not set up. #16 called the model over an API; there is no on-node server to start." >&2
  exit 2
fi

echo "=== node $(hostname), job $SLURM_JOB_ID, games $GAMES, mode $MODE, commit $(cat COMMIT), start $(date +%FT%T) ==="
PIDS=""
for G in $GAMES; do
  if [ "$MODE" = final_check ]; then
    python evolve_run.py --config config_evolve_18.yaml --game "$G" --run-dir "runs/${G}-v6" \
      --stage final_check --resume > "logs/${G}-v6-final_${SLURM_JOB_ID}.log" 2>&1 &
  else
    python evolve_run.py --config config_evolve_18.yaml --game "$G" --run-dir "runs/${G}-v6" \
      --rounds 10 --resume > "logs/${G}-v6_${SLURM_JOB_ID}.log" 2>&1 &
  fi
  PIDS="$PIDS $!"
  echo "  $G: pid $!"
done

# SLURM sends USR1 to this shell 15 minutes before the limit: pass it on to
# every runner, which saves its state and exits.
trap 'kill -USR1 $PIDS 2>/dev/null' USR1
alive() { for p in $PIDS; do kill -0 "$p" 2>/dev/null && return 0; done; return 1; }
while alive; do wait $PIDS; done

echo "=== end $(date +%FT%T) ==="
exit 0
