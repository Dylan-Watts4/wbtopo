"""Process affinity for the harness.

The mask is applied to this process before the child is spawned, so the child
inherits it on Linux and on Windows. It is read back and then restored.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psutil


class AffinityError(Exception):
    pass


def _process() -> psutil.Process:
    return psutil.Process()


def current_affinity() -> list[int]:
    try:
        return sorted(int(c) for c in _process().cpu_affinity())
    except (OSError, psutil.Error) as exc:
        raise AffinityError(f"could not read the harness process affinity: {exc}") from exc


@contextmanager
def pinned(cpus: list[int] | None) -> Iterator[dict]:
    """Pin this process to ``cpus``, or leave it unchanged when ``cpus`` is None.

    The yielded dict is filled in before the yield and updated with restore
    status when the block exits. Callers should read it after the block if
    they need ``restore_ok``.
    """
    proc = _process()
    original = current_affinity()
    requested = None if cpus is None else sorted(set(int(c) for c in cpus))
    info: dict = {
        "requested": requested,
        "applied": list(original),
        "verified": True,
        "changed": False,
        "original": list(original),
        "pinned": requested is not None,
        "restore_ok": True,
        "restored_to": list(original),
        "restore_error": None,
        "note": None,
    }
    if requested is not None and not requested:
        raise AffinityError("refusing to pin to an empty CPU list")
    try:
        if requested is not None and requested != original:
            try:
                proc.cpu_affinity(requested)
            except (OSError, ValueError, psutil.Error) as exc:
                raise AffinityError(
                    f"failed to set affinity to {requested} "
                    f"(current mask {current_affinity()}): {exc}"
                ) from exc
            info["changed"] = True
            applied = current_affinity()
            info["applied"] = applied
            info["verified"] = applied == requested
            if not info["verified"]:
                raise AffinityError(
                    f"affinity read-back {applied} does not match requested {requested}"
                )
        elif requested is not None:
            info["applied"] = list(original)
            info["verified"] = original == requested
            info["note"] = "requested mask already matched the process affinity"
        else:
            info["note"] = "unpinned: the harness affinity was not changed"
            info["verified"] = True
        yield info
    finally:
        if info["changed"]:
            try:
                proc.cpu_affinity(info["original"])
                restored = current_affinity()
                info["restored_to"] = restored
                info["restore_ok"] = restored == info["original"]
                if not info["restore_ok"]:
                    info["restore_error"] = (
                        f"restored mask {restored} does not match original {info['original']}"
                    )
            except (OSError, ValueError, psutil.Error) as exc:
                info["restore_ok"] = False
                info["restore_error"] = f"{type(exc).__name__}: {exc}"
