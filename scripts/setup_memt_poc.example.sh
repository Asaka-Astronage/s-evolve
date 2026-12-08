#!/usr/bin/env bash
# Optional external dynamic-memory backend PoC: MemTensor/MemT-1.0-Nano + tak633b/memt-mlx
# NOTE: tak633b/memt-mlx is licensed under PolyForm Noncommercial.
# This script is kept separate from the MIT core and downloads/converts into MEM_ROOT.
set -euo pipefail

MEM_ROOT="${1:-./memt-poc}"
mkdir -p "$MEM_ROOT"
export HF_HOME="$MEM_ROOT/hf-cache"
export UV_CACHE_DIR="$MEM_ROOT/uv-cache"

if [ ! -d "$MEM_ROOT/venv" ]; then
  uv venv --python 3.12 "$MEM_ROOT/venv"
fi
py="$MEM_ROOT/venv/bin/python"
uv pip install --python "$py" 'mlx==0.32.4' 'mlx-lm==0.32.2' huggingface_hub

if [ ! -d "$MEM_ROOT/memt-mlx/.git" ]; then
  git clone https://github.com/tak633b/memt-mlx.git "$MEM_ROOT/memt-mlx"
fi
git -C "$MEM_ROOT/memt-mlx" checkout --detach aff7cf9c444c29bdfb89587769af2767a40edc27

"$MEM_ROOT/venv/bin/hf" download MemTensor/MemT-1.0-Nano \
  --revision 4c08f5aa0a07972ea9c5525fafdcd2af05a326d0 \
  --local-dir "$MEM_ROOT/nano-bf16"

# Convert BF16 -> 4-bit MLX on CPU to avoid Metal command-buffer timeout on 70GB weights
"$py" - "$MEM_ROOT/nano-bf16" "$MEM_ROOT/stage" "$MEM_ROOT/nano-4bit" <<'PY'
import json, os, sys
from pathlib import Path
import mlx.core as mx
mx.set_default_device(mx.cpu)
from mlx_lm import convert

src, stage, out = (Path(p).expanduser() for p in sys.argv[1:4])
stage.mkdir(parents=True, exist_ok=True)
cfg = json.loads((src / "config.json").read_text())
backbone = dict(cfg["backbone_configs"])
backbone["tie_word_embeddings"] = cfg.get("tie_word_embeddings", False)
(stage / "config.json").write_text(json.dumps(backbone, indent=1))
for f in src.iterdir():
    if f.name.startswith("model-") or f.name in (
        "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt",
        "chat_template.jinja", "generation_config.json",
    ):
        link = stage / f.name
        if not link.exists():
            os.symlink(f, link)
convert(str(stage), mlx_path=str(out), quantize=True, q_bits=4, q_group_size=64)
print("converted ->", out)
PY
