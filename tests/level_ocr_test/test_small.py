"""The small data set of #71: whole screenshots, the 25, those with a hard slot and a tenth of each source."""
from collections import OrderedDict

from module.level_ocr_test.dataset import Cell
from module.level_ocr_test.detection import SchemeRecord
from module.level_ocr_test.small import COMPARED, choose, source_of, wrong_slots


def screenshot(source, group, slots=6, kind='sidebar'):
    return [Cell(source, group, slot, None, 100, kind=kind) for slot in range(slots)]


def sidebar(source, count):
    cells = []
    for number in range(count):
        cells += screenshot(source, '%s run 12-4 fleet 1 #%d' % (source, number))
    return cells


def test_a_dock_card_has_the_source_of_its_run_at_any_crop_width():
    assert source_of(Cell('#29 dock', 'g', 0, None, 100, kind='dock')) == '#29 dock'
    assert source_of(Cell('#29 dock 61px', 'g', 0, None, 100, kind='dock 61px')) == '#29 dock'
    assert source_of(Cell('#29', 'g', 0, None, 100)) == '#29'


def test_choose_draws_a_tenth_of_the_screenshots_of_each_source_and_at_least_one():
    cells = sidebar('#29', 100) + sidebar('#24', 5)
    drawn = choose(cells, [])
    assert sum(name.startswith('#29') for name in drawn) == 10
    assert sum(name.startswith('#24') for name in drawn) == 1


def test_choose_draws_whole_screenshots_the_same_every_time():
    cells = sidebar('#29', 100)
    assert choose(cells, []) == choose(cells, [])
    assert choose(cells, []) != choose(cells, [], seed=1)


def test_choose_leaves_out_the_screenshots_kept_anyway():
    cells = sidebar('#29', 20)
    kept = ['#29 run 12-4 fleet 1 #%d' % number for number in range(18)]
    drawn = choose(cells, kept)
    assert len(drawn) == 1
    assert drawn[0] in ('#29 run 12-4 fleet 1 #18', '#29 run 12-4 fleet 1 #19')


def test_choose_draws_a_dock_screenshot_once_for_both_crop_widths():
    cells = []
    for number in range(10):
        cells += screenshot('#29 dock', '20261207_153749 page 1 #%d' % number, 14, 'dock')
        cells += screenshot('#29 dock 61px', '20261207_153749 61px page 1 #%d' % number, 14, 'dock 61px')
    assert len(choose(cells, [])) == 1


def test_wrong_slots_are_the_slots_a_reading_compared_gives_another_level():
    right, empty_read, zero = Cell('#24', 'a', 0, None, 100), Cell('#24', 'b', 2, None, 0), Cell('#24', 'c', 1, None, 76)
    results = OrderedDict([
        ('whole', [(right, SchemeRecord('100', True, None, 100)), (empty_read, SchemeRecord('1', True, None, 1))]),
        ('no_dash_refined_veto', [(right, SchemeRecord('100', True, None, 100)), (zero, SchemeRecord('', True, None, 0))]),
    ])
    assert wrong_slots(results, names=('whole', 'no_dash_refined_veto')) == [('b', 2), ('c', 1)]


def test_a_dock_card_wrong_at_61px_is_the_slot_of_its_screenshot():
    card = Cell('#29 dock 61px', '20261207_153749 61px page 2 #1', 0, None, 120, kind='dock 61px')
    results = OrderedDict([('whole', [(card, SchemeRecord('1201', True, None, 0))])])
    assert wrong_slots(results, names=('whole',)) == [('20261207_153749 page 2 #1', 0)]


def test_master_and_the_schemes_of_28_are_not_compared():
    assert 'whole' in COMPARED and 'no_dash_refined_veto' in COMPARED
    assert 'digit_count_crop_text_fallback@otsu' in COMPARED
    for name in ('master', 'single_pass', 'baseline', 'pixel_empty', 'pixel_empty@otsu', 'digit_count', 'cross_check',
                 'template'):
        assert name not in COMPARED
