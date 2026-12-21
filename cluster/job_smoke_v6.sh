#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=15
#SBATCH --job-name=smoke-v6
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Smoke check for issue #18, in the setup of the real run: all three games in
# one job, the same resources. Submit from the repo root on TC1
# (~/evo-harness-18):
#     mkdir -p logs
#     sbatch cluster/job_smoke_v6.sh
# 1. the test suite (the leak test for ls20, ft09 and vc33 included);
# 2. per game, at the same time, evolve/smoke.py in runs/smoke_<game>-v6_<job>:
#    the game steps, the model answers from this node, a short episode with
#    all 5 seeds starting, a checkpoint and a resume, the action record, the
#    state-change and repeat checks, and (#18) one Meta LLM call with player
#    and Meta tokens recorded separately, a leak scan of that real Meta input;
#    each game's output in logs/smoke_<game>-v6_<job>.log;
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
  python evolve_run.py --config config_evolve_18.yaml --game "$G" --stage smoke \
    --run-dir "runs/smoke_${G}-v6_$SLURM_JOB_ID" > "logs/smoke_${G}-v6_${SLURM_JOB_ID}.log" 2>&1 &
  PIDS="$PIDS $G:$!"
done
SMOKE=0
for ENTRY in $PIDS; do
  G=${ENTRY%%:*}; P=${ENTRY##*:}
  wait "$P"; RC=$?
  echo "--- $G: preflight exit code $RC"
  grep -E "^\s+\[(PASS|FAIL|n/a )\]|smoke test:" "logs/smoke_${G}-v6_${SLURM_JOB_ID}.log"
  if [ $RC -ne 0 ]; then SMOKE=$RC; fi
done

echo "=== 3/3 earlier runs' directories untouched ==="
TOUCHED=0
for D in ~/evo-harness/runs/v3 ~/evo-harness/runs/ft09 ~/evo-harness/runs/vc33 \
         ~/evo-harness-16/runs/ft09-v4 ~/evo-harness-16/runs/vc33-v4 ~/evo-harness-17/runs/ft09-v5; do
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
