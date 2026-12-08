"""The data split of #36: thresholds and coordinates are tuned on the data of #28 alone, the rest is held out."""
from module.level_ocr_test.dataset import Cell, HELD_OUT, TUNING, split_of


def cell_of(source, kind='sidebar'):
    return Cell(source, 'made up', 0, None, 100, kind=kind)


def test_the_25_screenshots_and_the_runs_of_23_and_24_are_the_tuning_set():
    for source in ('captures', '#23', '#24'):
        assert split_of(cell_of(source)) == TUNING


def test_the_29_runs_and_the_dock_are_held_out():
    assert split_of(cell_of('#29')) == HELD_OUT
    assert split_of(cell_of('#29 dock', kind='dock')) == HELD_OUT
    assert split_of(cell_of('#29 dock 61px', kind='dock 61px')) == HELD_OUT


def test_a_run_not_listed_yet_like_the_dock_runs_of_31_is_held_out():
    # load_run() names the source of a run not in DATA_RUNS after the run itself
    assert split_of(cell_of('20261210_120000', kind='dock')) == HELD_OUT
    assert split_of(cell_of('#31 dock', kind='dock')) == HELD_OUT
