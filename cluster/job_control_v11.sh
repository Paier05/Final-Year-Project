#!/bin/bash
#SBATCH --partition=UGGPU-TC1
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --cpus-per-task=18
#SBATCH --mem=60G
#SBATCH --time=330
#SBATCH --signal=B:USR1@900
#SBATCH --job-name=ctl-v11
#SBATCH --output=logs/output_%x_%j.out
#SBATCH --error=logs/error_%x_%j.err

# Issue #27, follow-up: vc33's start version (#25's v5) without the KEY CHANGES
# block, seeds 1-10 at once, 4 h per episode, no evolution. Output:
# runs/control_v11/vc33. Submit from the repo root on TC1 (~/evo-harness-27):
#     sbatch cluster/job_control_v11.sh
# --resume starts it if it is new and replays cut episodes otherwise. Nothing
# is resubmitted automatically. Secrets come from ~/.evo_harness_env.

module load anaconda
source activate evo-harness
set -a; source ~/.evo_harness_env; set +a
export OPERATION_MODE=offline
export PYTHONUNBUFFERED=1

echo "=== node $(hostname), job $SLURM_JOB_ID, control vc33, commit $(cat COMMIT), start $(date +%FT%T) ==="
python evolve_run.py --config config_control_27.yaml --game vc33 --stage control --resume \
  --time-limit-min 330 --stop-by-min 312 > "logs/vc33-control-v11_${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
# SLURM sends USR1 to this shell 15 minutes before the limit: pass it on.
trap 'kill -USR1 $PID 2>/dev/null' USR1
while kill -0 "$PID" 2>/dev/null; do wait "$PID"; done
echo "=== end $(date +%FT%T) ==="
exit 0
