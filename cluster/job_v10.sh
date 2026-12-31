#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=q_ug1x48
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=2880
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-v10
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 48-hour part of the issue #25 run: ls20, ft09 and vc33, each its own
# runner process and run directory (runs/<game>-v10), all in this one job, as
# #23's cluster/job_v8.sh. Parts 1 and 2 (jobs 77048, 77049) were 6 hours on
# QoS normal; the account has the 48-hour QoS since 2026-12-28. Still 18 CPUs
# and 60 GB (the QoS allows 40 / 128 GB): the runners mostly wait for the
# model. Submit from the repo root on TC1 (~/evo-harness-25):
#     mkdir -p logs
#     sbatch cluster/job_v10.sh                                  # every game
#     sbatch --export=ALL,GAMES=ft09:vc33 cluster/job_v10.sh     # some games
#     sbatch --export=ALL,MODE=final_check cluster/job_v10.sh    # after round 15
# The same script runs every part: --resume starts a run if it is new and
# continues it otherwise; a game that has finished round 15 exits at once.
# The job's exit code does not say how each game ended: read each game's
# runs/<game>-v10/run_state.json and logs/<game>-v10_<job>.log. Nothing is
# resubmitted automatically.
#
# The model is called over an API: no GPU, no model server. Secrets come
# from ~/.evo_harness_env (chmod 600), never from this file.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
# The games run from environment_files/; no ARC API call is needed.
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1
# Issue #25: episodes that end on the 4 h time limit are accepted, so a run
# does not pause for the owner after round 0 (evolve/loop.py).
export EVO_ROUND0_OK=1

GAMES=${GAMES:-"ls20:ft09:vc33"}
GAMES=${GAMES//:/ }
MODE=${MODE:-run}
CONFIG=${CONFIG:-config_evolve_25.yaml}
# The job's length, as in --time above, and when the runners stop by
# themselves. The config still says 360 / 340 (6-hour parts) and must not
# change within a run: a runner refuses to resume on another config hash.
LIMITS="--time-limit-min 2880 --stop-by-min 2860"

echo "=== node $(hostname), job $SLURM_JOB_ID, games $GAMES, mode $MODE, config $CONFIG, commit $(cat COMMIT), start $(date +%FT%T) ==="
PIDS=""
for G in $GAMES; do
  case "$MODE" in
    final_check)
      python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v10" \
        --stage final_check --resume $LIMITS > "logs/${G}-v10-final_${SLURM_JOB_ID}.log" 2>&1 & ;;
    *)
      python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v10" \
        --rounds 15 --resume $LIMITS > "logs/${G}-v10_${SLURM_JOB_ID}.log" 2>&1 & ;;
  esac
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
