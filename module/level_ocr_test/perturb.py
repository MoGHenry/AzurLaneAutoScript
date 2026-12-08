"""
Perturbations of #36: each slot crop changed the way the screen can change, to see where the readings stop being right.

    brighten():         every pixel brighter or darker, like a ship low in health turning dark or another background.
    shift():            the crop 1 px off, like a grid coordinate 1 px off.
    swap_background():  the text of each occupied sidebar slot on the empty slot of another screenshot.

All work on the saved crops: the runs saved crops only, no whole screenshot to crop again.
"""
import random

import numpy as np

from module.level_ocr_test.dataset import Cell, split_of
from module.level_ocr_test.detection import darkest_channel


def brighten(image, delta):
    """
    Args:
        image (np.ndarray): RGB crop of one slot, uint8.
        delta (int): Added to every channel of every pixel, negative to darken.

    Returns:
        np.ndarray: uint8, clipped to 0 and 255.
    """
    return np.clip(image.astype(np.int16) + delta, 0, 255).astype(np.uint8)


def shift(image, dx, dy):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        dx (int): Columns to move the content right, negative to move it left.
            Moving it right is what a grid 1 px left of the text would crop.
        dy (int): Rows to move the content down, negative to move it up.

    Returns:
        np.ndarray: Same shape. The row or column moved in repeats the edge it moved from,
            since a run saved the crop only, not what was around it.
    """
    height, width = image.shape[:2]
    rows = np.clip(np.arange(height) - dy, 0, height - 1)
    columns = np.clip(np.arange(width) - dx, 0, width - 1)
    return image[rows][:, columns]


def with_image(cell, image):
    """
    Args:
        cell (Cell):
        image (np.ndarray): RGB crop to put in its place.

    Returns:
        Cell: A copy of the cell with another crop.
    """
    return Cell(cell.source, cell.group, cell.slot, image, cell.expected, kind=cell.kind)


# Seed of swap_background(), fixed so that every run picks the same backgrounds
SEED = 36
# How much of a pixel is text, on darkest_channel(): none at TEXT_LOW, all from TEXT_HIGH up.
# On the occupied slots of #28, the background is 85 at the median, 154 at the 99th percentile: every pixel
# but the text pixels of text_mask() at GLYPH_WHITE, dilated by a 5x5 square, and the top and bottom rows counted in.
# 'LV.' is near white, but the digits are pale blue or lavender, 180 to 200 on many slots:
# a ramp from 150 to 230 left them half see-through, and the whole reading then read 314 of the 402 slots
# of #28 as 0, with backgrounds from those slots only; 19 at 140 to 180.
# A bright portrait behind the text still comes through, as its own pixels are above TEXT_LOW.
TEXT_LOW = 140
TEXT_HIGH = 180


def swap_background(cells, seed=SEED):
    """
    Put the text of each occupied sidebar slot on an empty sidebar slot of another screenshot
    of the same part of the data split, picked at random with the seed, as if the map behind the sidebar were another.
    The same split, so that a tuning slot never carries pixels of a held-out one.

    Args:
        cells (list[Cell]): Every slot of the run.
        seed (int): Of the random picks, SEED but in tests.

    Returns:
        list[Cell]: One per cell, in its order. Empty slots, dock cards, and slots with no empty slot
            of another screenshot of the same size and split to use, are the same crops as given.
    """
    rng = random.Random(seed)
    backgrounds = [cell for cell in cells if cell.kind == 'sidebar' and cell.expected == 0]
    swapped = []
    for cell in cells:
        if cell.kind != 'sidebar' or cell.expected == 0:
            swapped.append(cell)
            continue
        choices = [background for background in backgrounds
                   if background.group != cell.group and background.image.shape == cell.image.shape
                   and split_of(background) == split_of(cell)]
        if not choices:
            swapped.append(cell)
            continue
        background = rng.choice(choices).image.astype(np.float32)
        alpha = (darkest_channel(cell.image).astype(np.float32) - TEXT_LOW) / (TEXT_HIGH - TEXT_LOW)
        alpha = np.clip(alpha, 0, 1)[:, :, None]
        image = alpha * cell.image.astype(np.float32) + (1 - alpha) * background
        swapped.append(with_image(cell, np.round(image).astype(np.uint8)))
    return swapped


def onset(counts, unperturbed):
    """
    Args:
        counts (list[tuple[int, int]]): Magnitude of one perturbation in one direction, from small to large,
            and the errors of one kind a reading makes at it.
        unperturbed (int): The errors of that kind the reading makes on the slots as they are.

    Returns:
        int | None: The smallest magnitude with more errors than unperturbed, None if none has.
    """
    for magnitude, count in counts:
        if count > unperturbed:
            return magnitude
    return None


def merge_runs(rows):
    """
    Args:
        rows (list[tuple[int, str]]): Values of a sweep in order, and what the slots give at each.

    Returns:
        list[tuple[int, int, str]]: Each run of neighbouring values with the same output, as (low, high, output).
    """
    runs = []
    for value, output in rows:
        if runs and runs[-1][2] == output:
            runs[-1] = (runs[-1][0], value, output)
        else:
            runs.append((value, value, output))
    return runs


class Perturbation:
    def __init__(self, kind, magnitude, name):
        """
        Args:
            kind (str): One of KINDS.
            magnitude (int): Delta of BRIGHTNESS, pixels of a shift, 0 for BACKGROUND.
            name (str): Name in the report, like '+30' or 'x-1'.
        """
        self.kind = kind
        self.magnitude = magnitude
        self.name = name

    def apply(self, cells):
        """
        Args:
            cells (list[Cell]): Every slot of the run, as loaded.

        Returns:
            list[Cell]: The perturbed copies, in the order of cells.
        """
        if self.kind == BRIGHTNESS:
            return [with_image(cell, brighten(cell.image, self.magnitude)) for cell in cells]
        elif self.kind == SHIFT_X:
            return [with_image(cell, shift(cell.image, self.magnitude, 0)) for cell in cells]
        elif self.kind == SHIFT_Y:
            return [with_image(cell, shift(cell.image, 0, self.magnitude)) for cell in cells]
        elif self.kind == BACKGROUND:
            return swap_background(cells)
        else:
            raise ValueError('Unknown perturbation: %s' % self.kind)

    def __repr__(self):
        return 'Perturbation(%s %s)' % (self.kind, self.name)


BRIGHTNESS = 'brightness'
SHIFT_X = 'shift x'
SHIFT_Y = 'shift y'
BACKGROUND = 'background'
KINDS = (BRIGHTNESS, SHIFT_X, SHIFT_Y, BACKGROUND)
# Deltas of brightness, each run over every slot with every reading, about 5.5 minutes each on 2842 slots.
# #34 measured the empty slots read as '1' as 103 at most on darkest_channel(), 62 below GLYPH_WHITE.
BRIGHTNESS_DELTAS = (15, 30, 45, 60, 75, 90)


def perturbations():
    """
    Returns:
        list[Perturbation]: Brightness darker then brighter, each from small to large, the shifts, the background.
    """
    found = []
    for delta in BRIGHTNESS_DELTAS:
        found.append(Perturbation(BRIGHTNESS, -delta, '-%d' % delta))
    for delta in BRIGHTNESS_DELTAS:
        found.append(Perturbation(BRIGHTNESS, delta, '+%d' % delta))
    for kind, axis in ((SHIFT_X, 'x'), (SHIFT_Y, 'y')):
        for pixels in (-1, 1):
            found.append(Perturbation(kind, pixels, '%s%+d' % (axis, pixels)))
    found.append(Perturbation(BACKGROUND, 0, 'swapped'))
    return found
