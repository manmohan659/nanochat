"""
samosaChaat — Modal GPU inference endpoint.

Downloads nanochat model weights from HuggingFace into a Modal Volume,
loads them on a GPU, and exposes an SSE streaming endpoint compatible
with the samosaChaat chat-api service.

Deploy:  modal deploy modal/serve.py
         Callers must send Modal proxy auth credentials; see docs/security-hardening.md.
Dev:     modal serve modal/serve.py
"""
from __future__ import annotations

import json
import os
import re
import time

import modal

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_REPO = "ManmohanSharma/nanochat-d24"
TOKENIZER_PKL = "tokenizer/tokenizer.pkl"
TOKEN_BYTES   = "tokenizer/token_bytes.pt"
# The checkpoints this server can run: folder and step on Hugging Face, and how the model uses tools.
#   text    markers are ordinary text and every call is JSON (r1 to r6)
#   python  upstream nanochat's own format: only sums, written as special tokens around a bare
#           expression inside a sentence, as in "12-5=7 apples". The reader sees the sentence.
# A checkpoint whose meta.json has a tool_markers entry (r7 on) goes by that.
MODELS = {
    "d24-sft-r6": {"source": "chatsft_checkpoints/d24-sft-r6", "step": 754, "tools": "text"},
    "d24-march": {"source": "chatsft_checkpoints/d24", "step": 484, "tools": "python"},
}
MODEL_TAG  = "d24-sft-r6"
MODEL_PT   = "{source}/model_{step:06d}.pt".format(**MODELS[MODEL_TAG])
WEIGHTS_ROOT = "/weights"                    # where the Modal volume is mounted
GPU_TYPE   = "L4"                           # 24 GB VRAM — fits 4 GB bf16 model loaded as fp32
VOLUME_NAME = "samosachaat-weights"
HF_SECRET_NAME = "huggingface"              # Modal secret containing HF_TOKEN
TAVILY_SECRET_NAME = "tavily"                # Modal secret containing TAVILY_API_KEY
# Modal stops a request, mid-stream, after this long. It must cover the largest
# reply (4096 thinking + 4096 answer tokens), which needs about 14 tokens/s.
REQUEST_TIMEOUT_SECONDS = 600
# How the next word is picked: see sample() in _generate.py
# Chosen on 132 replies of r6: 16 of 33 were bad, against 24 of 33 with temperature 0.8 alone.
TEMPERATURE = 0.4
MIN_P = 0.1
REPEAT_PENALTY = 1.1
# Most tool calls in one reply, for checkpoints trained with special-token markers
MAX_TOOL_CALLS = 4
# The same for checkpoints trained to browse (chat_sft --browse): search, open, search, open and two spare
MAX_BROWSE_CALLS = 6
# Look up questions about named places, people and things without being asked to. Today's
# model invents such facts. Each lookup costs two Tavily credits.
SEARCH_FACTS = True
# Most tokens of conversation and reply together. None means the length the
# checkpoint was trained with (4096 for r6). Raise it only as far as
# modal/eval_context.py shows that the model still recalls early messages.
CONTEXT_LEN = None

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
    .add_local_file("modal/_load.py", "/root/_load.py")
    .add_local_file("modal/_context.py", "/root/_context.py")
    .add_local_file("modal/_generate.py", "/root/_generate.py")
    .add_local_file("modal/_tokenizer.py", "/root/_tokenizer.py")
    .add_local_file("modal/_tools.py", "/root/_tools.py")
    .add_local_file("modal/_browse.py", "/root/_browse.py")
    .add_local_file("modal/_followup.py", "/root/_followup.py")
    .add_local_file("modal/_planner.py", "/root/_planner.py")
    .add_local_file("modal/_python_tools.py", "/root/_python_tools.py")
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
def download_weights(tag: str = MODEL_TAG):
    """Download model weights from HuggingFace into the Modal volume."""
    import shutil
    from huggingface_hub import hf_hub_download

    model_dir, chosen = f"/weights/{tag}", MODELS[tag]
    os.makedirs(model_dir, exist_ok=True)

    token = os.environ.get("HF_TOKEN")

    # (HF source path, local filename in volume)
    files = [
        (f"{chosen['source']}/model_{chosen['step']:06d}.pt", "model.pt"),
        (f"{chosen['source']}/meta_{chosen['step']:06d}.json", "meta.json"),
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
    max_containers=2,                # spending cap: each container is one GPU, one reply at a time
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
    python_tools = False  # upstream's tool format, see MODELS
    browse = False       # the checkpoint was trained to open pages itself
    page_reader = None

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

        model_dir = f"{WEIGHTS_ROOT}/{MODEL_TAG}"
        from _load import load_model

        model, config = load_model(model_dir, device)
        self.model = model
        self.context_len = CONTEXT_LEN or config.sequence_len

        # Load tokenizer
        from _tokenizer import get_tokenizer, SPECIAL_TOKENS
        # chat_sft records the format; checkpoints up to r6 have no entry and use "text"
        with open(os.path.join(model_dir, "meta.json")) as f:
            meta = json.load(f)
        self.browse = bool(meta.get("browse"))
        self.python_tools = "tool_markers" not in meta and MODELS.get(MODEL_TAG, {}).get("tools") == "python"
        self.tokenizer = get_tokenizer(model_dir, "special" if self.python_tools else meta.get("tool_markers", "text"))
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
        from _browse import TavilyReader
        from _tools import TavilySearchBackend, build_default_tool_registry, escape_markers, parse_tool_call_payload
        from _query_classifier import needs_web_search, needs_web_search_contextual, needs_calculator
        # A browsing model reads the pages itself, so it gets results without Tavily's summary
        has_key = bool(os.environ.get("TAVILY_API_KEY"))
        self.tool_registry = build_default_tool_registry(
            search_backend=TavilySearchBackend(summary=False) if self.browse and has_key else None
        )
        self.page_reader = TavilyReader() if has_key else None
        self._parse_tool_call = parse_tool_call_payload
        self._escape_markers = escape_markers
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

    @modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
    async def generate(self, request: dict):
        """
        Streaming chat endpoint — SSE compatible with samosaChaat format.

        Input: {"messages": [{"role": "user", "content": "..."}], "temperature": 0.4, "max_tokens": 1024, "top_k": 50}
          max_tokens           budget for the answer
          thinking_max_tokens  separate budget for <think>...</think>; without it,
                               thinking is counted against max_tokens
          max_tool_calls       most tool calls the reply may use, 1 to 4 (default 4),
                               or 1 to 6 for checkpoints trained to browse.
                               Always 1 for checkpoints with text markers (r6)
          tool_classifier      false leaves every tool call to the model (default true)
          local_date           optional ISO date resolved by chat-api for relative searches.
          system_prompt        kept when old messages are dropped to fit the context.
                               The first user message may also start with it.
        Output: SSE stream of data: {"token": "...", "gpu": 0} then
                data: {"done": true, "finish_reason": "stop" | "length" | "context" | "tool_loop"}
        """
        from fastapi.responses import StreamingResponse
        from _context import encode_prompt, grow_reply, plan_reply
        from _generate import CLOSE_THINK, generate_reply
        from _python_tools import plain_chat, python_sum, without_tools
        from _browse import Browser
        from _followup import asks_for_a_fact, catch_refusal, is_private, search_request, standalone_question
        from _planner import calculator_call, forced_reply, open_calls, plan_calls, say_call, search_call
        from datetime import date
        from _query_classifier import _FOLLOWUP_PATTERNS, _PRONOUN_RX, _is_identity_or_meta, anchor_query, brings_own_data

        try:
            local_date = date.fromisoformat(request.get("local_date", ""))
        except (TypeError, ValueError):
            local_date = None

        messages = request.get("messages", [])
        temperature = min(max(request.get("temperature", TEMPERATURE), 0.0), 2.0)
        max_tokens = min(max(request.get("max_tokens", 1024), 1), 4096)
        thinking_max_tokens = min(max(request.get("thinking_max_tokens") or 0, 0), 4096)
        system_prompt = request.get("system_prompt") or ""
        top_k = min(max(request.get("top_k", 50), 0), 200)
        min_p = min(max(float(request.get("min_p", MIN_P)), 0.0), 1.0)
        repeat_penalty = min(max(float(request.get("repeat_penalty", REPEAT_PENALTY)), 1.0), 2.0)
        force_web_search = bool(request.get("force_web_search", False))
        # A browsing model decides for itself, unless the user switched web search on
        tool_classifier = bool(request.get("tool_classifier", not self.browse or force_web_search))
        # r6 saw at most one call per reply in training and starts to loop after it
        max_tool_calls = 1
        if self.python_tools:
            system_prompt, messages = plain_chat(system_prompt, messages)
        elif self.tokenizer.tool_markers == "special":
            most = MAX_BROWSE_CALLS if self.browse else MAX_TOOL_CALLS
            max_tool_calls = min(max(int(request.get("max_tool_calls") or most), 1), most)

        # --- Forced tool use ---
        # The model's SFT training doesn't always trigger web_search even when
        # a question clearly needs current info (e.g. "present president" vs
        # "current president"). We classify the last user message and, if it
        # matches tool-worthy patterns, pre-seed the assistant turn with a real
        # tool call + Tavily result. The model then just writes the final
        # grounded answer instead of hallucinating from stale memory.
        forced_prefix_text = ""
        # Strip only injected context. User paragraphs can contain a location
        # or a date that materially changes the meaning of the final line.
        messages_clean = []
        first_user = True
        has_facts = False  # chat-api put checked festival facts in front of the last question
        for m in messages:
            if not isinstance(m, dict):
                continue
            role = m.get("role")
            content = m.get("content") or ""
            if role == "user":
                if first_user and system_prompt:
                    content = content.removeprefix(system_prompt + "\n\n")
                first_user = False
                has_facts = content.startswith("Facts to use in your answer. Today is ") and "\n\n" in content
                if content.startswith("Facts to use in your answer. Today is ") and "\n\n" in content:
                    content = content.split("\n\n", 1)[1]
            messages_clean.append({"role": role, "content": content})

        # "How about now?" means the question before it. Tools get the whole question, and
        # so does the model, which often forgets what was asked one message back.
        asked = [m["content"] for m in messages_clean if m["role"] == "user"]
        question = standalone_question(asked)
        # "Tell me more about him", with the name now filled in
        # Without the web search button, names from the user's own stories stay here
        private = is_private(question.text, asked)
        asks_more = bool(asked) and not private and question.text != asked[-1] and bool(
            _FOLLOWUP_PATTERNS.search(asked[-1][:300]) and _PRONOUN_RX.search(asked[-1][:300])
        )
        query_for_classify = search_request(question.text) or question.text
        if question.changed:
            last = max(i for i, m in enumerate(messages) if isinstance(m, dict) and m.get("role") == "user")
            content = messages[last].get("content") or ""
            messages = [*messages]
            messages[last] = {**messages[last], "content": content[: len(content) - len(asked[-1])] + question.text}

        browser = Browser(
            self.tool_registry, self.page_reader, question=query_for_classify,
            user_text="\n".join(m["content"] for m in messages_clean if m["role"] == "user"),
        )

        def classify(text: str) -> dict | None:
            """The tool call one part of the message needs, if any."""
            try:
                # Context-aware path: resolves pronouns against prior turns so
                # "tell me more about him" after Narendra Modi becomes a search
                # for "tell me more about Narendra Modi 2026".
                needs_search, rewritten = self._needs_web_search_contextual(
                    messages_clean, last_user_override=text, today=local_date,
                )
                if needs_search and rewritten:
                    return search_call(rewritten)
                needs_calc, expression = self._needs_calculator(text)
                if needs_calc and expression:
                    return calculator_call(expression)
            except Exception:
                pass
            return None

        def asked_search() -> dict:
            # No year is added: "traditional outfit for Kerala" has no date
            return search_call(anchor_query(query_for_classify.strip().rstrip("?.!"), local_date, relative_only=True))

        planned = []
        links = []
        identity = False
        if tool_classifier:
            # Identity and writing requests are one task, whatever their parts look like
            identity = _is_identity_or_meta(query_for_classify)
            links = open_calls(query_for_classify) if self.page_reader else []
            if links:
                planned = links
            elif identity:
                call = classify(query_for_classify)
                planned = [call] if call else []
            else:
                planned = plan_calls(query_for_classify, classify)
            # Explicit user toggle forces a search, BUT never for identity/meta queries.
            # Model's SFT training has the correct identity answer; Tavily returns
            # irrelevant junk (Tyler the Creator, personality quiz results, etc).
            # A sum or a brought-in table is no lookup, and neither is anything without a search key.
            if private and not force_web_search and re.match(r"(?:who|what)(?:['’]?s|\s+is)\b", query_for_classify, re.I):
                planned = [call for call in planned if call["tool"] != "web_search"]
            looks_up = (
                SEARCH_FACTS and not self.browse and self.page_reader is not None and not planned and not has_facts and not private
                and not brings_own_data(query_for_classify) and asks_for_a_fact(query_for_classify)
            )
            # An order such as "search for X" counts as the toggle.
            wants_search = force_web_search or search_request(question.text) or asks_more or looks_up
            if wants_search and query_for_classify and not identity and not links:
                if not any(call["tool"] == "web_search" for call in planned):
                    planned = [asked_search()]

        def run_first(calls: list[dict]) -> str:
            return forced_reply(
                calls, browser.execute, lambda text: self._escape_markers(self.tokenizer.clean_result(text))
            )

        if planned:
            forced_prefix_text = run_first(planned)

        # Fit the context: reserve room for the reply, then drop the oldest whole
        # messages until the prompt fits. The system prompt is always kept.
        def write_reply(start: str, calls: list[dict]):
            """The model's reply after `start`, which holds the results of `calls`."""
            if self.python_tools:
                start = without_tools(start)
            forced_prefix = self.tokenizer.encode_reply(start) if start else []
            closing = len(self.tokenizer.encode(CLOSE_THINK))
            plan = plan_reply(
                self.context_len,
                answer=max_tokens,
                thinking=thinking_max_tokens,
                overhead=len(forced_prefix) + closing,
                tool_calls=max(0, max_tool_calls - len(calls)),
            )
            tokens = encode_prompt(
                messages,
                system_prompt=system_prompt,
                encode=self.tokenizer.encode,
                encode_reply=self.tokenizer.encode_reply,
                special=lambda name: self.tokenizer.encode_special(name)[0],
                max_tokens=plan.prompt,
            ) + forced_prefix
            plan = grow_reply(
                plan,
                self.context_len,
                used=len(tokens) + closing,
                answer=max_tokens,
                thinking=thinking_max_tokens,
            )
            print(f"prompt {len(tokens)} tokens")
            return generate_reply(
                self.model,
                self.tokenizer,
                tokens,
                context_len=self.context_len,
                answer_budget=max_tokens,
                answer_reserve=plan.answer,
                thinking_budget=plan.thinking,
                tool_budget=plan.tool,
                temperature=temperature,
                top_k=top_k,
                min_p=min_p,
                repeat_penalty=repeat_penalty,
                stop_ids=self._stop_token_ids,
                run_tool=run_tool,
                python_sum=python_sum if self.python_tools else None,
                say_result=say_result if self.tokenizer.tool_markers == "text" else None,
                max_tool_calls=max_tool_calls,
                earlier_calls=[json.dumps(call) for call in calls],
            )

        last_output = {}

        def say_result(payload_text: str) -> tuple[str, bool]:
            """Up to r6 the model copies raw results into its answer, so the server writes them."""
            invocation = self._parse_tool_call(payload_text)
            said = say_call({"tool": invocation.tool_name, "arguments": invocation.arguments}, last_output)
            return self._escape_markers(self.tokenizer.clean_result(said)), bool(said) and invocation.tool_name == "web_search"

        def run_tool(payload_text: str) -> str:
            last_output.clear()
            try:
                invocation = self._parse_tool_call(payload_text)
                arguments = invocation.arguments
                if invocation.tool_name == "web_search" and isinstance(arguments.get("query"), str):
                    arguments = {**arguments, "query": anchor_query(arguments["query"], local_date, relative_only=True)}
                result = browser.execute(invocation.tool_name, arguments)
                last_output.update(result.output if isinstance(result.output, dict) else {})
                return self.tokenizer.clean_result(result.to_payload()[:4096])
            except Exception as exc:
                return json.dumps({"error": str(exc)[:500]})

        def found_enough(calls: list[dict]) -> bool:
            """Whether the search results are the whole reply. On the real model, checkpoints with text
            markers (up to r6) nearly always follow a right answer with invented sources and facts."""
            searched = any(call["tool"] == "web_search" for call in calls)
            return searched and not identity and (self.python_tools or self.tokenizer.tool_markers == "text")

        async def stream():
            # If we pre-seeded a forced tool call + result, stream it to the client
            # now so the UI can render the tool-call / tool-result cards.
            if forced_prefix_text:
                yield "data: " + json.dumps({"token": forced_prefix_text, "gpu": 0}) + "\n\n"
            # Up to r7 the models never saw an opened page in training and copy its raw data.
            # The quote with its source is the whole reply, and so is what a search found.
            if links and not self.browse or found_enough(planned):
                yield "data: " + json.dumps({"done": True, "finish_reason": "stop"}) + "\n\n"
                return

            events = write_reply(forced_prefix_text, planned)
            # The model sometimes says that it cannot search. The server can, so it does.
            # Without a search key there is nothing real to search with.
            can_search = tool_classifier and self.page_reader is not None
            if can_search and query_for_classify and not planned and not identity and not private:
                events = catch_refusal(events)
            finish_reason = "stop"
            while True:
                kind, value = next(events, ("end", ""))
                if kind == "end":
                    break
                if kind == "refused":
                    print("the model said it cannot search: searching for it")
                    calls = [asked_search()]
                    found = run_first(calls)
                    yield "data: " + json.dumps({"token": found, "gpu": 0}) + "\n\n"
                    if found_enough(calls):
                        break
                    events = write_reply(value + found, calls)
                elif kind == "text":
                    yield "data: " + json.dumps({"token": value, "gpu": 0}) + "\n\n"
                else:
                    finish_reason = value

            print(f"reply finished: {finish_reason}")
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

    @modal.fastapi_endpoint(method="GET", requires_proxy_auth=True)
    def health(self):
        return {
            "status": "ok",
            "model": MODEL_TAG,
            "gpu": GPU_TYPE,
            "ready": self.model is not None,
        }
