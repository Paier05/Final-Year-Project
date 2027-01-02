#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=45
#SBATCH --job-name=smoke-v11
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Smoke check for issue #27, in the setup of the real run: all three games in
# one job, the same resources. Submit from the repo root on TC1
# (~/evo-harness-27):
#     mkdir -p logs
#     sbatch cluster/job_smoke_v11.sh
# 1. the test suite (scorer/tests27.py -- protected text, KEY CHANGES, skills that
#    work on later levels -- and the leak tests on
#    all three games included);
# 2. per game, at the same time, evolve/smoke.py in runs/smoke_<game>-v11_<job>
#    with config_evolve_27.yaml: the game steps, the model answers from this
#    node, one short episode per seed at the new budget (no turn, token or
#    reset cap; it ends on 12 actions or 300 s), a checkpoint and a resume,
#    the action record, the state-change and repeat checks, one Meta LLM call
#    and the leak scan of that real Meta input (#18), and (#23) the removed
#    limits, a forced Level-1 clear that must play on into Level 2 (ft09,
#    vc33), the game-over reset on Level 2 (vc33), the frame evidence per
#    level and the leak scan of that Meta input, and (#25) on the episodes just
#    played: a compose edit that passes and one that fails, an archive import,
#    the nested-call count, F3 on a fixture with cleared and failed levels, one
#    Meta call with the two new sections, an episode that ends on a short time
#    limit and a second part that still starts a batch, and (#27) a dropped
#    protected_text edit and an append edit, a KEY CHANGES block on a fixture,
#    the fixed-position, other-level and Level-1 checks; each game's output in
#    logs/smoke_<game>-v11_<job>.log;
# 3. earlier runs' directories have no file newer than the start of this job.
# If any step fails the job exits non-zero: do not start the real run.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1
MARK=$(mktemp)

echo "=== node $(hostname), job $SLURM_JOB_ID, commit $(cat COMMIT), start $(date +%FT%T), $(python --version) ==="
echo "=== 1/3 test suite ==="
python -m evolve.selftest
TESTS=$?
echo "=== test suite exit code: $TESTS ==="
if [ $TESTS -ne 0 ]; then rm -f "$MARK"; exit $TESTS; fi

echo "=== 2/3 preflight, ls20 ft09 vc33 at once ==="
PIDS=""
for G in ls20 ft09 vc33; do
  python evolve_run.py --config config_evolve_27.yaml --game "$G" --stage smoke \
    --run-dir "runs/smoke_${G}-v11_$SLURM_JOB_ID" > "logs/smoke_${G}-v11_${SLURM_JOB_ID}.log" 2>&1 &
  PIDS="$PIDS $G:$!"
done
SMOKE=0
for ENTRY in $PIDS; do
  G=${ENTRY%%:*}; P=${ENTRY##*:}
  wait "$P"; RC=$?
  echo "--- $G: preflight exit code $RC"
  grep -E "^\s+\[(PASS|FAIL|n/a )\]|smoke test:" "logs/smoke_${G}-v11_${SLURM_JOB_ID}.log"
  if [ $RC -ne 0 ]; then SMOKE=$RC; fi
done

echo "=== 3/3 earlier runs' directories untouched ==="
TOUCHED=0
for D in ~/evo-harness/runs/v3 ~/evo-harness/runs/ft09 ~/evo-harness/runs/vc33 \
         ~/evo-harness-16/runs/ft09-v4 ~/evo-harness-16/runs/vc33-v4 ~/evo-harness-17/runs/ft09-v5 \
         ~/evo-harness-18/runs/ls20-v6 ~/evo-harness-18/runs/ft09-v6 ~/evo-harness-18/runs/vc33-v6 \
         ~/evo-harness-20/runs/ft09-v6c ~/evo-harness-22/runs/ft09-v7d ~/evo-harness-22/runs/ft09-v7d-from16v4 \
         ~/evo-harness-23/runs/ls20-v8 ~/evo-harness-23/runs/ft09-v8 ~/evo-harness-23/runs/vc33-v8 \
         ~/evo-harness-24/runs ~/evo-harness-25/runs; do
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
