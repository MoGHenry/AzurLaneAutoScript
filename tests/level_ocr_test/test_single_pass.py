"""The single pass of #71, on the slots the earlier readings got wrong, each read with its whole screenshot.

The slots are gitignored, see module/level_ocr_test/dataset.py. Their correct levels were checked by eye.
"""
from collections import OrderedDict

import cv2
import numpy as np
import pytest

from module.level_ocr_test.dataset import Cell, find_cell, load_cells, load_dock_run, narrow_dock
from module.level_ocr_test.detection import read_single_pass
from module.level_ocr_test.evaluate import frame_corner_cards, single_pass_interval
from module.level_ocr_test.readings import COLOR_MASKED, SINGLE_PASS_THRESHOLD, SinglePassLevelOcr

# Lv.125 that the whole reading read as '-25' in #23
DROPPED_DIGIT = ('20261206_183700 12-4 fleet 2 #2', 4)
# The empty slot that the whole reading read as '1' in #24
EMPTY_READ_AS_1 = ('20261206_191139 12-4 fleet 1 #1', 2)
# The dark Lv.104 of the #29 dock, cut to 61 px
DARK_104 = ('20261207_153749 61px page 5 #1', 6)


@pytest.fixture(scope='module')
def cells():
    cells = load_cells()
    if not cells:
        pytest.skip('JP sidebar slots are not in collection/ or log/level_ocr_test/')
    return cells


@pytest.fixture(scope='module')
def dock():
    dock = load_dock_run('20261207_153749')
    if not dock:
        pytest.skip('#29 dock cards are not in log/level_ocr_test/')
    return narrow_dock(dock)


def read_in_group(cells, group, slot):
    """
    Returns:
        tuple[str, int]: Model output and level of the slot, read with the slots of its screenshot in one call.
    """
    screenshot = [cell for cell in cells if cell.group == group]
    index = screenshot.index(find_cell(cells, group, slot))
    return read_single_pass([cell.image for cell in screenshot])[index]


def test_reads_the_dropped_digit_slot_right(cells):
    assert read_in_group(cells, *DROPPED_DIGIT)[1] == 125


def test_leaves_the_empty_slot_read_as_1_at_0(cells):
    assert read_in_group(cells, *EMPTY_READ_AS_1)[1] == 0


def test_reads_the_dark_104_right(dock):
    assert read_in_group(dock, *DARK_104)[1] == 104


def test_reads_the_frame_corner_cards_right_at_61_px(dock):
    cards = frame_corner_cards(dock)

    assert len(cards) == 15
    assert [read_in_group(dock, card.group, card.slot)[1] for card in cards] == [card.expected for card in cards]


def test_reads_the_25_screenshots_under_the_low_hp_mask(cells):
    # The mask turns white to COLOR_MASKED. No masked slot is in the data, so it is put on the slots with a ship.
    group = [cell for cell in cells if cell.group == 'd3_lv_1.png' and cell.expected > 0]
    scale = np.array(COLOR_MASKED) / 255
    masked = [(cell.image * scale).round().astype(np.uint8) for cell in group]

    assert all(image[:8, :, 0].max() <= COLOR_MASKED[0] for image in masked)
    assert [value for _, value in read_single_pass(masked)] == [cell.expected for cell in group]


def test_pre_process_is_the_stock_one_with_a_white_border():
    image = np.zeros((19, 68, 3), dtype=np.uint8)
    image[:, 10] = 255
    image[:, 20] = (200, 180, 255)

    result = SinglePassLevelOcr(threshold=150).pre_process(image)

    assert result.shape == (23, 72) and result.dtype == np.uint8
    assert (result[2:-2, 12] == 0).all()
    # The channel farthest from white, 75 of 150
    assert (result[2:-2, 22] == cv2.convertScaleAbs(np.array([[75]], np.uint8), alpha=255 / 150)[0, 0]).all()
    assert (result[:, 14] == 255).all()
    assert (result[:2] == 255).all() and (result[:, -2:] == 255).all()


@pytest.mark.parametrize('raw, level', [
    ('', 0),
    ('-125', 125),
    ('I4-I2S', 125),
    ('120', 120),
    ('1201', 0),
    ('-', 0),
])
def test_after_process_keeps_what_is_after_the_last_dash_up_to_125(raw, level):
    assert SinglePassLevelOcr().after_process(raw) == level


def test_lang_is_the_model_asked_for():
    # Ocr turns 'azur_lane' into 'azur_lane_jp' when the server is JP
    assert SinglePassLevelOcr(lang='azur_lane').lang == 'azur_lane'
    assert SinglePassLevelOcr().lang == 'azur_lane_jp'


def test_interval_leaves_out_the_dock_at_62_px():
    def row(kind, value):
        return Cell('made up', 'made up', 0, None, 125, kind=kind), str(value), value

    rows_at = OrderedDict([
        (160, [row('sidebar', 25), row('dock 61px', 125), row('dock', 125)]),
        (192, [row('sidebar', 125), row('dock 61px', 125), row('dock', 0)]),
        (224, [row('sidebar', 125), row('dock 61px', 125), row('dock', 0)]),
    ])

    interval = single_pass_interval(rows_at)

    assert (interval.low, interval.high, interval.right) == (192, 224, 2)
