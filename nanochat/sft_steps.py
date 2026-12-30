"""Step counting for chat SFT.

The SFT data generator yields one micro-batch at a time, while --num-iterations counts
optimizer updates. Each update uses grad_accum_steps micro-batches, and the training loop
fetches one batch before its first update (see replay in scripts/r7_checkpoint.py). So the
last update starts its final micro-batch when the generator has yielded
num_iterations * grad_accum_steps + 1 batches; that is where it must flag the last step.
"""


def micro_batch_budget(num_iterations: int, grad_accum_steps: int) -> int:
    """Micro-batches the train generator yields when the last update finishes (0 = no limit)."""
    if num_iterations <= 0:
        return 0
    assert grad_accum_steps >= 1, "grad_accum_steps must be at least 1"
    return num_iterations * grad_accum_steps + 1
