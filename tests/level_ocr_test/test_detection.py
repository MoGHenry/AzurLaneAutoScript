"""Detection candidates of #28 for the first pass of the two-pass level reading, fed with JP sidebar slots.

The slots are gitignored, see module/level_ocr_test/dataset.py: the 25 screenshots in collection/
and the crops of the #23 and #24 runs in log/level_ocr_test/. Their correct levels were checked by eye.
"""
import pytest

from module.level_ocr_test.dataset import find_cell, load_cells, load_dock_run, load_held_out, narrow_dock
from module.level_ocr_test.detection import (
    DETECTORS, FALLBACK_CONDITIONS, SchemeRecord, count_digits, count_refined_digits, ends_longer, fallback_level,
    get_reader, is_occupied, read_template, read_whole, run_scheme)
from module.level_ocr_test.evaluate import (
    BRIGHT_EMPTY_SLOTS, DARK_104_CARDS, EMPTY_READ_AS_1_SLOTS, digits_of, frame_corner_cards, named_slots)
from module.level_ocr_test.perturb import brighten, shift

# Lv.125 that the whole reading read as '-25' in #23
DROPPED_DIGIT = ('20261206_183700 12-4 fleet 2 #2', 4)
# The empty slot that the whole reading read as '1' in #24
EMPTY_READ_AS_1 = ('20261206_191139 12-4 fleet 1 #1', 2)


@pytest.fixture(scope='module')
def cells():
    cells = load_cells()
    if not cells:
        pytest.skip('JP sidebar slots are not in collection/ or log/level_ocr_test/')
    return cells


def test_is_occupied_tells_ships_from_empty_slots(cells):
    wrong = [cell for cell in cells if is_occupied(cell.image) != (cell.expected > 0)]

    assert wrong == []
    # The data has the empty slot of 12-4 that the whole reading reads as '1'
    assert any(cell.expected == 0 for cell in cells)


def test_count_digits_counts_the_digits_of_every_slot(cells):
    counts = [(cell, count_digits(cell.image)) for cell in cells]
    wrong = [(cell, count) for cell, count in counts if count != digits_of(cell.expected)]

    assert wrong == []


def test_count_digits_sees_the_digit_the_whole_reading_left_out(cells):
    assert count_digits(find_cell(cells, *DROPPED_DIGIT).image) == 3
    assert count_digits(find_cell(cells, *EMPTY_READ_AS_1).image) == 0


def template_misreads(cells):
    def text(level):
        return str(level) if level else ''

    reads = [(cell, read_template(cell.image)) for cell in cells]
    return [(cell, read) for cell, read in reads if read != text(cell.expected)]


def test_read_template_reads_the_screenshots_it_was_cut_from(cells):
    assert template_misreads([cell for cell in cells if cell.source == 'captures']) == []


def test_read_template_reads_119_as_110_on_crops_it_has_not_seen(cells):
    # The '9' template is cut from one ship's Lv.99 only, the single ship with a 9 in the 25 screenshots.
    # Measured when written: the 9 crops of one ship's Lv.119 in #23 are its only misreads in the runs of #23 and #24.
    # Cutting the templates again from more data, as #30 may, is meant to change this.
    misreads = template_misreads([cell for cell in cells if cell.source != 'captures'])

    assert [(cell.expected, text) for cell, text in misreads] == [(119, '110')] * 9


@pytest.mark.parametrize('scheme, dropped_digit_passes', [
    ('baseline', True),
    ('pixel_empty', True),
    ('digit_count', False),
    # The second pass finds the '.' of this slot and reads '25' too: the model leaves out the '1' both times
    ('cross_check', True),
    ('template', False),
])
def test_scheme_check_on_the_misreads_of_the_whole_reading(cells, scheme, dropped_digit_passes):
    dropped = find_cell(cells, *DROPPED_DIGIT)
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    records = run_scheme(scheme, [dropped.image, empty.image])

    assert records[0].first == '-25'
    assert records[0].passed is dropped_digit_passes
    # Every scheme keeps the check of TwoPassLevelOcr, which fails '1' with no '-' before it
    assert records[1].first == '1'
    assert records[1].passed is False
    assert records[1].value == 0


def test_second_pass_reads_the_dropped_digit_slot_as_25_again(cells):
    # So a scheme that catches the '-25' still gives 25: catching it is not enough to read it right
    dropped = find_cell(cells, *DROPPED_DIGIT)

    record = run_scheme('digit_count', [dropped.image])[0]

    assert (record.passed, record.second, record.value) == (False, '25', 25)


def test_digit_count_crop_reads_the_dropped_digit_slot_right(cells):
    # Read again from the first digit count_digits() found, the '1' of the '-25' is read too
    dropped = find_cell(cells, *DROPPED_DIGIT)
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    records = run_scheme('digit_count_crop', [dropped.image, empty.image])

    assert [(record.passed, record.value) for record in records] == [(False, 125), (False, 0)]


# Lv.104 on a dark background on page 5 of the #29 dock, all 5 screenshots: the whole reading reads '104'
# with no '-', which fails the check; at GLYPH_WHITE only the '4' is a glyph, and from it the second pass reads ''
DARK_104 = ('20261207_153749 page 5 #1', 6)


@pytest.fixture(scope='module')
def dock():
    # The #29 dock alone, which the counts below were measured on; the evaluation reports the other runs
    dock = load_dock_run('20261207_153749')
    if not dock:
        pytest.skip('#29 dock cards are not in log/level_ocr_test/')
    return dock


def test_digit_count_crop_fallback_leaves_the_dark_104_at_0(dock):
    # Its second pass finds a digit and its whole reading fails is_valid(), so neither condition holds
    record = run_scheme('digit_count_crop_fallback', [find_cell(dock, *DARK_104).image])[0]

    assert (record.first, record.passed, record.second, record.value, record.fallback) == (
        '104', False, '', 0, False)


def test_digit_count_crop_fallback_reads_the_sidebar_misreads_as_digit_count_crop(cells):
    dropped = find_cell(cells, *DROPPED_DIGIT)
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    records = run_scheme('digit_count_crop_fallback', [dropped.image, empty.image])

    assert (records[0].second, records[0].value) == ('125', 125)
    # The second pass finds no digit, yet '1' fails the check of TwoPassLevelOcr
    assert (records[1].first, records[1].second, records[1].value) == ('1', '?', 0)


def test_digit_count_crop_text_fallback_reads_the_dark_104_as_its_whole_reading(dock):
    # The second pass gives 0 on a card with a glyph, so the whole reading is taken, '-' or not
    record = run_scheme('digit_count_crop_text_fallback', [find_cell(dock, *DARK_104).image])[0]

    assert (record.first, record.second, record.value, record.fallback) == ('104', '', 104, True)


def test_digit_count_crop_text_fallback_leaves_the_empty_slot_read_as_1_at_0(cells):
    # count_digits() finds no text in it, so its whole reading '1' is not taken
    dropped = find_cell(cells, *DROPPED_DIGIT)
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    records = run_scheme('digit_count_crop_text_fallback', [dropped.image, empty.image])

    assert (records[0].second, records[0].value) == ('125', 125)
    assert (records[1].first, records[1].second, records[1].value, records[1].fallback) == ('1', '?', 0, False)


# Thresholds of #34, in DETECTORS, on the three kinds of slot of named_slots() the fixed thresholds get wrong
# or barely right: the dark Lv.104 above; the empty slot read as '1' in #24, the same slot in 3 runs, 11 screenshots;
# 14 empty slots of #29 with text but no '.' at GLYPH_WHITE. Their brightest pixel on darkest_channel() is
# 173 or 174 but on one at 169: only a GLYPH_WHITE of 174 or more gives all 14 a 0,
# above every value that counts the data of #28 right, 153 to 172.


@pytest.fixture(scope='module')
def named(cells, dock):
    held_out = load_held_out()
    if not held_out:
        pytest.skip('#29 sidebar runs are not in log/level_ocr_test/')
    return named_slots(cells + held_out + dock)


@pytest.mark.parametrize('detector, digits', [
    ('fixed', 1),
    ('otsu', 3),
    ('relative', 1),
    ('otsu_clamped', 3),
])
def test_count_digits_on_the_dark_104_by_detector(named, detector, digits):
    cards = named[DARK_104_CARDS]

    assert len(cards) == 5
    assert [count_digits(card.image, DETECTORS[detector].glyph) for card in cards] == [digits] * 5


@pytest.mark.parametrize('detector, digits', [
    ('fixed', 0),
    # Text but no '.': digit_count_crop_text_fallback would take the whole reading '1'
    ('otsu', None),
    ('relative', None),
    ('otsu_clamped', 0),
])
def test_count_digits_on_the_empty_slot_read_as_1_by_detector(named, detector, digits):
    slots = named[EMPTY_READ_AS_1_SLOTS]

    assert len(slots) == 11
    assert all(slot.expected == 0 for slot in slots)
    assert [count_digits(slot.image, DETECTORS[detector].glyph) for slot in slots] == [digits] * 11


@pytest.mark.parametrize('detector', list(DETECTORS))
def test_no_detector_finds_the_dot_on_the_bright_empty_slots(named, detector):
    slots = named[BRIGHT_EMPTY_SLOTS]

    assert len(slots) == 14
    assert [count_digits(slot.image, DETECTORS[detector].glyph) for slot in slots] == [None] * 14


@pytest.mark.parametrize('detector, occupied', [
    ('fixed', False),
    ('otsu', True),
    ('relative', True),
    ('otsu_clamped', True),
])
def test_is_occupied_on_the_bright_empty_slots_by_detector(named, detector, occupied):
    slots = named[BRIGHT_EMPTY_SLOTS]

    assert [is_occupied(slot.image, DETECTORS[detector].occupied) for slot in slots] == [occupied] * 14


def test_text_fallback_with_otsu_reads_the_empty_slot_read_as_1_as_lv_1(cells):
    # count_digits() at Otsu's threshold is None, not 0, so the whole reading '1' is taken: a wrong level
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    record = run_scheme('digit_count_crop_text_fallback', [empty.image], detector=DETECTORS['otsu'])[0]

    assert (record.first, record.second, record.value, record.fallback) == ('1', '?', 1, True)


def test_text_fallback_with_clamped_otsu_reads_the_dark_104_as_lv_10(dock):
    # At the clamped threshold the '1' and '0' are glyphs too, so the second pass is cropped left of the '1',
    # and the model leaves out the '4' from that crop. Measured when written: a wrong level,
    # where at GLYPH_WHITE the second pass reads '' and the scheme falls back to the whole reading, 104.
    record = run_scheme('digit_count_crop_text_fallback', [find_cell(dock, *DARK_104).image],
                        detector=DETECTORS['otsu_clamped'])[0]

    assert (record.first, record.second, record.value, record.fallback) == ('104', '10', 10, False)


# Dock crop of #35, 61 px instead of 62, to cut off the gold frame corner. The 15 cards the corner was read on:
# #29 dock page 1 slot 13, page 2 slot 13 and page 3 slot 11, on 5 screenshots each.


def read_values(images):
    reader = get_reader()
    return [reader.after_process(raw) for raw in read_whole(reader, images)]


def test_whole_reading_reads_the_frame_corner_as_a_4th_digit_at_62_px(dock):
    cards = frame_corner_cards(dock)
    reader = get_reader()

    raws = read_whole(reader, [card.image for card in cards])

    assert len(cards) == 15
    assert sorted(zip([card.expected for card in cards], raws)) == [(120, '1201')] * 10 + [(125, '-1251')] * 5
    # Over 125, so 0
    assert [reader.after_process(raw) for raw in raws] == [0] * 15


def test_whole_reading_reads_the_frame_corner_cards_right_at_61_px(dock):
    cards = frame_corner_cards(narrow_dock(dock))

    assert len(cards) == 15
    assert read_values([card.image for card in cards]) == [card.expected for card in cards]


def test_text_fallback_reads_the_frame_corner_cards_right_at_61_px(dock):
    cards = frame_corner_cards(narrow_dock(dock))

    records = run_scheme('digit_count_crop_text_fallback', [card.image for card in cards])

    assert [record.value for record in records] == [card.expected for card in cards]


def test_is_occupied_finds_a_ship_on_every_dock_card_at_61_px(dock):
    # At 62 px it takes 34 cards as empty, Lv.125 and Lv.104 cards
    assert sum(not is_occupied(card.image) for card in dock) == 34
    assert [card for card in narrow_dock(dock) if not is_occupied(card.image)] == []


def test_text_fallback_still_reads_the_dark_104_at_61_px(dock):
    # Measured when written: from 55 to 60 px its second pass reads the lone '4' as '1', a wrong level;
    # at 61 px it reads '' as at 62, and the scheme falls back to the whole reading
    card = find_cell(narrow_dock(dock), '20261207_153749 61px page 5 #1', 6)

    record = run_scheme('digit_count_crop_text_fallback', [card.image])[0]

    assert (record.first, record.second, record.value, record.fallback) == ('104', '', 104, True)


# No-dash variant of #38: the whole reading passes with no '-' when after_process gives a level
# with as many digits as count_digits() counts. Lv.120 on page 2 slot 0 of the #29 dock is read as '120'.
NO_DASH_120 = ('20261207_153749 61px page 2 #1', 0)


def test_no_dash_passes_a_dock_card_read_with_no_dash_in_one_pass(dock):
    card = find_cell(narrow_dock(dock), *NO_DASH_120)

    record = run_scheme('digit_count_crop_text_fallback_no_dash', [card.image])[0]

    assert (record.first, record.passed, record.second, record.value) == ('120', True, None, 120)


def test_no_dash_still_catches_the_dropped_digit_and_the_empty_slot_read_as_1(cells):
    # '-25' has 2 digits where count_digits() counts 3, so the check of digit_count stops it, as before.
    # '1' was stopped by TwoPassLevelOcr.is_valid() for having no '-'; now it is a level,
    # and the check of digit_count stops it instead: 1 digit where count_digits() counts 0.
    dropped = find_cell(cells, *DROPPED_DIGIT)
    empty = find_cell(cells, *EMPTY_READ_AS_1)

    records = run_scheme('digit_count_crop_text_fallback_no_dash', [dropped.image, empty.image])

    assert (records[0].first, records[0].passed, records[0].second, records[0].value) == ('-25', False, '125', 125)
    assert (records[1].first, records[1].passed, records[1].second, records[1].value, records[1].fallback) == (
        '1', False, '?', 0, False)


@pytest.mark.parametrize('group', ['20261207_153749 page 5 #1', '20261207_153749 61px page 5 #1'])
def test_no_dash_reads_the_dark_104_as_digit_count_crop_text_fallback(dock, group):
    # '104' has 3 digits where count_digits() counts 1, so it still fails the check and falls back after the second pass
    card = find_cell(dock + narrow_dock(dock), group, 6)

    record = run_scheme('digit_count_crop_text_fallback_no_dash', [card.image])[0]

    assert (record.first, record.passed, record.second, record.value, record.fallback) == (
        '104', False, '', 104, True)


# Fallback conditions of #30: the level a text fallback scheme gives a slot under each condition,
# worked out again from its record by fallback_level().


def test_fallback_level_on_the_dark_104_by_condition(dock):
    # count_digits() counts 1 glyph on it and is_occupied() finds no ship: only 'occupied' leaves it at 0
    card = find_cell(dock, *DARK_104)
    record = run_scheme('digit_count_crop_text_fallback', [card.image])[0]

    assert [fallback_level(record, card.image, condition) for condition in FALLBACK_CONDITIONS] == [104, 104, 0]


def test_fallback_level_on_an_empty_slot_with_text_but_no_dot_by_condition(named):
    # count_digits() gives None and is_occupied() finds no ship. These 14 slots are read as '';
    # the record is made up after 4 other empty slots of #29, which brightened by 60 are read as 'I',
    # 1 for after_process, with the same outputs of the two parts
    slot = named[BRIGHT_EMPTY_SLOTS][0]
    record = SchemeRecord('I', False, '?', 1, fallback=True)

    assert [fallback_level(record, slot.image, condition) for condition in FALLBACK_CONDITIONS] == [1, 0, 0]


def test_fallback_level_keeps_a_level_of_the_second_pass_and_of_the_check(cells, dock):
    dropped = find_cell(cells, *DROPPED_DIGIT)
    card = find_cell(narrow_dock(dock), *NO_DASH_120)
    second = run_scheme('digit_count_crop_text_fallback', [dropped.image])[0]
    passed = run_scheme('digit_count_crop_text_fallback_no_dash', [card.image])[0]

    assert (second.passed, passed.passed) == (False, True)
    assert [fallback_level(second, dropped.image, condition) for condition in FALLBACK_CONDITIONS] == [125] * 3
    assert [fallback_level(passed, card.image, condition) for condition in FALLBACK_CONDITIONS] == [120] * 3


# Changes of #39 to the no-dash scheme, for the slots it reads wrong the same way on every screenshot
# once perturbed: refined_digit_runs() and the schemes of CHANGED_SCHEMES.


def test_count_refined_digits_counts_every_card_of_the_29_dock(dock):
    cards = dock + narrow_dock(dock)
    wrong = [(card, count_refined_digits(card.image)) for card in cards
             if count_refined_digits(card.image) != digits_of(card.expected)]

    assert wrong == []
    # count_digits() counts the frame corner, the halves of a '0' and the bar of a '4' on some
    assert sum(count_digits(card.image) != digits_of(card.expected) for card in cards) == 125


def test_count_refined_digits_counts_the_sidebar_slots_as_count_digits(cells):
    different = [cell for cell in cells if count_refined_digits(cell.image) != count_digits(cell.image)]

    assert different == []


@pytest.fixture(scope='module')
def dock_31():
    dock = load_dock_run('20261208_225710')
    if not dock:
        pytest.skip('#31 dock cards are not in log/level_ocr_test/')
    return narrow_dock(dock)


# Lv.76 on page 3 slot 0 of the #31 dock: 15 darker both passes read it as '6', and count_digits() still counts 2
DARKER_76 = ('20261208_225710 61px page 3 #1', 0)
# The same level on page 4 slot 6: 1 px up, the frame line under the card joins its glyphs and no '.' is found
SHIFTED_76 = ('20261208_225710 61px page 4 #1', 6)
# Lv.1 on page 2 slot 10: 1 px up, digit_runs() takes a piece of the frame line under the card as the '.'
SHIFTED_1 = ('20261208_225710 61px page 2 #1', 10)
# Lv.125 on the #29 sidebar: 30 darker its '1' is below GLYPH_WHITE, so it is neither counted nor in the second crop
DARKER_125 = ('20261207_034331 1-4 fleet 1 #1', 4)


@pytest.mark.parametrize('group', ['20261207_153749 page 5 #1', '20261207_153749 61px page 5 #1'])
def test_refined_passes_the_dark_104_in_one_pass(dock, group):
    # The bar of its '4' is no longer taken as the '.', so 3 digits are counted where count_digits() counts 1
    card = find_cell(dock + narrow_dock(dock), group, 6)

    record = run_scheme('no_dash_refined', [card.image])[0]

    assert (record.first, record.passed, record.second, record.value) == ('104', True, None, 104)


def test_refined_reads_the_dark_104_as_101_when_15_darker(dock):
    # The count is right, 3, but the second pass reads the dim '4' as '1': no count catches that
    card = find_cell(narrow_dock(dock), '20261207_153749 61px page 5 #1', 6)
    image = brighten(card.image, -15)

    chosen = run_scheme('digit_count_crop_text_fallback_no_dash', [image])[0]
    refined = run_scheme('no_dash_refined_veto', [image])[0]

    assert (chosen.first, chosen.second, chosen.value, chosen.fallback) == ('10-I', '', 1, True)
    assert (refined.first, refined.second, refined.value) == ('10-I', '101', 101)


@pytest.mark.parametrize('scheme, level', [
    ('digit_count_crop_text_fallback_no_dash', 6),
    ('no_dash_refined', 6),
    ('no_dash_refined_veto', 0),
])
def test_veto_gives_0_for_a_second_pass_with_fewer_digits_than_counted(dock_31, scheme, level):
    image = brighten(find_cell(dock_31, *DARKER_76).image, -15)

    record = run_scheme(scheme, [image])[0]

    assert count_refined_digits(image) == 2
    assert (record.first, record.passed, record.second, record.value) == ('6', False, '6', level)


@pytest.mark.parametrize('scheme, level, fallback', [
    ('no_dash_refined_veto', 6, True),
    ('no_dash_refined_veto_digits', 0, False),
])
def test_digits_fallback_leaves_a_card_with_no_dot_found_at_0(dock_31, scheme, level, fallback):
    image = shift(find_cell(dock_31, *SHIFTED_76).image, 0, -1)

    record = run_scheme(scheme, [image])[0]

    assert count_refined_digits(image) is None
    assert (record.first, record.second, record.value, record.fallback) == ('6', '?', level, fallback)


def test_refined_counts_the_lv_1_shifted_up_onto_the_frame_line(dock_31):
    image = shift(find_cell(dock_31, *SHIFTED_1).image, 0, -1)

    chosen = run_scheme('digit_count_crop_text_fallback_no_dash', [image])[0]
    refined = run_scheme('no_dash_refined', [image])[0]

    assert (count_digits(image), count_refined_digits(image)) == (0, 1)
    assert (chosen.first, chosen.passed, chosen.value) == ('-2-1', False, 0)
    assert (refined.first, refined.passed, refined.value) == ('-2-1', True, 1)


@pytest.mark.parametrize('scheme, level, fallback', [
    ('digit_count_crop_text_fallback_no_dash', 25, False),
    ('no_dash_refined_veto', 25, False),
    ('no_dash_suffix', 125, True),
    ('no_dash_refined_suffix_veto', 125, True),
])
def test_suffix_takes_the_whole_reading_a_second_pass_is_the_end_of(scheme, level, fallback):
    held_out = load_held_out()
    if not held_out:
        pytest.skip('#29 sidebar slots are not in log/level_ocr_test/')
    image = brighten(find_cell(held_out, *DARKER_125).image, -30)

    record = run_scheme(scheme, [image])[0]

    assert (record.first, record.passed, record.second) == ('125', False, '25')
    assert (record.value, record.fallback) == (level, fallback)


@pytest.mark.parametrize('first, second, longer', [
    ('125', '25', True),
    ('-125', '25', True),
    ('I25', '25', True),
    # The same digits: nothing more in the whole reading
    ('-25', '25', False),
    # '1-25' is not digits with at most a '-' left of them, and after_process gives it 25
    ('1-25', '25', False),
    # 176 is no level
    ('176', '76', False),
    ('124', '25', False),
])
def test_ends_longer(first, second, longer):
    assert ends_longer(first, second) is longer
