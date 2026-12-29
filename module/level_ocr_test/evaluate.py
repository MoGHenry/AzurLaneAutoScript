"""
Evaluate the detection candidates of #28 on the labelled JP sidebar slots and dock cards of dataset.py.

    python -m module.level_ocr_test.evaluate [--full] [--perturb] [--repeat N] [--build-templates] [--output FILE]

Reads the small data set of #71, SMALL of dataset.py, chosen by small.py; --full reads every labelled slot,
and --perturb, with --full only, reads them again under each perturbation.

Prints a Markdown report, with LevelOcr of upstream master and the whole reading alone as references:
    1. Final accuracy of each reading, whole reading + check + second pass where needed, by data source.
    2. Wrong levels and zeros of each reading, sidebar and dock apart: a wrong level is a real risk,
       Alas checks it for an upgrade; 0 makes Alas skip the check, a safe failure.
    3. Accuracy by digits of the correct level, empty to 3 digits, sidebar and dock apart.
    4. Mean time to read a group, the 25 screenshots of 6 slots and the dock screenshots of 14,
       against the whole reading alone, and the worst case, every slot through the second pass.
       A scheme over 2 times the whole reading in mean is out.
    5. The slots each reading got wrong.
    6. Each part judged slot by slot against the correct level:
       is_occupied() ship or empty, count_digits() the number of digits,
       the second pass and read_template() the level they read.
       A part right on every slot closes its hole by construction, not by the hole not showing up.
    7. What the check of each scheme did with the slots the whole reading got wrong.
    8. The winner: of the schemes within 2 times, the highest final accuracy, ties to the faster.
    9. Thresholds of #34: each detector of DETECTORS swept on the data of #28 alone, its stable intervals,
       the parts at its thresholds by data source, and the slots the fixed thresholds get wrong or barely right.
       The schemes of DETECTOR_SCHEMES run with each detector in the sections above, named scheme@detector.
   10. The dock crop of #35: the cards are read both as the run cropped them, 62 px,
       and cut to DOCK_LEVEL_WIDTH of dataset.py, as a source and kind of their own, '#29 dock 61px'.
       The frame corner cards and the dark Lv.104 at each width, the whole reading and the second pass apart.
   11. The no-dash check of #38 against digit_count_crop_text_fallback: the slots each passes in one pass by kind,
       the dropped digits, the empty slots read as text and the dark Lv.104 slot by slot,
       and every slot the two give different levels.
   12. Coordinates of #36: each coordinate and count of the detection parts swept on the tuning set alone,
       and the dock crop width on the dock, with their stable intervals.
   13. With --perturb, the perturbations of #36, perturb.py: wrong levels and zeros of every reading
       under each perturbation, the known failures, the magnitude each reading starts to fail at,
       the slots of section 9 swept in brightness by steps of 1, and the fixed thresholds swept again
       on the perturbed tuning set.
   14. The fallback condition of #30: the two text fallback schemes with each of FALLBACK_CONDITIONS of detection.py,
       wrong levels and zeros by kind, and under each perturbation with --perturb,
       and the slots the conditions give different levels.
   15. The changes of #39: the no-dash scheme and each scheme of CHANGED_SCHEMES of detection.py side by side,
       wrong levels and zeros on the slots as they are, and with --perturb summed over the perturbations
       a screen may show and over all of them, and the slots each change gives another level as they are.
   16. The dock templates of #40: the no-dash scheme, no_dash_refined_veto and the two schemes that add
       the templates to it side by side, by source and by digits, and with --perturb under each perturbation,
       the slots the templates add a wrong level on, and the dark Lv.104.
       The templates are cut from the dock cards as the runs cropped them, each screenshot read
       with templates that leave its own glyphs out.
   17. The lowest score of #41: the two schemes of #40 and the two that add TEMPLATE_MIN_SCORE to them,
       in the tables of 16 too. The slots that change between each pair, those right before and not after
       listed, and the right and wrong template levels each of MIN_SCORE_BOUNDS keeps: on the slots
       as they are, and with --perturb under each perturbation too, with the cards the templates of #40
       add a wrong level on when 30 darker.
   18. The single pass of #71: master, the whole reading, the reading of the JP LevelOcr PR and the single pass
       side by side by kind, then the single pass at each of SINGLE_PASS_THRESHOLDS with the JP model,
       its stable interval, every slot it reads wrong and the empty slots it reads text on,
       and the same with the model of the other servers, for reference only: the crops are in the JP font.

The data split of #71, dataset.py: research runs on the small data set alone, which is the tuning set;
the rest is held out, read only with --full, once the scheme is chosen.
"""
import argparse
import re
import time
from collections import OrderedDict

from module.level_ocr_test.dataset import (
    DOCK_LEVEL_WIDTH, HELD_OUT, TUNING, load_captures, load_cells, load_dock, load_held_out, narrow_dock,
    screenshot_of, split_of)
from module.level_ocr_test.detection import (
    CHANGED_SCHEMES, CROP_MARGIN, DETECTORS, DOT_MAX_HEIGHT, DOT_MIN_TOP, FALLBACK_CONDITIONS, FIXED, NO_DASH,
    OCCUPIED_COLUMNS, OCCUPIED_PIXELS, SCHEMES, TEMPLATE_MIN_SCORE, SchemeRecord,
    build_dock_templates, build_templates, count_digits,
    count_refined_digits, fallback_level, first_digits, get_reader, is_occupied, read_master, read_second,
    read_second_at_digits, read_single_pass, read_template, read_whole, run_scheme, save_templates)
from module.level_ocr_test.perturb import (
    BACKGROUND, BRIGHTNESS, SEED, SHIFT_X, SHIFT_Y, brighten, merge_runs, onset, perturbations)
from module.level_ocr_test.readings import SINGLE_PASS_THRESHOLD
from module.level_ocr_test.thresholds import stable_interval
from module.logger import logger

MAX_SLOWDOWN = 2


def groups_of(cells):
    """
    Returns:
        OrderedDict: Key the group, value its cells, in the order of cells.
    """
    groups = OrderedDict()
    for cell in cells:
        groups.setdefault(cell.group, []).append(cell)
    return groups


def digits_of(level):
    if level == 0:
        return 0
    return len(str(level))


RIGHT = 'right'
# Not 0 and not the correct level: Alas takes it as the level and checks it for an upgrade, the real risk
WRONG_LEVEL = 'wrong level'
# 0 for an occupied slot: Alas takes the slot as empty and skips the check, a safe failure
ZERO = 'zero'
OUTCOMES = (RIGHT, WRONG_LEVEL, ZERO)


def outcome(expected, value):
    """
    Args:
        expected (int): Correct level, 0 for an empty slot.
        value (int): Level a reading gives the slot.

    Returns:
        str: One of OUTCOMES. An empty slot read as a level is WRONG_LEVEL.
    """
    if value == expected:
        return RIGHT
    elif value == 0:
        return ZERO
    else:
        return WRONG_LEVEL


DIGIT_LABELS = ('empty', '1 digit', '2 digits', '3 digits')


def split_label(cell, by):
    """
    Args:
        cell (Cell):
        by (str): 'source', 'kind' or 'digits'.

    Returns:
        str: The part of the split the slot falls in.
    """
    if by == 'source':
        return cell.source
    elif by == 'kind':
        return cell.kind
    elif by == 'digits':
        return DIGIT_LABELS[digits_of(cell.expected)]
    else:
        raise ValueError('Unknown split: %s' % by)


def tally(rows, by):
    """
    Args:
        rows (list[tuple[Cell, int]]): Slots and the level a reading gives each.
        by (str): 'source' or 'kind', in the order they first come in rows,
            or 'digits' of the correct level, in the order of DIGIT_LABELS.

    Returns:
        OrderedDict: Key a part of the split with at least one slot,
            value a dict of the slots of each of OUTCOMES and 'total'.
    """
    counts = OrderedDict()
    if by == 'digits':
        for label in DIGIT_LABELS:
            counts[label] = None
    for cell, value in rows:
        label = split_label(cell, by)
        if counts.get(label) is None:
            counts[label] = OrderedDict((name, 0) for name in OUTCOMES + ('total',))
        counts[label][outcome(cell.expected, value)] += 1
        counts[label]['total'] += 1
    return OrderedDict((label, count) for label, count in counts.items() if count is not None)


PARTS = ('count_digits', 'is_occupied')


def part_output(part, image, threshold):
    """
    Args:
        part (str): One of PARTS.
        image (np.ndarray): RGB crop of one slot.
        threshold (Threshold): See thresholds.py.

    Returns:
        int | bool | None: What the part says of the slot.
    """
    if part == 'count_digits':
        return count_digits(image, threshold)
    elif part == 'is_occupied':
        return is_occupied(image, threshold)
    else:
        raise ValueError('Unknown part: %s' % part)


def part_truth(part, cell):
    """
    Returns:
        int | bool: What the part should say of the slot: its digits, or True if a ship is in it.
    """
    if part == 'count_digits':
        return digits_of(cell.expected)
    elif part == 'is_occupied':
        return cell.expected > 0
    else:
        raise ValueError('Unknown part: %s' % part)


def part_threshold(part, detector):
    """
    Args:
        part (str): One of PARTS.
        detector (Detector): One of DETECTORS.

    Returns:
        Threshold: The threshold of the detector the part runs with.
    """
    if part == 'count_digits':
        return detector.glyph
    elif part == 'is_occupied':
        return detector.occupied
    else:
        raise ValueError('Unknown part: %s' % part)


def sweep(cells, part, threshold):
    """
    Args:
        cells (list[Cell]):
        part (str): One of PARTS.
        threshold (Threshold): Swept over its VALUES.

    Returns:
        list[tuple[object, frozenset]]: Each value and the indexes in cells of the slots the part is right on at it.
    """
    rights = []
    for value in threshold.VALUES:
        at = threshold.at(value)
        right = []
        for index, cell in enumerate(cells):
            if part_output(part, cell.image, at) == part_truth(part, cell):
                right.append(index)
        rights.append((value, frozenset(right)))
    return rights


def percent(right, total):
    if total == 0:
        return '-'
    return '%d/%d (%.1f%%)' % (right, total, right / total * 100)


# Schemes run with every detector of DETECTORS: pixel_empty, the one scheme on is_occupied(),
# and digit_count_crop_text_fallback, the winner of #33, on count_digits(). The other schemes on count_digits(),
# digit_count, digit_count_crop and digit_count_crop_fallback, keep the fixed thresholds: #33 left them behind.
DETECTOR_SCHEMES = ('pixel_empty', 'digit_count_crop_text_fallback')
# Readings in the report: three references with no check, the schemes of detection.py with the fixed thresholds,
# then DETECTOR_SCHEMES with the other detectors, as scheme@detector
REFERENCES = ('master', 'whole', 'single_pass')
VARIANTS = tuple('%s@%s' % (scheme, detector) for detector in DETECTORS if detector != FIXED.name
                 for scheme in DETECTOR_SCHEMES)
CHECKED = SCHEMES + VARIANTS
NAMES = REFERENCES + CHECKED


def scheme_of(name):
    """
    Args:
        name (str): One of CHECKED.

    Returns:
        tuple[str, Detector]: The scheme and the detector it runs with.
    """
    if '@' in name:
        scheme, detector = name.split('@')
        return scheme, DETECTORS[detector]
    else:
        return name, FIXED


def run_all(cells, templates):
    """
    Args:
        cells (list[Cell]):
        templates (DockTemplates): For the schemes of #40. Each group is read with those
            that leave out the screenshot it is from.

    Returns:
        OrderedDict: Key one of NAMES, value a list of (cell, SchemeRecord), in the order of cells.
            The REFERENCES read once with no check, as passed records:
            'master' is LevelOcr of upstream master, 'whole' the first pass alone, as after_process gives it,
            'single_pass' the reading of #71 at SINGLE_PASS_THRESHOLD.
    """
    reader = get_reader()
    results = OrderedDict((name, []) for name in NAMES)
    for group in groups_of(cells).values():
        images = [cell.image for cell in group]
        for cell, (raw, value) in zip(group, read_master(images)):
            results['master'].append((cell, SchemeRecord(raw, True, None, value)))
        for cell, first in zip(group, read_whole(reader, images)):
            results['whole'].append((cell, SchemeRecord(first, True, None, reader.after_process(first))))
        for cell, (raw, value) in zip(group, read_single_pass(images)):
            results['single_pass'].append((cell, SchemeRecord(raw, True, None, value)))
        for name in CHECKED:
            scheme, detector = scheme_of(name)
            records = run_scheme(scheme, images, detector=detector,
                                 templates=templates.without(screenshot_of(group[0])))
            results[name] += list(zip(group, records))
    return results


def values_of(records):
    """
    Args:
        records (list[tuple[Cell, SchemeRecord]]): One value of run_all().

    Returns:
        list[tuple[Cell, int]]: Input of tally().
    """
    return [(cell, record.value) for cell, record in records]


def read_group(name, images, read_all_again=False, templates=None):
    """
    Args:
        name (str): One of NAMES.
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.
        read_all_again (bool): See run_scheme(). The REFERENCES have no second pass and ignore it.
        templates (dict[str, np.ndarray] | None): See run_scheme().
    """
    if name == 'master':
        read_master(images)
    elif name == 'whole':
        read_whole(get_reader(), images)
    elif name == 'single_pass':
        read_single_pass(images)
    else:
        scheme, detector = scheme_of(name)
        run_scheme(scheme, images, read_all_again=read_all_again, detector=detector, templates=templates)


class Timing:
    def __init__(self, groups, slots, mean, worst):
        """
        Args:
            groups (int): Screenshots timed.
            slots (int): Slots of each.
            mean (OrderedDict): Mean seconds per group, key one of NAMES.
            worst (OrderedDict): Seconds per group with every slot through the second pass, key one of CHECKED.
        """
        self.groups = groups
        self.slots = slots
        self.mean = mean
        self.worst = worst


def time_groups(groups, repeat, templates):
    """
    Args:
        groups (list[list[Cell]]): Groups of slots, all of one kind.
        repeat (int): Times to read every group with each reading.
        templates (DockTemplates): See run_all(). Averaging the glyphs is not timed:
            the templates of every group are made before the first reading.

    Returns:
        tuple[OrderedDict, OrderedDict]: Mean seconds per group, key one of NAMES,
            and the worst case, every slot through the second pass, key one of CHECKED.
    """
    images = [[cell.image for cell in group] for group in groups]
    chosen = [templates.without(screenshot_of(group[0])) for group in groups]
    runs = [(name, False) for name in NAMES] + [(name, True) for name in CHECKED]
    # Warm up the model and the templates, the first calls are several times slower
    for name, read_all_again in runs:
        read_group(name, images[0], read_all_again, chosen[0])
    costs = OrderedDict((run, 0.) for run in runs)
    # Readings take turns on each group, so a slower moment of the machine falls on all of them
    for _ in range(repeat):
        for group, group_templates in zip(images, chosen):
            for name, read_all_again in runs:
                start = time.perf_counter()
                read_group(name, group, read_all_again, group_templates)
                costs[name, read_all_again] += time.perf_counter() - start
    mean = OrderedDict()
    worst = OrderedDict()
    for (name, read_all_again), cost in costs.items():
        if read_all_again:
            worst[name] = cost / repeat / len(images)
        else:
            mean[name] = cost / repeat / len(images)
    return mean, worst


def accuracy_section(results, sources):
    lines = ['## Final accuracy by data source', '',
             '| reading | ' + ' | '.join(sources) + ' | all |',
             '| --- |' + ' --- |' * (len(sources) + 1)]
    for name, records in results.items():
        counts = tally(values_of(records), 'source')
        row = []
        for source in sources:
            row.append(percent(counts[source][RIGHT], counts[source]['total']))
        row.append(percent(sum(count[RIGHT] for count in counts.values()),
                           sum(count['total'] for count in counts.values())))
        lines.append('| %s | %s |' % (name, ' | '.join(row)))
    lines.append('')
    lines.append('`master` is LevelOcr of upstream master, which finds `L`; `whole` is the whole reading alone, '
                 'no check; `single_pass` is that of #71, the whole reading with the stock pre_process of `Ocr`, no check. '
                 'All three read a group in one model call, as LevelOcr does.')
    return lines


def outcomes_section(results, kinds):
    lines = ['## Wrong levels and zeros', '',
             'A wrong level is neither 0 nor the correct level, an empty slot read as a level among them: '
             'Alas takes it for the level and checks it for an upgrade. '
             'A zero is 0 on an occupied slot: Alas takes the slot as empty and skips the check, a safe failure.',
             '']
    errors = [cell for cell, record in results['master'] if record.first.startswith('error: ')]
    if errors:
        lines += ['`master` raised on %d slots, counted as zeros here; upstream master raises on the whole group, '
                  'e.g. %s slot %s.' % (len(errors), errors[0].group, errors[0].slot), '']
    else:
        lines += ['`master` raised on no slot.', '']
    head = []
    for kind in kinds + ['all']:
        head += ['%s wrong level' % kind, '%s zero' % kind]
    lines += ['| reading | ' + ' | '.join(head) + ' |', '| --- |' + ' --- |' * len(head)]
    for name, records in results.items():
        counts = tally(values_of(records), 'kind')
        row = []
        for kind in kinds:
            row += [str(counts[kind][WRONG_LEVEL]), str(counts[kind][ZERO])]
        row += [str(sum(count[WRONG_LEVEL] for count in counts.values())),
                str(sum(count[ZERO] for count in counts.values()))]
        lines.append('| %s | %s |' % (name, ' | '.join(row)))
    return lines


def digits_section(results, kinds):
    lines = ['## Accuracy by digits of the correct level', '']
    for kind in kinds:
        rows = [row for row in values_of(results['whole']) if row[0].kind == kind]
        labels = list(tally(rows, 'digits'))
        missing = [label for label in DIGIT_LABELS if label not in labels]
        lines += ['%s:' % kind.capitalize(), '']
        if missing:
            lines += ['No slot in the data is %s.' % ', '.join(missing), '']
        lines += [
                  '| reading | ' + ' | '.join(labels) + ' |', '| --- |' + ' --- |' * len(labels)]
        for name, records in results.items():
            counts = tally([row for row in values_of(records) if row[0].kind == kind], 'digits')
            row = []
            for label in labels:
                row.append(percent(counts[label][RIGHT], counts[label]['total']))
            lines.append('| %s | %s |' % (name, ' | '.join(row)))
        lines.append('')
    return lines


def wrong_section(results):
    lines = ['## Slots each reading got wrong']
    for name, records in results.items():
        wrong = [(cell, record) for cell, record in records if cell.expected != record.value]
        if wrong:
            lines.append('')
            lines.append('`%s`:' % name)
            lines += summarize_wrong(wrong, checked=name in CHECKED)
    return lines


def summarize_wrong(wrong, checked=True):
    """
    Group identical misreads of the same slot over several screenshots.

    Args:
        wrong (list[tuple[Cell, SchemeRecord]]):
        checked (bool): False for the REFERENCES, which read once with no check.

    Returns:
        list[str]: A Markdown line for each kind, with an example slot.
    """
    kinds = OrderedDict()
    for cell, record in wrong:
        key = (cell.source, cell.expected, record.first, record.passed, record.second, record.value,
               record.fallback)
        kinds.setdefault(key, []).append(cell)
    lines = []
    for (source, expected, first, passed, second, value, fallback), cells in kinds.items():
        if not checked:
            how = 'read %r' % first
        elif passed:
            how = 'first %r passed' % first
        else:
            how = 'first %r failed, second %r' % (first, second)
            if fallback:
                how += ', fell back to the first'
        lines.append('- %s, Lv.%s, %d slots: %s, gives %s, %s, e.g. %s slot %s' % (
            source, expected, len(cells), how, value, outcome(expected, value), cells[0].group, cells[0].slot))
    return lines


def timing_section(timings):
    """
    Args:
        timings (OrderedDict): Key a kind, value its Timing.
    """
    if not timings:
        return ['## Time per group', '', 'Not timed, `--repeat 0`: see the report of #38.']
    lines = ['## Time per group', '',
             'Each screenshot read by every reading in turn. Worst: every slot through the second pass. '
             'A scheme over %d times the whole reading in mean, on either kind, is out.' % MAX_SLOWDOWN]
    for kind, timing in timings.items():
        mean = timing.mean
        worst = timing.worst
        whole = mean['whole']
        lines += ['', '%s, %d screenshots of %d slots:' % (kind.capitalize(), timing.groups, timing.slots), '',
                  '| reading | mean ms | against whole | worst ms | against whole |',
                  '| --- | --- | --- | --- | --- |']
        for name, cost in mean.items():
            if name in worst:
                worst_cells = '%.2f | %.2f' % (worst[name] * 1000, worst[name] / whole)
            else:
                worst_cells = '- | -'
            lines.append('| %s | %.2f | %.2f | %s |' % (name, cost * 1000, cost / whole, worst_cells))
    return lines


def parts_section(cells):
    reader = get_reader()
    seconds = []
    for group in groups_of(cells).values():
        seconds += read_second(reader, [cell.image for cell in group])
    parts = OrderedDict()
    parts['is_occupied (ship / empty)'] = [
        (cell, is_occupied(cell.image), cell.expected > 0) for cell in cells]
    parts['count_digits (digits)'] = [
        (cell, count_digits(cell.image), digits_of(cell.expected)) for cell in cells]
    parts['second pass, cross_check (level)'] = [
        (cell, second[1], cell.expected) for cell, second in zip(cells, seconds)]
    parts['read_template (level)'] = [
        (cell, read_template(cell.image), str(cell.expected) if cell.expected else '') for cell in cells]
    lines = ['## Parts slot by slot', '',
             'Their rows and thresholds are measured on the JP sidebar slot; on a dock card they run unchanged.', '',
             '| part | right | empty slots right | wrong |', '| --- | --- | --- | --- |']
    details = []
    for name, rows in parts.items():
        right = sum(output == truth for _, output, truth in rows)
        empty = [(output, truth) for cell, output, truth in rows if cell.expected == 0]
        wrong = [(cell, output, truth) for cell, output, truth in rows if output != truth]
        lines.append('| %s | %s | %s | %d |' % (
            name, percent(right, len(rows)), percent(sum(o == t for o, t in empty), len(empty)), len(wrong)))
        kinds = OrderedDict()
        for cell, output, truth in wrong:
            kinds.setdefault((cell.source, cell.expected, output), []).append(cell)
        for (source, expected, output), kind in kinds.items():
            details.append('- %s: %s, Lv.%s, %d slots gave %r, e.g. %s slot %s' % (
                name, source, expected, len(kind), output, kind[0].group, kind[0].slot))
    return lines + [''] + details


def checks_section(results):
    whole = {id(cell): record.value for cell, record in results['whole']}
    lines = ['## Checks on the slots the whole reading got wrong', '',
             '| scheme | whole wrong, caught | whole wrong, passed | whole right, failed |', '| --- | --- | --- | --- |']
    for name in CHECKED:
        caught = missed = false_alarm = 0
        for cell, record in results[name]:
            whole_right = whole[id(cell)] == cell.expected
            if not whole_right and not record.passed:
                caught += 1
            elif not whole_right and record.passed:
                missed += 1
            elif whole_right and not record.passed:
                false_alarm += 1
        lines.append('| %s | %d | %d | %d |' % (name, caught, missed, false_alarm))
    return lines


def winner_section(results, timings):
    """
    Args:
        results (OrderedDict): Output of run_all().
        timings (OrderedDict): See timing_section().
    """
    if not timings:
        return ['## Winner', '', 'Not timed, `--repeat 0`: see the report of #38 for the time per group.']
    within = []
    for name in CHECKED:
        # The schemes of #39 are read beside the scheme they change in changes_section(), whether one
        # replaces it is not decided here: as they are they tie with it on accuracy and differ in time only
        if name in CHANGED_SCHEMES:
            continue
        slow = False
        for timing in timings.values():
            if timing.mean[name] / timing.mean['whole'] > MAX_SLOWDOWN:
                slow = True
        if not slow:
            within.append(name)
    if not within:
        return ['## Winner', '', 'No scheme is within %d times the whole reading.' % MAX_SLOWDOWN]

    def score(name):
        right = sum(cell.expected == record.value for cell, record in results[name])
        cost = sum(timing.mean[name] for timing in timings.values())
        return -right, cost

    winner = sorted(within, key=score)[0]
    return ['## Winner', '',
            'Within %d times the whole reading: %s. Highest final accuracy over all slots, '
            'ties to the faster: `%s`.' % (MAX_SLOWDOWN, ', '.join('`%s`' % name for name in within), winner)]


# Slots the fixed thresholds get wrong or barely right, listed by thresholds_section():
# the dark Lv.104 card of the #29 dock, page 5 slot 6 on its 5 screenshots: at GLYPH_WHITE only its '4' is a glyph;
# the empty slot of 12-4 fleet 1 slot 2 that the whole reading reads as '1', 11 screenshots over 3 runs:
#     count_digits() 0 at GLYPH_WHITE keeps digit_count_crop_text_fallback from taking the '1', None would not;
# the empty slots of #29 that count_digits() gives None at GLYPH_WHITE, 14 of them: text but no '.'.
DARK_104_CARDS = 'dark Lv.104 card, #29 dock page 5 slot 6'
# Run of the #29 dock, and the page and slot of the dark Lv.104 on it
DOCK_29_RUN = '20261207_153749'
DARK_104_CARD = ('5', 6)
EMPTY_READ_AS_1_SLOTS = 'empty slot read as \'1\', 12-4 fleet 1 slot 2'
EMPTY_READ_AS_1_RUNS = ('20261206_191139', '20261206_201053', '20261207_042652')
EMPTY_READ_AS_1_STAGE = '12-4 fleet 1 #'
EMPTY_READ_AS_1_SLOT = 2
BRIGHT_EMPTY_SLOTS = 'empty #29 slots with text but no \'.\' at 165'


def named_slots(cells):
    """
    Returns:
        OrderedDict: Key DARK_104_CARDS, EMPTY_READ_AS_1_SLOTS and BRIGHT_EMPTY_SLOTS,
            value their cells, empty if not in cells.
    """
    named = OrderedDict()
    # At 62 px only, as the run cropped it, so that the rows of #34 stay as they were
    named[DARK_104_CARDS] = [cell for cell in dock_cards(cells, (DARK_104_CARD,)) if cell.kind == 'dock']
    named[EMPTY_READ_AS_1_SLOTS] = []
    for cell in cells:
        # Run slots only: a group of the 25 screenshots is a file name, with no space
        run, _, screenshot = cell.group.partition(' ')
        if run in EMPTY_READ_AS_1_RUNS and screenshot.startswith(EMPTY_READ_AS_1_STAGE) \
                and cell.slot == EMPTY_READ_AS_1_SLOT:
            named[EMPTY_READ_AS_1_SLOTS].append(cell)
    named[BRIGHT_EMPTY_SLOTS] = [
        cell for cell in cells if cell.source == '#29' and cell.expected == 0 and count_digits(cell.image) is None]
    return named


# Cards of the #29 dock with the gold frame corner the whole reading read as a 4th digit at 62 px, #35:
# Lv.125 on page 1 slot 13, Lv.120 on page 2 slot 13 and page 3 slot 11, 5 screenshots each
FRAME_CORNER_CARDS = 'gold frame corner cards, #29 dock page 1 slot 13, page 2 slot 13, page 3 slot 11'
FRAME_CORNER_SLOTS = (('1', 13), ('2', 13), ('3', 11))


def dock_29_card(cell):
    """
    Returns:
        tuple[str, int] | None: Page and slot of a card of the #29 dock, at any crop width; None for any other slot.
    """
    match = re.match(r'%s (?:\d+px )?page (\d+) #\d+$' % DOCK_29_RUN, cell.group)
    if match and cell.kind.startswith('dock'):
        return match.group(1), cell.slot
    return None


def dock_cards(cells, cards):
    """
    Args:
        cells (list[Cell]):
        cards (tuple[tuple[str, int]]): Page and slot of cards of the #29 dock.

    Returns:
        list[Cell]: Those cards in cells, at any crop width, in the order of cells.
    """
    return [cell for cell in cells if dock_29_card(cell) in cards]


def frame_corner_cards(cells):
    """
    Returns:
        list[Cell]: The cards of FRAME_CORNER_SLOTS in cells, in their order.
    """
    return dock_cards(cells, FRAME_CORNER_SLOTS)


def count_outputs(outputs):
    """
    Args:
        outputs (list): Outputs of a part or a reading over some slots.

    Returns:
        str: Each output and how many gave it, in the order they first come, like '0 x11' or '1 x2, 3 x3'.
    """
    counts = OrderedDict()
    for output in outputs:
        counts[output] = counts.get(output, 0) + 1
    return ', '.join('%s x%d' % (output, count) for output, count in counts.items())


def crop_section(cells):
    """
    The dock crop of #35, the whole reading and the second pass of digit_count_crop_text_fallback apart,
    on the frame corner cards and the dark Lv.104, at each width of the dock in cells.
    """
    reader = get_reader()
    lines = ['## Dock crop, #35', '',
             'Each kind of dock card at each crop width: the whole reading, `count_digits()`, '
             'the second pass of `digit_count_crop_text_fallback` (`?` where it finds no digit, '
             '`-` where the card passed the check and was not read again), and the level the scheme gives.', '',
             '| cards | width | whole reading | count_digits | second pass | text_fallback |',
             '| --- | --- | --- | --- | --- | --- |']
    named = OrderedDict()
    named[FRAME_CORNER_CARDS] = FRAME_CORNER_SLOTS
    named[DARK_104_CARDS] = (DARK_104_CARD,)
    kinds = list(OrderedDict.fromkeys(cell.kind for cell in cells if cell.kind.startswith('dock')))
    for name, slots in named.items():
        for kind in kinds:
            cards = dock_cards([cell for cell in cells if cell.kind == kind], slots)
            if not cards:
                continue
            images = [cell.image for cell in cards]
            width = '%d px' % images[0].shape[1]
            records = run_scheme('digit_count_crop_text_fallback', images)
            columns = [
                [repr(raw) for raw in read_whole(reader, images)],
                [str(count_digits(image)) for image in images],
                ['-' if record.second is None else repr(record.second) for record in records],
                [str(record.value) for record in records],
            ]
            row = [count_outputs(outputs) for outputs in columns]
            lines.append('| %s, %d | %s | %s |' % (name, len(cards), width, ' | '.join(row)))
    return lines


TEXT_FALLBACK = 'digit_count_crop_text_fallback'


def no_dash_section(results, kinds):
    """
    The no-dash check of #38 against digit_count_crop_text_fallback: the slots each passes in one pass,
    the slots the check of digit_count has to stop, and every slot the two give different levels.
    """
    records = OrderedDict((name, results[name]) for name in (TEXT_FALLBACK, NO_DASH))
    lines = ['## No-dash check, #38', '',
             '`%s` passes the whole reading with no `-` when `after_process` gives 1 to 125 '
             'with as many digits as `count_digits()` counts; the rest as `%s`.' % (NO_DASH, TEXT_FALLBACK), '',
             '| reading | kind | passed in one pass | of them wrong |', '| --- | --- | --- | --- |']
    for name, rows in records.items():
        for kind in kinds:
            passed = [(cell, record) for cell, record in rows if cell.kind == kind and record.passed]
            total = sum(cell.kind == kind for cell, _ in rows)
            wrong = sum(cell.expected != record.value for cell, record in passed)
            lines.append('| %s | %s | %s | %d |' % (name, kind, percent(len(passed), total), wrong))

    whole = [(cell, record.first) for cell, record in results['whole']]
    named = OrderedDict()
    named['dropped digit: the whole reading has fewer digits than the level'] = [
        cell for cell, first in whole if 0 < len(first_digits(first)) < digits_of(cell.expected)]
    named['empty slots the whole reading reads as text'] = [
        cell for cell, first in whole if cell.expected == 0 and first != '']
    named[DARK_104_CARDS + ', every width'] = dock_cards(
        [cell for cell, _ in whole if cell.kind.startswith('dock')], (DARK_104_CARD,))
    lines += ['', 'Slot by slot. Passed: `o` in one pass, `x` read again; '
              'second: `?` where it finds no digit, `-` where not read again.', '',
              '| slots | reading | whole reading | passed | second pass | level |',
              '| --- | --- | --- | --- | --- | --- |']
    for label, cells in named.items():
        if not cells:
            lines.append('| %s | not in the data | | | | |' % label)
            continue
        ids = set(id(cell) for cell in cells)
        correct = ', '.join('Lv.%d' % level if level else 'empty'
                            for level in sorted(set(cell.expected for cell in cells)))
        for name, rows in records.items():
            chosen = [record for cell, record in rows if id(cell) in ids]
            columns = [
                [repr(record.first) for record in chosen],
                ['o' if record.passed else 'x' for record in chosen],
                ['-' if record.second is None else repr(record.second) for record in chosen],
                [str(record.value) for record in chosen],
            ]
            lines.append('| %s, %d, %s | %s | %s |' % (
                label, len(cells), correct, name, ' | '.join(count_outputs(outputs) for outputs in columns)))

    differ = [(cell, old, new) for (cell, old), (_, new) in zip(records[TEXT_FALLBACK], records[NO_DASH])
              if old.value != new.value]
    lines += ['', 'Slots the two give different levels: %d.' % len(differ)]
    kinds_of = OrderedDict()
    for cell, old, new in differ:
        key = (cell.source, cell.expected, old.value, new.first, new.passed, new.second, new.value)
        kinds_of.setdefault(key, []).append(cell)
    for (source, expected, old, first, passed, second, new), cells in kinds_of.items():
        lines.append('- %s, Lv.%s, %d slots: %s %s, %s %s (first %r, passed %s, second %r), e.g. %s slot %s' % (
            source, expected, len(cells), TEXT_FALLBACK, old, NO_DASH, new, first, passed, second,
            cells[0].group, cells[0].slot))
    return lines


def tally_outputs(cells, part, threshold):
    """
    Returns:
        str: Each output of the part over the cells and how many gave it, like '0 x11' or '1 x2, 3 x3'.
    """
    return count_outputs([part_output(part, cell.image, threshold) for cell in cells])


def thresholds_section(tuning, cells):
    """
    Args:
        tuning (list[Cell]): The data of #28, load_cells(), the only slots the thresholds are tuned on.
        cells (list[Cell]): Every slot of the run.
    """
    lines = ['## Thresholds, #34', '',
             'Each threshold swept on the %d slots of #28 alone, never the #29 sidebar or dock. '
             'Stable interval: the widest run of values that gets the most of them right, '
             'counted, not checked slot by slot; "same slots" says whether the very same slots are right '
             'at every value of it. The value used is its middle, but for fixed, kept at 165 and 160. '
             'A part is right on a slot when `count_digits()` gives the digits of the correct level, '
             '0 on an empty slot, and when `is_occupied()` tells a ship from an empty slot.' % len(tuning), '',
             '| part | detector | value used | stable interval | same slots | runs at that count '
             '| tuning right at the value |',
             '| --- | --- | --- | --- | --- | --- | --- |']
    for part in PARTS:
        for detector in DETECTORS.values():
            threshold = part_threshold(part, detector)
            rights = sweep(tuning, part, threshold)
            interval = stable_interval([(value, len(right)) for value, right in rights])
            edge = ''
            if interval.low == threshold.VALUES[0] or interval.high == threshold.VALUES[-1]:
                edge = ', at the edge of the sweep %s to %s' % (threshold.VALUES[0], threshold.VALUES[-1])
            inside = set(right for value, right in rights if interval.low <= value <= interval.high)
            if len(inside) == 1:
                same = 'yes'
            else:
                same = 'no'
            right = len(dict(rights)[threshold.value])
            lines.append('| %s | %s | %s | %s to %s, %d right%s | %s | %d | %s |' % (
                part, detector.name, threshold, interval.low, interval.high, interval.right, edge, same,
                interval.runs, percent(right, len(tuning))))

    sources = list(OrderedDict.fromkeys(cell.source for cell in cells))
    lines += ['', '### Parts at each detector, slot by slot, by data source', '',
              '| part | detector | ' + ' | '.join(sources) + ' | empty slots |',
              '| --- | --- |' + ' --- |' * (len(sources) + 1)]
    for part in PARTS:
        for detector in DETECTORS.values():
            threshold = part_threshold(part, detector)
            right = OrderedDict((source, [0, 0]) for source in sources + ['empty'])
            for cell in cells:
                ok = part_output(part, cell.image, threshold) == part_truth(part, cell)
                keys = [cell.source]
                if cell.expected == 0:
                    keys.append('empty')
                for key in keys:
                    right[key][0] += ok
                    right[key][1] += 1
            lines.append('| %s | %s | %s |' % (
                part, detector.name, ' | '.join(percent(ok, total) for ok, total in right.values())))

    lines += ['', '### Slots the fixed thresholds get wrong or barely right', '',
              '`count_digits()` gives the digits, None for text with no `.`; `is_occupied()` True for a ship.', '',
              '| slots | correct | part | ' + ' | '.join(DETECTORS) + ' |',
              '| --- | --- | --- |' + ' --- |' * len(DETECTORS)]
    for name, named in named_slots(cells).items():
        if not named:
            lines.append('| %s | not in the data |%s' % (name, ' |' * (len(DETECTORS) + 1)))
            continue
        correct = ', '.join('Lv.%d' % level if level else 'empty'
                            for level in sorted(set(cell.expected for cell in named)))
        for part in PARTS:
            row = []
            for detector in DETECTORS.values():
                threshold = part_threshold(part, detector)
                row.append(tally_outputs(named, part, threshold))
            lines.append('| %s, %d | %s | %s | %s |' % (name, len(named), correct, part, ' | '.join(row)))
    return lines


def interval_row(name, used, values, rights, total):
    """
    Args:
        name (str): The parameter.
        used (int): Its value in detection.py or dataset.py.
        values (list): The values swept, from low to high.
        rights (list[frozenset]): The slots right at each value.
        total (int): Slots swept on.

    Returns:
        str: A row of the table of coordinates_section().
    """
    interval = stable_interval([(value, len(right)) for value, right in zip(values, rights)])
    edge = ''
    if interval.low == values[0] or interval.high == values[-1]:
        edge = ', at the edge of the sweep %s to %s' % (values[0], values[-1])
    inside = set(right for value, right in zip(values, rights) if interval.low <= value <= interval.high)
    if len(inside) == 1:
        same = 'yes'
    else:
        same = 'no'
    right = len(rights[values.index(used)])
    return '| %s | %s | %s to %s, %d right%s | %s | %d | %s |' % (
        name, used, interval.low, interval.high, interval.right, edge, same, interval.runs, percent(right, total))


def part_rights(cells, parameter, value):
    """
    Args:
        cells (list[Cell]):
        parameter (str): One of the sweeps of coordinates_section().
        value (int): Its value.

    Returns:
        frozenset: Indexes in cells of the slots the part is right on with the parameter at the value.
    """
    right = []
    for index, cell in enumerate(cells):
        if parameter == 'count_digits DOT_MAX_HEIGHT':
            ok = count_digits(cell.image, dot_max_height=value) == digits_of(cell.expected)
        elif parameter == 'count_digits DOT_MIN_TOP':
            ok = count_digits(cell.image, dot_min_top=value) == digits_of(cell.expected)
        elif parameter == 'is_occupied OCCUPIED_PIXELS':
            ok = is_occupied(cell.image, pixels=value) == (cell.expected > 0)
        elif parameter == 'is_occupied OCCUPIED_COLUMNS':
            ok = is_occupied(cell.image, columns=value) == (cell.expected > 0)
        else:
            raise ValueError('Unknown parameter: %s' % parameter)
        if ok:
            right.append(index)
    return frozenset(right)


def second_pass_rights(cells, margin):
    """
    Args:
        cells (list[Cell]):
        margin (int): See read_second_at_digits().

    Returns:
        frozenset: Indexes in cells of the occupied slots read_second_at_digits() reads right with the margin.
    """
    reader = get_reader()
    right = []
    indexes = OrderedDict()
    for index, cell in enumerate(cells):
        indexes.setdefault(cell.group, []).append(index)
    for group in indexes.values():
        results = read_second_at_digits(reader, [cells[index].image for index in group], margin=margin)
        for index, (_, level) in zip(group, results):
            if cells[index].expected > 0 and level == cells[index].expected:
                right.append(index)
    return frozenset(right)


DOCK_WIDTHS = list(range(50, 63))
COORDINATES_HEAD = ['| parameter | value used | stable interval | same slots | runs at that count '
                    '| right at the value |', '| --- | --- | --- | --- | --- | --- |']


def coordinates_section(tuning, dock):
    """
    Args:
        tuning (list[Cell]): The tuning set, the only slots the sidebar coordinates are swept on.
        dock (list[Cell]): The dock cards as the runs cropped them, 62 px, held out.
    """
    lines = ['## Coordinates, #36', '',
             'Each coordinate and count of the detection parts swept alone, the others as they are, '
             'on the %d slots of the tuning set. Columns as in "Thresholds, #34". '
             'A part is right as there; the crop margin of the second pass of `digit_count_crop` is right '
             'on an occupied slot it reads the level of.' % len(tuning), ''] + COORDINATES_HEAD

    sweeps = [
        ('count_digits DOT_MAX_HEIGHT', DOT_MAX_HEIGHT, list(range(1, 13))),
        ('count_digits DOT_MIN_TOP', DOT_MIN_TOP, list(range(0, 17))),
        ('is_occupied OCCUPIED_PIXELS', OCCUPIED_PIXELS, list(range(1, 101))),
        ('is_occupied OCCUPIED_COLUMNS', OCCUPIED_COLUMNS, list(range(1, 41))),
    ]
    for name, used, values in sweeps:
        rights = [part_rights(tuning, name, value) for value in values]
        lines.append(interval_row(name, used, values, rights, len(tuning)))
    margins = list(range(0, 7))
    occupied = sum(cell.expected > 0 for cell in tuning)
    lines.append(interval_row('second pass CROP_MARGIN, occupied slots', CROP_MARGIN, margins,
                              [second_pass_rights(tuning, margin) for margin in margins], occupied))

    lines += ['', 'The sidebar grid itself, `Level._lv_grid()`, 1 px off: see the shifts in "Perturbations, #36".']
    if not dock:
        lines += ['', 'Dock crop width: no dock card in the data.']
        return lines
    rights = []
    for width in DOCK_WIDTHS:
        narrowed = narrow_dock(dock, width)
        records = []
        for group in groups_of(narrowed).values():
            records += list(zip(group, run_scheme(TEXT_FALLBACK, [cell.image for cell in group])))
        rights.append(frozenset(index for index, (cell, record) in enumerate(records)
                                if record.value == cell.expected))
    lines += ['', 'Dock crop width, `DOCK_LEVEL_WIDTH`, by the final level of `%s` on the %d dock cards. '
              'Held-out data: the dock has no tuning set, and #35 set the width on the #29 dock '
              'before the split; the #31 dock is the first unseen.' % (TEXT_FALLBACK, len(dock)),
              ''] + COORDINATES_HEAD + [
              interval_row('dock DOCK_LEVEL_WIDTH', DOCK_LEVEL_WIDTH, DOCK_WIDTHS, rights, len(dock))]
    return lines


def fallback_rows(records, condition):
    """
    Args:
        records (list[tuple[Cell, SchemeRecord]]): Of a scheme of TEXT_FALLBACK_SCHEMES, one value of run_all().
        condition (str): One of FALLBACK_CONDITIONS.

    Returns:
        list[tuple[Cell, int]]: Input of tally(), the level of each slot with that fallback condition.
    """
    return [(cell, fallback_level(record, cell.image, condition)) for cell, record in records]


def fallback_errors(rows):
    """
    Args:
        rows (list[tuple[Cell, int]]): Output of fallback_rows().

    Returns:
        str: Wrong levels / zeros over the slots.
    """
    wrong = sum(outcome(cell.expected, value) == WRONG_LEVEL for cell, value in rows)
    zero = sum(outcome(cell.expected, value) == ZERO for cell, value in rows)
    return '%d / %d' % (wrong, zero)


def fallback_differences(records):
    """
    Args:
        records (list[tuple[Cell, SchemeRecord]]): As fallback_rows().

    Returns:
        list[str]: A Markdown line for each kind of slot the conditions give different levels, with an example slot.
    """
    # One list of levels for each condition, then one tuple of them for each slot
    levels = []
    for condition in FALLBACK_CONDITIONS:
        levels.append([value for _, value in fallback_rows(records, condition)])
    kinds = OrderedDict()
    for (cell, record), values in zip(records, zip(*levels)):
        if len(set(values)) > 1:
            key = (cell.source, cell.expected, record.first, record.second, count_digits(cell.image),
                   is_occupied(cell.image), values)
            kinds.setdefault(key, []).append(cell)
    lines = []
    for (source, expected, first, second, digits, occupied, values), cells in kinds.items():
        lines.append('- %s, Lv.%s, %d slots: first %r, second %r, count_digits %s, is_occupied %s, gives %s, '
                     'e.g. %s slot %s' % (
                         source, expected, len(cells), first, second, digits, occupied,
                         ', '.join('%s %d' % pair for pair in zip(FALLBACK_CONDITIONS, values)),
                         cells[0].group, cells[0].slot))
    return lines


def fallback_section(results, kinds, perturbed):
    """
    The fallback conditions of #30 on the two text fallback schemes: wrong levels and zeros with each
    of FALLBACK_CONDITIONS, on the slots as they are by kind and under each perturbation,
    and the slots the conditions give different levels.

    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        kinds (list[str]): Kinds of slot in the data.
        perturbed (OrderedDict): Key a Perturbation, value the output of run_all() on the perturbed slots.
            Empty without --perturb.
    """
    lines = ['## Fallback condition, #30', '',
             'When may a slot whose second pass gave 0 take its whole reading: `%s` if `count_digits()` is not 0, '
             'as the schemes run; `%s` if it is neither 0 nor None; `%s` if `is_occupied()` finds a ship. '
             'Each worked out from the records of the scheme, the check and the second pass being the same. '
             'Each cell: wrong levels / zeros.' % FALLBACK_CONDITIONS, '',
             '| reading | condition | ' + ' | '.join(kinds) + ' | all |', '| --- | --- |' + ' --- |' * (len(kinds) + 1)]
    for name in (TEXT_FALLBACK, NO_DASH):
        for condition in FALLBACK_CONDITIONS:
            rows = fallback_rows(results[name], condition)
            row = [fallback_errors([(cell, value) for cell, value in rows if cell.kind == kind]) for kind in kinds]
            lines.append('| %s | %s | %s | %s |' % (name, condition, ' | '.join(row), fallback_errors(rows)))
    for name in (TEXT_FALLBACK, NO_DASH):
        differences = fallback_differences(results[name])
        lines += ['', '`%s`, slots the conditions give different levels, as they are: %d kinds.'
                  % (name, len(differences))] + differences
    if not perturbed:
        return lines

    lines += ['', 'Under each perturbation of #36, over all %d slots:' % len(results['whole']), '',
              '| reading | condition | ' + ' | '.join(
                  '%s %s' % (perturbation.kind, perturbation.name) for perturbation in perturbed) + ' |',
              '| --- | --- |' + ' --- |' * len(perturbed)]
    for name in (TEXT_FALLBACK, NO_DASH):
        for condition in FALLBACK_CONDITIONS:
            row = [fallback_errors(fallback_rows(rows[name], condition)) for rows in perturbed.values()]
            lines.append('| %s | %s | %s |' % (name, condition, ' | '.join(row)))
    for name in (TEXT_FALLBACK, NO_DASH):
        for perturbation, rows in perturbed.items():
            differences = fallback_differences(rows[name])
            if not differences:
                continue
            lines += ['', '`%s`, %s %s, slots the conditions give different levels: %d kinds.'
                      % (name, perturbation.kind, perturbation.name, len(differences))]
            lines += differences[:MAX_KINDS]
            if len(differences) > MAX_KINDS:
                lines.append('- and %d more kinds' % (len(differences) - MAX_KINDS))
    return lines


def errors_of(results):
    """
    Returns:
        OrderedDict: Key one of NAMES, value (wrong levels, zeros) over every slot.
    """
    errors = OrderedDict()
    for name, records in results.items():
        wrong = zero = 0
        for cell, record in records:
            result = outcome(cell.expected, record.value)
            if result == WRONG_LEVEL:
                wrong += 1
            elif result == ZERO:
                zero += 1
        errors[name] = (wrong, zero)
    return errors


def perturbation_section(results, perturbed):
    """
    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        perturbed (OrderedDict): Key a Perturbation, value the output of run_all() on the perturbed slots.
    """
    base = errors_of(results)
    errors = OrderedDict((perturbation, errors_of(rows)) for perturbation, rows in perturbed.items())
    lines = ['## Perturbations, #36', '',
             'Every slot perturbed and read again with every reading, `perturb.py`. Each cell: wrong levels / zeros '
             'over all %d slots; 0 is the slots as they are. '
             'Brightness adds the delta to every channel of every pixel. '
             'A shift moves the crop 1 px, the row or column moved in repeating the edge: the runs saved crops only. '
             'The background puts the text of each occupied sidebar slot on the empty sidebar slot '
             'of another screenshot, seed %d; empty slots and dock cards stay as they are.'
             % (len(results['whole']), SEED)]
    tables = OrderedDict()
    tables['Brightness'] = (BRIGHTNESS,)
    tables['Shift'] = (SHIFT_X, SHIFT_Y)
    tables['Background'] = (BACKGROUND,)
    for title, kinds in tables.items():
        chosen = [perturbation for perturbation in errors if perturbation.kind in kinds]
        if not chosen:
            continue
        darker = [perturbation for perturbation in chosen
                  if perturbation.kind == BRIGHTNESS and perturbation.magnitude < 0]
        rest = [perturbation for perturbation in chosen if perturbation not in darker]
        # Darker from the largest delta, so the columns run from -90 to +90
        columns = [(perturbation.name, errors[perturbation]) for perturbation in darker[::-1]]
        columns.append(('0', base))
        columns += [(perturbation.name, errors[perturbation]) for perturbation in rest]
        lines += ['', '%s:' % title, '',
                  '| reading | ' + ' | '.join(name for name, _ in columns) + ' |',
                  '| --- |' + ' --- |' * len(columns)]
        for name in results:
            lines.append('| %s | %s |' % (name, ' | '.join('%d / %d' % column[name] for _, column in columns)))
    return lines


def new_errors(results, rows):
    """
    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        rows (OrderedDict): Output of run_all() on the same slots perturbed, in the same order.

    Returns:
        OrderedDict: Key one of NAMES, value a dict, key WRONG_LEVEL and ZERO,
            value the (cell, record) of the perturbed slots with that outcome that the slots as they are do not have.
    """
    errors = OrderedDict()
    for name, records in results.items():
        new = {WRONG_LEVEL: [], ZERO: []}
        for (cell, record), (_, changed) in zip(records, rows[name]):
            before = outcome(cell.expected, record.value)
            after = outcome(cell.expected, changed.value)
            if after != before and after in new:
                new[after].append((cell, changed))
        errors[name] = new
    return errors


def failures_section(results, perturbed):
    """
    The known failures: the magnitude each reading starts to fail at, and the slots it fails on.
    """
    new = OrderedDict((perturbation, new_errors(results, rows)) for perturbation, rows in perturbed.items())
    darker = [p for p in new if p.kind == BRIGHTNESS and p.magnitude < 0]
    brighter = [p for p in new if p.kind == BRIGHTNESS and p.magnitude > 0]
    others = [p for p in new if p.kind != BRIGHTNESS]
    lines = ['## Known failures, #36', '',
             'Slot by slot against the slots as they are: a new wrong level is a slot the perturbation gives '
             'a wrong level that it did not have, a new zero likewise. Brightness: the smallest delta with '
             'a new wrong level, or a new zero; `-` if none up to %s. Shifts and background: each with any, '
             'as new wrong levels / new zeros.' % ', '.join(p.name for p in darker[-1:] + brighter[-1:]), '',
             '| reading | darker, wrong level from | darker, zero from | brighter, wrong level from '
             '| brighter, zero from | shifts and background |', '| --- | --- | --- | --- | --- | --- |']

    def start(chosen, name, which):
        found = onset([(p.magnitude, len(new[p][name][which])) for p in chosen], 0)
        if found is None:
            return '-'
        return '%+d' % found

    for name in results:
        added = []
        for p in others:
            wrong = len(new[p][name][WRONG_LEVEL])
            zero = len(new[p][name][ZERO])
            if wrong > 0 or zero > 0:
                added.append('%s %d / %d' % (p.name, wrong, zero))
        if not added:
            added = ['-']
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            name, start(darker, name, WRONG_LEVEL), start(darker, name, ZERO),
            start(brighter, name, WRONG_LEVEL), start(brighter, name, ZERO), ', '.join(added)))

    for which in (WRONG_LEVEL, ZERO):
        lines += ['', '### New %ss of the schemes' % which, '',
                  'For `master`, `whole`, `%s` and `%s`: the slots of each new %s, '
                  'grouped as in "Slots each reading got wrong"; at most %d kinds each.'
                  % (TEXT_FALLBACK, NO_DASH, which, MAX_KINDS)]
        for name in ('master', 'whole', TEXT_FALLBACK, NO_DASH):
            for perturbation, errors in new.items():
                chosen = errors[name][which]
                if not chosen:
                    continue
                summary = summarize_wrong(chosen, checked=name in CHECKED)
                lines += ['', '`%s`, %s %s, %d slots:' % (name, perturbation.kind, perturbation.name, len(chosen))]
                lines += summary[:MAX_KINDS]
                if len(summary) > MAX_KINDS:
                    lines.append('- and %d more kinds' % (len(summary) - MAX_KINDS))
    return lines


MAX_KINDS = 8
# Deltas of the sweep of named_sweep_section(), by steps of 1
NAMED_DELTAS = list(range(-100, 101))


def named_sweep_section(cells):
    """
    The slots of "Slots the fixed thresholds get wrong or barely right", at each width of the dock,
    brightened by every delta of NAMED_DELTAS: count_digits() at 165, the whole reading,
    and digit_count_crop_text_fallback and its no-dash check, neighbouring deltas with the same outputs merged.
    """
    reader = get_reader()
    named = named_slots(cells)
    sets = OrderedDict()
    sets[EMPTY_READ_AS_1_SLOTS] = named[EMPTY_READ_AS_1_SLOTS]
    for kind in OrderedDict.fromkeys(cell.kind for cell in cells if cell.kind.startswith('dock')):
        sets['%s, %s' % (DARK_104_CARDS, kind)] = [
            cell for cell in dock_cards(cells, (DARK_104_CARD,)) if cell.kind == kind]
    sets[BRIGHT_EMPTY_SLOTS] = named[BRIGHT_EMPTY_SLOTS]
    lines = ['### Named slots by brightness, steps of 1', '',
             'Each delta from %d to %+d added to every pixel. Each cell: the outputs and how many slots gave each; '
             'the first column pairs the `count_digits()` of a slot, None for text with no `.`, '
             'with its whole reading. '
             'Schemes: `passed` `o` in one pass, `x` read again; '
             'then the second pass, `?` no digit, `-` not read again; '
             'then the level.' % (NAMED_DELTAS[0], NAMED_DELTAS[-1]), '',
             '| slots | delta | count_digits and whole reading, slot by slot | %s | %s |' % (TEXT_FALLBACK, NO_DASH),
             '| --- | --- | --- | --- | --- |']

    def scheme_outputs(records):
        return '%s; %s; %s' % (
            count_outputs(['o' if record.passed else 'x' for record in records]),
            count_outputs(['-' if record.second is None else repr(record.second) for record in records]),
            count_outputs([record.value for record in records]))

    for label, chosen in sets.items():
        if not chosen:
            lines.append('| %s | not in the data | | | |' % label)
            continue
        correct = ', '.join('Lv.%d' % level if level else 'empty'
                            for level in sorted(set(cell.expected for cell in chosen)))
        rows = []
        for delta in NAMED_DELTAS:
            images = [brighten(cell.image, delta) for cell in chosen]
            pairs = ['%s %r' % (count_digits(image), raw) for image, raw in zip(images, read_whole(reader, images))]
            row = (count_outputs(pairs),
                   scheme_outputs(run_scheme(TEXT_FALLBACK, images)),
                   scheme_outputs(run_scheme(NO_DASH, images)))
            rows.append((delta, ' | '.join(row)))
        for low, high, output in merge_runs(rows):
            if low == high:
                span = '%+d' % low
            else:
                span = '%+d to %+d' % (low, high)
            lines.append('| %s, %d, %s | %s | %s |' % (label, len(chosen), correct, span, output))
    return lines


# Perturbations the fixed thresholds are swept again on, by name
RESWEPT = ('-60', '-30', '+30', '+60', 'x-1', 'x+1', 'y-1', 'y+1', 'swapped')


def resweep_section(perturbed_tuning):
    """
    Args:
        perturbed_tuning (OrderedDict): Key a Perturbation, value the tuning set perturbed.
    """
    lines = ['### Fixed thresholds swept again on the perturbed tuning set', '',
             'As "Thresholds, #34", on the tuning set perturbed; is 165 / 160 still in the stable interval.', '',
             '| part | perturbation | stable interval | value used inside | right at the value |',
             '| --- | --- | --- | --- | --- |']
    for part in PARTS:
        threshold = part_threshold(part, FIXED)
        for perturbation, cells in perturbed_tuning.items():
            rights = sweep(cells, part, threshold)
            interval = stable_interval([(value, len(right)) for value, right in rights])
            if interval.low <= threshold.value <= interval.high:
                inside = 'yes'
            else:
                inside = 'no'
            lines.append('| %s | %s %s | %s to %s, %d right | %s | %s |' % (
                part, perturbation.kind, perturbation.name, interval.low, interval.high, interval.right, inside,
                percent(len(dict(rights)[threshold.value]), len(cells))))
    return lines


# Perturbations a screen may show, #39: a ship dimmed or lit a little, a grid 1 px off.
# The larger deltas and the swapped background are there to find where a reading breaks.
LIKELY = ('-15', '+15', '+30', 'x-1', 'x+1', 'y-1', 'y+1')


def error_totals(perturbed, names):
    """
    Args:
        perturbed (OrderedDict): Key the name of a perturbation, value a dict, key a reading,
            value its (wrong levels, zeros) under it, as errors_of() gives them.
        names (tuple[str]): Perturbations to sum over; those not run are left out.

    Returns:
        OrderedDict: Key a reading, value (wrong levels, zeros) summed over the perturbations.
    """
    totals = OrderedDict()
    for name, errors in perturbed.items():
        if name not in names:
            continue
        for reading, (wrong, zero) in errors.items():
            before = totals.get(reading, (0, 0))
            totals[reading] = (before[0] + wrong, before[1] + zero)
    return totals


def changes_section(results, perturbed):
    """
    The schemes of #39 beside the no-dash scheme they change.

    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        perturbed (OrderedDict): Key a Perturbation, value the output of run_all() on the perturbed slots.
            Empty without --perturb.
    """
    names = (NO_DASH,) + tuple(CHANGED_SCHEMES)
    base = errors_of(results)
    errors = OrderedDict((perturbation.name, errors_of(rows)) for perturbation, rows in perturbed.items())
    likely = error_totals(errors, LIKELY)
    every = error_totals(errors, tuple(errors))
    lines = ['## Changes, #39', '',
             '`%s` and the schemes that change it, `CHANGED_SCHEMES` of `detection.py`. '
             'Each cell: wrong levels / zeros over all %d slots. Likely: summed over %s. All: over the %d run. '
             'Another level: slots as they are that the scheme gives another level than `%s`.'
             % (NO_DASH, len(results[NO_DASH]), ', '.join(LIKELY), len(errors), NO_DASH), '',
             '| reading | as they are | likely perturbations | all perturbations run | another level |',
             '| --- | --- | --- | --- | --- |']
    different = OrderedDict()
    for name in names:
        different[name] = [(cell, record, changed) for (cell, record), (_, changed)
                           in zip(results[NO_DASH], results[name]) if record.value != changed.value]
        cells = ['%d / %d' % base[name]]
        for totals in (likely, every):
            if totals:
                cells.append('%d / %d' % totals[name])
            else:
                cells.append('not run')
        lines.append('| %s | %s | %d |' % (name, ' | '.join(cells), len(different[name])))
    for name, slots in different.items():
        if not slots:
            continue
        lines += ['', '`%s`, another level as they are:' % name, '']
        for cell, record, changed in slots:
            lines.append('- %s slot %d, Lv.%d: %d, `%s` %d' % (
                cell.group, cell.slot, cell.expected, changed.value, NO_DASH, record.value))
    return lines


# Schemes of #40 and what they are read beside: the chosen scheme, and the scheme the templates are added to
TEMPLATE_BASE = 'no_dash_refined_veto'
TEMPLATE_SCHEMES = ('no_dash_refined_veto_template', 'no_dash_refined_veto_template_check')
# Schemes of #41, each the scheme of TEMPLATE_SCHEMES at its place with TEMPLATE_MIN_SCORE
MIN_SCORE_SCHEMES = ('no_dash_refined_veto_template_min', 'no_dash_refined_veto_template_check_min')
TEMPLATE_NAMES = (NO_DASH, TEMPLATE_BASE) + TEMPLATE_SCHEMES + MIN_SCORE_SCHEMES
# Lowest scores compared in the report of #41, TEMPLATE_MIN_SCORE in the middle
MIN_SCORE_BOUNDS = (0.55, 0.60, 0.65, 0.70, 0.75)
# Perturbations the dark Lv.104 is listed under, #29: both are in LIKELY
DARK_104_PERTURBATIONS = ('-15', 'x-1')
# Digits of a score list shown, the best first
MAX_SCORES = 3
# Perturbation the templates of #40 add wrong levels under that TEMPLATE_BASE has none of, Lv.76 as 41 or 81
DARKER = '-30'


def more_wrong_levels(chosen, rows):
    """
    Args:
        chosen (list[tuple[Cell, SchemeRecord]]): Of the chosen scheme, one value of run_all().
        rows (list[tuple[Cell, SchemeRecord]]): Of another scheme over the same slots, in the same order.

    Returns:
        list[tuple[Cell, SchemeRecord, SchemeRecord]]: The slots the other scheme gives a wrong level
            and the chosen one does not, with the record of the chosen scheme, then of the other.
    """
    more = []
    for (cell, record), (_, other) in zip(chosen, rows):
        if outcome(cell.expected, other.value) == WRONG_LEVEL \
                and outcome(cell.expected, record.value) != WRONG_LEVEL:
            more.append((cell, record, other))
    return more


def card_of(cell):
    """
    Returns:
        str: The card or slot over its screenshots, like '20261208_225710 61px page 3 slot 0'.
    """
    return '%s slot %d' % (re.sub(r' #\d+$', '', cell.group), cell.slot)


def template_text(record):
    """
    Returns:
        str: What the templates read on the slot, 'not matched' if the scheme did not use them on it.
    """
    if record.template is None:
        return 'not matched'
    return repr(record.template.text)


def template_scores(record):
    """
    Returns:
        str: The best MAX_SCORES digits of each run the templates matched, like '4 0.71, 7 0.69, 1 0.40; ...'.
    """
    if record.template is None:
        return '-'
    runs = []
    for scores in record.template.scores:
        runs.append(', '.join('%s %.2f' % (digit, score) for digit, score in list(scores.items())[:MAX_SCORES]))
    return '; '.join(runs) or '-'


def outcome_counts(rows):
    """
    Returns:
        str: 'right / wrong levels / zeros' of the rows.
    """
    counts = OrderedDict((name, 0) for name in OUTCOMES)
    for cell, record in rows:
        counts[outcome(cell.expected, record.value)] += 1
    return ' / '.join(str(count) for count in counts.values())


def templates_section(results, perturbed, templates):
    """
    The schemes of #40 beside the chosen scheme and the scheme they add the templates to.

    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        perturbed (OrderedDict): Key a Perturbation, value the output of run_all() on the perturbed slots.
            Empty without --perturb.
        templates (DockTemplates): The templates the schemes ran with.
    """
    cells = [cell for cell, _ in results[NO_DASH]]
    glyphs = ', '.join('`%s` %d' % (digit, templates.count(digit)) for digit in '0123456789')
    lines = ['## Dock templates, #40', '',
             '`%s`, the chosen scheme, `%s`, and the two schemes that add the dock templates to it: '
             '`%s` takes the level of the templates for a dock card left at 0, if they read as many digits '
             'as counted; `%s` also gives 0 for a level the templates read otherwise. `%s` and `%s`, #41, '
             'are those two with the templates reading no level when a digit scores under %.2f. Sidebar slots '
             'are read as `%s` reads them.' % (
                 NO_DASH, TEMPLATE_BASE, TEMPLATE_SCHEMES[0], TEMPLATE_SCHEMES[1], MIN_SCORE_SCHEMES[0],
                 MIN_SCORE_SCHEMES[1], TEMPLATE_MIN_SCORE, TEMPLATE_BASE), '',
             'Templates: the average grey glyph of each digit, cut with `refined_digit_runs()` from the dock cards '
             'as the runs cropped them, 62 px, not perturbed. Glyphs: %s. A screenshot is read with templates '
             'that leave out its own glyphs, at both widths and under every perturbation. The other screenshots '
             'of the same page still have the same cards in them, so the templates have seen each card: '
             'the numbers are optimistic.' % glyphs]
    for by, title in (('source', 'By source'), ('digits', 'By digits of the correct level')):
        labels = list(OrderedDict.fromkeys(split_label(cell, by) for cell in cells))
        if by == 'digits':
            labels = [label for label in DIGIT_LABELS if label in labels]
        lines += ['', '%s, the slots as they are, right / wrong levels / zeros:' % title, '',
                  '| %s | slots | %s |' % (by, ' | '.join(TEMPLATE_NAMES)),
                  '| --- | --- |' + ' --- |' * len(TEMPLATE_NAMES)]
        for label in labels + ['all']:
            counts = []
            total = 0
            for name in TEMPLATE_NAMES:
                rows = [(cell, record) for cell, record in results[name]
                        if label == 'all' or split_label(cell, by) == label]
                total = len(rows)
                counts.append(outcome_counts(rows))
            lines.append('| %s | %d | %s |' % (label, total, ' | '.join(counts)))
    if not perturbed:
        lines += ['', 'Perturbations: not run, `--perturb`.']
        return lines

    errors = OrderedDict((perturbation.name, errors_of(rows)) for perturbation, rows in perturbed.items())
    likely = error_totals(errors, LIKELY)
    every = error_totals(errors, tuple(errors))
    lines += ['', 'Under each perturbation, wrong levels / zeros over all %d slots. Likely: summed over %s. '
              'All: over the %d run.' % (len(cells), ', '.join(LIKELY), len(errors)), '',
              '| perturbation | %s |' % ' | '.join(TEMPLATE_NAMES), '| --- |' + ' --- |' * len(TEMPLATE_NAMES)]
    for title, counts in list(errors.items()) + [('likely', likely), ('all', every)]:
        if counts:
            lines.append('| %s | %s |' % (title, ' | '.join('%d / %d' % counts[name] for name in TEMPLATE_NAMES)))

    lines += ['', '### Wrong levels the templates add', '',
              'Slots a template scheme gives a wrong level and `%s` does not, as they are and under each perturbation. '
              'Each kind: what `%s` gives, what the templates read with the best %d scores of each digit, '
              'and the cards.' % (NO_DASH, NO_DASH, MAX_SCORES)]
    runs = [('0', results)] + [(perturbation.name, rows) for perturbation, rows in perturbed.items()]
    for name in TEMPLATE_SCHEMES + MIN_SCORE_SCHEMES:
        lines += ['', '`%s`:' % name, '']
        found = False
        for title, rows in runs:
            more = more_wrong_levels(rows[NO_DASH], rows[name])
            if not more:
                continue
            found = True
            lines.append('- %s: %d slots' % (title, len(more)))
            kinds = OrderedDict()
            for cell, chosen, record in more:
                key = (cell.source, cell.expected, chosen.value, record.first, record.second,
                       template_text(record), record.value)
                kinds.setdefault(key, []).append((cell, record))
            for (source, expected, before, first, second, text, value), slots in kinds.items():
                cards = list(OrderedDict.fromkeys(card_of(cell) for cell, _ in slots))
                lines.append(
                    '  - %s, Lv.%d, %d slots: first %r, second %r, templates %s, gives %d, `%s` %d; scores %s; '
                    'cards: %s' % (source, expected, len(slots), first, second, text, value, NO_DASH, before,
                                   template_scores(slots[0][1]), ', '.join(cards)))
        if not found:
            lines.append('- none')

    lines += ['', '### %s' % DARK_104_CARDS, '',
              'At each crop width, 5 screenshots: the whole reading, the second pass and the level of each scheme, '
              'with `count_refined_digits()` and what the templates read.', '',
              '| perturbation | width | reading | first | second | count | templates | level |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for title, rows in runs:
        if title != '0' and title not in DARK_104_PERTURBATIONS:
            continue
        for kind in OrderedDict.fromkeys(cell.kind for cell in cells if cell.kind.startswith('dock')):
            for name in TEMPLATE_NAMES:
                chosen = [(cell, record) for cell, record in rows[name]
                          if cell.kind == kind and dock_29_card(cell) == DARK_104_CARD]
                if not chosen:
                    continue
                lines.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
                    title, kind, name,
                    count_outputs([repr(record.first) for _, record in chosen]),
                    count_outputs([repr(record.second) for _, record in chosen]),
                    count_outputs([count_refined_digits(cell.image) for cell, _ in chosen]),
                    count_outputs([template_text(record) for _, record in chosen]),
                    count_outputs([record.value for _, record in chosen])))
    return lines


def template_reads(rows):
    """
    Args:
        rows (list[tuple[Cell, SchemeRecord]]): Of a scheme that matches the templates on every dock card,
            TEMPLATE_CHECK.

    Returns:
        tuple[list[float], list[float]]: TemplateReading.min_score of the cards the templates read
            the right level on, and of those they read a wrong one on. A card they read no level on is in neither.
    """
    right = []
    wrong = []
    for cell, record in rows:
        if record.template is None or record.template.level == 0:
            continue
        if record.template.level == cell.expected:
            right.append(record.template.min_score)
        else:
            wrong.append(record.template.min_score)
    return right, wrong


def bound_counts(right, wrong, bound):
    """
    Args:
        right (list[float]): Output of template_reads().
        wrong (list[float]):
        bound (float): A lowest score, as TEMPLATE_MIN_SCORE.

    Returns:
        tuple[int, int]: The right template levels the bound keeps, and the wrong ones it leaves.
    """
    kept = sum(1 for score in right if score >= bound)
    remaining = sum(1 for score in wrong if score >= bound)
    return kept, remaining


RIGHT_LOST = 'right lost'
RIGHT_GAINED = 'right gained'
WRONG_REMOVED = 'wrong levels removed'
WRONG_ADDED = 'wrong levels added'


def outcome_changes(before, after):
    """
    Args:
        before (list[tuple[Cell, SchemeRecord]]): Of one scheme, one value of run_all().
        after (list[tuple[Cell, SchemeRecord]]): Of another over the same slots, in the same order.

    Returns:
        OrderedDict: Key RIGHT_LOST, RIGHT_GAINED, WRONG_REMOVED and WRONG_ADDED, value a list of
            (cell, record before, record after): the slots right before and not after, the reverse,
            and the same for a wrong level.
    """
    changes = OrderedDict((key, []) for key in (RIGHT_LOST, RIGHT_GAINED, WRONG_REMOVED, WRONG_ADDED))
    for (cell, record), (_, other) in zip(before, after):
        was = outcome(cell.expected, record.value)
        now = outcome(cell.expected, other.value)
        if was == now:
            continue
        if was == RIGHT:
            changes[RIGHT_LOST].append((cell, record, other))
        if now == RIGHT:
            changes[RIGHT_GAINED].append((cell, record, other))
        if was == WRONG_LEVEL:
            changes[WRONG_REMOVED].append((cell, record, other))
        if now == WRONG_LEVEL:
            changes[WRONG_ADDED].append((cell, record, other))
    return changes


def score_range(scores):
    """
    Returns:
        str: The least and the greatest of the scores, like '0.74 to 0.98', '-' if none.
    """
    if not scores:
        return '-'
    return '%.2f to %.2f' % (min(scores), max(scores))


def min_score_section(results, perturbed):
    """
    The schemes of #41 beside the schemes of #40 they add TEMPLATE_MIN_SCORE to.

    Args:
        results (OrderedDict): Output of run_all() on the slots as they are.
        perturbed (OrderedDict): Key a Perturbation, value the output of run_all() on the perturbed slots.
            Empty without --perturb.
    """
    lines = ['## Lowest template score, #41', '',
             'The score of a digit is the best its run has over the 10 templates, and the lowest score '
             'of a template reading the least over its digits. With `%s` and `%s` a reading with a lowest score '
             'under %.2f is no reading: `%s` and `%s` otherwise. The outcomes of the four are in the tables '
             'of the section above.' % (MIN_SCORE_SCHEMES[0], MIN_SCORE_SCHEMES[1], TEMPLATE_MIN_SCORE,
                                        TEMPLATE_SCHEMES[0], TEMPLATE_SCHEMES[1])]
    runs = [('0', results)] + [(perturbation.name, rows) for perturbation, rows in perturbed.items()]
    keys = (RIGHT_LOST, RIGHT_GAINED, WRONG_REMOVED, WRONG_ADDED)
    if perturbed:
        summed_over = ' Likely: summed over %s. All: over the %d perturbations run.' % (
            ', '.join(LIKELY), len(perturbed))
    else:
        summed_over = ' Perturbations: not run, `--perturb`.'
    lines += ['', 'Slots that change from the scheme of #40 to the one with the lowest score, %s.%s' % (
        ' / '.join(keys), summed_over), '',
              '| perturbation | %s |' % ' | '.join('`%s`' % name for name in MIN_SCORE_SCHEMES),
              '| --- |' + ' --- |' * len(MIN_SCORE_SCHEMES)]
    changes = OrderedDict()
    for title, rows in runs:
        for before, after in zip(TEMPLATE_SCHEMES, MIN_SCORE_SCHEMES):
            changes[title, after] = outcome_changes(rows[before], rows[after])
    totals = [('likely', [title for title, _ in runs if title in LIKELY]),
              ('all', [title for title, _ in runs if title != '0'])]
    for title, _ in runs:
        counts = []
        for name in MIN_SCORE_SCHEMES:
            counts.append(' / '.join(str(len(changes[title, name][key])) for key in keys))
        lines.append('| %s | %s |' % (title, ' | '.join(counts)))
    for title, summed in totals:
        if not summed:
            continue
        counts = []
        for name in MIN_SCORE_SCHEMES:
            counts.append(' / '.join(
                str(sum(len(changes[run, name][key]) for run in summed)) for key in keys))
        lines.append('| %s | %s |' % (title, ' | '.join(counts)))

    lines += ['', '### Right slots the lowest score loses', '',
              'Slots the scheme of #40 reads right and the one with the lowest score does not, as they are '
              'and under %s. Each kind: the readings, what the templates read with the best %d scores '
              'of each digit, and the cards.' % (', '.join(LIKELY), MAX_SCORES)]
    for before, name in zip(TEMPLATE_SCHEMES, MIN_SCORE_SCHEMES):
        lines += ['', '`%s`, from `%s`:' % (name, before), '']
        found = False
        for title, _ in runs:
            if title != '0' and title not in LIKELY:
                continue
            lost = changes[title, name][RIGHT_LOST]
            if not lost:
                continue
            found = True
            lines.append('- %s: %d slots' % (title, len(lost)))
            kinds = OrderedDict()
            for cell, _, record in lost:
                key = (cell.source, cell.expected, record.first, record.second, template_text(record),
                       record.value)
                kinds.setdefault(key, []).append((cell, record))
            for (source, expected, first, second, text, value), slots in kinds.items():
                cards = list(OrderedDict.fromkeys(card_of(cell) for cell, _ in slots))
                lines.append('  - %s, Lv.%d, %d slots: first %r, second %r, templates %s, gives %d; scores %s; '
                             'cards: %s' % (source, expected, len(slots), first, second, text, value,
                                            template_scores(slots[0][1]), ', '.join(cards)))
        if not found:
            lines.append('- none')

    darker = [rows for title, rows in runs if title == DARKER]
    if darker:
        rows = darker[0]
        added = more_wrong_levels(rows[TEMPLATE_BASE], rows[TEMPLATE_SCHEMES[0]])
        added_cells = set(id(cell) for cell, _, _ in added)
        lines += ['', '### Wrong levels of the templates at %s' % DARKER, '',
                  'The %d slots `%s` gives a wrong level and `%s` does not at %s, by level: '
                  'what each reading gives them, and what the templates read with their lowest scores.' % (
                      len(added), TEMPLATE_SCHEMES[0], TEMPLATE_BASE, DARKER), '',
                  '| level | slots | reading | first | second | templates | lowest score | gives |',
                  '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for expected in sorted(set(cell.expected for cell, _, _ in added)):
            for name in TEMPLATE_NAMES:
                slots = [(cell, record) for cell, record in rows[name]
                         if id(cell) in added_cells and cell.expected == expected]
                lowest = [record.template.min_score for _, record in slots
                          if record.template is not None and record.template.min_score is not None]
                lines.append('| %d | %d | %s | %s | %s | %s | %s | %s |' % (
                    expected, len(slots), name,
                    count_outputs([repr(record.first) for _, record in slots]),
                    count_outputs([repr(record.second) for _, record in slots]),
                    count_outputs([template_text(record) for _, record in slots]),
                    score_range(lowest),
                    count_outputs([record.value for _, record in slots])))

    lines += ['', '### Lowest scores compared', '',
              'The template readings alone, of `%s`, which matches the templates on every dock card: '
              'a reading is right if its level is the level of the card, wrong if it is another, and left out '
              'if the templates read no level. For each lowest score, the right readings it keeps and '
              'the wrong ones it leaves. Likely and all as in the first table.' % TEMPLATE_SCHEMES[1], '',
              '| slots | right | their lowest scores | wrong | their lowest scores | %s |' % ' | '.join(
                  '%.2f' % bound for bound in MIN_SCORE_BOUNDS),
              '| --- | --- | --- | --- | --- |' + ' --- |' * len(MIN_SCORE_BOUNDS)]
    for title, summed in [('0', ['0'])] + totals:
        if not summed:
            continue
        right = []
        wrong = []
        for run, rows in runs:
            if run in summed:
                run_right, run_wrong = template_reads(rows[TEMPLATE_SCHEMES[1]])
                right += run_right
                wrong += run_wrong
        counts = ['%d / %d' % bound_counts(right, wrong, bound) for bound in MIN_SCORE_BOUNDS]
        lines.append('| %s | %d | %s | %d | %s | %s |' % (
            title, len(right), score_range(right), len(wrong), score_range(wrong), ' | '.join(counts)))
    return lines


# Reading of the JP LevelOcr PR as it is now: two passes, and the templates for the dock cards left at 0
PR_SCHEME = 'no_dash_refined_veto_template_min'
SINGLE_PASS_THRESHOLDS = (128, 160, 176, 192, 208, 224, 240, 255)
# Model of JP, which decides the threshold, and that of the other servers, for reference
SINGLE_PASS_LANGS = ('azur_lane_jp', 'azur_lane')
# The dock as the runs cropped it, 62 px: the PR crops 61 px, so it takes no part in choosing the threshold
UNUSED_KIND = 'dock'


def read_single_passes(cells, langs=SINGLE_PASS_LANGS, thresholds=SINGLE_PASS_THRESHOLDS):
    """
    Returns:
        OrderedDict: Key (lang, threshold), value a list of (cell, raw, level), in the order of cells.
    """
    groups = [(group, [cell.image for cell in group]) for group in groups_of(cells).values()]
    reads = OrderedDict()
    for lang in langs:
        for threshold in thresholds:
            rows = []
            for group, images in groups:
                for cell, (raw, value) in zip(group, read_single_pass(images, lang=lang, threshold=threshold)):
                    rows.append((cell, raw, value))
            reads[lang, threshold] = rows
    return reads


def single_pass_interval(rows_at):
    """
    Args:
        rows_at (OrderedDict): Key a threshold from low to high, value its rows of read_single_passes().

    Returns:
        Interval: Over the slots a server would read, so not those of UNUSED_KIND.
    """
    counts = []
    for threshold, rows in rows_at.items():
        counts.append((threshold, sum(
            value == cell.expected for cell, _, value in rows if cell.kind != UNUSED_KIND)))
    return stable_interval(counts)


def outcome_row(name, rows, kinds):
    counts = tally(rows, 'kind')
    row = []
    for kind in kinds:
        count = counts[kind]
        row.append('%d/%d' % (count[RIGHT], count['total']))
        row.append('%d / %d' % (count[WRONG_LEVEL], count[ZERO]))
    return '| %s | %s |' % (name, ' | '.join(row))


def single_pass_section(results, kinds, reads):
    """
    Args:
        results (OrderedDict): From run_all().
        kinds (list[str]):
        reads (OrderedDict): From read_single_passes().
    """
    head = []
    for kind in kinds:
        head += ['%s right' % kind, '%s wrong level / zero' % kind]
    rule = '| --- |' + ' --- |' * len(head)
    lines = ['## Single pass, #71', '',
             '`%s` is the reading of the JP LevelOcr PR as it is now. `single_pass` is at threshold %s.' % (
                 PR_SCHEME, SINGLE_PASS_THRESHOLD), '',
             '| reading | %s |' % ' | '.join(head), rule]
    for name in ('master', 'whole', PR_SCHEME, 'single_pass'):
        lines.append(outcome_row('`%s`' % name, values_of(results[name]), kinds))
    for lang in OrderedDict.fromkeys(lang for lang, _ in reads):
        rows_at = OrderedDict((threshold, rows) for (at, threshold), rows in reads.items() if at == lang)
        lines += ['', '### `%s`' % lang, '']
        if lang != SINGLE_PASS_LANGS[0]:
            lines += ['For reference only: the model of the other servers on crops in the JP font.', '']
        lines += ['| threshold | %s |' % ' | '.join(head), rule]
        for threshold, rows in rows_at.items():
            lines.append(outcome_row(threshold, [(cell, value) for cell, _, value in rows], kinds))
        interval = single_pass_interval(rows_at)
        lines += ['', 'Most slots right without `%s`: %d, at %s to %s, middle %s, %d runs at that count.' % (
            UNUSED_KIND, interval.right, interval.low, interval.high, interval.middle, interval.runs)]
        lines += ['', 'Empty slots, every kind:', '',
                  '| threshold | empty | read as text | given a level | outputs that are not empty |',
                  '| --- | --- | --- | --- | --- |']
        for threshold, rows in rows_at.items():
            empty = [(raw, value) for cell, raw, value in rows if cell.expected == 0]
            texts = [repr(raw) for raw, _ in empty if raw]
            lines.append('| %s | %d | %d | %d | %s |' % (
                threshold, len(empty), len(texts), sum(value > 0 for _, value in empty), count_outputs(texts) or '-'))
        for title in (EMPTY_READ_AS_1_SLOTS, BRIGHT_EMPTY_SLOTS):
            named = set(named_slots([cell for cell, _, _ in rows])[title])
            lines += ['', '%s, %d slots:' % (title, len(named)), '']
            for threshold, rows in rows_at.items():
                lines.append('- %s: %s' % (
                    threshold, count_outputs('%r gives %s' % (raw, value) for cell, raw, value in rows if cell in named)))
        lines += ['', 'Slots read wrong:']
        for threshold, rows in rows_at.items():
            wrong = [(cell, raw, value) for cell, raw, value in rows if value != cell.expected]
            lines += ['', 'Threshold %s, %d slots:' % (threshold, len(wrong))]
            for cell, raw, value in wrong:
                lines.append('- %s, %s slot %s: Lv.%s read %r, gives %s, %s' % (
                    cell.kind, cell.group, cell.slot, cell.expected, raw, value, outcome(cell.expected, value)))
    return lines


def split_line(cells):
    """
    Returns:
        str: The slots of each part of the data split.
    """
    parts = []
    for name in (TUNING, HELD_OUT):
        chosen = [cell for cell in cells if split_of(cell) == name]
        sources = list(OrderedDict.fromkeys(cell.source for cell in chosen))
        parts.append('%s %d (%s)' % (name, len(chosen), ', '.join(sources) or 'none'))
    return 'Split: %s. Thresholds and coordinates are swept on the tuning set alone.' % '; '.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--repeat', type=int,
                        help='Times to read every screenshot for the timing, 0 not to time; '
                             '1 on the small data set, 20 with --full')
    parser.add_argument('--build-templates', action='store_true',
                        help='Cut the digit templates from the 25 screenshots before evaluating')
    parser.add_argument('--output', help='Also write the report to this file')
    parser.add_argument('--full', action='store_true',
                        help='Read every labelled slot, not the small data set of #71 alone, to check the scheme chosen')
    parser.add_argument('--perturb', action='store_true',
                        help='With --full only: read every slot again under each perturbation of perturb.py, about 1.5 hours')
    args = parser.parse_args()
    if args.perturb and not args.full:
        # #71: research runs on the small data set with no perturbation, the final check reads them all
        parser.error('--perturb reads the perturbations on the final check alone, add --full')
    if args.repeat is None:
        # #71: one timing pass over the small data set is about 5.5 minutes, 20 would be 1.8 hours
        args.repeat = 20 if args.full else 1

    if args.build_templates:
        save_templates(build_templates(load_captures()))
    # Every source, the dock at 62 px and at DOCK_LEVEL_WIDTH, then the small data set of #71 alone
    # unless --full. The templates of #40 are cut from every dock card, read or not.
    # With no card there is no template, and the schemes of #40 read as the scheme they change
    cards = load_dock()
    templates = build_dock_templates(cards)
    cells = load_cells() + load_held_out() + cards + narrow_dock(cards)
    if not args.full:
        cells = [cell for cell in cells if split_of(cell) == TUNING]
    dock = [cell for cell in cells if cell.kind == 'dock']
    if not cells:
        raise SystemExit('No labelled slots, see module/level_ocr_test/dataset.py')
    tuning = [cell for cell in cells if split_of(cell) == TUNING]
    sources = list(OrderedDict.fromkeys(cell.source for cell in cells))
    kinds = list(OrderedDict.fromkeys(cell.kind for cell in cells))

    results = run_all(cells, templates)
    # The sidebar is timed on the 25 screenshots only: the runs saved the crops some reading got wrong
    # before 1825a074d, so their groups are not always 6 slots.
    timed = OrderedDict()
    timed['sidebar'] = [group for group in groups_of(cells).values() if group[0].source == 'captures']
    for kind in kinds:
        if kind != 'sidebar':
            timed[kind] = [group for group in groups_of(cells).values() if group[0].kind == kind]
    timings = OrderedDict()
    if args.repeat > 0:
        for kind, groups in timed.items():
            if groups:
                mean, worst = time_groups(groups, args.repeat, templates)
                timings[kind] = Timing(len(groups), len(groups[0]), mean, worst)
    count = ', '.join('%s %d' % (source, sum(cell.source == source for cell in cells)) for source in sources)
    lines = ['# Detection candidates, #28 and #32', '', 'Slots: %s, %d in all, %d of them empty.' % (
        count, len(cells), sum(cell.expected == 0 for cell in cells)), '', split_line(cells), '']
    sections = [accuracy_section(results, sources), outcomes_section(results, kinds),
                digits_section(results, kinds), timing_section(timings), wrong_section(results),
                parts_section(cells), checks_section(results), winner_section(results, timings),
                thresholds_section(tuning, cells), crop_section(cells), no_dash_section(results, kinds),
                coordinates_section(tuning, dock)]
    perturbed = OrderedDict()
    if args.perturb:
        perturbed_tuning = OrderedDict()
        for perturbation in perturbations():
            logger.info('Perturbation: %s %s' % (perturbation.kind, perturbation.name))
            changed = perturbation.apply(cells)
            perturbed[perturbation] = run_all(changed, templates)
            if perturbation.name in RESWEPT:
                perturbed_tuning[perturbation] = [cell for cell in changed if split_of(cell) == TUNING]
        sections += [perturbation_section(results, perturbed), failures_section(results, perturbed),
                     named_sweep_section(cells), resweep_section(perturbed_tuning)]
    sections.append(fallback_section(results, kinds, perturbed))
    sections.append(changes_section(results, perturbed))
    sections.append(templates_section(results, perturbed, templates))
    sections.append(min_score_section(results, perturbed))
    sections.append(single_pass_section(results, kinds, read_single_passes(cells)))
    for section in sections:
        lines += section + ['']
    text = '\n'.join(lines)
    # The report goes to stdout as it is, to paste into an issue: logger would prefix every line.
    # It names only the screenshots and run folders of dataset.py, no local path.
    print(text)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(text)


if __name__ == '__main__':
    main()
