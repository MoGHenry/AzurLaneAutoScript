"""Detection candidates of #28 for the first pass of the two-pass level reading, fed with JP sidebar slots.

The slots are gitignored, see module/level_ocr_test/dataset.py: the 25 screenshots in collection/
and the crops of the #23 and #24 runs in log/level_ocr_test/. Their correct levels were checked by eye.
"""
import pytest

from module.level_ocr_test.dataset import find_cell, load_cells, load_dock, load_held_out
from module.level_ocr_test.detection import DETECTORS, count_digits, is_occupied, read_template, run_scheme
from module.level_ocr_test.evaluate import digits_of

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
    dock = load_dock()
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


# Thresholds of #34, in DETECTORS, on the three kinds of slot the fixed thresholds get wrong or barely right:
# the dark Lv.104 above; the empty slot read as '1' in #24, the same slot in 3 runs, 11 screenshots;
# 14 empty slots of #29 whose background is 169 to 174 on darkest_channel(), brighter than every GLYPH_WHITE that
# counts the data of #28 right, 153 to 172.
EMPTY_READ_AS_1_RUNS = ('20261206_191139', '20261206_201053', '20261207_042652')


@pytest.fixture(scope='module')
def held_out():
    held_out = load_held_out()
    if not held_out:
        pytest.skip('#29 sidebar runs are not in log/level_ocr_test/')
    return held_out


def dark_104_cards(dock):
    return [cell for cell in dock if cell.group.startswith('20261207_153749 page 5 ') and cell.slot == 6]


def empty_slots_read_as_1(cells, held_out):
    return [cell for cell in cells + held_out if cell.group.split()[0] in EMPTY_READ_AS_1_RUNS
            and ' 12-4 fleet 1 ' in cell.group and cell.slot == 2]


def bright_empty_slots(held_out):
    return [cell for cell in held_out if cell.expected == 0 and count_digits(cell.image) is None]


@pytest.mark.parametrize('detector, digits', [
    ('fixed', 1),
    ('otsu', 3),
    ('relative', 1),
    ('otsu_clamped', 3),
])
def test_count_digits_on_the_dark_104_by_detector(dock, detector, digits):
    cards = dark_104_cards(dock)

    assert len(cards) == 5
    assert [count_digits(card.image, DETECTORS[detector].glyph) for card in cards] == [digits] * 5


@pytest.mark.parametrize('detector, digits', [
    ('fixed', 0),
    # Text but no '.': digit_count_crop_text_fallback would take the whole reading '1'
    ('otsu', None),
    ('relative', None),
    ('otsu_clamped', 0),
])
def test_count_digits_on_the_empty_slot_read_as_1_by_detector(cells, held_out, detector, digits):
    slots = empty_slots_read_as_1(cells, held_out)

    assert len(slots) == 11
    assert all(slot.expected == 0 for slot in slots)
    assert [count_digits(slot.image, DETECTORS[detector].glyph) for slot in slots] == [digits] * 11


@pytest.mark.parametrize('detector, occupied', [
    ('fixed', False),
    ('otsu', True),
    ('relative', True),
    ('otsu_clamped', True),
])
def test_no_detector_finds_the_dot_on_the_bright_empty_slots(held_out, detector, occupied):
    slots = bright_empty_slots(held_out)

    assert len(slots) == 14
    assert [count_digits(slot.image, DETECTORS[detector].glyph) for slot in slots] == [None] * 14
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
