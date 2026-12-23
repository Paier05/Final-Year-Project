#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=15
#SBATCH --job-name=smoke-ft09-v9e
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Smoke check for issue #24, in the setup of the real runs (script A, ft09).
# Submit from the repo root on TC1 (~/evo-harness-24):
#     mkdir -p logs
#     sbatch cluster/job_smoke24.sh                                       # Run A's config
#     sbatch --export=ALL,CONFIG=config_evolve_24_c3.yaml cluster/job_smoke24.sh   # Run B's
# The job: the test suite in parts, 5 at a time (#24's tests included), then
# the preflight (evolve/smoke.py: the game steps, the model endpoint answers
# from this node, a short run with all 5 seeds starting, a checkpoint and a
# resume, #16's, #20's and #22's checks, and #24's: goal_state claims are
# extracted by the model, a planted "fill the bar" edit is dropped as
# contradicted_goal, and its corrected version is not a repeat), in its own
# run directory runs/smoke_ft09-v9e_<job>. Last, the earlier issues' run
# directories must have no file newer than the start of this job (#23's are
# only listed: it may be running). If any step fails the job exits non-zero:
# do not start the real runs.

GAME=ft09
CONFIG="${CONFIG:-config_evolve_24.yaml}"

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1
MARK=$(mktemp)

echo "=== node $(hostname), job $SLURM_JOB_ID, game $GAME, $CONFIG, commit $(cat COMMIT), start $(date +%FT%T), $(python --version) ==="
echo "=== 1/3 test suite ==="
python -m evolve.selftest --jobs 5
TESTS=$?
echo "=== test suite exit code: $TESTS ==="
if [ $TESTS -ne 0 ]; then rm -f "$MARK"; exit $TESTS; fi

echo "=== 2/3 preflight ==="
python evolve_run.py --config "$CONFIG" --game "$GAME" --stage smoke --run-dir "runs/smoke_${GAME}-v9e_$SLURM_JOB_ID"
SMOKE=$?
echo "=== preflight exit code: $SMOKE ==="

echo "=== 3/3 the earlier issues' run directories untouched ==="
TOUCHED=0
for D in ~/evo-harness-16/runs/ft09-v4 ~/evo-harness-16/runs/vc33-v4 ~/evo-harness-17/runs/ft09-v5 \
         ~/evo-harness-18/runs/ft09-v6 ~/evo-harness-18/runs/vc33-v6 ~/evo-harness-20/runs/ft09-v6c \
         ~/evo-harness-22/runs/ft09-v7d ~/evo-harness-22/runs/ft09-v7d-from16v4; do
  if [ -d "$D" ]; then
    N=$(find "$D" -newer "$MARK" | wc -l)
    echo "$D: $N file(s) changed since this job started"
    TOUCHED=$((TOUCHED + N))
  else
    echo "$D: not there"
  fi
done
for D in ~/evo-harness-23/runs/*/; do
  [ -d "$D" ] && echo "#23, listed only: $D: $(find "$D" -newer "$MARK" | wc -l) file(s) changed since this job started"
done
rm -f "$MARK"
echo "=== end $(date +%FT%T) ==="
if [ $SMOKE -ne 0 ]; then exit $SMOKE; fi
if [ $TOUCHED -ne 0 ]; then exit 4; fi
exit 0
