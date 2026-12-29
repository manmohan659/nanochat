from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import main
from config import Settings

SYSTEM = "You are samosaChaat."


class CharTokenizer:
    """One token per character; specials are negative ids."""

    names = ["<|bos|>", "<|user_start|>", "<|user_end|>", "<|assistant_start|>", "<|assistant_end|>"]

    def get_bos_token_id(self) -> int:
        return -1

    def encode_special(self, name: str) -> int:
        return -1 - self.names.index(name)

    def encode(self, text: str) -> list[int]:
        return [ord(c) for c in text]

    def decode(self, tokens: list[int]) -> str:
        return "".join(chr(t) if t >= 0 else self.names[-1 - t] for t in tokens)


class RecordingEngine:
    def __init__(self, sequence_len: int) -> None:
        self.model = SimpleNamespace(config=SimpleNamespace(sequence_len=sequence_len))

    def generate(self, tokens, **kwargs):
        self.tokens, self.max_tokens = tokens, kwargs["max_tokens"]
        yield [ord("k")], [1]


def _message(role: str, content: str) -> main.ChatMessage:
    return main.ChatMessage(role=role, content=content)


def test_local_model_prompt_fits_and_keeps_the_system_prompt() -> None:
    engine = RecordingEngine(sequence_len=2048)
    worker = SimpleNamespace(tokenizer=CharTokenizer(), engine=engine, gpu_id=0)
    messages = [_message("user", f"{SYSTEM}\n\nfirst")]
    for i in range(20):
        messages += [_message("assistant", f"reply {i} " + "x" * 300), _message("user", f"question {i}")]
    request = main.GenerateRequest(
        messages=messages, system_prompt=SYSTEM, max_tokens=2048, thinking_max_tokens=4096
    )

    async def collect() -> str:
        return "".join([chunk async for chunk in main.generate_stream(worker, request, Settings())])

    assert '"done":true' in asyncio.run(collect())
    prompt = worker.tokenizer.decode(engine.tokens)
    assert prompt.startswith(f"<|bos|><|user_start|>{SYSTEM}\n\nquestion ")
    assert prompt.endswith("<|user_start|>question 19<|user_end|><|assistant_start|>")
    assert len(engine.tokens) + engine.max_tokens <= 2048


def test_validation_accepts_a_conversation_with_a_long_reply() -> None:
    # The longest user message with the system prompt in front, and a full-length reply
    main.validate_generate_request(
        main.GenerateRequest(
            messages=[
                _message("user", "s" * 500 + "q" * 8000),
                _message("assistant", "a" * 40000),
                _message("user", "next"),
            ],
            max_tokens=2048,
            thinking_max_tokens=4096,
        )
    )


def test_validation_rejects_a_thinking_budget_that_is_too_large() -> None:
    with pytest.raises(HTTPException) as error:
        main.validate_generate_request(
            main.GenerateRequest(messages=[_message("user", "hi")], thinking_max_tokens=5000)
        )
    assert "thinking_max_tokens" in error.value.detail
