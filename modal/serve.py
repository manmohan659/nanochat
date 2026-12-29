"""
samosaChaat — Modal GPU inference endpoint.

Downloads nanochat model weights from HuggingFace into a Modal Volume,
loads them on a GPU, and exposes an SSE streaming endpoint compatible
with the samosaChaat chat-api service.

Deploy:  modal deploy modal/serve.py
Dev:     modal serve modal/serve.py
"""
from __future__ import annotations

import json
import os
import time

import modal

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_REPO = "ManmohanSharma/nanochat-d24"
MODEL_PT   = "chatsft_checkpoints/d24-sft-r6/model_000754.pt"
META_JSON  = "chatsft_checkpoints/d24-sft-r6/meta_000754.json"
TOKENIZER_PKL = "tokenizer/tokenizer.pkl"
TOKEN_BYTES   = "tokenizer/token_bytes.pt"
MODEL_TAG  = "d24-sft-r6"
GPU_TYPE   = "L4"                           # 24 GB VRAM — fits 4 GB bf16 model loaded as fp32
VOLUME_NAME = "samosachaat-weights"
HF_SECRET_NAME = "huggingface"              # Modal secret containing HF_TOKEN
TAVILY_SECRET_NAME = "tavily"                # Modal secret containing TAVILY_API_KEY
# Modal stops a request, mid-stream, after this long. It must cover the largest
# reply (4096 thinking + 4096 answer tokens), which needs about 14 tokens/s.
REQUEST_TIMEOUT_SECONDS = 600

# ---------------------------------------------------------------------------
# Modal app + image
# ---------------------------------------------------------------------------
app = modal.App("samosachaat-inference")

# Build the container image with all dependencies
inference_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "torch==2.5.1",
        "tiktoken>=0.11.0",
        "tokenizers>=0.22.0",
        "huggingface_hub>=0.25.0",
        "requests>=2.31.0",
        "fastapi>=0.115.0",
        "uvicorn>=0.30.0",
        extra_index_url="https://download.pytorch.org/whl/cu124",
    )
    .add_local_file("modal/_model.py", "/root/_model.py")
    .add_local_file("modal/_context.py", "/root/_context.py")
    .add_local_file("modal/_generate.py", "/root/_generate.py")
    .add_local_file("modal/_tokenizer.py", "/root/_tokenizer.py")
    .add_local_file("modal/_tools.py", "/root/_tools.py")
    .add_local_file("modal/_query_classifier.py", "/root/_query_classifier.py")
)

# Persistent volume for model weights
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

# ---------------------------------------------------------------------------
# Download weights into the volume (runs once)
# ---------------------------------------------------------------------------
@app.function(
    image=inference_image,
    volumes={"/weights": volume},
    secrets=[modal.Secret.from_name(HF_SECRET_NAME)],
    timeout=1800,
)
def download_weights():
    """Download model weights from HuggingFace into the Modal volume."""
    import shutil
    from huggingface_hub import hf_hub_download

    model_dir = f"/weights/{MODEL_TAG}"
    os.makedirs(model_dir, exist_ok=True)

    token = os.environ.get("HF_TOKEN")

    # (HF source path, local filename in volume)
    files = [
        (MODEL_PT,       "model.pt"),
        (META_JSON,      "meta.json"),
        (TOKENIZER_PKL,  "tokenizer.pkl"),
        (TOKEN_BYTES,    "token_bytes.pt"),
    ]

    for src, local_name in files:
        dest = os.path.join(model_dir, local_name)
        if os.path.exists(dest):
            print(f"  Already exists: {dest}")
            continue
        print(f"  Downloading {src} from {MODEL_REPO}...")
        path = hf_hub_download(MODEL_REPO, src, token=token)
        shutil.copy2(path, dest)
        print(f"  Saved to {dest}")

    volume.commit()
    print("Weights downloaded and committed to volume.")


# ---------------------------------------------------------------------------
# Inference class — GPU singleton
# ---------------------------------------------------------------------------
@app.cls(
    image=inference_image,
    volumes={"/weights": volume},
    gpu=GPU_TYPE,
    scaledown_window=300,            # keep warm for 5 min after last request
    # concurrency handled by @modal.concurrent below
    timeout=REQUEST_TIMEOUT_SECONDS,
    secrets=[modal.Secret.from_name(TAVILY_SECRET_NAME)],
)
class Inference:
    model: object
    tokenizer: object
    engine: object
    device: object

    @modal.enter()
    def load_model(self):
        """Called once when the container starts — loads model onto GPU."""
        import torch
        import sys

        # Add the nanochat engine code path
        # We inline the minimal loading logic here to avoid importing the full
        # nanochat package (which has heavy deps we don't need on Modal).
        print("Loading model...")
        t0 = time.time()

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.device = device

        model_dir = f"/weights/{MODEL_TAG}"
        meta_path = os.path.join(model_dir, "meta.json")
        model_path = os.path.join(model_dir, "model.pt")

        # Load meta
        with open(meta_path) as f:
            meta = json.load(f)
        model_config = meta if "model_config" not in meta else meta["model_config"]

        # Normalize config key names (HF format → nanochat format)
        # Map HF config keys → nanochat GPTConfig keys
        seq_len = model_config.pop("n_positions", None) or model_config.pop("n_ctx", None)
        if seq_len and "sequence_len" not in model_config:
            model_config["sequence_len"] = seq_len
        # Also remove n_ctx if sequence_len was already set
        model_config.pop("n_ctx", None)
        model_config.pop("n_positions", None)
        # Remove HF-specific keys that GPTConfig doesn't accept
        for k in ["architectures", "model_type", "rotary", "rotary_base", "tie_word_embeddings"]:
            model_config.pop(k, None)

        # Patch missing config keys
        model_config.setdefault("window_pattern", "L")

        print(f"  Config: {model_config}")

        # Build model
        # We need the GPT class — download it from the repo itself
        # For simplicity, we define a minimal inline version that matches nanochat
        from _model import GPT, GPTConfig

        config = GPTConfig(**model_config)
        model_data = torch.load(model_path, map_location=device, weights_only=False)

        # Strip torch.compile prefix
        model_data = {k.removeprefix("_orig_mod."): v for k, v in model_data.items()}

        # Convert bfloat16 weights to float32 for compatibility on non-Hopper GPUs
        model_data = {
            k: v.float() if v.dtype == torch.bfloat16 else v
            for k, v in model_data.items()
        }

        model = GPT.from_state_dict(config, model_data)
        model.load_state_dict(model_data, strict=True, assign=True)
        model.to(device)
        model.init_rotary(device=device, dtype=torch.float32)
        model.eval()

        self.model = model
        self.config = config

        # Load tokenizer
        from _tokenizer import get_tokenizer, SPECIAL_TOKENS
        # chat_sft records the format; checkpoints up to r6 have no entry and use "text"
        self.tokenizer = get_tokenizer(model_dir, meta.get("tool_markers", "text"))
        print(f"  Tool markers: {self.tokenizer.tool_markers}")

        # Resolve actual special-token IDs (nanochat appends specials at end of vocab)
        self.special_token_ids = set()
        for name in SPECIAL_TOKENS:
            ids = self.tokenizer.encode_special(name)
            self.special_token_ids.update(ids)
        self.assistant_end_id = self.tokenizer.encode_special("<|assistant_end|>")[0]
        print(f"  Special token IDs: {sorted(self.special_token_ids)}")

        # Initialize tool registry (Tavily web_search + calculator)
        import sys as _sys
        if '/root' not in _sys.path: _sys.path.insert(0, '/root')
        from _tools import build_default_tool_registry, parse_tool_call_payload
        from _query_classifier import needs_web_search, needs_web_search_contextual, needs_calculator
        self.tool_registry = build_default_tool_registry()
        self._parse_tool_call = parse_tool_call_payload
        self._needs_web_search = needs_web_search
        self._needs_web_search_contextual = needs_web_search_contextual
        self._needs_calculator = needs_calculator
        # Marker tokens for tool state machine
        self.python_start_id = self.tokenizer.encode_special("<|python_start|>")[0]
        self.python_end_id = self.tokenizer.encode_special("<|python_end|>")[0]
        self.output_start_id = self.tokenizer.encode_special("<|output_start|>")[0]
        self.output_end_id = self.tokenizer.encode_special("<|output_end|>")[0]
        # Stop tokens (exclude tool markers so generation continues through tool calls)
        self._stop_token_ids = {self.assistant_end_id, self.tokenizer.get_bos_token_id() if hasattr(self.tokenizer, "get_bos_token_id") else self.tokenizer.encode_special("<|bos|>")[0]}

        dt = time.time() - t0
        print(f"Model loaded in {dt:.1f}s on {device} | tools: {[t for t in self.tool_registry._tools.keys()] if hasattr(self.tool_registry, '_tools') else 'registered'}")

    @modal.fastapi_endpoint(method="POST", docs=True)
    async def generate(self, request: dict):
        """
        Streaming chat endpoint — SSE compatible with samosaChaat format.

        Input: {"messages": [{"role": "user", "content": "..."}], "temperature": 0.8, "max_tokens": 1024, "top_k": 50}
          max_tokens           budget for the answer
          thinking_max_tokens  separate budget for <think>...</think>; without it,
                               thinking is counted against max_tokens
          tool_classifier      false leaves every tool call to the model (default true)
          system_prompt        kept when old messages are dropped to fit the context.
                               The first user message may also start with it.
        Output: SSE stream of data: {"token": "...", "gpu": 0} then
                data: {"done": true, "finish_reason": "stop" | "length" | "context" | "tool_loop"}
        """
        from fastapi.responses import StreamingResponse
        from _context import encode_prompt, plan_reply
        from _generate import CLOSE_THINK, generate_reply

        messages = request.get("messages", [])
        temperature = min(max(request.get("temperature", 0.8), 0.0), 2.0)
        max_tokens = min(max(request.get("max_tokens", 1024), 1), 4096)
        thinking_max_tokens = min(max(request.get("thinking_max_tokens") or 0, 0), 4096)
        system_prompt = request.get("system_prompt") or ""
        top_k = min(max(request.get("top_k", 50), 0), 200)
        force_web_search = bool(request.get("force_web_search", False))
        tool_classifier = bool(request.get("tool_classifier", True))

        # --- Forced tool use ---
        # The model's SFT training doesn't always trigger web_search even when
        # a question clearly needs current info (e.g. "present president" vs
        # "current president"). We classify the last user message and, if it
        # matches tool-worthy patterns, pre-seed the assistant turn with a real
        # tool call + Tavily result. The model then just writes the final
        # grounded answer instead of hallucinating from stale memory.
        forced_prefix_text = ""
        last_user = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last_user = msg.get("content", "")
                break
        # chat-api inlines the system prompt into the first user message as
        # "{SYS_PROMPT}\n\n{actual_user_question}". Strip the sys prefix for
        # the classifier so Tavily gets a clean query.
        query_for_classify = last_user
        if "\n\n" in query_for_classify:
            query_for_classify = query_for_classify.rsplit("\n\n", 1)[-1].strip()
        # Also strip prefixes from prior user turns so context-entity extraction
        # doesn't pick up "samosaChaat" from the SYS_PROMPT text.
        messages_clean = []
        for m in messages:
            if not m or not isinstance(m, dict):
                continue
            role = m.get("role")
            content = m.get("content", "") or ""
            if role == "user" and "\n\n" in content:
                content = content.rsplit("\n\n", 1)[-1].strip()
            messages_clean.append({"role": role, "content": content})
        try:
            # Context-aware path: resolves pronouns against prior turns so
            # "tell me more about him" after Narendra Modi becomes a search
            # for "tell me more about Narendra Modi 2026".
            needs_search, rewritten = self._needs_web_search_contextual(
                messages_clean, last_user_override=query_for_classify,
            )
        except Exception:
            needs_search, rewritten = False, ""
        # Explicit user toggle forces — BUT never for identity/meta queries.
        # Model's SFT training has the correct identity answer; Tavily returns
        # irrelevant junk (Tyler the Creator, personality quiz results, etc).
        if force_web_search and query_for_classify:
            try:
                from _query_classifier import _is_identity_or_meta
                _identity_q = _is_identity_or_meta(query_for_classify)
            except Exception:
                _identity_q = False
            if not _identity_q:
                needs_search = True
                if not rewritten:
                    rewritten = query_for_classify.strip().rstrip("?.!") + " 2026"
            # if identity, leave needs_search as whatever contextual returned (False)
        if not tool_classifier:
            pass
        elif needs_search and rewritten:
            preface = "I'll look that up for you. "
            tool_call_json = json.dumps(
                {"arguments": {"query": rewritten, "top_k": 1}, "tool": "web_search"},
                separators=(",", ":"),
            )
            # Extract the cleanest snippet from the Tavily result so the grounding
            # suffix includes the ACTUAL content (not a meta reference to it).
            grounding_snippet = ""
            try:
                invocation = self._parse_tool_call(tool_call_json)
                tool_result = self.tool_registry.execute(invocation.tool_name, invocation.arguments)
                result_text = self.tokenizer.clean_result(tool_result.to_payload()[:4096])
                # dig out the first result's snippet for the grounding suffix
                tr_out = getattr(tool_result, "output", None)
                if isinstance(tr_out, dict):
                    results = tr_out.get("results") or []
                    if results and isinstance(results[0], dict):
                        grounding_snippet = self.tokenizer.clean_result((results[0].get("snippet") or "").strip()[:400])
            except Exception as exc:
                result_text = json.dumps({"error": str(exc)[:500]})
            # Grounding suffix: seed the model with the actual snippet text so its
            # next tokens continue from real content — not meta-commentary on the JSON.
            if grounding_snippet:
                suffix = "Here's what I found: " + grounding_snippet + "\n\n"
            else:
                suffix = "Based on the search results above, "
            forced_prefix_text = (
                preface
                + "<|python_start|>" + tool_call_json + "<|python_end|>"
                + "<|output_start|>" + result_text + "<|output_end|>\n"
                + suffix
            )
        else:
            # Try calculator force-inject: arithmetic in the user message?
            try:
                needs_calc, calc_expr = self._needs_calculator(query_for_classify)
            except Exception:
                needs_calc, calc_expr = False, ""
            if needs_calc and calc_expr:
                preface = "Let me calculate that. "
                calc_call_json = json.dumps(
                    {"arguments": {"expression": calc_expr}, "tool": "calculator"},
                    separators=(",", ":"),
                )
                try:
                    invocation = self._parse_tool_call(calc_call_json)
                    calc_result = self.tool_registry.execute(invocation.tool_name, invocation.arguments)
                    calc_result_text = self.tokenizer.clean_result(calc_result.to_payload()[:2048])
                except Exception as exc:
                    calc_result_text = json.dumps({"error": str(exc)[:500]})
                forced_prefix_text = (
                    preface
                    + "<|python_start|>" + calc_call_json + "<|python_end|>"
                    + "<|output_start|>" + calc_result_text + "<|output_end|>\n"
                    + "The result is "
                )

        # Fit the context: reserve room for the reply, then drop the oldest whole
        # messages until the prompt fits. The system prompt is always kept.
        forced_prefix = self.tokenizer.encode_reply(forced_prefix_text) if forced_prefix_text else []
        plan = plan_reply(
            self.config.sequence_len,
            answer=max_tokens,
            thinking=thinking_max_tokens,
            overhead=len(forced_prefix) + len(self.tokenizer.encode(CLOSE_THINK)),
            uses_tool=not forced_prefix,
        )
        tokens = encode_prompt(
            messages,
            system_prompt=system_prompt,
            encode=self.tokenizer.encode,
            encode_reply=self.tokenizer.encode_reply,
            special=lambda name: self.tokenizer.encode_special(name)[0],
            max_tokens=plan.prompt,
        ) + forced_prefix

        def run_tool(payload_text: str) -> str:
            try:
                invocation = self._parse_tool_call(payload_text)
                result = self.tool_registry.execute(invocation.tool_name, invocation.arguments)
                return self.tokenizer.clean_result(result.to_payload()[:4096])
            except Exception as exc:
                return json.dumps({"error": str(exc)[:500]})

        async def stream():
            # If we pre-seeded a forced tool call + result, stream it to the client
            # now so the UI can render the tool-call / tool-result cards.
            if forced_prefix_text:
                yield "data: " + json.dumps({"token": forced_prefix_text, "gpu": 0}) + "\n\n"

            finish_reason = "stop"
            for kind, value in generate_reply(
                self.model,
                self.tokenizer,
                tokens,
                context_len=self.config.sequence_len,
                answer_budget=plan.answer,
                thinking_budget=plan.thinking,
                tool_budget=plan.tool,
                temperature=temperature,
                top_k=top_k,
                stop_ids=self._stop_token_ids,
                run_tool=run_tool,
                tool_used=bool(forced_prefix),
            ):
                if kind == "text":
                    yield "data: " + json.dumps({"token": value, "gpu": 0}) + "\n\n"
                else:
                    finish_reason = value

            print(f"reply finished: {finish_reason} | prompt {len(tokens)} tokens")
            yield "data: " + json.dumps({"done": True, "finish_reason": finish_reason}) + "\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @modal.fastapi_endpoint(method="GET", docs=True)
    def health(self):
        return {
            "status": "ok",
            "model": MODEL_TAG,
            "gpu": GPU_TYPE,
            "ready": self.model is not None,
        }
