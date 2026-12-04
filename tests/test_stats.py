"""Known-answer checks for medians and percentile bootstrap intervals."""

import numpy as np

from wbbench.stats import (
    N_RESAMPLES,
    bootstrap_median_ci,
    bootstrap_ratio_ci,
    outlier_flags,
    sample_median,
    summarize_pair,
)


def test_constant_samples_have_a_zero_width_interval():
    ci = bootstrap_median_ci([2.0, 2.0, 2.0, 2.0], seed=1)
    assert ci["median"] == 2.0
    assert ci["lo"] == 2.0 and ci["hi"] == 2.0
    assert ci["width"] == 0.0
    assert ci["n_resamples"] == N_RESAMPLES
    ratio = bootstrap_ratio_ci([2.0, 2.0, 2.0], [2.0, 2.0, 2.0], seed=1)
    assert ratio["estimate"] == 1.0
    assert ratio["excludes_one"] is False
    assert ratio["width"] == 0.0


def test_separated_samples_exclude_one():
    ratio = bootstrap_ratio_ci([1.0] * 20, [2.0] * 20, seed=3)
    assert ratio["estimate"] == 2.0
    assert ratio["lo"] == 2.0 and ratio["hi"] == 2.0
    assert ratio["excludes_one"] is True


def test_outlier_is_flagged_and_kept_in_the_median():
    sample = [1.0, 2.0, 3.0, 4.0, 5.0, 1000.0]
    flags = outlier_flags(sample)
    assert flags == [False, False, False, False, False, True]
    assert sample_median(sample) == float(np.median(sample))
    summary = summarize_pair(sample, [1.0, 1.0, 1.0, 1.0, 1.0, 1.0], seed=1)
    assert summary["A"]["median"] == float(np.median(sample))
    assert summary["A"]["outlier_count"] == 1
    assert summary["A"]["outliers_removed"] is False
    assert summary["ratio"]["outliers_removed"] is False
    # Dropping the outlier would move this median from 3.5 to 3.
    assert summary["A"]["median"] == 3.5


def test_lognormal_ratio_interval_covers_the_truth():
    n = 80
    sigma = 0.15
    true_ratio = 1.5
    cover = 0
    for trial in range(100):
        rng = np.random.default_rng(10_000 + trial)
        a = rng.lognormal(mean=0.0, sigma=sigma, size=n)
        b = rng.lognormal(mean=np.log(true_ratio), sigma=sigma, size=n)
        result = bootstrap_ratio_ci(a, b, seed=trial)
        if result["lo"] <= true_ratio <= result["hi"]:
            cover += 1
    assert cover >= 90, cover


def test_ratio_of_one_is_not_often_called_significant():
    n = 80
    sigma = 0.15
    significant = 0
    for trial in range(100):
        rng = np.random.default_rng(20_000 + trial)
        a = rng.lognormal(mean=0.0, sigma=sigma, size=n)
        b = rng.lognormal(mean=0.0, sigma=sigma, size=n)
        result = bootstrap_ratio_ci(a, b, seed=50_000 + trial)
        # excludes_one is the significance call. With equal medians it should
        # happen about 5% of the time, and not much more than 10%.
        if result["excludes_one"]:
            significant += 1
    assert significant <= 15, significant
