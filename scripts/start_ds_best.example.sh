#!/usr/bin/env bash
# Example launch script for DeepSeek-V4.1-Flash (EXL3) on Apple Silicon via mlx-serve
# Verified lossless --kv-quant 8 + MTP depth 3 + optional domain-specific resident expert seed.
set -euo pipefail

CTX="${1:-65536}"
KV_QUANT="${KV_QUANT:-8}"
WIRED_MARGIN="${WIRED_MARGIN:-4}"
MTP_MAX_DEPTH="${MTP_MAX_DEPTH:-3}"

# Set these to your local paths:
: "${MLX_SERVE_BIN:?Set MLX_SERVE_BIN to your mlx-serve binary}"
: "${MODEL_DIR:?Set MODEL_DIR to your model directory}"

# Optional: domain-specific resident expert usage seed (e.g., JP + Math + Finance)
if [ -n "${EXPERT_USAGE_DIR:-}" ] && [ -f "${EXPERT_USAGE_DIR}/expert-usage-v1.json" ]; then
  export TURBOEXL3_DS41_RESIDENT_SEED="${TURBOEXL3_DS41_RESIDENT_SEED:-usage}"
  export TURBOEXL3_DS41_EXPERT_USAGE_DIR="${EXPERT_USAGE_DIR}"
fi

exec "${MLX_SERVE_BIN}" "${MODEL_DIR}" \
  --ctx-size "${CTX}" \
  --kv-quant "${KV_QUANT}" \
  --wired-margin-gib "${WIRED_MARGIN}" \
  --mtp-max-depth "${MTP_MAX_DEPTH}"
