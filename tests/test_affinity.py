import psutil

from wbbench.affinity import AffinityError, current_affinity, pinned


def test_pin_round_trip_restores_the_original_mask():
    original = current_affinity()
    assert len(original) >= 1
    target = [original[0]]
    with pinned(target) as info:
        assert current_affinity() == target
        assert info["verified"] is True
        assert info["pinned"] is True
    assert current_affinity() == original
    assert info["restore_ok"] is True
    assert info["restored_to"] == original


def test_unpinned_does_not_change_the_mask():
    original = current_affinity()
    with pinned(None) as info:
        assert current_affinity() == original
        assert info["changed"] is False
        assert info["pinned"] is False
    assert current_affinity() == original


def test_impossible_cpu_does_not_leave_the_mask_changed():
    original = current_affinity()
    try:
        with pinned([9999]):
            raise AssertionError("pin should have failed")
    except AffinityError:
        pass
    assert current_affinity() == original
    assert psutil.Process().cpu_affinity() == original or sorted(psutil.Process().cpu_affinity()) == original
