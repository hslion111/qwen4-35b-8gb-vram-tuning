#!/usr/bin/env bash
# Sanitized WSL2 SGLang 1.0.1 launcher: Ling-3.0-tiny-int4 single-stream DFLASH speculative decoding (bs=1, ~7,434-7,620 MiB)
set -euo pipefail

VENV_DIR="${SGLANG_VENV_DIR:-/opt/sglang-env/venv}"
MODEL_PATH="${LING3_INT4_MODEL_PATH:-/path/to/Ling-3.0-tiny-int4}"
DRAFT_SHIM_PATH="${LING3_DFLASH_SHIM_PATH:-/path/to/ubtree_as_dflash_shim}"
HOST="${SGLANG_HOST:-127.0.0.1}"
PORT="${SGLANG_PORT:-30000}"

source "${VENV_DIR}/bin/activate"

exec python3 -m sglang.launch_server \
  --model-path "${MODEL_PATH}" \
  --served-model-name ling3-tiny-int4 \
  --host "${HOST}" \
  --port "${PORT}" \
  --tp-size 1 \
  --quantization compressed-tensors \
  --kv-cache-dtype fp8_e4m3 \
  --max-total-tokens 20480 \
  --mem-fraction-static 0.95 \
  --max-running-requests 1 \
  --max-mamba-cache-size 1 \
  --attention-backend triton \
  --mamba-backend triton \
  --linear-attn-backend triton \
  --mamba-ssm-dtype float16 \
  --disable-radix-cache \
  --speculative-algorithm DFLASH \
  --speculative-draft-model-path "${DRAFT_SHIM_PATH}" \
  --speculative-draft-model-quantization unquant \
  --speculative-num-draft-tokens 16 \
  --speculative-dflash-block-size 16 \
  --speculative-draft-attention-backend triton \
  --enable-linear-replayssm-spec \
  --cuda-graph-backend-prefill disabled \
  --cuda-graph-backend-decode full \
  --cuda-graph-bs-decode 1 \
  --reasoning-parser ling3 \
  --tool-call-parser ling3 \
  --trust-remote-code
