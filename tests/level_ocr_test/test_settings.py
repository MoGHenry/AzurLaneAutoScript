import pytest

from module.level_ocr_test.settings import SettingError, parse_levels, parse_stage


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


@pytest.mark.parametrize('text, stage', [
    ('1-4', '1-4'),
    (' 12-4 ', '12-4'),
    ('15-4', '15-4'),
], ids=['1-4', 'spaces', '15-4'])
def test_parse_stage_reads_main_stage_4(text, stage):
    assert parse_stage(text) == stage


@pytest.mark.parametrize('text', [
    None,
    '',
    '1-3',
    '0-4',
    '16-4',
    '01-4',
    'a-4',
    '1-4 > 2-4',
], ids=['none', 'empty', 'not_stage_4', 'chapter_0', 'chapter_16', 'leading_zero', 'letter', 'several_stages'])
def test_parse_stage_rejects_other_stages(text):
    with pytest.raises(SettingError):
        parse_stage(text)
