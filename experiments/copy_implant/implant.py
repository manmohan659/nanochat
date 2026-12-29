"""
A hand-written "copy the calculator result" circuit, attached to a frozen nanochat GPT.

Nothing here is trained. Every matrix is filled in by the code below. The circuit is a tiny
attention-only side network (3 attention layers with threshold units between them) that reads the same tokens
as the host model and adds a vector to the host's final logits. When its trigger is absent it adds
exactly 0.0, so the host's output is bit-for-bit unchanged.

Trigger, matching what modal/serve.py writes for a calculator call:
    ..."value":1138712},"success":true ... The result is <copy starts here>

How it works, for a position t while the answer is being written:
  layer 1  previous-token heads: spot  `value` + `":`   (source anchor)  and  ` result` + ` is` + ` ` (answer anchor)
  layer 2  "latest anchor" heads: find the positions S and A of the most recent source and answer anchors
  layer 3  pointer head: attend to position S + (t - A) + 1 and copy the number token found there.
           Just past the end of the number it pushes digits down instead, so the number cannot grow.

A position is addressed with the 2-D key trick: query (p, 1) . key (2j, -j^2) = p^2 - (p - j)^2 is
largest at j = p. It is copied by index and not by matching earlier digits, so repeated digits are safe.

Based on the idea in "Weight-Space Micromachines" (https://dimitrisp.substack.com/p/weight-space-micromachines-brain).
"""
import re

import torch
import torch.nn as nn

FLAGS = ["one", "num", "value", "colon", "minus", "result", "is", "space",  # read from the token
         "stop_val"]                                                       # written by the pointer head
F = {name: i for i, name in enumerate(FLAGS)}
SHARP = 60.0     # attention sharpness: the runner-up position gets a weight of at most e^-60
FORCE = 100.0    # host logits are capped to +-15, so 100 always wins


def number_token_ids(vocab: list[str]) -> list[int]:
    return [i for i, s in enumerate(vocab) if re.fullmatch(r"[0-9]{1,2}|[.e+-]|e[+-]", s)]


class CopyImplant(nn.Module):
    def __init__(self, vocab: list[str], pointer_shift: int = 0):
        """vocab[i] is the text of token i. pointer_shift != 0 makes a deliberately broken control."""
        super().__init__()
        num_ids = number_token_ids(vocab)
        self.n_flags, self.n_num = len(FLAGS), len(num_ids)
        d = self.n_flags + self.n_num

        embed = torch.zeros(len(vocab), d, dtype=torch.float64)
        embed[:, F["one"]] = 1
        for column, token in enumerate(num_ids):
            embed[token, F["num"]] = 1
            embed[token, self.n_flags + column] = 1
        minus = [c for c, t in enumerate(num_ids) if vocab[t] == "-"]
        for i, s in enumerate(vocab):
            if s in ("value", '"value'):
                embed[i, F["value"]] = 1
            if s in ('":', '":-'):
                embed[i, F["colon"]] = 1
            if s == '":-':  # the minus sign can be glued to the anchor token
                embed[i, F["minus"]] = 1
                embed[i, self.n_flags + minus[0]] = 1
            if s == " result":
                embed[i, F["result"]] = 1
            if s == " is":
                embed[i, F["is"]] = 1
            if s == " ":
                embed[i, F["space"]] = 1
        self.embed = nn.Parameter(embed, requires_grad=False)

        unembed = torch.zeros(d, len(vocab), dtype=torch.float64)
        for column, token in enumerate(num_ids):
            unembed[self.n_flags + column, token] = FORCE
        for token in num_ids:
            if re.fullmatch(r"[0-9]{1,2}", vocab[token]):
                unembed[F["stop_val"], token] = -FORCE
        self.unembed = nn.Parameter(unembed, requires_grad=False)
        self.pointer_shift = pointer_shift

    def missing_pieces(self) -> list[str]:
        """Trigger tokens this tokenizer lacks. Empty means the circuit can fire."""
        return [f for f in ("value", "colon", "result", "is", "space", "num") if self.embed[:, F[f]].sum() == 0]

    def _attend(self, query_pos, bonus, value):
        """One attention head. score(t, j) = SHARP * (2 q_t j - j^2) + bonus_j, causal."""
        T = value.size(1)
        j = torch.arange(T, dtype=torch.float64, device=value.device)
        score = bonus.unsqueeze(1)
        if query_pos is not None:
            q = torch.stack([query_pos, torch.ones_like(query_pos)], -1)
            k = torch.stack([2 * j, -j * j], 0)
            score = score + SHARP * (q @ k)
        else:
            score = score + SHARP * j  # "latest" heads: prefer later positions
        causal = torch.ones(T, T, dtype=torch.bool, device=value.device).tril()
        score = score.expand(-1, T, T).masked_fill(~causal, float("-inf"))
        return torch.softmax(score, -1) @ value

    @staticmethod
    def _step(x):
        """1 if x >= 1, 0 if x <= 0 for whole numbers, made of two ReLU units."""
        return torch.relu(2 * x - 0.5) - torch.relu(2 * x - 1.5)

    def forward(self, idx):
        """idx (B, T) -> vector to add to the host's logits, shape (B, T, vocab)."""
        x = self.embed[idx].clone()
        B, T, _ = x.shape
        flag = lambda name: x[..., F[name]]
        pos = torch.arange(T, dtype=torch.float64, device=idx.device).expand(B, T)
        none = torch.zeros(B, T, dtype=torch.float64, device=idx.device)
        has_prev, has_prev2 = self._step(pos), self._step(pos - 1)

        # Layer 1: look one and two tokens back, then AND the pieces together.
        prev = self._attend(pos - 1, none, x[..., :self.n_flags]) * has_prev.unsqueeze(-1)
        prev2 = self._attend(pos - 2, none, x[..., :self.n_flags]) * has_prev2.unsqueeze(-1)
        src = self._step(flag("colon") + prev[..., F["value"]] - 1)
        ans = self._step(flag("space") + prev[..., F["is"]] + prev2[..., F["result"]] - 2)
        nonnum = 1 - flag("num")

        # Layer 2: most recent anchor of each kind, and most recent non-number token.
        big = SHARP * 1e6
        s = self._attend(None, big * src, torch.stack([src, pos, src * flag("minus")], -1))
        a = self._attend(None, big * ans, torch.stack([ans, pos], -1))
        n = self._attend(None, big * nonnum, pos.unsqueeze(-1))[..., 0]
        have_src, src_pos, src_minus = s.unbind(-1)
        have_ans, ans_pos = a.unbind(-1)
        # "inside": this token is part of the number that starts right after its source anchor.
        inside = have_src * self._step(1 - (n - src_pos).abs()) * flag("num")
        anchor_minus = src * flag("minus")
        copyable = inside + anchor_minus
        after = self._attend(pos - 1, none, torch.stack([inside + src, pos], -1))[..., 0] * has_prev
        stop1 = after * nonnum                                                    # first token past the number
        stop2 = self._attend(pos - 1, none, stop1.unsqueeze(-1))[..., 0] * has_prev  # and the one after it

        # Layer 3: the pointer head.
        live = have_src * have_ans * self._step(ans_pos - src_pos)
        target = src_pos + (pos - ans_pos) + 1 - src_minus + self.pointer_shift
        value = torch.zeros_like(x)
        value[..., self.n_flags:] = x[..., self.n_flags:] * copyable.unsqueeze(-1)
        value[..., F["stop_val"]] = self._step(stop1 + stop2)
        picked = self._attend(target, none, value) * live.unsqueeze(-1)
        # Rounding inside softmax leaves dust around 1e-26, so threshold it back to exactly 0 or 1.
        return (self._step(picked) @ self.unembed)


class WithImplant(nn.Module):
    """The host model with the circuit attached. Same call signature as the host."""

    def __init__(self, host: nn.Module, implant: CopyImplant):
        super().__init__()
        self.host, self.implant = host, implant

    def forward(self, idx):
        logits = self.host(idx)
        return logits + self.implant(idx).to(logits.dtype)
