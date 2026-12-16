#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=30G
#SBATCH --time=15
#SBATCH --job-name=smoke-ft09-v7d
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Smoke check for issue #22, in the setup of the real runs (script A, ft09).
# Submit from the repo root on TC1 (~/evo-harness-22):
#     mkdir -p logs
#     sbatch cluster/job_smoke22.sh
# The job: the test suite (#22's tests included), then the preflight
# (evolve/smoke.py: the game steps, the model endpoint answers from this
# node, a short run with all 5 seeds starting, the action record, a
# checkpoint and a resume, the state-change and repeat checks, #20's Fix C
# check, and #22's: D1's lines and sentence and the claims-review paragraph
# in the Meta input, the "unverified" header with Run B's start harness as
# the parent, and one real Meta LLM call whose claims_review must parse), in
# its own run directory runs/smoke_ft09-v7d_<job>. Last, #16's, #17's, #18's
# and #20's run directories must have no file newer than the start of this
# job. If any step fails the job exits non-zero: do not start the real runs.

GAME=ft09

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1
MARK=$(mktemp)

echo "=== node $(hostname), job $SLURM_JOB_ID, game $GAME, commit $(cat COMMIT), start $(date +%FT%T), $(python --version) ==="
echo "=== 1/3 test suite ==="
python -m evolve.selftest
TESTS=$?
echo "=== test suite exit code: $TESTS ==="
if [ $TESTS -ne 0 ]; then rm -f "$MARK"; exit $TESTS; fi

echo "=== 2/3 preflight ==="
python evolve_run.py --config config_evolve_22.yaml --game "$GAME" --stage smoke --run-dir "runs/smoke_${GAME}-v7d_$SLURM_JOB_ID"
SMOKE=$?
echo "=== preflight exit code: $SMOKE ==="

echo "=== 3/3 #16's, #17's, #18's and #20's run directories untouched ==="
TOUCHED=0
for D in ~/evo-harness-16/runs/ft09-v4 ~/evo-harness-16/runs/vc33-v4 ~/evo-harness-17/runs/ft09-v5 \
         ~/evo-harness-18/runs/ft09-v6 ~/evo-harness-18/runs/vc33-v6 ~/evo-harness-20/runs/ft09-v6c; do
  if [ -d "$D" ]; then
    N=$(find "$D" -newer "$MARK" | wc -l)
    echo "$D: $N file(s) changed since this job started"
    TOUCHED=$((TOUCHED + N))
  else
    echo "$D: not there"
  fi
done
rm -f "$MARK"
echo "=== end $(date +%FT%T) ==="
if [ $SMOKE -ne 0 ]; then exit $SMOKE; fi
if [ $TOUCHED -ne 0 ]; then exit 4; fi
exit 0
