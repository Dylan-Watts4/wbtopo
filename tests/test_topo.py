import struct
from pathlib import Path

import pytest

from wbbench.topo import (
    ModeRefused,
    cpus_for_mode,
    document_from_core_records,
    load_topology_file,
    merge_topologies,
    parse_modes,
    parse_probe_document,
    parse_range_list,
    walk_processor_information,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def _load(name: str):
    return load_topology_file(RESULTS / name)


def test_range_list_and_modes():
    assert parse_range_list("0,2,4-7") == [0, 2, 4, 5, 6, 7]
    assert parse_modes("p,e,unpinned") == ["p", "e", "unpinned"]
    assert parse_modes("unpinned,cpus:0,1,2") == ["unpinned", "cpus:0,1,2"]
    assert parse_modes("p,cpus:0,1,e") == ["p", "cpus:0,1", "e"]
    with pytest.raises(ValueError):
        parse_modes("nope")


def test_windows_12900k_mode_map():
    topo = _load("2026-11-21_i9-12900K_windows.json")
    assert topo.hybrid_visible is True
    assert topo.probe_verdict == "hybrid_visible"
    assert cpus_for_mode(topo, "p") == list(range(16))
    assert len(cpus_for_mode(topo, "p")) == 16
    assert cpus_for_mode(topo, "e") == list(range(16, 24))
    assert len(cpus_for_mode(topo, "e")) == 8
    assert cpus_for_mode(topo, "p1") == [0, 2, 4, 6, 8, 10, 12, 14]
    assert len(cpus_for_mode(topo, "p1")) == 8
    assert topo.p1_approximate is True
    assert topo.p1_method == "apic_smt_bit"
    assert topo.summary_mismatch == []
    assert cpus_for_mode(topo, "unpinned") is None
    assert cpus_for_mode(topo, "cpus:0,2-3") == [0, 2, 3]


def test_wsl_and_microserver_are_not_hybrid():
    wsl = _load("2026-11-21_i9-12900K_wsl2.json")
    assert wsl.hybrid_visible is False
    assert wsl.probe_verdict == "hybrid_hidden"
    assert wsl.p_cpus == []
    assert wsl.e_cpus == []
    with pytest.raises(ModeRefused) as caught:
        cpus_for_mode(wsl, "p")
    assert "unpinned" in str(caught.value)
    micro = _load("2026-11-21_hp-microserver-gen10_linux.json")
    # The committed file is the v0.1 verdict string. Do not relabel it.
    assert micro.probe_verdict == "hybrid_hidden"
    assert micro.hybrid_visible is False
    with pytest.raises(ModeRefused):
        cpus_for_mode(micro, "e")
    assert cpus_for_mode(micro, "cpus:1") == [1]


def test_schema_example_follows_the_cpu_list_not_the_summary():
    topo = load_topology_file(ROOT / "schema_example.json")
    assert topo.hybrid_visible is True
    assert cpus_for_mode(topo, "p") == [0]
    assert cpus_for_mode(topo, "e") == [16]
    assert any("summary.p_threads is 16" in item for item in topo.summary_mismatch)
    assert any("logical_cpus" in item for item in topo.summary_mismatch)
    # One P record claims two siblings, so the APIC grouping does not match.
    assert topo.p1_cpus is None
    with pytest.raises(ModeRefused):
        cpus_for_mode(topo, "p1")


def test_disputed_labels_refuse_pe_modes():
    doc = {
        "tool": "wbtopo",
        "cpus": [
            {
                "cpu": 0,
                "cpuid_type": "P",
                "os_type": "E",
                "pin_ok": True,
                "apic_id": 0,
                "siblings": 1,
            },
            {
                "cpu": 1,
                "cpuid_type": "E",
                "os_type": "E",
                "pin_ok": True,
                "apic_id": 2,
                "siblings": 1,
            },
        ],
        "summary": {"verdict": "inconsistent", "p_threads": 1, "e_threads": 1, "logical_cpus": 2, "unknown": 0},
    }
    topo = parse_probe_document(doc, source="test")
    assert topo.hybrid_visible is False
    assert topo.disputed_cpus == [0]
    with pytest.raises(ModeRefused):
        cpus_for_mode(topo, "p")


def _pack_core(eff: int, masks: list[tuple[int, int]]) -> bytes:
    group_count = len(masks)
    rel_size = 24 + 16 * group_count
    total = 8 + rel_size
    rel = bytearray(rel_size)
    rel[0] = 0xAB  # Flags; must not be read as the class
    rel[1] = eff
    struct.pack_into("<H", rel, 22, group_count)
    for index, (group, mask) in enumerate(masks):
        base = 24 + 16 * index
        struct.pack_into("<Q", rel, base, mask)
        struct.pack_into("<H", rel, base + 8, group)
    return struct.pack("<II", 0, total) + bytes(rel)


def test_windows_buffer_uses_the_efficiency_byte_and_sibling_mask():
    buf = _pack_core(1, [(0, 0b11)]) + _pack_core(0, [(0, 0b100)])
    records = walk_processor_information(buf)
    assert records == [
        {"efficiency_class": 1, "cpus": [0, 1], "group_count": 1},
        {"efficiency_class": 0, "cpus": [2], "group_count": 1},
    ]
    doc = document_from_core_records(records, host={"kernel": "windows"})
    topo = parse_probe_document(doc, source="python-fallback")
    assert topo.p_cpus == [0, 1]
    assert topo.e_cpus == [2]
    assert topo.hybrid_visible is True
    assert cpus_for_mode(topo, "p1") == [0]
    assert topo.p1_approximate is False
    assert topo.p1_method == "os_sibling_mask"


def test_short_processor_buffer_is_an_error():
    with pytest.raises(Exception):
        walk_processor_information(b"\x00\x00")


def _pe_doc(verdict: str, *, pin_ok: bool | None = True) -> dict:
    cpus = []
    for cpu, kind in ((0, "P"), (1, "E")):
        cpus.append(
            {
                "cpu": cpu,
                "cpuid_type": kind,
                "os_type": kind,
                "pin_ok": pin_ok,
                "apic_id": cpu * 2,
                "siblings": 1,
            }
        )
    return {
        "cpus": cpus,
        "summary": {
            "verdict": verdict,
            "p_threads": 1,
            "e_threads": 1,
            "logical_cpus": 2,
            "unknown": 0,
        },
    }


def test_merged_verdict_note_quotes_the_probe_or_is_omitted():
    probe = parse_probe_document(_pe_doc("hybrid_visible"), source="probe")
    fallback = parse_probe_document(_pe_doc("python_fallback", pin_ok=None), source="python-fallback")
    assert probe.probe_verdict == "hybrid_visible"
    assert probe.hybrid_visible is True
    assert any("python_fallback" in note for note in fallback.notes)
    merged = merge_topologies(probe, fallback)
    assert merged.probe_verdict == "hybrid_visible"
    assert merged.hybrid_visible is True
    assert not any("probe summary.verdict" in note for note in merged.notes)
    assert not any("python_fallback" in note for note in merged.notes)
    # Other fallback notes still describe the combined document.
    assert any("pin_ok null" in note for note in merged.notes)
    assert any(note.startswith("probe and python fallback were both run") for note in merged.notes)

    hidden = parse_probe_document(_pe_doc("hybrid_hidden"), source="probe")
    disagree = merge_topologies(hidden, fallback)
    assert disagree.probe_verdict == "hybrid_hidden"
    assert disagree.hybrid_visible is True
    quoted = [note for note in disagree.notes if note.startswith("probe summary.verdict is ")]
    assert quoted == [
        "probe summary.verdict is 'hybrid_hidden' and the harness hybrid_visible flag is "
        "true. Modes follow the harness flag. The raw document is unchanged."
    ]
