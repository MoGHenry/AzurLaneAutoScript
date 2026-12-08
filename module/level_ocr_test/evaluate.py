"""
Evaluate the detection candidates of #28 on the labelled JP sidebar slots and dock cards of dataset.py.

    python -m module.level_ocr_test.evaluate [--repeat N] [--build-templates] [--held-out] [--dock] [--output FILE]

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
"""
import argparse
import time
from collections import OrderedDict

from module.level_ocr_test.dataset import load_captures, load_cells, load_dock, load_held_out
from module.level_ocr_test.detection import (
    SCHEMES, SchemeRecord, build_templates, count_digits, get_reader, is_occupied, read_master, read_second,
    read_template, read_whole, run_scheme, save_templates)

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


def percent(right, total):
    if total == 0:
        return '-'
    return '%d/%d (%.1f%%)' % (right, total, right / total * 100)


# Readings in the report: two references with no check, then the schemes of detection.py
REFERENCES = ('master', 'whole')
NAMES = REFERENCES + SCHEMES


def run_all(cells):
    """
    Returns:
        OrderedDict: Key one of NAMES, value a list of (cell, SchemeRecord), in the order of cells.
            The REFERENCES read once with no check, as passed records:
            'master' is LevelOcr of upstream master, 'whole' the first pass alone, as after_process gives it.
    """
    reader = get_reader()
    results = OrderedDict((name, []) for name in NAMES)
    for group in groups_of(cells).values():
        images = [cell.image for cell in group]
        for cell, (raw, value) in zip(group, read_master(images)):
            results['master'].append((cell, SchemeRecord(raw, True, None, value)))
        for cell, first in zip(group, read_whole(reader, images)):
            results['whole'].append((cell, SchemeRecord(first, True, None, reader.after_process(first))))
        for scheme in SCHEMES:
            results[scheme] += list(zip(group, run_scheme(scheme, images)))
    return results


def values_of(records):
    """
    Args:
        records (list[tuple[Cell, SchemeRecord]]): One value of run_all().

    Returns:
        list[tuple[Cell, int]]: Input of tally().
    """
    return [(cell, record.value) for cell, record in records]


def read_group(name, images, read_all_again=False):
    """
    Args:
        name (str): One of NAMES.
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.
        read_all_again (bool): See run_scheme(). The REFERENCES have no second pass and ignore it.
    """
    if name == 'master':
        read_master(images)
    elif name == 'whole':
        read_whole(get_reader(), images)
    else:
        run_scheme(name, images, read_all_again=read_all_again)


class Timing:
    def __init__(self, groups, slots, mean, worst):
        """
        Args:
            groups (int): Screenshots timed.
            slots (int): Slots of each.
            mean (OrderedDict): Mean seconds per group, key one of NAMES.
            worst (OrderedDict): Seconds per group with every slot through the second pass, key one of SCHEMES.
        """
        self.groups = groups
        self.slots = slots
        self.mean = mean
        self.worst = worst


def time_groups(groups, repeat):
    """
    Args:
        groups (list[list[Cell]]): Groups of slots, all of one kind.
        repeat (int): Times to read every group with each reading.

    Returns:
        tuple[OrderedDict, OrderedDict]: Mean seconds per group, key one of NAMES,
            and the worst case, every slot through the second pass, key one of SCHEMES.
    """
    images = [[cell.image for cell in group] for group in groups]
    runs = [(name, False) for name in NAMES] + [(name, True) for name in SCHEMES]
    # Warm up the model and the templates, the first calls are several times slower
    for name, read_all_again in runs:
        read_group(name, images[0], read_all_again)
    costs = OrderedDict((run, 0.) for run in runs)
    # Readings take turns on each group, so a slower moment of the machine falls on all of them
    for _ in range(repeat):
        for group in images:
            for name, read_all_again in runs:
                start = time.perf_counter()
                read_group(name, group, read_all_again)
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
                 'no check. Both read a group in one model call, as LevelOcr does.')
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
            lines += summarize_wrong(wrong, checked=name in SCHEMES)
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
    for name in SCHEMES:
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
    within = []
    for name in SCHEMES:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--repeat', type=int, default=20, help='Times to read every screenshot for the timing')
    parser.add_argument('--build-templates', action='store_true',
                        help='Cut the digit templates from the 25 screenshots before evaluating')
    parser.add_argument('--output', help='Also write the report to this file')
    parser.add_argument('--held-out', action='store_true',
                        help='Add the #29 sidebar runs, every slot saved, as a source of their own')
    parser.add_argument('--dock', action='store_true',
                        help='Add the dock runs with labelled cards, DOCK_RUNS in dataset.py')
    args = parser.parse_args()

    if args.build_templates:
        save_templates(build_templates(load_captures()))
    cells = load_cells()
    if args.held_out:
        cells += load_held_out()
    if args.dock:
        cells += load_dock()
    if not cells:
        raise SystemExit('No labelled slots, see module/level_ocr_test/dataset.py')
    sources = list(OrderedDict.fromkeys(cell.source for cell in cells))
    kinds = list(OrderedDict.fromkeys(cell.kind for cell in cells))

    results = run_all(cells)
    # The sidebar is timed on the 25 screenshots only: the runs saved the crops some reading got wrong
    # before 1825a074d, so their groups are not always 6 slots.
    timed = OrderedDict()
    timed['sidebar'] = [group for group in groups_of(cells).values() if group[0].source == 'captures']
    timed['dock'] = [group for group in groups_of(cells).values() if group[0].kind == 'dock']
    timings = OrderedDict()
    for kind, groups in timed.items():
        if groups:
            mean, worst = time_groups(groups, args.repeat)
            timings[kind] = Timing(len(groups), len(groups[0]), mean, worst)
    count = ', '.join('%s %d' % (source, sum(cell.source == source for cell in cells)) for source in sources)
    lines = ['# Detection candidates, #28 and #32', '', 'Slots: %s, %d in all, %d of them empty.' % (
        count, len(cells), sum(cell.expected == 0 for cell in cells)), '']
    for section in (accuracy_section(results, sources), outcomes_section(results, kinds),
                    digits_section(results, kinds), timing_section(timings), wrong_section(results),
                    parts_section(cells), checks_section(results), winner_section(results, timings)):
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
