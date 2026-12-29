"""Publish a single-rank snapshot only after all three files are closed."""
import hashlib
import json
import os
from pathlib import Path


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parts(step):
    return [f"model_{step:06d}.pt", f"optim_{step:06d}_rank0.pt", f"meta_{step:06d}.json"]


def publish(directory, step):
    root = Path(directory)
    write_json(root / f"ready_{step:06d}.json", {name: digest(root / name) for name in parts(step)})


def verified(marker):
    """The ready marker can itself be truncated, or precede another file on a remote volume."""
    try:
        step = int(marker.stem.removeprefix("ready_"))
        if step <= 0 or marker.name != f"ready_{step:06d}.json":
            raise ValueError("Invalid checkpoint name")
        hashes = json.loads(marker.read_text())
        root = marker.parent
        meta = json.loads((root / parts(step)[2]).read_text())
        if (meta["step"] == step and meta["tool_markers"] == "special"
                and isinstance(meta["finished"], bool)
                and all(digest(root / name) == hashes[name] for name in parts(step))):
            return meta
    except (ValueError, OSError, KeyError, TypeError):
        pass
    print(f"Ignoring incomplete or damaged snapshot {marker}", flush=True)
    return None


def latest(root):
    markers = sorted(root.glob("ready_*.json"), reverse=True)
    for marker in markers:
        if meta := verified(marker):
            return meta
    if markers:
        raise RuntimeError("No intact published checkpoint")
    return None


def replay(loader, steps, accumulation):
    # Each optimizer step consumes accumulation batches and prefetches one more.
    for _ in range(steps * accumulation):
        next(loader)
    return next(loader)
