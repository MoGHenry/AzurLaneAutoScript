"""
Write the results of compare_readings(): a text report to paste into a PR comment,
and small crops of the slots that a reading got wrong.
"""
import os
import re

from module.base.utils import crop, save_image
from module.level_ocr_test.readings import READINGS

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
                record.time * 1000))

    lines.append('')
    lines.append('== Summary ==')
    lines.append('%-9s %-9s %-9s %-9s %s' % ('reading', 'correct', 'accuracy', 'total ms', 'ms per slot'))
    for reading in READINGS:
        records = [record for _, shot in shots for record in shot if record.reading == reading]
        total = len(records)
        correct = sum(record.correct for record in records)
        cost = sum(record.time for record in records) * 1000
        if total:
            accuracy = '%.1f%%' % (correct / total * 100)
            mean = '%.2f' % (cost / total)
        else:
            accuracy = '-'
            mean = '-'
        lines.append('%-9s %-9s %-9s %-9s %s' % (reading, '%s/%s' % (correct, total), accuracy, '%.1f' % cost, mean))

    return '\n'.join(lines) + '\n'


def write_report(folder, meta, shots):
    """
    Args:
        folder (str): Output folder of this run.
        meta (dict[str, str]):
        shots (list[tuple[str, list[Record]]]):

    Returns:
        str: Path of the report.
    """
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, REPORT_FILE)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(format_report(meta, shots))
    return path


def save_misread_crops(folder, label, image, grid, records):
    """
    Save one crop of each slot that any reading got wrong, in the size of the server's grid.

    Args:
        folder (str): Output folder of this run.
        label (str): Label of the screenshot, as in the report.
        image (np.ndarray): Screenshot, RGB.
        grid (ButtonGrid): Level grid the records were read from.
        records (list[Record]):

    Returns:
        list[str]: Paths of the crops saved.
    """
    os.makedirs(folder, exist_ok=True)
    name = re.sub(r'[^0-9A-Za-z-]+', '_', label).strip('_')
    slots = sorted(set(record.slot for record in records if not record.correct))
    files = []
    for slot in slots:
        path = os.path.join(folder, '%s_slot%s.png' % (name, slot))
        save_image(crop(image, grid.buttons[slot].area), path)
        files.append(path)
    return files
