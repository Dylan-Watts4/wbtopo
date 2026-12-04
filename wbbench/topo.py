"""Load wbtopo JSON and the pure-Python topology fallback.

P/E membership used for modes comes from the CPU records, not from the summary
counts. The summary is compared with the records and any mismatch is kept.
"""

from __future__ import annotations

import json
import os
import platform
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# PROCESSOR_RELATIONSHIP layout, also asserted in wbtopo_win.c:
#   byte 1 of the relationship is EfficiencyClass (Reserved[0] on old MinGW)
#   GroupCount at offset 22, GroupMask at offset 24, GROUP_AFFINITY is 16 bytes.
# The SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX header before the relationship
# is Relationship (DWORD) + Size (DWORD) = 8 bytes.
_REL_HEADER = 8
_EFF_BYTE = 1
_GROUP_COUNT_AT = 22
_GROUP_MASK_AT = 24
_GROUP_AFFINITY_BYTES = 16
_RELATION_PROCESSOR_CORE = 0  # Windows ABI value of RelationProcessorCore


class TopologyError(Exception):
    pass


class ModeRefused(TopologyError):
    """P/E mode requested where hybrid topology is not usable."""


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def parse_range_list(text: str) -> list[int]:
    """Parse ``0,2,4-7`` into a list of CPU ids. Rejects duplicates and empty fields."""
    text = text.strip()
    if not text:
        raise ValueError("empty CPU list")
    out: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"empty field in CPU list {text!r}")
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            if not lo_s.strip() or not hi_s.strip():
                raise ValueError(f"bad CPU range {part!r}")
            lo, hi = int(lo_s), int(hi_s)
            if hi < lo:
                raise ValueError(f"descending CPU range {part}")
            if hi - lo > 4096:
                raise ValueError(f"CPU range {part} is larger than 4096; it was not truncated")
            out.extend(range(lo, hi + 1))
        else:
            out.append(int(part))
    if any(cpu < 0 for cpu in out):
        raise ValueError(f"CPU ids must be >= 0, got {text!r}")
    if len(out) != len(set(out)):
        raise ValueError(f"duplicate CPU in {text!r}")
    return out


_MODE_WORDS = {"p", "p1", "e", "unpinned"}


def parse_modes(spec: str) -> list[str]:
    """Parse ``p,e,unpinned`` or ``unpinned,cpus:0,1``.

    Commas inside a ``cpus:`` list stay with that mode until the next mode word.
    """
    parts = [p.strip() for p in spec.split(",")]
    if not parts or any(p == "" for p in parts):
        raise ValueError(f"empty mode field in {spec!r}")
    modes: list[str] = []
    i = 0
    while i < len(parts):
        part = parts[i]
        if part == "cpus" or part.startswith("cpus:"):
            if part == "cpus" or part == "cpus:":
                raise ValueError("cpus mode needs a list, for example cpus:0,1")
            body = [part[5:]]
            i += 1
            while i < len(parts) and parts[i] not in _MODE_WORDS and not parts[i].startswith("cpus:"):
                body.append(parts[i])
                i += 1
            modes.append("cpus:" + ",".join(body))
        else:
            if part not in _MODE_WORDS:
                raise ValueError(f"unknown mode {part!r}")
            modes.append(part)
            i += 1
    return modes


def _norm_type(value: Any) -> str | None:
    if value is None:
        return None
    if value in ("missing", "unknown", ""):
        return None
    if value in ("P", "E"):
        return str(value)
    raise TopologyError(f"unexpected core type {value!r}")


def _os_field(rec: dict) -> tuple[str | None, str | None]:
    """Return (type or None, field name) from os_type and/or sysfs_type."""
    has_os = "os_type" in rec
    has_sys = "sysfs_type" in rec
    os_t = _norm_type(rec.get("os_type")) if has_os else None
    sys_t = _norm_type(rec.get("sysfs_type")) if has_sys else None
    if has_os and has_sys and os_t != sys_t:
        return "disputed", "os_type/sysfs_type"
    if has_os:
        return os_t, "os_type"
    if has_sys:
        return sys_t, "sysfs_type"
    return None, None


def effective_type(rec: dict) -> str:
    if rec.get("core_type_conflict") is True:
        return "disputed"
    cpuid = _norm_type(rec.get("cpuid_type"))
    os_t, _field = _os_field(rec)
    if os_t == "disputed":
        return "disputed"
    if cpuid and os_t and cpuid != os_t:
        return "disputed"
    if cpuid:
        return cpuid
    if os_t:
        return os_t
    return "unknown"


def _is_pow2(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def p1_from_sibling_lists(p_records: list[dict]) -> tuple[list[int] | None, str]:
    groups: dict[tuple[int, ...], list[int]] = {}
    for rec in p_records:
        sibs = rec.get("sibling_cpus")
        if not isinstance(sibs, list) or not sibs:
            return None, "OS sibling list missing on at least one P CPU; p1 was not guessed from a partial list"
        key = tuple(sorted(int(cpu) for cpu in sibs))
        groups.setdefault(key, []).append(int(rec["cpu"]))
    reps = sorted(min(members) for members in groups.values())
    return reps, "one lowest CPU id from each OS sibling list among P CPUs; approximate: false"


def p1_from_apic(p_records: list[dict]) -> tuple[list[int] | None, str]:
    """Group P CPUs by the APIC id with the SMT sub-field cleared.

    wbtopo JSON stores a sibling count, not the sibling list. When ``siblings``
    is a power of two the core key is ``apic_id >> log2(siblings)``. This is
    an approximation of Intel's APIC-ID layout, not an OS sibling mask.
    """
    groups: dict[int, list[dict]] = {}
    for rec in p_records:
        if rec.get("apic_id") is None:
            return None, "APIC id missing; p1 was not guessed"
        if rec.get("siblings") is None:
            return None, "siblings count missing; p1 was not guessed"
        sib = int(rec["siblings"])
        apic = int(rec["apic_id"])
        if not _is_pow2(sib):
            return None, (
                f"siblings={sib} is not a power of two; "
                "APIC SMT-bit grouping was not applied and p1 was not guessed"
            )
        shift = sib.bit_length() - 1
        groups.setdefault(apic >> shift, []).append(rec)
    reps: list[int] = []
    for key, members in groups.items():
        sib_counts = {int(m["siblings"]) for m in members}
        if len(sib_counts) != 1:
            return None, (
                f"APIC group {key} has mixed siblings counts {sorted(sib_counts)}; p1 refused"
            )
        sib = next(iter(sib_counts))
        if len(members) != sib:
            return None, (
                f"APIC group {key} has {len(members)} P CPUs but siblings={sib}; "
                "this does not match the APIC SMT-bit assumption, so p1 was not guessed"
            )
        reps.append(min(int(m["cpu"]) for m in members))
    return sorted(reps), (
        "approximate: no OS sibling list. P CPUs that share apic_id with the low "
        "log2(siblings) bits cleared are treated as one core. This matches Intel's "
        "APIC-ID SMT sub-field only when the platform uses that layout."
    )


def _choose_p1(records: list[dict], p_ids: list[int]) -> tuple[list[int] | None, str | None, bool | None, str]:
    if not p_ids:
        return None, None, None, "no P CPUs, so p1 is not defined"
    p_records = [r for r in records if int(r["cpu"]) in set(p_ids)]
    if all(isinstance(r.get("sibling_cpus"), list) and r["sibling_cpus"] for r in p_records):
        cpus, reason = p1_from_sibling_lists(p_records)
        if cpus is None:
            return None, "os_sibling_mask", False, reason
        return cpus, "os_sibling_mask", False, reason
    cpus, reason = p1_from_apic(p_records)
    if cpus is None:
        return None, "apic_smt_bit", True, reason
    return cpus, "apic_smt_bit", True, reason


@dataclass
class Topology:
    source: str
    hybrid_visible: bool
    hybrid_reason: str
    p_cpus: list[int] | None
    e_cpus: list[int] | None
    unknown_cpus: list[int]
    disputed_cpus: list[int]
    pin_failures: list[int]
    p1_cpus: list[int] | None
    p1_method: str | None
    p1_approximate: bool | None
    p1_reason: str
    classification: str
    probe_verdict: str | None
    cpus: list[dict]
    notes: list[str] = field(default_factory=list)
    summary_mismatch: list[str] = field(default_factory=list)
    raw_document: dict | None = None
    probe_exit_code: int | None = None
    probe_stderr: str | None = None
    by_source: dict[str, Any] | None = None
    agreed: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "hybrid_visible": self.hybrid_visible,
            "hybrid_reason": self.hybrid_reason,
            "p_cpus": self.p_cpus,
            "e_cpus": self.e_cpus,
            "unknown_cpus": self.unknown_cpus,
            "disputed_cpus": self.disputed_cpus,
            "pin_failures": self.pin_failures,
            "p1_cpus": self.p1_cpus,
            "p1_method": self.p1_method,
            "p1_approximate": self.p1_approximate,
            "p1_reason": self.p1_reason,
            "classification": self.classification,
            "probe_verdict": self.probe_verdict,
            "cpus": self.cpus,
            "notes": self.notes,
            "summary_mismatch": self.summary_mismatch,
            "raw_document": self.raw_document,
            "probe_exit_code": self.probe_exit_code,
            "probe_stderr": self.probe_stderr,
            "by_source": self.by_source,
            "agreed": self.agreed,
        }


def parse_probe_document(doc: dict, *, source: str) -> Topology:
    if not isinstance(doc, dict):
        raise TopologyError("topology document is not a JSON object")
    raw_cpus = doc.get("cpus")
    if not isinstance(raw_cpus, list) or not raw_cpus:
        raise TopologyError("topology document has no cpus array")
    cpus: list[dict] = []
    p_ids: list[int] = []
    e_ids: list[int] = []
    unknown: list[int] = []
    disputed: list[int] = []
    pin_failures: list[int] = []
    sources_used: set[str] = set()
    for rec in raw_cpus:
        if not isinstance(rec, dict) or "cpu" not in rec:
            raise TopologyError(f"cpu record is missing cpu id: {rec!r}")
        copied = dict(rec)
        kind = effective_type(copied)
        copied["effective_type"] = kind
        cpu_id = int(copied["cpu"])
        cpus.append(copied)
        if copied.get("pin_ok") is False:
            pin_failures.append(cpu_id)
        if kind == "P":
            p_ids.append(cpu_id)
            cpuid = _norm_type(copied.get("cpuid_type"))
            sources_used.add("cpuid" if cpuid == "P" else "os")
        elif kind == "E":
            e_ids.append(cpu_id)
            cpuid = _norm_type(copied.get("cpuid_type"))
            sources_used.add("cpuid" if cpuid == "E" else "os")
        elif kind == "disputed":
            disputed.append(cpu_id)
        else:
            unknown.append(cpu_id)
    p_ids = sorted(p_ids)
    e_ids = sorted(e_ids)
    if sources_used == {"cpuid"}:
        classification = "cpuid"
    elif sources_used == {"os"}:
        classification = "os"
    elif not sources_used:
        classification = "none"
    else:
        classification = "mixed"
    summary = doc.get("summary") if isinstance(doc.get("summary"), dict) else {}
    mismatches: list[str] = []
    notes: list[str] = []
    if "summary" not in doc:
        notes.append("summary object is missing; counts below are from the cpu list only")

    def _check(field: str, actual: int) -> None:
        if field in summary and summary[field] != actual:
            mismatches.append(
                f"summary.{field} is {summary[field]} but the cpu list has {actual}; "
                "mode masks follow the cpu list"
            )

    cpuid_p = sum(1 for c in cpus if _norm_type(c.get("cpuid_type")) == "P")
    cpuid_e = sum(1 for c in cpus if _norm_type(c.get("cpuid_type")) == "E")
    _check("p_threads", cpuid_p)
    _check("e_threads", cpuid_e)
    _check("logical_cpus", len(cpus))
    _check("unknown", sum(1 for c in cpus if c["effective_type"] == "unknown"))
    if "os_p_threads" in summary or "os_e_threads" in summary:
        os_p = sum(1 for c in cpus if _os_field(c)[0] == "P")
        os_e = sum(1 for c in cpus if _os_field(c)[0] == "E")
        _check("os_p_threads", os_p)
        _check("os_e_threads", os_e)
    verdict = summary.get("verdict")
    if pin_failures:
        visible = False
        reason = (
            f"{len(pin_failures)} CPU(s) have pin_ok false ({pin_failures}); "
            "P/E modes are refused. The classified lists are still recorded."
        )
    elif disputed:
        visible = False
        reason = (
            f"CPUID and OS type disagree on CPU(s) {sorted(disputed)}; "
            "P/E modes are refused. Both labels remain on those records."
        )
    elif p_ids and e_ids:
        visible = True
        reason = f"P and E lists are both non-empty ({classification} classification)"
    else:
        visible = False
        reason = (
            "hybrid topology is not visible: the cpu list does not contain both P and E. "
            f"probe verdict is {verdict!r}." if verdict else
            "hybrid topology is not visible: the cpu list does not contain both P and E."
        )
    mismatch = _verdict_flag_note(verdict, visible)
    if mismatch is not None:
        notes.append(mismatch)
    if any(c.get("pin_ok") is None for c in cpus):
        notes.append(
            "at least one CPU has pin_ok null. That means this source did not pin; "
            "it is not recorded as a pin failure."
        )
    if any(isinstance(c.get("max_khz"), (int, float)) and not isinstance(c.get("max_khz"), bool) and c["max_khz"] < 0 for c in cpus):
        notes.append(
            "max_khz below 0 is the missing-value sentinel used by wbtopo, not a measured negative frequency."
        )
    p1_cpus, p1_method, p1_approx, p1_reason = _choose_p1(cpus, p_ids)
    return Topology(
        source=source,
        hybrid_visible=visible,
        hybrid_reason=reason,
        p_cpus=p_ids,
        e_cpus=e_ids,
        unknown_cpus=sorted(unknown),
        disputed_cpus=sorted(disputed),
        pin_failures=sorted(pin_failures),
        p1_cpus=p1_cpus,
        p1_method=p1_method,
        p1_approximate=p1_approx,
        p1_reason=p1_reason,
        classification=classification,
        probe_verdict=verdict if isinstance(verdict, str) else None,
        cpus=cpus,
        notes=notes,
        summary_mismatch=mismatches,
        raw_document=doc,
    )


def cpus_for_mode(topo: Topology, mode: str) -> list[int] | None:
    """CPU list for a mode. None means unpinned (do not change affinity)."""
    if mode == "unpinned":
        return None
    if mode.startswith("cpus:"):
        return parse_range_list(mode[5:])
    if mode in ("p", "p1", "e"):
        if not topo.hybrid_visible or topo.p_cpus is None or topo.e_cpus is None:
            raise ModeRefused(
                f"refusing mode {mode!r}: hybrid P/E topology is not visible.\n"
                f"{topo.hybrid_reason}\n"
                f"P CPUs: {topo.p_cpus}\n"
                f"E CPUs: {topo.e_cpus}\n"
                "unpinned and cpus:LIST are still allowed."
            )
        if mode == "p":
            return list(topo.p_cpus)
        if mode == "e":
            return list(topo.e_cpus)
        if topo.p1_cpus is None:
            raise ModeRefused(
                f"refusing mode 'p1': {topo.p1_reason}\n"
                "p and e do not use this grouping. unpinned and cpus:LIST are still allowed."
            )
        return list(topo.p1_cpus)
    raise ValueError(f"unknown mode {mode!r}")


def _source_view(topo: Topology) -> dict[str, Any]:
    return {
        "source": topo.source,
        "hybrid_visible": topo.hybrid_visible,
        "hybrid_reason": topo.hybrid_reason,
        "p_cpus": topo.p_cpus,
        "e_cpus": topo.e_cpus,
        "p1_cpus": topo.p1_cpus,
        "p1_method": topo.p1_method,
        "p1_approximate": topo.p1_approximate,
        "p1_reason": topo.p1_reason,
        "classification": topo.classification,
        "probe_verdict": topo.probe_verdict,
        "summary_mismatch": topo.summary_mismatch,
        "notes": topo.notes,
        "probe_exit_code": topo.probe_exit_code,
        "probe_stderr": topo.probe_stderr,
    }


def _verdict_flag_note(verdict: Any, visible: bool) -> str | None:
    if verdict is not None and (verdict == "hybrid_visible") != visible:
        return (
            f"probe summary.verdict is {verdict!r} and the harness hybrid_visible flag is "
            f"{str(visible).lower()}. Modes follow the harness flag. The raw document is unchanged."
        )
    return None


def _merged_notes(intro: list[str], probe: Topology, fallback: Topology, *, visible: bool) -> list[str]:
    """Notes on the combined document.

    Source notes that quote summary.verdict describe that source. The combined
    document's probe verdict is the native probe's. Keep such a note only when
    it quotes that verdict against this document's harness flag, and omit it
    when those two agree.
    """
    expected = _verdict_flag_note(probe.probe_verdict, visible)
    out: list[str] = []
    for note in intro + probe.notes + fallback.notes:
        if note.startswith("probe summary.verdict is "):
            if expected is not None and note == expected and note not in out:
                out.append(note)
            continue
        if note not in out:
            out.append(note)
    if expected is not None and expected not in out:
        out.append(expected)
    return out


def merge_topologies(probe: Topology, fallback: Topology) -> Topology:
    """Use P/E lists only when the probe and the fallback agree.

    On agreement, p1 prefers an OS sibling mask (approximate false) when one
    of the sources has it.
    """
    same = probe.p_cpus == fallback.p_cpus and probe.e_cpus == fallback.e_cpus
    notes = [
        "probe and python fallback were both run. "
        + (
            "Their P and E lists match."
            if same
            else "Their P and E lists differ, so P/E modes are refused and neither list is chosen."
        )
    ]
    by_source = {"probe": _source_view(probe), "fallback": _source_view(fallback)}
    if not same:
        return Topology(
            source="probe+fallback",
            hybrid_visible=False,
            hybrid_reason=(
                "probe and python fallback disagree on P/E membership. "
                f"probe P={probe.p_cpus} E={probe.e_cpus}; "
                f"fallback P={fallback.p_cpus} E={fallback.e_cpus}. "
                "Both are stored under by_source. P/E modes are refused."
            ),
            p_cpus=None,
            e_cpus=None,
            unknown_cpus=sorted(set(probe.unknown_cpus) | set(fallback.unknown_cpus)),
            disputed_cpus=sorted(set(probe.disputed_cpus) | set(fallback.disputed_cpus)),
            pin_failures=sorted(set(probe.pin_failures) | set(fallback.pin_failures)),
            p1_cpus=None,
            p1_method=None,
            p1_approximate=None,
            p1_reason="p1 was not chosen because the probe and the fallback disagree on P/E membership",
            classification="disagreement",
            probe_verdict=probe.probe_verdict,
            cpus=probe.cpus,
            notes=_merged_notes(notes, probe, fallback, visible=False),
            summary_mismatch=probe.summary_mismatch,
            raw_document=probe.raw_document,
            probe_exit_code=probe.probe_exit_code,
            probe_stderr=probe.probe_stderr,
            by_source={
                **by_source,
                "fallback_document": fallback.raw_document,
            },
            agreed=False,
        )
    visible = probe.hybrid_visible and fallback.hybrid_visible
    if visible:
        reason = "probe and python fallback agree, and both report both P and E. " + probe.hybrid_reason
    else:
        reason = (
            "probe and python fallback agree on the CPU lists, and at least one source "
            "does not treat hybrid topology as visible. "
            f"probe: {probe.hybrid_reason} fallback: {fallback.hybrid_reason}"
        )
    # Prefer a non-approximate p1 when the lists agree.
    if fallback.p1_approximate is False and fallback.p1_cpus is not None:
        p1_cpus, p1_method, p1_approx, p1_reason = (
            fallback.p1_cpus,
            fallback.p1_method,
            fallback.p1_approximate,
            fallback.p1_reason + " Grouping taken from the python fallback; P/E membership matches the probe.",
        )
    else:
        p1_cpus, p1_method, p1_approx, p1_reason = (
            probe.p1_cpus,
            probe.p1_method,
            probe.p1_approximate,
            probe.p1_reason,
        )
    return Topology(
        source="probe+fallback",
        hybrid_visible=visible,
        hybrid_reason=reason,
        p_cpus=list(probe.p_cpus or []),
        e_cpus=list(probe.e_cpus or []),
        unknown_cpus=list(probe.unknown_cpus),
        disputed_cpus=list(probe.disputed_cpus),
        pin_failures=list(probe.pin_failures),
        p1_cpus=p1_cpus,
        p1_method=p1_method,
        p1_approximate=p1_approx,
        p1_reason=p1_reason,
        classification=probe.classification,
        probe_verdict=probe.probe_verdict,
        cpus=probe.cpus,
        notes=_merged_notes(notes, probe, fallback, visible=visible),
        summary_mismatch=probe.summary_mismatch,
        raw_document=probe.raw_document,
        probe_exit_code=probe.probe_exit_code,
        probe_stderr=probe.probe_stderr,
        by_source={**by_source, "fallback_document": fallback.raw_document},
        agreed=True,
    )


def walk_processor_information(buf: bytes) -> list[dict[str, Any]]:
    """Walk a GetLogicalProcessorInformationEx(RelationProcessorCore) buffer.

    Only RelationProcessorCore records are returned. Other relationships are
    skipped. A short or overlapping size raises; it is not skipped.
    """
    if len(buf) < _REL_HEADER:
        raise TopologyError(
            f"processor information buffer is {len(buf)} bytes, shorter than a header"
        )
    records: list[dict[str, Any]] = []
    offset = 0
    while offset + _REL_HEADER <= len(buf):
        relationship, size = struct.unpack_from("<II", buf, offset)
        if size < _REL_HEADER or offset + size > len(buf):
            raise TopologyError(
                f"malformed processor information at offset {offset}: "
                f"size {size}, buffer {len(buf)}"
            )
        if relationship == _RELATION_PROCESSOR_CORE:
            base = offset + _REL_HEADER
            if size < _REL_HEADER + _GROUP_MASK_AT:
                raise TopologyError(
                    f"processor-core record at {offset} is {size} bytes, "
                    "shorter than the GroupCount field"
                )
            eff = buf[base + _EFF_BYTE]
            group_count = struct.unpack_from("<H", buf, base + _GROUP_COUNT_AT)[0]
            need = _GROUP_MASK_AT + group_count * _GROUP_AFFINITY_BYTES
            if _REL_HEADER + need > size:
                raise TopologyError(
                    f"processor-core record at {offset} declares {group_count} groups "
                    f"but size {size} is too small"
                )
            cpus: list[int] = []
            for group_index in range(group_count):
                gbase = base + _GROUP_MASK_AT + group_index * _GROUP_AFFINITY_BYTES
                mask, group = struct.unpack_from("<QH", buf, gbase)
                for bit in range(64):
                    if mask & (1 << bit):
                        # Same flat index as wbtopo_win.c: group * 64 + bit.
                        cpus.append(int(group) * 64 + bit)
            records.append(
                {
                    "efficiency_class": int(eff),
                    "cpus": cpus,
                    "group_count": int(group_count),
                }
            )
        offset += size
    if offset != len(buf):
        raise TopologyError(
            f"{len(buf) - offset} trailing bytes in processor information were not consumed"
        )
    return records


def document_from_core_records(records: list[dict[str, Any]], *, host: dict) -> dict[str, Any]:
    """Build a probe-shaped document from Windows core records.

    Matches wbtopo_win.c: if more than one EfficiencyClass exists, the highest
    is P and every lower class is E. A single class is not labeled P or E.
    Raw classes are kept either way.
    """
    classes = {int(rec["efficiency_class"]) for rec in records}
    multi = len(classes) >= 2
    hi = max(classes) if classes else None
    seen: dict[int, dict] = {}
    duplicates: list[int] = []
    for rec in records:
        eff = int(rec["efficiency_class"])
        sibs = sorted(int(c) for c in rec["cpus"])
        if multi and hi is not None and eff == hi:
            os_type = "P"
        elif multi:
            os_type = "E"
        else:
            os_type = "unknown"
        for cpu in sibs:
            row = {
                "cpu": cpu,
                "pin_ok": None,
                "cpuid_type": "unknown",
                "os_type": os_type,
                "efficiency_class": eff,
                "siblings": len(sibs),
                "sibling_cpus": sibs,
                "apic_id": None,
                "max_khz": -1,
            }
            if cpu in seen:
                duplicates.append(cpu)
                row["duplicate_core_record"] = True
                row["core_type_conflict"] = True
                seen[cpu]["duplicate_core_record"] = True
                seen[cpu]["core_type_conflict"] = True
            seen[cpu] = row
    note = (
        "Pure-Python Windows fallback. EfficiencyClass is the byte at offset 1 of "
        "PROCESSOR_RELATIONSHIP. Highest class is P and lower classes are E when more "
        "than one class exists, matching wbtopo_win.c. This path does not pin and does not read CPUID."
    )
    if not multi:
        note += " One EfficiencyClass (or none): logical CPUs are not labeled P or E."
    cpus = [seen[cpu] for cpu in sorted(seen)]
    p_threads = sum(1 for c in cpus if c["os_type"] == "P")
    e_threads = sum(1 for c in cpus if c["os_type"] == "E")
    doc: dict[str, Any] = {
        "tool": "wbbench-python-fallback",
        "version": "0.1.0",
        "host": host,
        "note": note,
        "hybrid_flag": None,
        "cpus": cpus,
        "core_records": records,
        "summary": {
            "logical_cpus": len(cpus),
            "p_threads": 0,
            "e_threads": 0,
            "os_p_threads": p_threads,
            "os_e_threads": e_threads,
            "unknown": sum(
                1 for c in cpus if c["os_type"] == "unknown" and not c.get("core_type_conflict")
            ),
            "verdict": "python_fallback",
            "notes": note,
        },
    }
    if duplicates:
        doc["duplicate_cpus"] = sorted(set(duplicates))
        doc["note"] += f" CPU(s) {sorted(set(duplicates))} appeared in more than one core record."
    return doc


def _windows_host() -> dict[str, Any]:
    return {"kernel": "windows", "is_wsl": False, "platform": platform.platform()}


def windows_fallback_document() -> dict[str, Any]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetLogicalProcessorInformationEx.argtypes = [
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
    ]
    k32.GetLogicalProcessorInformationEx.restype = wintypes.BOOL
    length = wintypes.DWORD(0)
    k32.GetLogicalProcessorInformationEx(_RELATION_PROCESSOR_CORE, None, ctypes.byref(length))
    err = ctypes.get_last_error()
    if length.value == 0:
        raise TopologyError(
            f"GetLogicalProcessorInformationEx size query failed: WinError {err}"
        )
    if err not in (0, 122):  # 122 = ERROR_INSUFFICIENT_BUFFER
        raise TopologyError(
            f"GetLogicalProcessorInformationEx size query failed: WinError {err}"
        )
    buf = ctypes.create_string_buffer(length.value)
    got = wintypes.DWORD(length.value)
    ok = k32.GetLogicalProcessorInformationEx(
        _RELATION_PROCESSOR_CORE, ctypes.cast(buf, ctypes.c_void_p), ctypes.byref(got)
    )
    if not ok:
        raise TopologyError(
            "GetLogicalProcessorInformationEx failed: "
            f"WinError {ctypes.get_last_error()}"
        )
    records = walk_processor_information(buf.raw[: got.value])
    return document_from_core_records(records, host=_windows_host())


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None


def _cpuinfo() -> tuple[str | None, dict[int, dict[str, str]]]:
    text = _read_text(Path("/proc/cpuinfo"))
    if text is None:
        return None, {}
    model = None
    rows: dict[int, dict[str, str]] = {}
    for block in text.split("\n\n"):
        info: dict[str, str] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            info[key.strip()] = value.strip()
        if model is None and "model name" in info:
            model = info["model name"]
        if "processor" in info:
            try:
                rows[int(info["processor"])] = info
            except ValueError:
                continue
    return model, rows


def linux_fallback_document() -> dict[str, Any]:
    core_text = _read_text(Path("/sys/devices/cpu_core/cpus"))
    atom_text = _read_text(Path("/sys/devices/cpu_atom/cpus"))
    core_present = core_text is not None
    atom_present = atom_text is not None
    core_cpus = parse_range_list(core_text) if core_text and core_text.strip() else []
    atom_cpus = parse_range_list(atom_text) if atom_text and atom_text.strip() else []
    cpu_root = Path("/sys/devices/system/cpu")
    if not cpu_root.is_dir():
        raise TopologyError(f"{cpu_root} is not a directory; Linux fallback cannot list CPUs")
    model, info = _cpuinfo()
    release = platform.release()
    is_wsl = any(token in release.lower() for token in ("microsoft", "wsl"))
    dirs = []
    for path in cpu_root.glob("cpu[0-9]*"):
        suffix = path.name[3:]
        if suffix.isdigit():
            dirs.append((int(suffix), path))
    dirs.sort()
    cpus = []
    for cpu, path in dirs:
        sib_text = _read_text(path / "topology" / "thread_siblings_list")
        sibling_cpus = parse_range_list(sib_text) if sib_text and sib_text.strip() else None
        freq_text = _read_text(path / "cpufreq" / "cpuinfo_max_freq")
        if freq_text and freq_text.strip():
            try:
                max_khz = int(freq_text.strip())
            except ValueError:
                max_khz = -1
        else:
            max_khz = -1
        in_core = cpu in core_cpus
        in_atom = cpu in atom_cpus
        conflict = in_core and in_atom
        if in_core and not in_atom:
            sysfs_type = "P"
        elif in_atom and not in_core:
            sysfs_type = "E"
        elif core_present or atom_present:
            sysfs_type = "unknown"
        else:
            sysfs_type = "missing"
        apic = None
        if cpu in info and "apicid" in info[cpu]:
            try:
                apic = int(info[cpu]["apicid"], 0)
            except ValueError:
                apic = None
        row: dict[str, Any] = {
            "cpu": cpu,
            "pin_ok": None,
            "cpuid_type": "unknown",
            "sysfs_type": sysfs_type,
            "siblings": None if sibling_cpus is None else len(sibling_cpus),
            "apic_id": apic,
            "max_khz": max_khz,
        }
        if sibling_cpus is not None:
            row["sibling_cpus"] = sibling_cpus
        if conflict:
            row["core_type_conflict"] = True
            row["sysfs_lists"] = "in both cpu_core and cpu_atom"
        cpus.append(row)
    note = (
        "Pure-Python Linux fallback from /sys/devices/cpu_core/cpus, "
        "/sys/devices/cpu_atom/cpus, and thread_siblings_list. It does not pin and does not read CPUID. "
        f"cpu_core present: {str(core_present).lower()}; cpu_atom present: {str(atom_present).lower()}. "
        "max_khz -1 means cpuinfo_max_freq was absent. "
        "Only CPUs with a /sys/devices/system/cpu/cpuN directory are listed."
    )
    return {
        "tool": "wbbench-python-fallback",
        "version": "0.1.0",
        "host": {
            "kernel": release,
            "is_wsl": is_wsl,
            "model_name": model,
        },
        "note": note,
        "hybrid_flag": None,
        "cpus": cpus,
        "summary": {
            "logical_cpus": len(cpus),
            "p_threads": 0,
            "e_threads": 0,
            "unknown": sum(
                1
                for c in cpus
                if not c.get("core_type_conflict") and c["sysfs_type"] in ("unknown", "missing")
            ),
            "verdict": "python_fallback",
            "notes": note,
        },
    }


def _probe_binary(root: Path) -> tuple[Path, Path]:
    if os.name == "nt":
        return root / "wbtopo_win.exe", root / "wbtopo_win.c"
    return root / "wbtopo", root / "wbtopo.c"


def ensure_probe(root: Path) -> Path:
    binary, source = _probe_binary(root)
    if binary.exists() and binary.stat().st_mtime >= source.stat().st_mtime:
        return binary
    if os.name == "nt":
        raise TopologyError(
            f"{binary.name} is missing or older than {source.name}. "
            "Build it with cl /O2 /W4 wbtopo_win.c powrprof.lib, "
            "or pass --topo-json."
        )
    proc = subprocess.run(
        ["make", "wbtopo"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not binary.exists():
        raise TopologyError(
            "building wbtopo failed: "
            f"exit {proc.returncode}; stdout={proc.stdout!r}; stderr={proc.stderr!r}"
        )
    return binary


def run_probe(root: Path) -> Topology:
    binary = ensure_probe(root)
    proc = subprocess.run([str(binary)], cwd=root, capture_output=True, text=True)
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise TopologyError(
            f"probe exit {proc.returncode} did not print JSON ({exc}). stderr={proc.stderr!r}"
        ) from exc
    topo = parse_probe_document(doc, source="probe")
    topo.probe_exit_code = proc.returncode
    topo.probe_stderr = proc.stderr
    if proc.returncode not in (0, 2, 3, 4):
        topo.notes.append(
            f"probe exit code {proc.returncode} is outside the documented verdict codes 0, 2, 3, 4. "
            "The JSON was still parsed and is stored unmodified."
        )
    return topo


def python_fallback() -> Topology:
    if os.name == "nt":
        doc = windows_fallback_document()
    else:
        doc = linux_fallback_document()
    return parse_probe_document(doc, source="python-fallback")


def load_topology_file(path: Path) -> Topology:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise TopologyError(f"could not read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise TopologyError(f"{path} is not JSON: {exc}") from exc
    topo = parse_probe_document(doc, source=f"topo-json:{path}")
    topo.notes.insert(0, "Loaded from --topo-json. The live machine was not probed and the python fallback was not run.")
    return topo


def discover_topology(root: Path, topo_json: str | None = None) -> Topology:
    if topo_json:
        return load_topology_file(Path(topo_json))
    probe_error = None
    fallback_error = None
    probe_topo = None
    fallback_topo = None
    try:
        probe_topo = run_probe(root)
    except (TopologyError, OSError) as exc:
        probe_error = f"{type(exc).__name__}: {exc}"
    try:
        fallback_topo = python_fallback()
    except (TopologyError, OSError) as exc:
        fallback_error = f"{type(exc).__name__}: {exc}"
    if probe_topo and fallback_topo:
        return merge_topologies(probe_topo, fallback_topo)
    if probe_topo:
        probe_topo.notes.append(f"python fallback was not used: {fallback_error}")
        probe_topo.agreed = None
        return probe_topo
    if fallback_topo:
        fallback_topo.notes.append(f"probe was not used: {probe_error}")
        fallback_topo.agreed = None
        return fallback_topo
    raise TopologyError(f"probe failed: {probe_error}; python fallback failed: {fallback_error}")
