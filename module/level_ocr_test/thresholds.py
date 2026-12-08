"""
Thresholds of #34: how a detection part of detection.py splits the text pixels of a slot from its background.

    FixedThreshold:       one value for every slot, GLYPH_WHITE 165 and OCCUPIED_LUMA 160 before #34.
    OtsuThreshold:        Otsu's threshold of the slot, with cv2.threshold, plus an offset.
    RelativeThreshold:    a ratio of the brightest pixel of the slot.
    ClampedOtsuThreshold: Otsu's threshold of the slot, kept between a low and a high value.

Each has one value to tune, swept over VALUES by evaluate.py on the data of #28 only.
"""
import copy

import cv2
import numpy as np


class Threshold:
    # Name in the report
    name = ''
    # Values of the sweep, from low to high
    VALUES = ()

    def __init__(self, value):
        """
        Args:
            value (int | float): The value to tune.
        """
        self.value = value

    def of(self, channel):
        """
        Args:
            channel (np.ndarray): uint8, one channel of one slot.

        Returns:
            float: Brightness a text pixel of the slot has above.
        """
        raise NotImplementedError

    def at(self, value):
        """
        Returns:
            Threshold: The same kind of threshold with another value to tune.
        """
        threshold = copy.copy(self)
        threshold.value = value
        return threshold

    def __repr__(self):
        return '%s %s' % (self.name, self.value)


class FixedThreshold(Threshold):
    name = 'fixed'
    VALUES = tuple(range(60, 255))

    def of(self, channel):
        return self.value


def otsu(channel):
    """
    Returns:
        float: Otsu's threshold of the channel, text pixels above it.
    """
    threshold, _ = cv2.threshold(np.ascontiguousarray(channel), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return threshold


class OtsuThreshold(Threshold):
    name = 'otsu'
    # Offset added to Otsu's threshold
    VALUES = tuple(range(-80, 81))

    def of(self, channel):
        return otsu(channel) + self.value


class RelativeThreshold(Threshold):
    name = 'relative'
    # Ratio of the brightest pixel
    VALUES = tuple(round(ratio / 100, 2) for ratio in range(30, 100))

    def of(self, channel):
        # The brightest pixel, as #34 asks, against recognition.md's averages:
        # on about 2000 of the 2492 slots it is 250 to 255, so this is close to a fixed threshold there
        return self.value * float(channel.max())


class ClampedOtsuThreshold(Threshold):
    name = 'otsu_clamped'

    def __init__(self, value, high):
        """
        Args:
            value (int): Low bound, the value to tune.
            high (int): High bound, the fixed threshold of the part.
        """
        super().__init__(value)
        self.high = high
        # Low bounds up to the high one, where the threshold is the fixed one
        self.VALUES = tuple(range(60, high + 1))

    def of(self, channel):
        threshold = otsu(channel)
        if threshold < self.value:
            return self.value
        elif threshold > self.high:
            return self.high
        else:
            return threshold

    def __repr__(self):
        return '%s [%s, %s]' % (self.name, self.value, self.high)


class Interval:
    def __init__(self, low, high, middle, right, runs):
        """
        Args:
            low: Lowest value of the interval.
            high: Highest value of the interval.
            middle: Middle value, the lower one of an even interval: the value tuned.
            right (int): Slots right at every value of the interval, the most of the sweep.
            runs (int): Separate runs of values that get that many right, the interval the widest.
        """
        self.low = low
        self.high = high
        self.middle = middle
        self.right = right
        self.runs = runs

    def __repr__(self):
        return 'Interval(%s to %s, middle %s, %d right, %d runs)' % (
            self.low, self.high, self.middle, self.right, self.runs)


def stable_interval(counts):
    """
    Args:
        counts (list[tuple]): Value of a threshold and the slots right at it, values from low to high.

    Returns:
        Interval: The widest run of values that get the most slots right, ties to the lower run.
    """
    best = max(right for _, right in counts)
    runs = []
    start = None
    for index, (_, right) in enumerate(counts):
        if right == best:
            if start is None:
                start = index
        else:
            if start is not None:
                runs.append((start, index - 1))
                start = None
    if start is not None:
        runs.append((start, len(counts) - 1))
    first, last = runs[0]
    for start, end in runs[1:]:
        if end - start > last - first:
            first, last = start, end
    return Interval(counts[first][0], counts[last][0], counts[(first + last) // 2][0], best, len(runs))
