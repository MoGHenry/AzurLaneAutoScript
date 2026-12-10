"""Digit templates of #40 for the JP dock cards the schemes of #39 leave at 0.

The cards are gitignored, see module/level_ocr_test/dataset.py: the labelled dock runs of #29 and #31
in log/level_ocr_test/.
"""
import pytest

from module.level_ocr_test.dataset import (
    find_cell, load_cells, load_dock, load_held_out, narrow_dock, screenshot_of)
from module.level_ocr_test.detection import (
    TemplateReading, build_dock_templates, read_dock_template, run_scheme, template_level)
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


@pytest.mark.parametrize('scheme', ['no_dash_refined_veto_template', 'no_dash_refined_veto_template_check'])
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
