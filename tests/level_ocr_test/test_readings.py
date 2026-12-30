"""Reading comparison of the level OCR test tool, fed with JP fleet sidebar screenshots.

The screenshots are gitignored: collection/combat/level/captures/*.png, with the
correct levels of each in levels.json beside them, checked by eye.
"""
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from module.base.utils import load_image
from module.level_ocr_test.live import WIDE_LV_GRID
from module.level_ocr_test.readings import READINGS, compare_readings

CAPTURES = 'collection/combat/level/captures'


def jp_lv_grid():
    # The copies of older readings need the grid of upstream master, Level._lv_grid() is narrower
    return WIDE_LV_GRID


def load_captures():
    path = os.path.join(CAPTURES, 'levels.json')
    if not os.path.exists(path):
        pytest.skip('JP sidebar screenshots are not in %s' % CAPTURES)
    with open(path, encoding='utf-8') as f:
        levels = json.load(f)
    return [(name, load_image(os.path.join(CAPTURES, name)), expected) for name, expected in sorted(levels.items())]


@pytest.fixture(scope='module')
def jp_records():
    grid = jp_lv_grid()
    records = []
    for name, image, expected in load_captures():
        records += compare_readings(image, grid, expected, server_name='jp')
    return records


def count_correct(records, reading):
    return sum(record.correct for record in records if record.reading == reading)


def test_one_record_per_slot_and_reading():
    name, image, expected = load_captures()[0]
    records = compare_readings(image, jp_lv_grid(), expected, server_name='jp')

    assert [(r.slot, r.reading) for r in records] == [(slot, reading) for slot in range(6) for reading in READINGS]
    for record in records:
        assert isinstance(record.raw, str)
        assert isinstance(record.value, int)
        assert record.expected == expected[record.slot]
        assert record.cost > 0


def test_right_and_wrong_follow_expected_levels():
    name, image, expected = load_captures()[0]
    wrong = [level + 1 for level in expected]
    records = compare_readings(image, jp_lv_grid(), wrong, server_name='jp')

    whole = [r for r in records if r.reading == 'whole']
    assert not any(r.correct for r in whole)
    right = compare_readings(image, jp_lv_grid(), expected, server_name='jp')
    assert all(r.correct for r in right if r.reading == 'whole')


def test_whole_reading_reads_all_jp_slots(jp_records):
    # Fork analysis of the JP LevelOcr PR: 150/150 on these 25 screenshots
    assert count_correct(jp_records, 'whole') == 150


def test_master_reading_reads_47_jp_slots(jp_records):
    # Upstream master finds 'L', which lace frames and dark portraits break on JP.
    # The earlier analysis kept no total for it: 47 is what this tool measured when written.
    assert count_correct(jp_records, 'master') == 47


def test_two_pass_reads_all_jp_slots(jp_records):
    # The 17 slots of one married ship read '123' without '-' take the second pass
    assert count_correct(jp_records, 'two_pass') == 150
    second = [r for r in jp_records if r.reading == 'two_pass' and ' > ' in r.raw]
    assert len(second) == 17


def test_reading_that_raises_is_recorded_as_error():
    # A 62 px dock card crop with a bright column at x=40: on JP, master takes it as the 'L',
    # crops from x=63, past the right edge, to an empty image, and cv2.copyMakeBorder raises.
    image = np.zeros((22, 62, 3), dtype=np.uint8)
    image[:, 40] = 255
    grid = SimpleNamespace(buttons=[SimpleNamespace(area=(0, 0, 62, 22))])

    records = compare_readings(image, grid, [None], server_name='jp')

    master = [record for record in records if record.reading == 'master'][0]
    assert master.raw.startswith('error:')
    assert master.value == 0
    assert [record.reading for record in records] == list(READINGS)
