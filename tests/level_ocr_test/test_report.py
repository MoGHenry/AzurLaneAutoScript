"""Report and crops of the level OCR test tool, from hand-made records."""
import numpy as np
from PIL import Image

from module.base.button import ButtonGrid
from module.level_ocr_test.readings import READINGS, Record
from module.level_ocr_test.report import format_dock_report, format_report, save_slot_crops, write_report

META = {'Server': 'jp', 'Resolution': '1280x720', 'Screenshot method': 'DroidCast_raw'}
GRID = ButtonGrid(origin=(34, 125), delta=(0, 100), button_shape=(68, 19), grid_shape=(1, 6))
# CARD_LEVEL_GRIDS of servers other than JP
DOCK_GRID = ButtonGrid(origin=(170, 81), delta=(164 + 2 / 3, 227), button_shape=(61, 22), grid_shape=(7, 2))


def shot_records():
    # Slot 0 misread by master, slot 1 read right by all, slot 2 misread by two_pass
    return [
        Record(0, 'master', '', 0, 123, 0.010),
        Record(0, 'whole', 'I-123', 123, 123, 0.006),
        Record(0, 'two_pass', 'I-123', 123, 123, 0.006),
        Record(1, 'master', '108', 108, 108, 0.008),
        Record(1, 'whole', '1-108', 108, 108, 0.005),
        Record(1, 'two_pass', '1-108', 108, 108, 0.005),
        Record(2, 'master', '99', 99, 99, 0.008),
        Record(2, 'whole', '-99', 99, 99, 0.005),
        Record(2, 'two_pass', '199 > ?', 0, 99, 0.013),
    ]


def dock_records():
    # 14 cards, no correct level known; the last card is an empty slot all readings agree on
    records = []
    for slot in range(14):
        for reading in READINGS:
            if slot == 13:
                records.append(Record(slot, reading, '', 0, None, 0.004))
            else:
                records.append(Record(slot, reading, '1-%s' % (slot + 100), slot + 100, None, 0.005))
    return records


def test_report_starts_with_device_and_lists_every_record():
    report = format_report(META, [('1-4 fleet 1 #1', shot_records())])
    head = report.split('1-4 fleet 1 #1')[0]

    assert 'jp' in head and '1280x720' in head and 'DroidCast_raw' in head
    for raw in ["'I-123'", "'1-108'", "'199 > ?'", "''"]:
        assert raw in report


def test_report_summary_counts_accuracy_and_time_per_reading():
    shots = [('1-4 fleet 1 #1', shot_records()), ('1-4 fleet 1 #2', shot_records())]
    summary = format_report(META, shots).split('Summary')[-1]
    lines = {line.split()[0]: line.split() for line in summary.splitlines() if line.strip()}

    # master: 2 right of 3 on each shot, 4/6; time 26 ms a shot over 3 slots
    assert lines['master'][1] == '4/6'
    assert lines['master'][2] == '66.7%'
    assert lines['master'][3] == '52.0'
    assert lines['master'][4] == '8.67'
    assert lines['whole'][1] == '6/6'
    assert lines['two_pass'][1] == '4/6'


def test_crops_saved_for_every_slot_named_by_level_and_misreads(tmp_path):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    files = save_slot_crops(str(tmp_path), '1-4 fleet 1 #1', image, GRID, shot_records())

    assert len(files) == 3
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        '1-4_fleet_1_1_slot0_lv123_master.png',
        '1-4_fleet_1_1_slot1_lv108.png',
        '1-4_fleet_1_1_slot2_lv99_two_pass.png',
    ]
    assert Image.open(files[0]).size == (68, 19)


def test_dock_crops_saved_for_every_card_without_level(tmp_path):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    files = save_slot_crops(str(tmp_path), 'page 2', image, DOCK_GRID, dock_records())

    assert len(files) == 14
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names[:3] == ['page_2_slot0.png', 'page_2_slot1.png', 'page_2_slot10.png']
    assert Image.open(files[0]).size == (61, 22)


def test_report_written_to_folder(tmp_path):
    path = write_report(str(tmp_path), META, [('1-4 fleet 1 #1', shot_records())])

    with open(path, encoding='utf-8') as f:
        assert f.read() == format_report(META, [('1-4 fleet 1 #1', shot_records())])


def test_dock_report_asks_for_labels_and_lists_every_card():
    report = format_dock_report(META, [('page 1', dock_records())])
    head, body = report.split('== page 1 ==')

    assert 'jp' in head and 'label' in head.lower()
    assert 'expected' not in body and ' ok ' not in body
    for raw in ["'1-100'", "'1-112'", "''"]:
        assert raw in body


def test_dock_report_summary_counts_levels_read_and_time_per_reading():
    pages = [('page 1', dock_records()), ('page 2', dock_records())]
    summary = format_dock_report(META, pages).split('Summary')[-1]
    lines = {line.split()[0]: line.split() for line in summary.splitlines() if line.strip()}

    # 13 cards read as a level and 1 empty on each page; 13 * 5 + 4 = 69 ms a page
    assert lines['master'][1] == '26/28'
    assert lines['master'][2] == '138.0'
    assert lines['master'][3] == '4.93'
    # All readings agree on every card here
    assert 'agree on 28/28' in summary


def test_dock_report_counts_slots_read_the_same_on_every_screenshot_of_a_page():
    changed = [Record(r.slot, r.reading, '7', 7, None, r.cost) if (r.slot, r.reading) == (1, 'whole') else r
               for r in dock_records()]
    pages = [('page 1 #1', dock_records()), ('page 1 #2', changed), ('page 2 #1', dock_records())]
    summary = format_dock_report(META, pages).split('Summary')[-1]
    lines = {line.split()[0]: line.split() for line in summary.splitlines() if line.strip()}

    # 14 slots on page 1 and 14 on page 2; whole read slot 1 of page 1 differently on #2
    assert lines['master'][4] == '28/28'
    assert lines['whole'][4] == '27/28'
