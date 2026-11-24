#!/usr/bin/env bash
# Local development runner - uses extended market hours (00:00-23:59)
# Usage: ./run_local.sh [--dry-run]

set -e

echo "🔧 Running locally with extended market hours (00:00-23:59)"
echo "📁 Config: config/settings.local.yaml"

uv run python -m etf_alert --config config/settings.local.yaml "$@"