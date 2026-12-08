"""Thresholds of #34 that split the text pixels of a slot from its background, on hand-made channels."""
import numpy as np

from module.level_ocr_test.thresholds import (
    ClampedOtsuThreshold, FixedThreshold, OtsuThreshold, RelativeThreshold, stable_interval)


def two_level(dark, bright):
    """A 4x6 channel, the right half text of brightness bright on a background of brightness dark."""
    channel = np.full((4, 6), dark, dtype=np.uint8)
    channel[:, 3:] = bright
    return channel


def text_of(threshold, channel):
    return channel > threshold.of(channel)


def test_fixed_threshold_ignores_the_slot():
    assert FixedThreshold(165).of(two_level(40, 200)) == 165
    assert FixedThreshold(165).of(two_level(180, 250)) == 165


def test_otsu_threshold_splits_text_from_dark_mid_and_bright_backgrounds():
    for dark, bright in ((40, 200), (120, 170), (180, 250)):
        channel = two_level(dark, bright)

        assert text_of(OtsuThreshold(0), channel).tolist() == (channel == bright).tolist()


def test_otsu_offset_moves_the_threshold():
    channel = two_level(40, 200)

    assert OtsuThreshold(25).of(channel) == OtsuThreshold(0).of(channel) + 25


def test_relative_threshold_is_a_ratio_of_the_brightest_pixel():
    assert RelativeThreshold(0.5).of(two_level(40, 200)) == 100
    assert RelativeThreshold(0.8).of(two_level(40, 250)) == 200


def test_clamped_otsu_stays_between_its_bounds():
    # Otsu of a two-level channel lands at its darker level
    assert OtsuThreshold(0).of(two_level(40, 200)) == 40

    assert ClampedOtsuThreshold(150, 165).of(two_level(40, 200)) == 150
    assert ClampedOtsuThreshold(150, 165).of(two_level(158, 250)) == 158
    assert ClampedOtsuThreshold(150, 165).of(two_level(200, 250)) == 165


def test_at_gives_the_same_kind_with_another_value():
    threshold = ClampedOtsuThreshold(150, 165).at(155)

    assert isinstance(threshold, ClampedOtsuThreshold)
    assert threshold.of(two_level(40, 200)) == 155
    assert threshold.of(two_level(200, 250)) == 165


def test_stable_interval_is_the_widest_run_at_the_best_count():
    # 398 at 150 alone, then 402 at 152 to 154, then 402 at 157 to 162
    counts = [(150, 398), (151, 400), (152, 402), (153, 402), (154, 402), (155, 401),
              (156, 400), (157, 402), (158, 402), (159, 402), (160, 402), (161, 402), (162, 402), (163, 390)]

    interval = stable_interval(counts)

    assert (interval.low, interval.high, interval.right) == (157, 162, 402)
    # The lower of the two middle values of an even run
    assert interval.middle == 159
    assert interval.runs == 2


def test_stable_interval_of_one_value():
    interval = stable_interval([(0.6, 395), (0.65, 396), (0.7, 391)])

    assert (interval.low, interval.high, interval.middle, interval.right, interval.runs) == (0.65, 0.65, 0.65, 396, 1)
