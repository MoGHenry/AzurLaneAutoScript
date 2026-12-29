"""
Detection candidates of #28: checks on the first pass of the two-pass level reading,
to close its two holes:
    a digit left out, like Lv.125 read as '-25', passes the check of TwoPassLevelOcr;
    an occupied slot read as '' is taken as an empty slot, 0, and never read again.

Parts, each judged slot by slot against the correct level in evaluate.py:
    is_occupied():   'LV.' text pixels in the slot.
    count_digits():  glyphs right of the '.'.
    read_template(): digits matched against templates of the JP sidebar font.
The schemes built on them are in SCHEMES.

The text of 'LV.xxx' is near white on every background seen, so the parts look for bright pixels
instead of using the grey image of LevelOcr, where the sea behind an empty slot turns as dark as text.
Measured on the JP 68x19 sidebar slot only.
"""
import os
import re
from collections import OrderedDict

import cv2
import numpy as np

from module.base.utils import rgb2luma
from module.level_ocr_test.dataset import screenshot_of
from module.level_ocr_test.readings import (
    SINGLE_PASS_THRESHOLD, MasterLevelOcr, SinglePassLevelOcr, TwoPassLevelOcr, is_level, revise)
from module.level_ocr_test.thresholds import ClampedOtsuThreshold, FixedThreshold, OtsuThreshold, RelativeThreshold
from module.logger import logger

# Luma of a text pixel. Every value from 90, the lowest tried, to 188 tells every slot of the data right;
# from 189 some ships are taken as empty.
OCCUPIED_LUMA = 160
# Text pixels an occupied slot has in its last 8 columns, where the last digit always is
# since the text is right aligned. At OCCUPIED_LUMA, 29 or more on every occupied slot of the data, 0 on the empty one.
OCCUPIED_PIXELS = 8
# Last columns of the slot is_occupied() looks in
OCCUPIED_COLUMNS = 8
OCCUPIED = FixedThreshold(OCCUPIED_LUMA)


def darkest_channel(image):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.

    Returns:
        np.ndarray: Smallest of R, G, B of each pixel, uint8.

    Glyphs are split on this instead of luma, against recognition.md: a pale blue or cream background
    has a high luma but a low smallest channel, while white text has both high.
    Over the 402 slots of dataset.py, count_digits() counts every slot right at every threshold from 153 to 172
    on this channel, and only at 183 and 184 on luma.
    """
    return np.min(image, axis=2)


def is_occupied(image, threshold=OCCUPIED, pixels=OCCUPIED_PIXELS, columns=OCCUPIED_COLUMNS):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): Of text pixels on the luma of the whole slot, see thresholds.py.
        pixels (int): Text pixels a ship has at least, OCCUPIED_PIXELS but for the sweep of #36.
        columns (int): Last columns to look in, OCCUPIED_COLUMNS but for the sweep of #36.

    Returns:
        bool: True if a ship is in the slot.
    """
    luma = rgb2luma(image)
    text = luma[:, -columns:] > threshold.of(luma)
    return int(np.count_nonzero(text)) >= pixels


# Threshold of text pixels on darkest_channel() to split glyphs. Every value from 153 to 172 counts every slot
# of the data right; 150 joins two digits of a Lv.125 and a Lv.120, 173 and above split the '4' of Lv.124 in two.
GLYPH_WHITE = 165
GLYPH = FixedThreshold(GLYPH_WHITE)
# The '.' of 'LV.': a run of columns whose text pixels stay in a few bottom rows.
# Rows are counted with the top and bottom rows of the slot cut off, which the frame line makes white.
DOT_MAX_HEIGHT = 5
DOT_MIN_TOP = 10


def text_mask(image, threshold=GLYPH):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): Of text pixels on darkest_channel() without the top and bottom rows,
            see thresholds.py.

    Returns:
        np.ndarray: bool, True on text pixels, without the top and bottom rows of the slot.
    """
    dark = darkest_channel(image)[1:-1]
    return dark > threshold.of(dark)


def column_runs(mask):
    """
    Args:
        mask (np.ndarray): Output of text_mask().

    Returns:
        list[tuple[int, int, int, int]]: Runs of columns with text pixels, from left to right,
            as (left, right, top, bottom), right and bottom exclusive.
    """
    columns = mask.any(axis=0)
    runs = []
    x = 0
    width = len(columns)
    while x < width:
        if not columns[x]:
            x += 1
            continue
        left = x
        while x < width and columns[x]:
            x += 1
        rows = np.nonzero(mask[:, left:x].any(axis=1))[0]
        runs.append((left, x, int(rows[0]), int(rows[-1]) + 1))
    return runs


def digit_runs(image, threshold=GLYPH, dot_max_height=DOT_MAX_HEIGHT, dot_min_top=DOT_MIN_TOP):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): See text_mask().
        dot_max_height (int): DOT_MAX_HEIGHT but for the sweep of #36.
        dot_min_top (int): DOT_MIN_TOP but for the sweep of #36.

    Returns:
        list[tuple[int, int, int, int]] | None: Runs right of the '.', one per digit, from left to right.
            [] if the slot has no text at all, None if it has text but no '.'.
    """
    runs = column_runs(text_mask(image, threshold))
    if not runs:
        return []
    digits = []
    for run in reversed(runs):
        left, right, top, bottom = run
        if bottom - top <= dot_max_height and top >= dot_min_top:
            return digits[::-1]
        digits.append(run)
    return None


def count_digits(image, threshold=GLYPH, dot_max_height=DOT_MAX_HEIGHT, dot_min_top=DOT_MIN_TOP):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): See text_mask().
        dot_max_height (int): See digit_runs().
        dot_min_top (int): See digit_runs().

    Returns:
        int | None: Digits of the level, 0 for a slot without text, None if text but no '.' is found.
    """
    runs = digit_runs(image, threshold, dot_max_height, dot_min_top)
    if runs is None:
        return None
    return len(runs)


# Refined runs of #39. A glyph as tall as this many rows gives the baseline of the text
LINE_MIN_HEIGHT = 10
# The '.' ends this many rows above the baseline at most, and 1 below it: 2 above on the sidebar, 0 on a dock card;
# the bar of the '4' of the dark Lv.104, which digit_runs() takes as the '.', ends 5 above, 4 above 15 darker
DOT_ABOVE_LINE = 3
# Rows of a dock card crop, 19 on the sidebar
DOCK_HEIGHT = 22
# The corner of the gold frame of a dock card: a run at the right edge of the crop within this many rows of the top
FRAME_CORNER_BOTTOM = 7
# Two runs this many columns apart at most are one digit, if no wider together than a digit:
# the left and right of a '0' or a '6' whose top and bottom are below GLYPH_WHITE.
# Two digits are 1 column apart too, but wider together than one; a '1' is 4 columns or more from its neighbours.
HALVES_GAP = 2
# Columns of the widest digit, on the sidebar and on a dock card
DIGIT_WIDTH = 6
DOCK_DIGIT_WIDTH = 10


def refined_digit_runs(image, threshold=GLYPH):
    """
    digit_runs() with what #39 found it counts wrong, each on the dock cards, which are held out:
    the rules were made looking at them, not on the tuning set.
        A run below the baseline of the text is left out: the frame line of the next card, after a shift.
        The '.' ends at the baseline, so the bar of a '4' is not taken as one.
        The corner of the gold frame of a dock card is not a digit.
        The two halves of a digit split at its dim top and bottom are one digit.

    Args:
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): See text_mask().

    Returns:
        list[tuple[int, int, int, int]] | None: As digit_runs().
    """
    runs = column_runs(text_mask(image, threshold))
    if not runs:
        return []
    dock = image.shape[0] >= DOCK_HEIGHT
    bottoms = sorted(bottom for _, _, top, bottom in runs if bottom - top >= LINE_MIN_HEIGHT)
    if bottoms:
        # The lower median: a glyph joined to the frame line under it ends lower than the text
        line = bottoms[(len(bottoms) - 1) // 2]
        runs = [run for run in runs if run[2] < line]
    else:
        line = None
    digits = None
    found = []
    for run in reversed(runs):
        left, right, top, bottom = run
        on_line = line is None or line - DOT_ABOVE_LINE <= bottom <= line + 1
        if bottom - top <= DOT_MAX_HEIGHT and top >= DOT_MIN_TOP and on_line:
            digits = found[::-1]
            break
        found.append(run)
    if digits is None:
        return None
    if dock and digits:
        left, right, top, bottom = digits[-1]
        # text_mask() has no top row, so the corner starts at row 0 or 1 of it
        if right >= image.shape[1] - 1 and top <= 1 and bottom <= FRAME_CORNER_BOTTOM:
            digits = digits[:-1]
    widest = DOCK_DIGIT_WIDTH if dock else DIGIT_WIDTH
    merged = []
    for run in digits:
        if merged and run[0] - merged[-1][1] <= HALVES_GAP and run[1] - merged[-1][0] <= widest:
            last = merged[-1]
            merged[-1] = (last[0], run[1], min(last[2], run[2]), max(last[3], run[3]))
        else:
            merged.append(run)
    return merged


def count_refined_digits(image, threshold=GLYPH):
    """
    Returns:
        int | None: As count_digits(), from refined_digit_runs().
    """
    runs = refined_digit_runs(image, threshold)
    if runs is None:
        return None
    return len(runs)


TEMPLATE_FOLDER = './module/level_ocr_test/digit_templates'
# Glyphs are placed centred on a canvas this wide. The widest JP sidebar digit of the data is 6 px at GLYPH_WHITE,
# a wider one is squeezed to fit.
TEMPLATE_WIDTH = 9


def glyph_canvas(image, run, width=TEMPLATE_WIDTH):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.
        run (tuple[int, int, int, int]): One digit of digit_runs().
        width (int): Columns of the canvas, TEMPLATE_WIDTH but for the dock templates of #40.

    Returns:
        np.ndarray: float32, the rows of the slot but its top and bottom one, 17 on the sidebar, by width,
            the glyph centred,
            scaled to its own darkest and brightest pixel, since the text is dimmer on some ships.
            Cut from darkest_channel(), the same image the glyph was split on, see there why not luma.
    """
    left, right, _, _ = run
    dark = darkest_channel(image)[1:-1, left:right].astype(np.float32)
    low, high = dark.min(), dark.max()
    glyph = (dark - low) / max(high - low, 1)
    if glyph.shape[1] > width:
        glyph = cv2.resize(glyph, (width, glyph.shape[0]), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((glyph.shape[0], width), dtype=np.float32)
    x = (width - glyph.shape[1]) // 2
    canvas[:, x:x + glyph.shape[1]] = glyph
    return canvas


def build_templates(cells):
    """
    Average glyph of each digit over the slots whose digits count_digits() splits right.

    Args:
        cells (list[Cell]): Labelled slots, see dataset.py.

    Returns:
        dict[str, np.ndarray]: Key the digit, value a glyph_canvas() average.
    """
    glyphs = {}
    for cell in cells:
        if cell.expected == 0:
            continue
        runs = digit_runs(cell.image)
        text = str(cell.expected)
        if runs is None or len(runs) != len(text):
            continue
        for digit, run in zip(text, runs):
            glyphs.setdefault(digit, []).append(glyph_canvas(cell.image, run))
    return {digit: np.mean(canvases, axis=0) for digit, canvases in sorted(glyphs.items())}


def save_templates(templates, folder=TEMPLATE_FOLDER):
    os.makedirs(folder, exist_ok=True)
    for digit, canvas in templates.items():
        cv2.imwrite(os.path.join(folder, '%s.png' % digit), (canvas * 255).round().astype(np.uint8))


_templates = {}


def load_templates(folder=TEMPLATE_FOLDER):
    """
    Returns:
        dict[str, np.ndarray]: Key the digit, value a glyph_canvas() like float32 image.
    """
    if folder not in _templates:
        templates = {}
        for name in sorted(os.listdir(folder)):
            digit, ext = os.path.splitext(name)
            if ext == '.png':
                image = cv2.imread(os.path.join(folder, name), cv2.IMREAD_GRAYSCALE)
                templates[digit] = image.astype(np.float32) / 255
        _templates[folder] = templates
    return _templates[folder]


def match_glyph(canvas, templates):
    """
    Args:
        canvas (np.ndarray): Output of glyph_canvas().
        templates (dict[str, np.ndarray]): Output of load_templates().

    Returns:
        str: The digit whose template correlates best with the glyph.
    """
    # 1 px of room on each side, as centring a glyph of odd and even width differs by 1 px
    canvas = cv2.copyMakeBorder(canvas, 0, 0, 1, 1, cv2.BORDER_CONSTANT, value=0)
    best_digit = None
    best_score = -1.
    for digit, template in templates.items():
        score = float(cv2.matchTemplate(canvas, template, cv2.TM_CCOEFF_NORMED).max())
        if score > best_score:
            best_digit = digit
            best_score = score
    return best_digit


def read_template(image):
    """
    Args:
        image (np.ndarray): RGB crop of one slot.

    Returns:
        str | None: Digits right of the '.', '' for a slot without text, None if text but no '.' is found.
    """
    runs = digit_runs(image)
    if runs is None:
        return None
    templates = load_templates()
    return ''.join(match_glyph(glyph_canvas(image, run), templates) for run in runs)


# Dock templates of #40. Glyphs are placed centred on a canvas this wide, DOCK_DIGIT_WIDTH and a column each side
DOCK_TEMPLATE_WIDTH = 12


def dock_glyph_canvas(image, run):
    """
    Args:
        image (np.ndarray): RGB crop of one dock card.
        run (tuple[int, int, int, int]): One digit of refined_digit_runs().

    Returns:
        np.ndarray | None: glyph_canvas() at DOCK_TEMPLATE_WIDTH: grey, not the pixels above GLYPH_WHITE alone.
            Over the 1400 dock cards as they are, templates of those pixels read 8 crops of a Lv.105 as '195',
            its '0' open at the top, 0.70 for '9' and 0.68 for '0'; grey ones read them right.
            None if the run is wider than the canvas, like a '5' joined to the corner of the gold frame,
            15 columns: squeezed to fit it would be matched as a digit.
    """
    left, right, _, _ = run
    if right - left > DOCK_TEMPLATE_WIDTH:
        return None
    return glyph_canvas(image, run, width=DOCK_TEMPLATE_WIDTH)


class DockTemplates:
    def __init__(self, glyphs):
        """
        Args:
            glyphs (list[tuple[str, str, np.ndarray]]): The screenshot a glyph is from, see screenshot_of()
                of dataset.py, its digit, and its dock_glyph_canvas().
        """
        self.glyphs = glyphs
        self._without = {}

    def count(self, digit):
        """
        Returns:
            int: Glyphs of the digit.
        """
        return sum(1 for _, glyph_digit, _ in self.glyphs if glyph_digit == digit)

    def without(self, screenshot):
        """
        Args:
            screenshot (str | None): Screenshot to leave out, so that a card is never read with templates
                its own glyphs are in. None to leave none out.

        Returns:
            dict[str, np.ndarray]: Key the digit, value the average of its glyphs from the other screenshots.
                A digit with glyphs from this screenshot alone has no template.
        """
        if screenshot not in self._without:
            canvases = {}
            for glyph_screenshot, digit, canvas in self.glyphs:
                if glyph_screenshot != screenshot:
                    canvases.setdefault(digit, []).append(canvas)
            self._without[screenshot] = {
                digit: np.mean(chosen, axis=0) for digit, chosen in sorted(canvases.items())}
        return self._without[screenshot]


def build_dock_templates(cells):
    """
    Args:
        cells (list[Cell]): Labelled dock cards as the runs cropped them, load_dock() of dataset.py.

    Returns:
        DockTemplates: The glyphs of the cards whose digits refined_digit_runs() splits right.
    """
    glyphs = []
    for cell in cells:
        runs = refined_digit_runs(cell.image)
        text = str(cell.expected)
        if cell.expected == 0 or runs is None or len(runs) != len(text):
            continue
        for digit, run in zip(text, runs):
            canvas = dock_glyph_canvas(cell.image, run)
            if canvas is not None:
                glyphs.append((screenshot_of(cell), digit, canvas))
    return DockTemplates(glyphs)


def match_dock_glyph(canvas, templates):
    """
    Args:
        canvas (np.ndarray): Output of dock_glyph_canvas().
        templates (dict[str, np.ndarray]): Output of DockTemplates.without().

    Returns:
        OrderedDict: Key the digit, value its score: the normalised correlation of the glyph and the template,
            the best with the glyph moved up to 1 px each way. The best digit first.
    """
    canvas = cv2.copyMakeBorder(canvas, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    scores = {}
    for digit, template in templates.items():
        scores[digit] = float(cv2.matchTemplate(canvas, template, cv2.TM_CCOEFF_NORMED).max())
    matched = OrderedDict()
    for digit in sorted(scores, key=scores.get, reverse=True):
        matched[digit] = scores[digit]
    return matched


class TemplateReading:
    def __init__(self, text, scores):
        """
        Args:
            text (str | None): Digits right of the '.', one per run of refined_digit_runs(),
                '' for a card without text. None if text but no '.' is found, a run is wider than a template,
                or there is no template to match.
            scores (list[OrderedDict]): Output of match_dock_glyph() for each run matched.
        """
        self.text = text
        self.scores = scores

    @property
    def level(self):
        """
        Returns:
            int: Level read, 0 if none: no text, or digits that are no level in 1 to 125 as written, like '06'.
        """
        if not self.text or self.text.startswith('0'):
            return 0
        level = int(self.text)
        if is_level(level):
            return level
        else:
            return 0

    @property
    def min_score(self):
        """
        Returns:
            float | None: The lowest score of the reading: the score of a digit is the best its run has
                over the templates, and this is the least of them. None if no run was matched.
        """
        if not self.scores:
            return None
        return min(max(scores.values()) for scores in self.scores)

    def __repr__(self):
        return 'TemplateReading(%r)' % self.text


def read_dock_template(image, templates, threshold=GLYPH):
    """
    Args:
        image (np.ndarray): RGB crop of one dock card.
        templates (dict[str, np.ndarray]): Output of DockTemplates.without().
        threshold (Threshold): See text_mask().

    Returns:
        TemplateReading:
    """
    runs = refined_digit_runs(image, threshold)
    if runs is None or not templates:
        return TemplateReading(None, [])
    text = ''
    scores = []
    for run in runs:
        canvas = dock_glyph_canvas(image, run)
        if canvas is None:
            return TemplateReading(None, scores)
        matched = match_dock_glyph(canvas, templates)
        scores.append(matched)
        text += next(iter(matched))
    return TemplateReading(text, scores)


# Lowest score of #41 for the templates to count as having read a card, see template_level().
# Over the 1400 dock cards at both widths, as they are and under the 17 perturbations, every digit of a right reading
# scores 0.74 or more, and a wrong reading within LIKELY of evaluate.py or 30 darker has a digit at 0.56 or less:
# a '7' cut to pieces at 165 scores 0.48 as '4', and its Lv.76 came out as 41.
TEMPLATE_MIN_SCORE = 0.65


def template_level(value, reading, count, check=False, min_score=None):
    """
    Args:
        value (int): Level a scheme gives a dock card.
        reading (TemplateReading): Of the card.
        count (int | None): Output of count_refined_digits() on the card. read_dock_template() matches
            one digit per run it counts, so in run_scheme() the two differ only if they are given other thresholds.
        check (bool): True to also give 0 for a level of the scheme the template reads otherwise.
        min_score (float | None): TemplateReading.min_score under it, the template read no level.
            At it, it did. None for no lowest score, #40.

    Returns:
        int: The level of the scheme if the template read no level. Else, for a card the scheme left at 0,
            the level of the template if it has as many digits as counted, 0 if not; and for a card
            the scheme gave a level, that level, or with check 0 if the template read another.
    """
    level = reading.level
    if level == 0:
        return value
    if min_score is not None:
        lowest = reading.min_score
        if lowest is None or lowest < min_score:
            return value
    if value == 0:
        if len(reading.text) == count:
            return level
        else:
            return 0
    if check and level != value:
        return 0
    return value


class Detector:
    def __init__(self, name, glyph, occupied):
        """
        Args:
            name (str): Name in the report.
            glyph (Threshold): Of count_digits() and digit_runs().
            occupied (Threshold): Of is_occupied().
        """
        self.name = name
        self.glyph = glyph
        self.occupied = occupied

    def __repr__(self):
        return 'Detector(%s, glyph %s, occupied %s)' % (self.name, self.glyph, self.occupied)


# Thresholds of #34, each value the middle of the widest interval that gets the most slots of the data of #28 right,
# load_cells() of dataset.py, never the #29 sidebar or dock; evaluate.py reports the intervals.
# count_digits(): otsu 9 to 28, 396 of 402; relative 0.61 to 0.67, 396; otsu_clamped 142 to 165, 402.
# is_occupied(): otsu -80, the lowest swept, to 22, 396; relative 0.63 to 0.74, 402; otsu_clamped 85 to 160, 402.
# fixed stays at 165 and 160, the thresholds before #34, though the middles of its intervals are 162 and 136.
DETECTORS = OrderedDict((detector.name, detector) for detector in (
    Detector('fixed', GLYPH, OCCUPIED),
    Detector('otsu', OtsuThreshold(18), OtsuThreshold(-29)),
    Detector('relative', RelativeThreshold(0.64), RelativeThreshold(0.68)),
    Detector('otsu_clamped', ClampedOtsuThreshold(153, GLYPH_WHITE), ClampedOtsuThreshold(122, OCCUPIED_LUMA)),
))
FIXED = DETECTORS['fixed']


SCHEMES = ('baseline', 'pixel_empty', 'digit_count', 'cross_check', 'template', 'digit_count_crop',
           'digit_count_crop_fallback', 'digit_count_crop_text_fallback', 'digit_count_crop_text_fallback_no_dash',
           'no_dash_suffix', 'no_dash_refined', 'no_dash_refined_suffix', 'no_dash_refined_veto',
           'no_dash_refined_suffix_veto', 'no_dash_refined_veto_digits',
           'no_dash_refined_veto_template', 'no_dash_refined_veto_template_check',
           'no_dash_refined_veto_template_min', 'no_dash_refined_veto_template_check_min')
# Schemes with the check of digit_count and the second pass of digit_count_crop
CROP_SCHEMES = ('digit_count_crop', 'digit_count_crop_fallback', 'digit_count_crop_text_fallback',
                'digit_count_crop_text_fallback_no_dash')
# Schemes that fall back to the whole reading when the second pass gives 0 on a slot with text
TEXT_FALLBACK_SCHEMES = ('digit_count_crop_text_fallback', 'digit_count_crop_text_fallback_no_dash')


# Conditions a scheme of TEXT_FALLBACK_SCHEMES may fall back to the whole reading on, after a second pass that gave 0.
# #33 left the choice to #30; the schemes run with FALLBACK_TEXT, fallback_level() gives the others.
# count_digits() is not 0: glyphs with a '.' left of them, or text it finds no '.' in, None
FALLBACK_TEXT = 'text'
# count_digits() counts digits: a '.' with at least one glyph right of it
FALLBACK_DIGITS = 'digits'
# is_occupied() finds a ship
FALLBACK_OCCUPIED = 'occupied'
FALLBACK_CONDITIONS = (FALLBACK_TEXT, FALLBACK_DIGITS, FALLBACK_OCCUPIED)


# What a scheme of #40 does with read_dock_template() on a dock card, see template_level().
# The level of the template for a card the scheme leaves at 0
TEMPLATE_RESCUE = 'rescue'
# TEMPLATE_RESCUE, and 0 for a level of the scheme the template reads otherwise
TEMPLATE_CHECK = 'check'


class Changes:
    def __init__(self, refined=False, suffix=False, veto=False, fallback=FALLBACK_TEXT, template=None,
                 min_score=None):
        """
        Changes of #39 to digit_count_crop_text_fallback_no_dash, each for failures it has under perturbation,
        of #40, for the dock cards those leave at 0, and of #41, for the wrong levels #40 adds.

        Args:
            refined (bool): refined_digit_runs() in place of digit_runs(), for the check, the crop of the second pass
                and the fallback. For the digits count_digits() counts wrong on dock cards.
            suffix (bool): A second pass that is the end of a longer whole reading gives way to the whole reading,
                if that is digits with at most a '-' left of them. For a first digit below GLYPH_WHITE:
                count_digits() does not count it and the second pass is cropped right of it,
                so the two agree on a level without it, like 25 for a Lv.125 read as '125' at first.
            veto (bool): A second pass with fewer digits than counted gives 0. For a digit both passes leave out,
                like the Lv.76 of the #31 dock read as '6' twice 15 darker.
            fallback (str): One of FALLBACK_TEXT and FALLBACK_DIGITS, on the count of the scheme.
                FALLBACK_DIGITS for a whole reading taken with no '.' found to count digits from,
                like another Lv.76 of that dock read as '6' once shifted 1 px up.
            template (str | None): TEMPLATE_RESCUE or TEMPLATE_CHECK, on dock cards alone, the sidebar read
                as without it. For the cards both passes read the corner of the gold frame on as a 4th digit,
                like Lv.120 as '1201', and those the veto gives 0. None for no template.
            min_score (float | None): With template, the lowest score the templates count as having read
                a card with, see template_level(). For the Lv.76 they read as 41 or 81 when 30 darker.
                None for none.
        """
        self.template = template
        self.min_score = min_score
        self.refined = refined
        self.suffix = suffix
        self.veto = veto
        self.fallback = fallback


NO_DASH = 'digit_count_crop_text_fallback_no_dash'
# Schemes of #39: NO_DASH with the changes named, to read beside it
CHANGED_SCHEMES = OrderedDict((
    ('no_dash_suffix', Changes(suffix=True)),
    ('no_dash_refined', Changes(refined=True)),
    ('no_dash_refined_suffix', Changes(refined=True, suffix=True)),
    ('no_dash_refined_veto', Changes(refined=True, veto=True)),
    ('no_dash_refined_suffix_veto', Changes(refined=True, suffix=True, veto=True)),
    ('no_dash_refined_veto_digits', Changes(refined=True, veto=True, fallback=FALLBACK_DIGITS)),
    ('no_dash_refined_veto_template', Changes(refined=True, veto=True, template=TEMPLATE_RESCUE)),
    ('no_dash_refined_veto_template_check', Changes(refined=True, veto=True, template=TEMPLATE_CHECK)),
    ('no_dash_refined_veto_template_min', Changes(
        refined=True, veto=True, template=TEMPLATE_RESCUE, min_score=TEMPLATE_MIN_SCORE)),
    ('no_dash_refined_veto_template_check_min', Changes(
        refined=True, veto=True, template=TEMPLATE_CHECK, min_score=TEMPLATE_MIN_SCORE)),
))


def fallback_holds(condition, image, detector, count=count_digits):
    """
    Args:
        condition (str): One of FALLBACK_CONDITIONS.
        image (np.ndarray): RGB crop of one slot.
        detector (Detector): One of DETECTORS.
        count (callable): count_digits(), or count_refined_digits() for the schemes of #39.

    Returns:
        bool: True if the slot may take its whole reading after a second pass that gave 0.
    """
    if condition == FALLBACK_TEXT:
        return count(image, detector.glyph) != 0
    elif condition == FALLBACK_DIGITS:
        return count(image, detector.glyph) not in (0, None)
    elif condition == FALLBACK_OCCUPIED:
        return is_occupied(image, detector.occupied)
    else:
        raise ValueError('Unknown fallback condition: %s' % condition)


class SchemeRecord:
    def __init__(self, first, passed, second, value, fallback=False, template=None):
        """
        Args:
            first (str): Model output of the whole reading, the first pass.
            passed (bool): True if the first pass passed the check of the scheme.
            second (str | None): Model output of the second pass, '?' if it finds nowhere to crop:
                no '.' for locate_dot(), no digit for the schemes of CROP_SCHEMES.
                None if the slot was not read again.
            value (int): Level the scheme gives the slot.
            fallback (bool): True if the scheme gave the slot its whole reading after all: the second pass failing,
                or being the end of the whole reading with the suffix of Changes.
            template (TemplateReading | None): Of a dock card read with a scheme of #40 or #41, which value then
                comes through template_level() with. None if the templates were not matched on the slot.
        """
        self.template = template
        self.first = first
        self.passed = passed
        self.second = second
        self.value = value
        self.fallback = fallback

    def __repr__(self):
        return 'SchemeRecord(first=%r, passed=%s, second=%r, value=%s, fallback=%s)' % (
            self.first, self.passed, self.second, self.value, self.fallback)


_reader = []


def get_reader():
    """
    Returns:
        TwoPassLevelOcr: JP, the only server the parts are measured on.
            Its whole reading is the first pass, its read_digits() the second.
    """
    if not _reader:
        _reader.append(TwoPassLevelOcr('jp'))
    return _reader[0]


def first_digits(raw):
    """
    Args:
        raw (str): Model output of the whole reading.

    Returns:
        str: What after_process of the whole reading takes as the level, letters turned into digits.
    """
    return revise(raw.rsplit('-', 1)[-1])


def read_whole(reader, images):
    """
    One model call over a group of slots, as LevelOcr reads a sidebar.

    Args:
        reader (TwoPassLevelOcr): Output of get_reader().
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.

    Returns:
        list[str]: Model output of each slot.
    """
    grey = [reader.pre_process(image) for image in images]
    return [''.join(result) for result in reader.cnocr.atomic_ocr_for_single_lines(grey, reader.alphabet)]


def read_second(reader, images):
    """
    TwoPassLevelOcr.read_digits() over a group of slots: cropped right of the '.' found by locate_dot(),
    with one model call over the slots it found a '.' in, where read_digits() makes one per slot.
    readings.py is left as it is, since its readings are the copies the tool compares.

    Args:
        reader (TwoPassLevelOcr): Output of get_reader().
        images (list[np.ndarray]): RGB crops of the slots to read again.

    Returns:
        list[tuple[str, int]]: Model output, '?' if no '.' is found, and level, 0 if invalid.
    """
    results = [('?', 0)] * len(images)
    crops = {}
    for index, image in enumerate(images):
        grey = reader.to_grey(image)
        first_digit = reader.locate_dot(grey)
        if first_digit is not None and first_digit < grey.shape[1]:
            crops[index] = reader.pad(grey[:, first_digit:])
    if crops:
        raws = reader.cnocr.atomic_ocr_for_single_lines(list(crops.values()), reader.digit_alphabet)
        for index, raw in zip(crops, raws):
            raw = ''.join(raw)
            level = int(raw) if raw else 0
            results[index] = (raw, level if is_level(level) else 0)
    return results


# Columns left of the first digit read_second_at_digits() crops from
CROP_MARGIN = 1


def read_second_at_digits(reader, images, threshold=GLYPH, margin=CROP_MARGIN, find_runs=digit_runs):
    """
    Second pass of digit_count_crop: the grey image of LevelOcr cropped 1 px left of the first digit
    digit_runs() finds, instead of right of the '.' locate_dot() finds, read with digits only.

    On the '-25' slot of #23 the '.' is found right, yet the model leaves out the '1' from that crop too;
    from the first digit it reads '125'. Over the data of dataset.py and the #29 sidebar runs,
    this reads all 1631 occupied slots right, the crop of locate_dot() 21 wrong.

    Args:
        reader (TwoPassLevelOcr): Output of get_reader().
        images (list[np.ndarray]): RGB crops of the slots to read again.
        threshold (Threshold): Of digit_runs().
        margin (int): CROP_MARGIN but for the sweep of #36.
        find_runs (callable): digit_runs(), or refined_digit_runs() for the schemes of #39.

    Returns:
        list[tuple[str, int]]: Model output, '?' if no digit is found, and level, 0 if invalid.
    """
    results = [('?', 0)] * len(images)
    crops = {}
    for index, image in enumerate(images):
        runs = find_runs(image, threshold)
        if runs:
            left = max(runs[0][0] - margin, 0)
            crops[index] = reader.pad(reader.to_grey(image)[:, left:])
    if crops:
        raws = reader.cnocr.atomic_ocr_for_single_lines(list(crops.values()), reader.digit_alphabet)
        for index, raw in zip(crops, raws):
            raw = ''.join(raw)
            level = int(raw) if raw else 0
            results[index] = (raw, level if is_level(level) else 0)
    return results


_master_reader = []


def get_master_reader():
    """
    Returns:
        MasterLevelOcr: JP, as get_reader().
    """
    if not _master_reader:
        _master_reader.append(MasterLevelOcr('jp'))
    return _master_reader[0]


def read_master(images):
    """
    LevelOcr of upstream master over a group of slots: pre_process on each, then one model call, as Ocr.ocr does.

    Args:
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.

    Returns:
        list[tuple[str, int]]: Model output and level of each slot. A slot whose pre_process raises
            gets 'error: ' and the message, and 0, where master would raise on the whole group:
            the error is a result to count, as in read_or_error(). Master raised so on a 62 px JP dock card
            cropped to an empty image, on the misaligned page 2 of 20261207_150552, a run not in dataset.py;
            on none of the labelled cards.
    """
    reader = get_master_reader()
    results = [('', 0)] * len(images)
    greys = OrderedDict()
    for index, image in enumerate(images):
        try:
            greys[index] = reader.pre_process(image)
        except cv2.error as e:
            logger.warning('MasterLevelOcr raised: %s' % e)
            results[index] = ('error: %s' % str(e).strip().replace('\n', ' '), 0)
    if greys:
        raws = reader.cnocr.atomic_ocr_for_single_lines(list(greys.values()), reader.alphabet)
        for index, raw in zip(greys, raws):
            raw = ''.join(raw)
            results[index] = (raw, reader.after_process(raw))
    return results


_single_pass_readers = {}


def read_single_pass(images, lang='azur_lane_jp', threshold=SINGLE_PASS_THRESHOLD):
    """
    The single pass of #71 over a group of slots, one model call, as LevelOcr reads a sidebar.

    Args:
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.
        lang (str): See SinglePassLevelOcr.
        threshold (int): See SinglePassLevelOcr.

    Returns:
        list[tuple[str, int]]: Model output and level of each slot.
    """
    key = (lang, threshold)
    if key not in _single_pass_readers:
        _single_pass_readers[key] = SinglePassLevelOcr(lang=lang, threshold=threshold)
    reader = _single_pass_readers[key]
    raws = reader.cnocr.atomic_ocr_for_single_lines([reader.pre_process(image) for image in images], reader.alphabet)
    raws = [''.join(raw) for raw in raws]
    return [(raw, reader.after_process(raw)) for raw in raws]


def ends_longer(first, second):
    """
    Args:
        first (str): Model output of the whole reading.
        second (str): Model output of the second pass, digits.

    Returns:
        bool: True if the whole reading is a level, nothing but digits with at most a '-' left of them,
            and has the digits of the second pass at its end with more before them, like '125' and '25'.
    """
    if not re.fullmatch(r'-?[0-9IDSB]{1,3}', first):
        return False
    digits = first_digits(first)
    return is_level(int(digits)) and len(digits) > len(second) and digits.endswith(second)


def run_scheme(scheme, images, read_all_again=False, detector=FIXED, templates=None):
    """
    Read a group of slots with one scheme: the whole reading, the check of the scheme,
    then the second pass of TwoPassLevelOcr on the slots that fail it.

    Every scheme keeps the check of TwoPassLevelOcr.is_valid() and adds its own:
        baseline:     nothing more.
        pixel_empty:  the whole reading is '' exactly when is_occupied() finds no ship.
        digit_count:  the whole reading has as many digits as count_digits() counts.
        cross_check:  the whole reading and the second pass give the same level;
                      the second pass then runs on every slot.
        template:     the whole reading has the digits read_template() reads.
        digit_count_crop: the check of digit_count, with read_second_at_digits() as the second pass
                      instead of the one of TwoPassLevelOcr.
        digit_count_crop_fallback: digit_count_crop, then on a slot the second pass finds no digit in,
                      the whole reading after all, if it passes TwoPassLevelOcr.is_valid().
                      On the data it gives no slot a level: a slot it falls back on is empty, read as ''.
        digit_count_crop_text_fallback: digit_count_crop, then on a slot the second pass gives 0
                      and count_digits() finds text in, the whole reading after all, as after_process gives it.
                      For the dark Lv.104 of the #29 dock, read as '104' with no '-': at GLYPH_WHITE only
                      its '4' is a glyph, and from it the second pass reads ''.
                      The text check keeps out the empty slots read as '1', at GLYPH_WHITE.
        digit_count_crop_text_fallback_no_dash: digit_count_crop_text_fallback, but the whole reading needs no '-'
                      to pass: a level in 1 to 125 as after_process gives it is enough, with the check of digit_count
                      still on its digits. On the #29 dock at 61 px, 327 of 350 cards are read right with no '-',
                      like '120', and fail TwoPassLevelOcr.is_valid(); this passes 272 of them in one pass,
                      the rest still fail the check of digit_count, like the dark Lv.104.
        the schemes of CHANGED_SCHEMES, #39: digit_count_crop_text_fallback_no_dash with the changes
                      their names give, see Changes. Those of #40 end in template, TEMPLATE_RESCUE,
                      and template_check, TEMPLATE_CHECK; those of #41 add min to either,
                      TEMPLATE_MIN_SCORE.
    The detector gives the thresholds of is_occupied(), count_digits() and the crop of read_second_at_digits();
    read_template() keeps GLYPH_WHITE, which its templates were cut at.

    Args:
        scheme (str): One of SCHEMES.
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.
        read_all_again (bool): True to run the second pass on every slot, whatever the check says,
            for the worst case of the timing. The records then come from the second pass on every slot,
            but for cross_check, which runs the second pass on every slot anyway and ignores it.
        detector (Detector): One of DETECTORS.
        templates (dict[str, np.ndarray] | None): Output of DockTemplates.without() for the screenshot
            the slots are from. The schemes of #40 and #41 need it, the others do not use it.

    Returns:
        list[SchemeRecord]: One per slot.
    """
    changes = CHANGED_SCHEMES.get(scheme, Changes())
    if changes.template is not None and templates is None:
        raise ValueError('Scheme %s needs templates' % scheme)
    if scheme in CHANGED_SCHEMES:
        scheme = NO_DASH
    if changes.refined:
        find_runs, count = refined_digit_runs, count_refined_digits
    else:
        find_runs, count = digit_runs, count_digits
    reader = get_reader()
    firsts = read_whole(reader, images)
    if scheme == 'cross_check':
        seconds = read_second(reader, images)
    passed = []
    for index, (image, first) in enumerate(zip(images, firsts)):
        ok = reader.is_valid(first)
        if not ok and scheme == 'digit_count_crop_text_fallback_no_dash':
            ok = is_level(reader.after_process(first))
        if ok and scheme == 'pixel_empty':
            if first == '':
                ok = not is_occupied(image, detector.occupied)
            else:
                ok = is_occupied(image, detector.occupied)
        elif ok and scheme in ('digit_count',) + CROP_SCHEMES:
            ok = count(image, detector.glyph) == len(first_digits(first))
        elif ok and scheme == 'cross_check':
            ok = reader.after_process(first) == seconds[index][1]
        elif ok and scheme == 'template':
            ok = read_template(image) == first_digits(first)
        passed.append(ok)
    if scheme != 'cross_check':
        if read_all_again:
            passed = [False] * len(images)
        failed = [index for index, ok in enumerate(passed) if not ok]
        failed_images = [images[index] for index in failed]
        if scheme in CROP_SCHEMES:
            results = read_second_at_digits(reader, failed_images, detector.glyph, find_runs=find_runs)
        else:
            results = read_second(reader, failed_images)
        seconds = [None] * len(images)
        for index, result in zip(failed, results):
            seconds[index] = result
    records = []
    for image, first, ok, second in zip(images, firsts, passed, seconds):
        if ok:
            records.append(SchemeRecord(first, True, None, reader.after_process(first)))
        elif (scheme == 'digit_count_crop_fallback' and second[0] == '?' and reader.is_valid(first)) or (
                scheme in TEXT_FALLBACK_SCHEMES and second[1] == 0
                and fallback_holds(changes.fallback, image, detector, count)):
            records.append(SchemeRecord(first, False, second[0], reader.after_process(first), fallback=True))
        elif changes.suffix and second[1] > 0 and ends_longer(first, second[0]):
            records.append(SchemeRecord(first, False, second[0], reader.after_process(first), fallback=True))
        elif changes.veto and second[1] > 0 and len(second[0]) < count(image, detector.glyph):
            # A second pass that gave a level had digits to crop at, so the count is not None
            records.append(SchemeRecord(first, False, second[0], 0))
        else:
            records.append(SchemeRecord(first, False, second[0], second[1]))
    if changes.template is not None:
        check = changes.template == TEMPLATE_CHECK
        for image, record in zip(images, records):
            # A dock card: the templates are of the dock font, and the sidebar is left as it is read
            if image.shape[0] < DOCK_HEIGHT:
                continue
            # The rescue alone has no use for the templates on a card that has a level
            if record.value > 0 and not check:
                continue
            record.template = read_dock_template(image, templates, detector.glyph)
            record.value = template_level(
                record.value, record.template, count(image, detector.glyph), check, changes.min_score)
    return records


def fallback_level(record, image, condition):
    """
    The level a scheme of TEXT_FALLBACK_SCHEMES gives a slot with another fallback condition,
    from the record of its run with FALLBACK_TEXT: the check and the second pass are the same,
    so no model call is needed.

    Args:
        record (SchemeRecord): Of the slot, from run_scheme() with a scheme of TEXT_FALLBACK_SCHEMES
            and the fixed thresholds.
        image (np.ndarray): RGB crop of the slot.
        condition (str): One of FALLBACK_CONDITIONS.

    Returns:
        int: Level of the slot.
    """
    if record.passed:
        return record.value
    if record.fallback:
        # The scheme fell back, so its second pass gave 0
        second = 0
    else:
        second = record.value
    if second == 0 and fallback_holds(condition, image, FIXED):
        return get_reader().after_process(record.first)
    return second
