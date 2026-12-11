"""Digit templates of #40 for the JP dock cards the schemes of #39 leave at 0, and their lowest score of #41.

The cards are gitignored, see module/level_ocr_test/dataset.py: the labelled dock runs of #29 and #31
in log/level_ocr_test/.
"""
from collections import OrderedDict

import pytest

from module.level_ocr_test.dataset import (
    find_cell, load_cells, load_dock, load_held_out, narrow_dock, screenshot_of)
from module.level_ocr_test.detection import (
    TEMPLATE_MIN_SCORE, TemplateReading, build_dock_templates, read_dock_template, run_scheme, template_level)
from module.level_ocr_test.evaluate import groups_of
from module.level_ocr_test.perturb import brighten


@pytest.fixture(scope='module')
def dock():
    dock = load_dock()
    if not dock:
        pytest.skip('Dock cards are not in log/level_ocr_test/')
    return dock


@pytest.fixture(scope='module')
def templates(dock):
    return build_dock_templates(dock)


# Lv.76 on page 3 slot 0 of the #31 dock, as the run cropped it, 62 px
CARD_76 = ('20261208_225710 page 3 #1', 0)


def test_read_dock_template_reads_a_card_with_its_screenshot_left_out(dock, templates):
    card = find_cell(dock, *CARD_76)

    reading = read_dock_template(card.image, templates.without(screenshot_of(card)))

    assert reading.text == '76'


def test_read_dock_template_misreads_no_card_as_it_is_at_either_width(dock, templates):
    # Templates of the pixels above GLYPH_WHITE alone read a Lv.105 of the #31 dock as '195' on 8 of these crops
    reads = [(card, read_dock_template(card.image, templates.without(screenshot_of(card))).text)
             for card in dock + narrow_dock(dock)]

    # Not read: the '5' of one Lv.125 of the #29 dock is one run with the corner of the gold frame
    assert [(card.expected, card.slot) for card, text in reads if text is None] == [(125, 2)] * 10
    assert [(card, text) for card, text in reads if text is not None and text != str(card.expected)] == []


@pytest.mark.parametrize('text, count, level', [
    ('76', 2, 76),
    # A run more or less than the digits the scheme counts: the template did not split the card as the scheme did
    ('76', 3, 0),
    ('76', 1, 0),
    ('76', None, 0),
])
def test_rescue_takes_the_template_level_only_with_as_many_digits_as_counted(text, count, level):
    assert template_level(0, TemplateReading(text, []), count) == level


@pytest.mark.parametrize('text', [None, '', '06', '176', '000'])
def test_rescue_leaves_a_0_the_template_reads_no_level_for(text):
    assert template_level(0, TemplateReading(text, []), 2) == 0


def test_rescue_keeps_a_level_of_the_scheme_the_template_reads_otherwise():
    assert template_level(6, TemplateReading('76', []), 2) == 6


@pytest.mark.parametrize('value, text, level', [
    # Both passes of a Lv.76 read '6' while the template reads '76'
    (6, '76', 0),
    (76, '76', 76),
    # No level from the template, nothing to check against
    (6, None, 6),
    (6, '', 6),
    (6, '06', 6),
])
def test_check_gives_0_for_a_level_the_template_reads_otherwise(value, text, level):
    assert template_level(value, TemplateReading(text, []), 2, check=True) == level


def test_check_still_takes_the_template_level_for_a_0():
    assert template_level(0, TemplateReading('76', []), 2, check=True) == 76


# Lv.120 on page 2 slot 13 of the #29 dock at 62 px: both passes read the corner of its gold frame as a 4th digit
FRAME_CORNER_120 = ('20261207_153749 page 2 #1', 13)


@pytest.mark.parametrize('scheme, level', [
    ('no_dash_refined_veto', 0),
    ('no_dash_refined_veto_template', 120),
    ('no_dash_refined_veto_template_check', 120),
])
def test_template_schemes_read_a_card_the_scheme_they_change_leaves_at_0(dock, templates, scheme, level):
    card = find_cell(dock, *FRAME_CORNER_120)

    record = run_scheme(scheme, [card.image], templates=templates.without(screenshot_of(card)))[0]

    assert (record.first, record.second, record.value) == ('1201', '1201', level)


@pytest.mark.parametrize('scheme', ['no_dash_refined_veto_template', 'no_dash_refined_veto_template_check'])
def test_template_schemes_need_templates(dock, scheme):
    with pytest.raises(ValueError):
        run_scheme(scheme, [find_cell(dock, *FRAME_CORNER_120).image])


# The dark Lv.104 on page 5 slot 6 of the #29 dock: 15 darker the second pass reads its dim '4' as '1'
DARK_104 = ('20261207_153749 61px page 5 #1', 6)


@pytest.mark.parametrize('scheme, level', [
    ('no_dash_refined_veto', 101),
    ('no_dash_refined_veto_template', 101),
    ('no_dash_refined_veto_template_check', 0),
])
def test_check_gives_0_for_the_dark_104_read_as_101_when_15_darker(dock, templates, scheme, level):
    card = find_cell(narrow_dock(dock), *DARK_104)
    image = brighten(card.image, -15)

    record = run_scheme(scheme, [image], templates=templates.without(screenshot_of(card)))[0]

    assert (record.first, record.second, record.value) == ('10-I', '101', level)
    assert read_dock_template(image, templates.without(screenshot_of(card))).text == '104'


# Lv.125 on page 1 slot 2 of the #29 dock at 62 px: its '5' and the corner of the gold frame are one run, 15 columns
JOINED_125 = ('20261207_153749 page 1 #1', 2)


@pytest.mark.parametrize('scheme', ['no_dash_refined_veto_template', 'no_dash_refined_veto_template_check'])
def test_template_schemes_keep_the_level_of_a_card_the_template_does_not_read(dock, templates, scheme):
    card = find_cell(dock, *JOINED_125)
    chosen = templates.without(screenshot_of(card))

    base = run_scheme('no_dash_refined_veto', [card.image])[0]
    record = run_scheme(scheme, [card.image], templates=chosen)[0]

    assert read_dock_template(card.image, chosen).text is None
    assert base.value == 125
    assert (record.first, record.passed, record.second, record.value) == (
        base.first, base.passed, base.second, base.value)


@pytest.mark.parametrize('scheme', [
    'no_dash_refined_veto_template', 'no_dash_refined_veto_template_check',
    'no_dash_refined_veto_template_min', 'no_dash_refined_veto_template_check_min'])
def test_template_schemes_read_every_sidebar_slot_as_the_scheme_they_change(templates, scheme):
    cells = load_cells() + load_held_out()
    if not cells:
        pytest.skip('JP sidebar slots are not in collection/ or log/level_ocr_test/')

    different = []
    for group in groups_of(cells).values():
        images = [cell.image for cell in group]
        base = run_scheme('no_dash_refined_veto', images)
        changed = run_scheme(scheme, images, templates=templates.without(None))
        for cell, before, after in zip(group, base, changed):
            if (before.first, before.passed, before.second, before.value, before.fallback) != (
                    after.first, after.passed, after.second, after.value, after.fallback):
                different.append((cell, before, after))
            assert after.template is None

    assert different == []


def scored(text, *best):
    """
    Args:
        text (str): Digits the templates read.
        *best (float): The best score of each digit.

    Returns:
        TemplateReading: With scores as match_dock_glyph() gives them, the digit read first.
    """
    return TemplateReading(text, [OrderedDict([(digit, score), ('x', 0.1)]) for digit, score in zip(text, best)])


def test_min_score_is_the_lowest_of_the_best_scores_of_the_digits():
    assert scored('104', 0.9, 0.56, 0.8).min_score == 0.56


def test_the_lowest_score_is_0_65():
    assert TEMPLATE_MIN_SCORE == 0.65


def test_rescue_leaves_a_0_the_template_reads_with_a_digit_under_the_lowest_score():
    # Lv.76 of the #31 dock 30 darker: '4' 0.48 and '1' 0.76
    assert template_level(0, scored('41', 0.48, 0.76), 2, min_score=0.65) == 0


def test_check_keeps_a_level_the_template_reads_otherwise_with_a_digit_under_the_lowest_score():
    assert template_level(6, scored('76', 0.9, 0.64), 2, check=True, min_score=0.65) == 6


def test_a_digit_at_the_lowest_score_is_read():
    assert template_level(0, scored('76', 0.65, 0.9), 2, min_score=0.65) == 76
    assert template_level(6, scored('76', 0.65, 0.9), 2, check=True, min_score=0.65) == 0


@pytest.mark.parametrize('value, text, count, check', [
    (0, '76', 2, False),
    (0, '76', 3, False),
    (6, '76', 2, False),
    (0, '76', 2, True),
    (6, '76', 2, True),
    (76, '76', 2, True),
    (6, '06', 2, True),
])
def test_template_level_with_every_digit_over_the_lowest_score_is_as_without_one(value, text, count, check):
    reading = scored(text, 0.74, 0.9)

    assert template_level(value, reading, count, check, min_score=0.65) == template_level(
        value, reading, count, check)


@pytest.mark.parametrize('scheme', [
    'no_dash_refined_veto_template_min', 'no_dash_refined_veto_template_check_min'])
def test_min_score_schemes_read_a_card_the_templates_read_over_the_lowest_score(dock, templates, scheme):
    card = find_cell(dock, *FRAME_CORNER_120)

    record = run_scheme(scheme, [card.image], templates=templates.without(screenshot_of(card)))[0]

    assert record.template.min_score >= TEMPLATE_MIN_SCORE
    assert (record.first, record.second, record.value) == ('1201', '1201', 120)


def test_min_score_check_still_gives_0_for_the_dark_104_read_as_101_when_15_darker(dock, templates):
    card = find_cell(narrow_dock(dock), *DARK_104)

    record = run_scheme('no_dash_refined_veto_template_check_min', [brighten(card.image, -15)],
                        templates=templates.without(screenshot_of(card)))[0]

    assert record.template.text == '104'
    assert record.template.min_score >= TEMPLATE_MIN_SCORE
    assert (record.first, record.second, record.value) == ('10-I', '101', 0)


# Two Lv.76 on page 3 of the #31 dock at 61 px. 30 darker both passes read '6', and the templates read
# the '7', cut to pieces at 165, as '4' 0.48 or '8' 0.51, and the '6' as '1' 0.76
DARKER_76_AS_41 = ('20261208_225710 61px page 3 #2', 0)
DARKER_76_AS_81 = ('20261208_225710 61px page 3 #2', 1)


@pytest.mark.parametrize('card, scheme, level', [
    (DARKER_76_AS_41, 'no_dash_refined_veto', 0),
    (DARKER_76_AS_41, 'no_dash_refined_veto_template', 41),
    (DARKER_76_AS_41, 'no_dash_refined_veto_template_check', 41),
    (DARKER_76_AS_41, 'no_dash_refined_veto_template_min', 0),
    (DARKER_76_AS_41, 'no_dash_refined_veto_template_check_min', 0),
    (DARKER_76_AS_81, 'no_dash_refined_veto', 0),
    (DARKER_76_AS_81, 'no_dash_refined_veto_template', 81),
    (DARKER_76_AS_81, 'no_dash_refined_veto_template_check', 81),
    (DARKER_76_AS_81, 'no_dash_refined_veto_template_min', 0),
    (DARKER_76_AS_81, 'no_dash_refined_veto_template_check_min', 0),
])
def test_min_score_schemes_give_0_for_a_76_the_templates_misread_when_30_darker(
        dock, templates, card, scheme, level):
    card = find_cell(narrow_dock(dock), *card)
    assert card.expected == 76

    record = run_scheme(scheme, [brighten(card.image, -30)], templates=templates.without(screenshot_of(card)))[0]

    assert (record.first, record.second, record.value) == ('6', '6', level)
