import pytest

from module.level_ocr_test.settings import SettingError, parse_fleets, parse_levels, parse_pages, parse_stages


def test_parse_levels_reads_six_levels():
    assert parse_levels('120 1 75 100 125 9') == [120, 1, 75, 100, 125, 9]


def test_parse_levels_reads_empty_slots_as_0():
    assert parse_levels('  80 0  0 0 0 0 ') == [80, 0, 0, 0, 0, 0]


@pytest.mark.parametrize('text', [
    None,
    '',
    '120 1 75 100 125',
    '120 1 75 100 125 9 9',
], ids=['none', 'empty', 'five_levels', 'seven_levels'])
def test_parse_levels_rejects_wrong_count(text):
    with pytest.raises(SettingError):
        parse_levels(text)


def test_parse_levels_rejects_level_over_125():
    with pytest.raises(SettingError):
        parse_levels('120 1 75 100 126 9')


@pytest.mark.parametrize('text', [
    '120 1 75 100 12a 9',
    '120 1 75 100 -1 9',
    '120,1,75,100,125,9',
], ids=['letter', 'negative', 'commas'])
def test_parse_levels_rejects_non_level(text):
    with pytest.raises(SettingError):
        parse_levels(text)


def test_parse_stages_reads_one_stage():
    assert parse_stages(' 12-4 ', False) == (['12-4'], [])


def test_parse_stages_keeps_order_of_several_stages():
    assert parse_stages('13-4>12-4 > 1-4', False) == (['13-4', '12-4', '1-4'], [])


@pytest.mark.parametrize('text, stages, invalid', [
    ('12-4 > 12-3 > 13-4', ['12-4', '13-4'], ['12-3']),
    ('0-4 > 1-4 > 16-4', ['1-4'], ['0-4', '16-4']),
    ('01-4 > a-4 > 2-4', ['2-4'], ['01-4', 'a-4']),
], ids=['not_stage_4', 'outside_1_to_15', 'typo'])
def test_parse_stages_skips_invalid_items(text, stages, invalid):
    assert parse_stages(text, False) == (stages, invalid)


@pytest.mark.parametrize('text', [None, '', '3-4 > 1-3'], ids=['none', 'empty', 'stages_filled'])
def test_parse_stages_all_reads_1_4_to_15_4(text):
    stages = ['1-4', '2-4', '3-4', '4-4', '5-4', '6-4', '7-4', '8-4',
              '9-4', '10-4', '11-4', '12-4', '13-4', '14-4', '15-4']
    assert parse_stages(text, True) == (stages, [])


@pytest.mark.parametrize('text', [None, '', ' > ', '1-3 > 16-4'], ids=['none', 'empty', 'only_separator', 'all_invalid'])
def test_parse_stages_rejects_no_valid_stage(text):
    with pytest.raises(SettingError):
        parse_stages(text, False)


def test_parse_stages_ignores_empty_items():
    assert parse_stages('> 12-4 >> 13-4 >', False) == (['12-4', '13-4'], [])


def test_parse_stages_reads_full_width_separator():
    assert parse_stages('12-4 ＞ 13-4', False) == (['12-4', '13-4'], [])


@pytest.mark.parametrize('fleet2, level2', [
    (2, None),
    (2, ''),
    (0, '  '),
], ids=['none', 'empty', 'spaces_and_no_fleet_2'])
def test_parse_fleets_reads_fleet_1_alone_if_fleet_2_levels_empty(fleet2, level2):
    assert parse_fleets(1, '120 1 75 0 0 0', fleet2, level2) == {1: [120, 1, 75, 0, 0, 0]}


def test_parse_fleets_reads_both_fleets():
    assert parse_fleets(1, '120 1 75 0 0 0', 3, ' 9 100 0 0 0 0 ') == {
        1: [120, 1, 75, 0, 0, 0],
        2: [9, 100, 0, 0, 0, 0],
    }


@pytest.mark.parametrize('fleet1, level1, fleet2, level2', [
    (1, '120 1 75 0 0', 2, ''),
    (1, '120 1 75 0 0 0', 2, '9 100 0 0 0'),
    (1, '120 1 75 0 0 0', 0, '9 100 0 0 0 0'),
    (3, '120 1 75 0 0 0', 3, '9 100 0 0 0 0'),
], ids=['fleet_1_levels_wrong', 'fleet_2_levels_wrong', 'fleet_2_number_0', 'same_fleet_number'])
def test_parse_fleets_rejects_wrong_fleets(fleet1, level1, fleet2, level2):
    with pytest.raises(SettingError):
        parse_fleets(fleet1, level1, fleet2, level2)


@pytest.mark.parametrize('pages', [1, 5, 100])
def test_parse_pages_keeps_page_count(pages):
    assert parse_pages(pages) == pages


@pytest.mark.parametrize('pages', [0, -1, 101, None], ids=['zero', 'negative', 'over_100', 'none'])
def test_parse_pages_rejects_count_out_of_range(pages):
    with pytest.raises(SettingError):
        parse_pages(pages)
