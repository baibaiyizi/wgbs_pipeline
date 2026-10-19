#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export MPLCONFIGDIR="${MPLCONFIGDIR:-$ROOT/.cache/matplotlib}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
"$PYTHON_BIN" "$ROOT/scripts/render.py" \
  --kind effect \
  --input "$ROOT/examples/public_pfos_effect.tsv" \
  --output "$ROOT/previews/python_effect" \
  --value-label 'log2 effect (PFOS − vehicle); frozen 95% Welch CI'
