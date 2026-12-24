#!/usr/bin/env bash
set -euo pipefail

# Isolated sandbox runner for Topic 9 Coding Assistant.
# Mounts the target workspace READ-ONLY at /repo:ro and copies it into an
# ephemeral tmpfs at /work so generated code cannot modify host files.

WORKSPACE_DIR="${1:-$PWD/workspace/sample-python-repository}"
TEST_TARGET="${2:-}"
IMAGE="${SANDBOX_IMAGE:-coding-agent-sandbox:latest}"
TIMEOUT_SECONDS="${SANDBOX_TIMEOUT_SECONDS:-180}"

if [[ ! -d "$WORKSPACE_DIR" ]]; then
  echo "Workspace directory not found: $WORKSPACE_DIR" >&2
  exit 2
fi

PYTEST_CMD="pytest -q"
if [[ -n "$TEST_TARGET" ]]; then
  PYTEST_CMD="pytest -q -- $TEST_TARGET"
fi

docker run --rm \
  --network none \
  --cpus 1 \
  --memory 1g \
  --pids-limit 128 \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --read-only \
  --user 10001:10001 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=10001,gid=10001,mode=1777 \
  --tmpfs /work:rw,nosuid,size=128m,uid=10001,gid=10001,mode=0755 \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -e HOME=/tmp \
  -e PYTHONPATH=/work/src \
  -v "${WORKSPACE_DIR}:/repo:ro" \
  -w /work \
  "$IMAGE" \
  sh -c "cp -r /repo/. /work/ && timeout ${TIMEOUT_SECONDS} ${PYTEST_CMD}"
