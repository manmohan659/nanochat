"""Load a nanochat checkpoint (meta.json + model.pt) for inference."""
from __future__ import annotations

import json
import os

import torch

from _model import GPT, GPTConfig


def load_model(model_dir: str, device, step: int | None = None):
    """step picks a training checkpoint (model_000754.pt); without it, model.pt."""
    suffix = "" if step is None else f"_{step:06d}"
    meta_path = os.path.join(model_dir, f"meta{suffix}.json")
    model_path = os.path.join(model_dir, f"model{suffix}.pt")

    with open(meta_path) as f:
        meta = json.load(f)
    model_config = meta if "model_config" not in meta else meta["model_config"]

    # Normalize config key names (HF format → nanochat format)
    seq_len = model_config.pop("n_positions", None) or model_config.pop("n_ctx", None)
    if seq_len and "sequence_len" not in model_config:
        model_config["sequence_len"] = seq_len
    # Remove HF-specific keys that GPTConfig doesn't accept
    for k in ["n_ctx", "n_positions", "architectures", "model_type", "rotary", "rotary_base", "tie_word_embeddings"]:
        model_config.pop(k, None)
    model_config.setdefault("window_pattern", "L")
    print(f"  Config: {model_config}")

    config = GPTConfig(**model_config)
    model_data = torch.load(model_path, map_location=device, weights_only=False)

    # Strip torch.compile prefix, and convert bfloat16 weights to float32 for
    # compatibility on non-Hopper GPUs
    model_data = {k.removeprefix("_orig_mod."): v for k, v in model_data.items()}
    model_data = {k: v.float() if v.dtype == torch.bfloat16 else v for k, v in model_data.items()}

    model = GPT.from_state_dict(config, model_data)
    model.load_state_dict(model_data, strict=True, assign=True)
    model.to(device)
    model.init_rotary(device=device, dtype=torch.float32)
    model.eval()
    return model, config
