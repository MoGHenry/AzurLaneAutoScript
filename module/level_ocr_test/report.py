"""
Write the results of compare_readings(): a text report to paste into a PR comment,
and a small crop of every slot.
"""
import os
import re

from module.base.utils import crop, save_image
from module.level_ocr_test.readings import READINGS, is_level

REPORT_FILE = 'report.txt'


def format_report(meta, shots):
    """
    Args:
        meta (dict[str, str]): Lines for the head of the report, like
            {'Server': 'jp', 'Resolution': '1280x720', 'Screenshot method': 'DroidCast_raw'}.
        shots (list[tuple[str, list[Record]]]): Label of each screenshot, like '12-4 fleet 1 #2',
            and its records from compare_readings().

    Returns:
        str:
    """
    lines = ['Level OCR test']
    for key, value in meta.items():
        lines.append('%s: %s' % (key, value))

    for label, records in shots:
        lines.append('')
        lines.append('== %s ==' % label)
        lines.append('%-5s %-9s %-9s %-16s %-6s %-3s %s' % ('slot', 'expected', 'reading', 'raw', 'value', 'ok', 'ms'))
        for record in records:
            if record.correct:
                ok = 'o'
            else:
                ok = 'x'
            lines.append('%-5s %-9s %-9s %-16s %-6s %-3s %.2f' % (
                record.slot, record.expected, record.reading, repr(record.raw), record.value, ok,
                record.cost * 1000))

    lines.append('')
    lines.append('== Summary ==')
    lines.append('%-9s %-9s %-9s %-9s %s' % ('reading', 'correct', 'accuracy', 'total ms', 'ms per slot'))
    for reading in READINGS:
        records = [record for _, shot in shots for record in shot if record.reading == reading]
        total = len(records)
        correct = sum(record.correct for record in records)
        cost = sum(record.cost for record in records) * 1000
        if total:
            accuracy = '%.1f%%' % (correct / total * 100)
            mean = '%.2f' % (cost / total)
        else:
            accuracy = '-'
            mean = '-'
        lines.append('%-9s %-9s %-9s %-9s %s' % (reading, '%s/%s' % (correct, total), accuracy, '%.1f' % cost, mean))

    lines.append('Times are one model call per slot; Alas reads all 6 slots in one call.')
    return '\n'.join(lines) + '\n'


def format_dock_report(meta, pages):
    """
    Report of dock cards, which have no correct level to compare with.

    Args:
        meta (dict[str, str]): Lines for the head of the report.
        pages (list[tuple[str, list[Record]]]): Label of each dock screenshot, like 'page 1 #2',
            and its records from compare_readings() with no expected levels.

    Returns:
        str:
    """
    lines = ['Level OCR test, dock']
    for key, value in meta.items():
        lines.append('%s: %s' % (key, value))
    lines.append('No correct levels in the dock: label the crops by hand, '
                 'then accuracy can be recomputed offline from this report.')

    for label, records in pages:
        lines.append('')
        lines.append('== %s ==' % label)
        lines.append('%-5s %-9s %-16s %-6s %s' % ('slot', 'reading', 'raw', 'value', 'ms'))
        for record in records:
            lines.append('%-5s %-9s %-16s %-6s %.2f' % (
                record.slot, record.reading, repr(record.raw), record.value, record.cost * 1000))

    lines.append('')
    lines.append('== Summary ==')
    lines.append('%-9s %-9s %-9s %-11s %s' % ('reading', 'level', 'total ms', 'ms per slot', 'stable'))
    for reading in READINGS:
        records = [record for _, page in pages for record in page if record.reading == reading]
        total = len(records)
        read = sum(is_level(record.value) for record in records)
        cost = sum(record.cost for record in records) * 1000
        if total:
            mean = '%.2f' % (cost / total)
        else:
            mean = '-'
        # Values of each slot of each page over its screenshots, labels like 'page 1 #2'
        shots = {}
        for label, page in pages:
            for record in page:
                if record.reading == reading:
                    shots.setdefault((label.split(' #')[0], record.slot), set()).add(record.value)
        stable = sum(len(value) == 1 for value in shots.values())
        lines.append('%-9s %-9s %-9s %-11s %s' % (
            reading, '%s/%s' % (read, total), '%.1f' % cost, mean, '%s/%s' % (stable, len(shots))))

    # Slots of a screenshot where every reading gives the same value, the rest are worth labelling first
    values = {}
    for index, (_, page) in enumerate(pages):
        for record in page:
            values.setdefault((index, record.slot), set()).add(record.value)
    agree = sum(len(value) == 1 for value in values.values())
    lines.append('Readings agree on %s/%s slots.' % (agree, len(values)))
    lines.append('"level" counts slots read as a level from 1 to 125, the others read as empty or invalid.')
    lines.append('"stable" counts slots of a page read the same on every screenshot of it.')
    lines.append('Times are one model call per slot; Alas reads all 14 slots in one call.')
    return '\n'.join(lines) + '\n'


def write_report(folder, meta, shots, formatter=format_report):
    """
    Args:
        folder (str): Output folder of this run.
        meta (dict[str, str]):
        shots (list[tuple[str, list[Record]]]):
        formatter (callable): format_report, or format_dock_report for dock pages.
    Returns:
        str: Path of the report.
    """
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, REPORT_FILE)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(formatter(meta, shots))
    return path


def save_slot_crops(folder, label, image, grid, records):
    """
    Save one crop of every slot, in the size of the grid, named with the correct level
    and the readings that got it wrong, like '12-4_fleet_1_2_slot0_lv123_master_whole.png'.
    A slot with no correct level, like a dock card, is named by its slot only, like 'page_1_slot0.png'.

    Args:
        folder (str): Output folder of this run.
        label (str): Label of the screenshot, as in the report.
        image (np.ndarray): Screenshot, RGB.
        grid (ButtonGrid): Level grid the records were read from.
        records (list[Record]):

    Returns:
        list[str]: Paths of the crops saved, slot by slot.
    """
    os.makedirs(folder, exist_ok=True)
    name = re.sub(r'[^0-9A-Za-z-]+', '_', label).strip('_')
    parts = {}
    for record in records:
        if record.slot not in parts:
            parts[record.slot] = ['slot%s' % record.slot]
            if record.expected is not None:
                parts[record.slot].append('lv%s' % record.expected)
        if record.correct is False:
            parts[record.slot].append(record.reading)
    files = []
    for slot in sorted(parts):
        path = os.path.join(folder, '%s_%s.png' % (name, '_'.join(parts[slot])))
        save_image(crop(image, grid.buttons[slot].area), path)
        files.append(path)
    return files
