"""Perturbations of #36 on slot crops, fed with small made-up crops whose pixels are counted by hand."""
import numpy as np

from module.level_ocr_test import dataset
from module.level_ocr_test.dataset import Cell
from module.level_ocr_test.perturb import brighten, merge_runs, onset, shift, swap_background


def test_brighten_adds_to_every_channel_and_clips_to_0_and_255():
    image = np.array([[[0, 100, 250]]], dtype=np.uint8)

    assert brighten(image, 10).tolist() == [[[10, 110, 255]]]
    assert brighten(image, -10).tolist() == [[[0, 90, 240]]]
    assert brighten(image, 10).dtype == np.uint8
    # The crop it was given is left as it is
    assert image.tolist() == [[[0, 100, 250]]]


def test_shift_moves_the_crop_and_repeats_the_edge_it_moved_from():
    # 2 rows, 3 columns, one channel value per pixel
    image = np.array([[1, 2, 3], [4, 5, 6]], dtype=np.uint8)[:, :, None].repeat(3, axis=2)

    def first_channel(shifted):
        return shifted[:, :, 0].tolist()

    # dx 1: what was at x now shows at x + 1, as if the grid were 1 px left of where it is
    assert first_channel(shift(image, 1, 0)) == [[1, 1, 2], [4, 4, 5]]
    assert first_channel(shift(image, -1, 0)) == [[2, 3, 3], [5, 6, 6]]
    assert first_channel(shift(image, 0, 1)) == [[1, 2, 3], [1, 2, 3]]
    assert first_channel(shift(image, 0, -1)) == [[4, 5, 6], [4, 5, 6]]
    assert shift(image, 1, 0).shape == image.shape


def made_up_slot(group, expected, value, kind='sidebar', text=False):
    """
    A 19x68 crop of one colour, with its left half pure white text if text.
    """
    image = np.full((19, 68, 3), value, dtype=np.uint8)
    if text:
        image[:, :34] = 255
    return Cell('#24', group, 0, image, expected, kind=kind)


def test_swap_background_puts_the_text_on_an_empty_slot_of_another_screenshot():
    ship = made_up_slot('run 12-4 fleet 1 #1', 120, 0, text=True)
    # An empty slot of the same screenshot is never its background
    same = made_up_slot('run 12-4 fleet 1 #1', 0, 50)
    other = made_up_slot('run 13-4 fleet 1 #1', 0, 100)

    for seed in range(5):
        swapped = swap_background([ship, same, other], seed=seed)

        # The white text stays, the black background becomes the other empty slot
        assert swapped[0].image[:, :34].tolist() == ship.image[:, :34].tolist()
        assert (swapped[0].image[:, 34:] == 100).all()
        assert (swapped[0].group, swapped[0].expected) == (ship.group, 120)
        # The crop it was given is left as it is
        assert (ship.image[:, 34:] == 0).all()


def test_swap_background_leaves_empty_slots_and_dock_cards_as_they_are():
    empty = made_up_slot('run 12-4 fleet 1 #1', 0, 50)
    other = made_up_slot('run 13-4 fleet 1 #1', 0, 100)
    card = made_up_slot('run page 1 #1', 120, 0, kind='dock', text=True)

    swapped = swap_background([empty, other, card])

    assert [cell.image.tolist() for cell in swapped] == [cell.image.tolist() for cell in (empty, other, card)]


def test_swap_background_with_the_same_seed_picks_the_same_backgrounds():
    ships = [made_up_slot('run %d-4 fleet 1 #1' % stage, 100, 0, text=True) for stage in range(1, 6)]
    empties = [made_up_slot('run %d-4 fleet 2 #1' % stage, 0, stage * 20) for stage in range(1, 6)]

    def backgrounds(seed):
        return [int(cell.image[0, -1, 0]) for cell in swap_background(ships + empties, seed=seed)[:5]]

    assert backgrounds(1) == backgrounds(1)
    assert len(set(backgrounds(1) + backgrounds(2) + backgrounds(3))) > 1


def test_onset_is_the_smallest_magnitude_with_more_errors_than_unperturbed():
    # Wrong levels at brightness +15, +30, +45, +60, with 3 unperturbed
    assert onset([(15, 3), (30, 3), (45, 5), (60, 4)], 3) == 45
    # Fewer than unperturbed is no onset
    assert onset([(15, 2), (30, 3)], 3) is None
    assert onset([(-15, 0), (-30, 1)], 0) == -30


def test_merge_runs_joins_neighbouring_values_with_the_same_outputs():
    rows = [(60, '0 x11'), (61, '0 x11'), (62, '0 x11'), (63, '0 x10, None x1'), (64, '0 x10, None x1'), (65, '0 x11')]

    assert merge_runs(rows) == [(60, 62, '0 x11'), (63, 64, '0 x10, None x1'), (65, 65, '0 x11')]
    assert merge_runs([]) == []


def test_swap_background_takes_the_background_of_a_tuning_slot_from_the_tuning_set_only(monkeypatch):
    # The split of #71 goes by the screenshots of the small data set: the first two here
    monkeypatch.setattr(dataset, '_small', {'run 12-4 fleet 1 #1', 'run 13-4 fleet 1 #1'})
    ship = made_up_slot('run 12-4 fleet 1 #1', 120, 0, text=True)
    tuning = made_up_slot('run 13-4 fleet 1 #1', 0, 100)
    held_out = Cell('#29', 'run 14-4 fleet 1 #1', 0, np.full((19, 68, 3), 170, dtype=np.uint8), 0)

    for seed in range(10):
        swapped = swap_background([ship, tuning, held_out], seed=seed)

        assert (swapped[0].image[:, 34:] == 100).all()
