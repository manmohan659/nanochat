# Copy circuit: a weight-space programming experiment

**Weight-space programming** means reading and writing a network's weights directly instead of training them
([origin, Nov 2026](https://rikiyat.github.io/blog/weight-space-programming/)). This folder tests one small case on samosaChaat.

## The target

On the live site the calculator returned `1138712` and r6 then wrote `113,232,912`. The circuit in `implant.py`
is attached beside the frozen model. After a calculator call, once the text reaches `The result is `, it points at the number in the
tool result and copies it token by token. It is written by hand, with about 1,700 nonzero weights in the test build and no training.

## Status

| Question | Answer |
|---|---|
| Is the circuit exact? | Yes, on a small random stand-in model: 4,000 of 4,000 random numbers, including negatives, decimals and `3e-07` |
| Does it change anything when it is not needed? | No. It adds exactly zero on the untriggered texts in the tests |
| Does it fix r6? | **Not tested yet.** The real weights cannot be reached from the machine this was written on |

## Run it on r6

```bash
modal run modal/copy_implant.py
python -m pytest tests/test_copy_implant.py    # needs torch, tiktoken, rustbpe, requests; no GPU
```

120 calculator questions, five arms: the model as served, without sampling noise, without commas, with the circuit, and with a
deliberately misaimed circuit as a control. Every reply is saved. The job is killed after 30 minutes.

## Limits

- **Ordinary code can do the same job.** `serve.py` could write the calculator's number into the reply itself. For the product that is
  simpler. The circuit is only worth publishing as an experiment, and the write-up should say so.
- It fires only after `The result is `. If the model words the answer another way, it stays silent.
- It does not make the model reason better, choose tools better, or remember more.
- `modal/serve.py` does not use it.

Related work: [Weight-Space Micromachines](https://dimitrisp.substack.com/p/weight-space-micromachines-brain) attached
hand-written calculators and rule checkers to 0.6B models. A
[replication](https://arxiv.org/abs/2611.20953) and a [critique](https://honnibal.dev/blog/astra-read-write-misleading)
cover what direct weight edits can and cannot do.
