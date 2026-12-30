"""--num-iterations in chat_sft.py must mean optimizer updates, also with gradient accumulation."""

from pathlib import Path

import pytest

from nanochat.sft_steps import micro_batch_budget


def run_loop(num_iterations, grad_accum_steps, dataset_batches=10**9):
    """Mirror chat_sft.py: the generator flags last_step, the loop prefetches one batch ahead."""
    state = {"last_step": False, "progress": 0.0}
    budget = micro_batch_budget(num_iterations, grad_accum_steps)

    def generator():
        it = 0
        while True:
            it += 1
            if 0 < budget <= it:
                state["last_step"] = True
            state["progress"] = it / budget if budget else 0.0
            if it >= dataset_batches:
                state["last_step"] = True
            yield it

    loader = generator()
    next(loader)  # first batch, fetched before the loop
    steps, progress_seen = 0, []
    while True:
        if state["last_step"]:
            break
        for _ in range(grad_accum_steps):
            next(loader)
            progress_seen.append(state["progress"])
        steps += 1
    return steps, progress_seen


@pytest.mark.parametrize("num_iterations,grad_accum_steps", [(768, 8), (100, 1), (5, 3), (1, 8)])
def test_optimizer_steps_equal_requested_iterations(num_iterations, grad_accum_steps):
    steps, progress = run_loop(num_iterations, grad_accum_steps)
    assert steps == num_iterations
    assert progress[-1] == pytest.approx(1.0)  # the LR schedule reaches its end exactly at the last update
    assert max(progress) <= 1.0


def test_next_round_bug_is_gone():
    # The bug: 768 requested with 8 micro-batches per update stopped after 96 updates.
    assert micro_batch_budget(768, 8) == 6145
    assert run_loop(768, 8)[0] != 96


def test_no_limit_means_dataset_end():
    assert micro_batch_budget(-1, 8) == 0
    assert run_loop(-1, 4, dataset_batches=41)[0] == 10


def test_chat_sft_uses_the_budget():
    src = (Path(__file__).resolve().parents[1] / "scripts" / "chat_sft.py").read_text()
    assert "train_micro_batches = micro_batch_budget(args.num_iterations, grad_accum_steps)" in src
    assert "0 < train_micro_batches <= it" in src
    assert "approx_progress = it / train_micro_batches" in src
    assert "args.num_iterations <= it" not in src


def test_resume_replay_matches_budget():
    # replay() fetches steps * accumulation + 1 batches; an unbroken run has fetched the same
    # number after that many updates, so a resumed run still stops at the requested update.
    from scripts.r7_checkpoint import replay
    for n, g in [(768, 8), (10, 1)]:
        loader = iter(range(1, 10**6))
        assert replay(loader, n, g) == micro_batch_budget(n, g)
