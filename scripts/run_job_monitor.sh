#!/bin/zsh
set -eu

PROJECT_DIR="/Users/work/Desktop/NewGradRoleTracker"

cd "$PROJECT_DIR"
exec "$PROJECT_DIR/.venv/bin/python" -m job_monitor.main
