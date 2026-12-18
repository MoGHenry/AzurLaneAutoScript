"""The data split of #71: research tunes on the small data set alone, the rest is held out for the final check."""
import json

from module.level_ocr_test.dataset import Cell, HELD_OUT, TUNING, load_small, split_of

SMALL = {'d3_lv_1.png', '20261206_191139 12-4 fleet 1 #1', '20261207_153749 page 5 #1'}


def cell_of(group, source='#29', kind='sidebar'):
    return Cell(source, group, 0, None, 100, kind=kind)


def test_a_screenshot_of_the_small_data_set_is_the_tuning_set():
    assert split_of(cell_of('d3_lv_1.png', source='captures'), small=SMALL) == TUNING
    assert split_of(cell_of('20261206_191139 12-4 fleet 1 #1', source='#24'), small=SMALL) == TUNING


def test_any_other_screenshot_is_held_out_whatever_its_source():
    assert split_of(cell_of('d4_lv_1.png', source='captures'), small=SMALL) == HELD_OUT
    assert split_of(cell_of('20261206_191139 12-4 fleet 1 #2', source='#24'), small=SMALL) == HELD_OUT
    assert split_of(cell_of('20261210_120000 page 1 #1', source='20261210_120000', kind='dock'),
                    small=SMALL) == HELD_OUT


def test_a_dock_card_is_on_the_side_of_its_screenshot_at_any_crop_width():
    assert split_of(cell_of('20261207_153749 page 5 #1', '#29 dock', 'dock'), small=SMALL) == TUNING
    assert split_of(cell_of('20261207_153749 61px page 5 #1', '#29 dock 61px', 'dock 61px'), small=SMALL) == TUNING
    assert split_of(cell_of('20261207_153749 61px page 5 #2', '#29 dock 61px', 'dock 61px'), small=SMALL) == HELD_OUT


def test_load_small_gives_the_screenshots(tmp_path):
    path = tmp_path / 'small.json'
    path.write_text(json.dumps({'fraction': 0.1, 'seed': 71, 'kept': 1, 'screenshots': ['a', 'b']}))
    assert load_small(str(path)) == {'a', 'b'}


def test_load_small_with_no_file_gives_no_screenshot(tmp_path):
    assert load_small(str(tmp_path / 'small.json')) == set()
