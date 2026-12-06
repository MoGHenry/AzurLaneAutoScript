"""Report and crops of the level OCR test tool, from hand-made records."""
import numpy as np
from PIL import Image

from module.base.button import ButtonGrid
from module.level_ocr_test.readings import Record
from module.level_ocr_test.report import format_report, save_misread_crops, write_report

META = {'Server': 'jp', 'Resolution': '1280x720', 'Screenshot method': 'DroidCast_raw'}
GRID = ButtonGrid(origin=(34, 125), delta=(0, 100), button_shape=(68, 19), grid_shape=(1, 6))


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


def test_crops_saved_for_misread_slots_only(tmp_path):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    files = save_misread_crops(str(tmp_path), '1-4 fleet 1 #1', image, GRID, shot_records())

    assert len(files) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ['1-4_fleet_1_1_slot0_master.png', '1-4_fleet_1_1_slot2_two_pass.png']
    assert Image.open(files[0]).size == (68, 19)


def test_report_written_to_folder(tmp_path):
    path = write_report(str(tmp_path), META, [('1-4 fleet 1 #1', shot_records())])

    with open(path, encoding='utf-8') as f:
        assert f.read() == format_report(META, [('1-4 fleet 1 #1', shot_records())])
