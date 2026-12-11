"""Counting in the evaluation report of #32, fed with slots whose readings are made up and counted by hand."""
import json
from collections import OrderedDict

import cv2
import numpy as np

from module.level_ocr_test.dataset import Cell, load_dock_run, narrow_dock
from module.level_ocr_test.detection import CHANGED_SCHEMES, NO_DASH, SchemeRecord, TemplateReading
from module.level_ocr_test.evaluate import (
    CHECKED, RIGHT, WRONG_LEVEL, ZERO, Timing, bound_counts, error_totals, more_wrong_levels, outcome,
    outcome_changes, tally, template_reads, winner_section,
)


def test_outcome_tells_a_wrong_level_from_a_zero():
    assert outcome(125, 125) == RIGHT
    assert outcome(0, 0) == RIGHT
    # Alas checks the level for an upgrade with a wrong level, and skips the check with 0
    assert outcome(125, 25) == WRONG_LEVEL
    assert outcome(125, 0) == ZERO
    # An empty slot read as a level is a wrong level too
    assert outcome(0, 1) == WRONG_LEVEL


def made_up_rows():
    """
    Returns:
        list[tuple[Cell, int]]: 8 slots and the level a reading gives each.
    """
    def cell(source, kind, expected):
        return Cell(source, 'made up', 0, None, expected, kind=kind)

    return [
        (cell('#24', 'sidebar', 0), 0),  # empty, right
        (cell('#24', 'sidebar', 0), 1),  # empty, wrong level
        (cell('#24', 'sidebar', 7), 7),  # 1 digit, right
        (cell('#24', 'sidebar', 70), 0),  # 2 digits, zero
        (cell('#29', 'sidebar', 125), 25),  # 3 digits, wrong level
        (cell('#29 dock', 'dock', 120), 120),  # 3 digits, right
        (cell('#29 dock', 'dock', 120), 0),  # 3 digits, zero
        (cell('#29 dock', 'dock', 104), 10),  # 3 digits, wrong level
    ]


def test_tally_by_kind_counts_each_outcome():
    counts = tally(made_up_rows(), 'kind')

    assert list(counts) == ['sidebar', 'dock']
    assert counts['sidebar'] == {RIGHT: 2, WRONG_LEVEL: 2, ZERO: 1, 'total': 5}
    assert counts['dock'] == {RIGHT: 1, WRONG_LEVEL: 1, ZERO: 1, 'total': 3}


def test_tally_by_source_keeps_the_order_sources_come_in():
    counts = tally(made_up_rows(), 'source')

    assert list(counts) == ['#24', '#29', '#29 dock']
    assert counts['#29'] == {RIGHT: 0, WRONG_LEVEL: 1, ZERO: 0, 'total': 1}


def test_tally_by_digits_orders_empty_then_1_to_3_digits():
    counts = tally(made_up_rows()[::-1], 'digits')

    assert list(counts) == ['empty', '1 digit', '2 digits', '3 digits']
    assert counts['empty'] == {RIGHT: 1, WRONG_LEVEL: 1, ZERO: 0, 'total': 2}
    assert counts['1 digit'] == {RIGHT: 1, WRONG_LEVEL: 0, ZERO: 0, 'total': 1}
    assert counts['2 digits'] == {RIGHT: 0, WRONG_LEVEL: 0, ZERO: 1, 'total': 1}
    assert counts['3 digits'] == {RIGHT: 1, WRONG_LEVEL: 2, ZERO: 1, 'total': 4}


def test_tally_by_digits_leaves_out_digit_counts_with_no_slot():
    rows = [row for row in made_up_rows() if row[0].kind == 'dock']

    assert list(tally(rows, 'digits')) == ['3 digits']


def write_dock_run(folder):
    """
    A dock run of 2 pages with 4 slot crops, the whole screenshot, and labels of page 1 only.
    """
    folder.mkdir()
    labels = {'page 1': [125] * 7 + [120] * 6 + [104]}
    (folder / 'labels.json').write_text(json.dumps(labels), encoding='utf-8')
    image = np.zeros((22, 62, 3), dtype=np.uint8)
    for name in ['page_1_1.png', 'page_1_1_slot0.png', 'page_1_1_slot13.png', 'page_1_2_slot7.png',
                 'page_2_1_slot0.png']:
        cv2.imwrite(str(folder / name), image)


def test_load_dock_run_gives_each_crop_the_label_of_its_page_and_slot(tmp_path):
    write_dock_run(tmp_path / '20261207_153749')

    cells = load_dock_run('20261207_153749', folder=str(tmp_path))

    assert [(cell.group, cell.slot, cell.expected) for cell in cells] == [
        ('20261207_153749 page 1 #1', 0, 125),
        ('20261207_153749 page 1 #1', 13, 104),
        ('20261207_153749 page 1 #2', 7, 120),
    ]
    assert all(cell.kind == 'dock' for cell in cells)
    assert all(cell.source == '#29 dock' for cell in cells)
    assert cells[0].image.shape == (22, 62, 3)


def test_load_dock_run_without_labels_gives_no_slot(tmp_path):
    (tmp_path / '20261207_150552').mkdir()

    assert load_dock_run('20261207_150552', folder=str(tmp_path)) == []


def test_narrow_dock_cuts_each_card_to_its_left_61_columns_as_a_source_of_its_own():
    image = np.zeros((22, 62, 3), dtype=np.uint8)
    # The gold frame corner, on the last column only
    image[:, 61] = 255
    cell = Cell('#29 dock', '20261207_153749 page 1 #1', 13, image, 125, kind='dock')

    narrowed = narrow_dock([cell])

    assert len(narrowed) == 1
    assert narrowed[0].image.shape == (22, 61, 3)
    assert not narrowed[0].image.any()
    assert (narrowed[0].source, narrowed[0].kind, narrowed[0].slot, narrowed[0].expected) == (
        '#29 dock 61px', 'dock 61px', 13, 125)
    # A group of its own, so it is never read in one model call with the 62 px cards
    assert narrowed[0].group == '20261207_153749 61px page 1 #1'
    # The 62 px card is left as it is
    assert cell.image.shape == (22, 62, 3) and cell.source == '#29 dock'


def test_error_totals_sums_wrong_levels_and_zeros_over_the_perturbations_named():
    perturbed = {
        '-15': {'chosen': (65, 15), 'changed': (10, 90)},
        '+15': {'chosen': (1, 16), 'changed': (1, 16)},
        '-90': {'chosen': (0, 3031), 'changed': (0, 3031)},
    }

    totals = error_totals(perturbed, ('-15', '+15', 'x-1'))

    assert totals == {'chosen': (66, 31), 'changed': (11, 106)}


def test_winner_section_leaves_out_the_changed_schemes_of_39():
    # Every reading right on the one slot, and each changed scheme faster than the chosen one
    cell = Cell('#24', 'made up', 0, None, 120, kind='sidebar')
    results = {name: [(cell, SchemeRecord('120', True, None, 120))] for name in CHECKED}
    mean = {name: 30.0 for name in CHECKED}
    mean['whole'] = 30.0
    mean[NO_DASH] = 20.0
    for name in CHANGED_SCHEMES:
        mean[name] = 10.0
    timings = {'sidebar': Timing(1, 1, mean, {})}

    text = '\n'.join(winner_section(results, timings))

    assert text.endswith('ties to the faster: `%s`.' % NO_DASH)
    for name in CHANGED_SCHEMES:
        assert name not in text


def test_more_wrong_levels_are_the_slots_a_scheme_gets_a_wrong_level_on_and_the_chosen_one_does_not():
    cells = [Cell('#31 dock', 'made up', slot, None, 76, kind='dock') for slot in range(4)]

    def rows(values):
        return [(cell, SchemeRecord('6', False, '6', value)) for cell, value in zip(cells, values)]

    # Slot 0: both wrong. Slot 1: a wrong level where the chosen one gives 0. Slot 2: where it is right.
    # Slot 3: 0 where the chosen one is wrong, which is not a wrong level.
    more = more_wrong_levels(rows([6, 0, 76, 6]), rows([6, 41, 81, 0]))

    assert [(cell.slot, chosen.value, record.value) for cell, chosen, record in more] == [(1, 0, 41), (2, 76, 81)]


def template_rows(cards):
    """
    Args:
        cards (list[tuple[int, str | None, tuple[float]]]): The level of a card, the digits the templates read
            on it, and the best score of each.

    Returns:
        list[tuple[Cell, SchemeRecord]]: With no reading of the model, the templates alone.
    """
    rows = []
    for slot, (expected, text, best) in enumerate(cards):
        scores = [OrderedDict([(digit, score)]) for digit, score in zip(text or '', best)]
        cell = Cell('#31 dock', 'made up', slot, None, expected, kind='dock')
        rows.append((cell, SchemeRecord('', False, '', 0, template=TemplateReading(text, scores))))
    return rows


def test_template_reads_are_the_lowest_scores_of_the_right_and_of_the_wrong_template_levels():
    rows = template_rows([
        (76, '76', (0.9, 0.8)),
        (76, '41', (0.48, 0.76)),
        (104, '104', (0.95, 0.74, 0.9)),
        # No level from the templates: neither right nor wrong
        (76, None, ()),
        (76, '06', (0.7, 0.9)),
        # An empty slot read as a level is a wrong one
        (0, '1', (0.6,)),
    ])
    # A sidebar slot: the templates are not matched on it
    rows.append((Cell('#29', 'made up', 0, None, 76), SchemeRecord('76', True, None, 76)))

    assert template_reads(rows) == ([0.8, 0.74], [0.48, 0.6])


def test_bound_counts_keep_the_scores_at_the_bound_and_over():
    assert bound_counts([0.8, 0.74, 0.65], [0.48, 0.65, 0.7], 0.65) == (3, 2)
    assert bound_counts([0.8, 0.74, 0.65], [0.48, 0.65, 0.7], 0.75) == (1, 0)


def test_outcome_changes_count_the_slots_right_and_wrong_before_and_not_after_and_the_reverse():
    cells = [Cell('#31 dock', 'made up', slot, None, 76, kind='dock') for slot in range(6)]

    def rows(values):
        return [(cell, SchemeRecord('6', False, '6', value)) for cell, value in zip(cells, values)]

    # Slot 0: right to 0. Slot 1: 0 to right. Slot 2: a wrong level to 0. Slot 3: 0 to a wrong level.
    # Slot 4: one wrong level to another, and slot 5 right both times: no change.
    changes = outcome_changes(rows([76, 0, 41, 0, 41, 76]), rows([0, 76, 0, 81, 81, 76]))

    assert [[cell.slot for cell, _, _ in changes[key]] for key in changes] == [[0], [1], [2], [3]]
