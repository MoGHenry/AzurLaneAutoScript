"""
Evaluate the detection candidates of #28 on the labelled JP sidebar slots of dataset.py.

    python -m module.level_ocr_test.evaluate [--repeat N] [--build-templates] [--held-out] [--output FILE]

Prints a Markdown report:
    1. Final accuracy of each scheme, whole reading + check + second pass where needed, by data source.
    2. Mean time to read a group of 6 slots, the 25 screenshots, against the whole reading alone.
       A scheme over 2 times the whole reading is out.
    3. Each part judged slot by slot against the correct level:
       is_occupied() ship or empty, count_digits() the number of digits,
       the second pass and read_template() the level they read.
       A part right on every slot closes its hole by construction, not by the hole not showing up.
    4. What the check of each scheme did with the slots the whole reading got wrong.
    5. The winner: of the schemes within 2 times, the highest final accuracy, ties to the faster.
"""
import argparse
import time
from collections import OrderedDict

from module.level_ocr_test.dataset import load_captures, load_cells, load_held_out
from module.level_ocr_test.detection import (
    SCHEMES, build_templates, count_digits, get_reader, is_occupied, read_second, read_template, read_whole,
    run_scheme, save_templates)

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


def percent(right, total):
    if total == 0:
        return '-'
    return '%d/%d (%.1f%%)' % (right, total, right / total * 100)


def run_all(cells):
    """
    Returns:
        dict: Key a scheme or 'whole', value a list of (cell, SchemeRecord), in the order of cells.
            'whole' is the first pass with no check, its value as after_process gives it.
    """
    reader = get_reader()
    results = {}
    groups = groups_of(cells)
    whole = []
    for group in groups.values():
        firsts = read_whole(reader, [cell.image for cell in group])
        whole += [(cell, first, reader.after_process(first)) for cell, first in zip(group, firsts)]
    results['whole'] = whole
    for scheme in SCHEMES:
        records = []
        for group in groups.values():
            records += list(zip(group, run_scheme(scheme, [cell.image for cell in group])))
        results[scheme] = records
    return results


def read_group(name, images):
    """
    Args:
        name (str): 'whole' for the whole reading alone, or one of SCHEMES.
        images (list[np.ndarray]): RGB crops of the slots of one screenshot.
    """
    if name == 'whole':
        read_whole(get_reader(), images)
    else:
        run_scheme(name, images)


def time_groups(groups, repeat):
    """
    Args:
        groups (list[list[Cell]]): Groups of 6 slots.
        repeat (int): Times to read every group with each scheme.

    Returns:
        dict: Key a scheme or 'whole', value mean seconds per group.
    """
    images = [[cell.image for cell in group] for group in groups]
    names = ['whole'] + list(SCHEMES)
    # Warm up the model and the templates, the first calls are several times slower
    for name in names:
        read_group(name, images[0])
    costs = OrderedDict((name, 0.) for name in names)
    # Schemes take turns on each group, so a slower moment of the machine falls on all of them
    for _ in range(repeat):
        for group in images:
            for name in names:
                start = time.perf_counter()
                read_group(name, group)
                costs[name] += time.perf_counter() - start
    return {name: cost / repeat / len(images) for name, cost in costs.items()}


def accuracy_section(results, sources):
    lines = ['## Final accuracy', '', '| scheme | ' + ' | '.join(sources) + ' | all |',
             '| --- |' + ' --- |' * (len(sources) + 1)]
    for name in ['whole'] + list(SCHEMES):
        row = []
        for source in sources + ['all']:
            if name == 'whole':
                rows = [(cell, value) for cell, _, value in results[name] if source in ('all', cell.source)]
            else:
                rows = [(cell, record.value) for cell, record in results[name] if source in ('all', cell.source)]
            row.append(percent(sum(cell.expected == value for cell, value in rows), len(rows)))
        lines.append('| %s | %s |' % (name, ' | '.join(row)))
    lines.append('')
    lines.append('`whole` is the first pass alone, no check, as a reference.')
    for name in SCHEMES:
        wrong = [(cell, record) for cell, record in results[name] if cell.expected != record.value]
        if wrong:
            lines.append('')
            lines.append('`%s` got wrong:' % name)
            lines += summarize_wrong(wrong)
    return lines


def summarize_wrong(wrong):
    """
    Group identical misreads of the same slot over several screenshots.

    Args:
        wrong (list[tuple[Cell, SchemeRecord]]):

    Returns:
        list[str]: A Markdown line for each kind, with an example slot.
    """
    kinds = OrderedDict()
    for cell, record in wrong:
        key = (cell.source, cell.expected, record.first, record.passed, record.second, record.value)
        kinds.setdefault(key, []).append(cell)
    lines = []
    for (source, expected, first, passed, second, value), cells in kinds.items():
        if passed:
            how = 'first %r passed' % first
        else:
            how = 'first %r failed, second %r' % (first, second)
        lines.append('- %s, Lv.%s, %d slots: %s, gives %s, e.g. %s slot %s' % (
            source, expected, len(cells), how, value, cells[0].group, cells[0].slot))
    return lines


def timing_section(costs, groups):
    whole = costs['whole']
    lines = ['## Time per group of 6 slots', '',
             'Mean of the %d screenshots of `collection/`, each read by every scheme in turn.' % groups, '',
             '| scheme | ms per group | against whole | within %d times |' % MAX_SLOWDOWN, '| --- | --- | --- | --- |']
    for name, cost in costs.items():
        ratio = cost / whole
        lines.append('| %s | %.2f | %.2f | %s |' % (name, cost * 1000, ratio, 'yes' if ratio <= MAX_SLOWDOWN else 'no'))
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
    lines = ['## Parts slot by slot', '', '| part | right | empty slots right | wrong |', '| --- | --- | --- | --- |']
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
    whole = {id(cell): value for cell, _, value in results['whole']}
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


def winner_section(results, costs):
    whole = costs['whole']
    within = [name for name in SCHEMES if costs[name] / whole <= MAX_SLOWDOWN]
    if not within:
        return ['## Winner', '', 'No scheme is within %d times the whole reading.' % MAX_SLOWDOWN]

    def score(name):
        right = sum(cell.expected == record.value for cell, record in results[name])
        return -right, costs[name]

    winner = sorted(within, key=score)[0]
    return ['## Winner', '',
            'Within %d times the whole reading: %s. Highest final accuracy, ties to the faster: `%s`.' % (
                MAX_SLOWDOWN, ', '.join('`%s`' % name for name in within), winner)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--repeat', type=int, default=20, help='Times to read every screenshot for the timing')
    parser.add_argument('--build-templates', action='store_true',
                        help='Cut the digit templates from the 25 screenshots before evaluating')
    parser.add_argument('--output', help='Also write the report to this file')
    parser.add_argument('--held-out', action='store_true',
                        help='Add the #29 sidebar runs, every slot saved, as a source of their own')
    args = parser.parse_args()

    if args.build_templates:
        save_templates(build_templates(load_captures()))
    cells = load_cells()
    if args.held_out:
        cells += load_held_out()
    if not cells:
        raise SystemExit('No labelled slots, see module/level_ocr_test/dataset.py')
    sources = list(OrderedDict.fromkeys(cell.source for cell in cells))
    timing_groups = [group for group in groups_of(cells).values() if group[0].source == 'captures']

    results = run_all(cells)
    costs = time_groups(timing_groups, args.repeat)
    count = ', '.join('%s %d' % (source, sum(cell.source == source for cell in cells)) for source in sources)
    lines = ['# Detection candidates, #28', '', 'Slots: %s, %d in all, %d of them empty.' % (
        count, len(cells), sum(cell.expected == 0 for cell in cells)), '']
    for section in (accuracy_section(results, sources), timing_section(costs, len(timing_groups)),
                    parts_section(cells), checks_section(results), winner_section(results, costs)):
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
