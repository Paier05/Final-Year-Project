#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=360
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=evo-v8
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# One 6-hour part of the issue #23 run: ls20, ft09 and vc33, each its own
# runner process and run directory (runs/<game>-v8), all in this one job, as
# #18's cluster/job_v6.sh (18 CPUs and 60 GB of the 20 / 64 GB MaxTRESPU, so
# nothing else may run beside it). Submit from the repo root on TC1
# (~/evo-harness-23):
#     mkdir -p logs
#     sbatch cluster/job_v8.sh                                  # every game
#     sbatch --export=ALL,GAMES=ft09:vc33 cluster/job_v8.sh     # some games
#     sbatch --export=ALL,MODE=final_check cluster/job_v8.sh    # after round 15
#     sbatch --export=ALL,MODE=control cluster/job_v8.sh        # #18's parents, 400 moves
#     sbatch --export=ALL,EVO_ROUND0_OK=1 cluster/job_v8.sh     # only with the owner's OK:
#         a run whose round 0 had an episode at >= 80 % of the time limit
#         pauses before round 1 (the issue: ask the owner first)
#     CONFIG=config_remeasure_23.yaml MODE=control GAMES=ft09 # replay ft09's parent v1 on seeds 1-5
#     MODE=remeasured GAMES=ft09 # put that replay into the run (evolve/remeasure.py), then its rounds
# The same script runs every part: --resume starts a run if it is new and
# continues it otherwise; a game that has finished round 15 exits at once.
# The job's exit code does not say how each game ended: read each game's
# runs/<game>-v8/run_state.json and logs/<game>-v8_<job>.log. Nothing is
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

GAMES=${GAMES:-"ls20:ft09:vc33"}
GAMES=${GAMES//:/ }
MODE=${MODE:-run}
CONFIG=${CONFIG:-config_evolve_23.yaml}

echo "=== node $(hostname), job $SLURM_JOB_ID, games $GAMES, mode $MODE, config $CONFIG, commit $(cat COMMIT), start $(date +%FT%T) ==="
PIDS=""
for G in $GAMES; do
  case "$MODE" in
    final_check)
      python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v8" \
        --stage final_check --resume > "logs/${G}-v8-final_${SLURM_JOB_ID}.log" 2>&1 & ;;
    control)
      # --run-dir: the control uses the model this game's run used
      python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v8" \
        --stage control --resume > "logs/${G}-v8-control_${SLURM_JOB_ID}.log" 2>&1 & ;;
    remeasured)
      # ft09 only: finish the replay of v1 if it is not (it exits at once if it
      # is), put it into the run, then go on with the rounds. A step that fails
      # stops here, so no version is gated against the old v1. The minutes the
      # replay used come off the run's time limit.
      ( python evolve_run.py --config config_remeasure_23.yaml --game "$G" --run-dir "runs/${G}-v8" \
          --stage control --resume \
        && python -m evolve.remeasure --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v8" \
          --source "runs/remeasure_v8/$G" --version v1 --note "owner's OK 2026-12-26" \
        && python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v8" \
          --rounds 15 --resume --elapsed-min $((SECONDS / 60)) \
      ) > "logs/${G}-v8_${SLURM_JOB_ID}.log" 2>&1 & ;;
    *)
      python evolve_run.py --config "$CONFIG" --game "$G" --run-dir "runs/${G}-v8" \
        --rounds 15 --resume > "logs/${G}-v8_${SLURM_JOB_ID}.log" 2>&1 & ;;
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
