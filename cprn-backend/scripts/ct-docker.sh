#!/usr/bin/env bash
# Guarded wrapper around `docker compose` for the isolated CommUnity test stack.
#
#   scripts/ct-docker.sh up -d db           start only the test Postgres
#   scripts/ct-docker.sh ps | logs | stop | exec ...
#
# Guarantees:
#   * always uses project name "community_test" and docker-compose.community_test.yml
#   * refuses anything that could touch other Docker resources (volume removal flags, prune, system, rm -f of
#     arbitrary names ...). Only an allow-list of compose sub-commands is accepted.
#   * never uses `down -v` / `--volumes` / `--rmi`.
# Removing the test volume (if ever needed) must be done manually and explicitly:
#   docker volume rm community_test_pgdata
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="community_test"
FILE="docker-compose.community_test.yml"
ENVFILE=".env.community_test"

[ -f "$ENVFILE" ] || { echo "missing $ENVFILE (run scripts/make_test_env.py)"; exit 2; }

# collect args, find the compose sub-command (first arg that is not a global/profile flag)
args=("$@")
sub=""
skip_next=0
for a in "${args[@]}"; do
  if [ "$skip_next" = 1 ]; then skip_next=0; continue; fi
  case "$a" in
    --profile) skip_next=1 ;;
    -*) ;;
    *) sub="$a"; break ;;
  esac
done

case "$sub" in
  up|build|ps|logs|stop|start|restart|exec|run|config|down|images|top) ;;
  *) echo "REFUSED: sub-command '$sub' is not allowed by ct-docker.sh"; exit 3 ;;
esac

for a in "${args[@]}"; do
  case "$a" in
    -v|--volumes|--rmi|--remove-orphans|-p|--project-name|-f|--file|prune)
      echo "REFUSED: flag/arg '$a' is not allowed by ct-docker.sh"; exit 3 ;;
  esac
done

echo ">> docker compose -p $PROJECT -f $FILE --env-file $ENVFILE ${args[*]}"
exec docker compose -p "$PROJECT" -f "$FILE" --env-file "$ENVFILE" "${args[@]}"
