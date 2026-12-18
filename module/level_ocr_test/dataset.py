"""
Labelled JP sidebar slots to evaluate the detection candidates on, all gitignored, kept on the machine
that collected them:

    collection/combat/level/captures/*.png: 25 fleet sidebar screenshots, correct levels in levels.json.
    log/level_ocr_test/<run>/*_slot<n>_*.png: slot crops this tool saved in a run, correct levels in
        the run's report.txt. The runs before 1825a074d saved only the slots some reading got wrong.
"""
import json
import os
import re
from types import SimpleNamespace

from module.base.utils import crop, load_image
from module.combat.level import Level
from module.logger import logger

CAPTURES = 'collection/combat/level/captures'
RUNS = 'log/level_ocr_test'
# The runs whose crops make up the data of #28, by the ticket that ran them.
# #23: a trial on 1-4 with one fleet, then 12-4 and 13-4, with the slot of Lv.125 read as '-25'.
# #24: 1-4 to 15-4, 4 fleets, with the empty slot of 12-4 read as '1'.
DATA_RUNS = {
    '20261206_180554': '#23',
    '20261206_183700': '#23',
    '20261206_191139': '#24',
    '20261206_193336': '#24',
    '20261206_195737': '#24',
    '20261206_201053': '#24',
}


class Cell:
    def __init__(self, source, group, slot, image, expected, kind='sidebar'):
        """
        Args:
            source (str): 'captures', or the ticket of a run, like '#24' or '#29 dock'.
            group (str): The screenshot the slot is from, like 'd3_lv_1.png' or '20261206_183700 12-4 fleet 2 #2'.
                Slots of one group are read together, as LevelOcr reads a sidebar.
            slot (int): 0 to 5, from top to bottom of the sidebar, or 0 to 13 on a dock page,
                0 to 6 the top row.
            image (np.ndarray): RGB crop of the slot, 68x19 on the JP sidebar, 62x22 on a JP dock card.
            expected (int): Correct level, 0 for an empty slot.
            kind (str): 'sidebar' or 'dock'.
        """
        self.kind = kind
        self.source = source
        self.group = group
        self.slot = slot
        self.image = image
        self.expected = expected

    def __repr__(self):
        return 'Cell(%s, slot=%s, expected=%s)' % (self.group, self.slot, self.expected)


def jp_lv_grid():
    return Level._lv_grid(SimpleNamespace(config=SimpleNamespace(SERVER='jp')))


def load_captures(folder=CAPTURES):
    """
    Returns:
        list[Cell]: 6 per screenshot, empty if the screenshots are not there.
    """
    path = os.path.join(folder, 'levels.json')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        levels = json.load(f)
    grid = jp_lv_grid()
    cells = []
    for name, expected in sorted(levels.items()):
        image = load_image(os.path.join(folder, name))
        for slot, button in enumerate(grid.buttons):
            cells.append(Cell('captures', name, slot, crop(image, button.area), expected[slot]))
    return cells


def report_levels(text):
    """
    Args:
        text (str): report.txt of a run.

    Returns:
        dict: Key ('12-4', '1', '2', 4), stage, fleet, screenshot number and slot, value the correct level.
    """
    levels = {}
    for block in re.split(r'\n== ', text)[1:]:
        head, *rows = block.split('\n')
        match = re.match(r'(\S+) fleet (\d+) #(\d+) ==', head)
        if not match:
            continue
        for row in rows:
            parts = row.split()
            # Dock runs write None for a level not known; only sidebar rows have one
            if len(parts) > 3 and parts[0].isdigit() and parts[1].isdigit():
                levels[match.group(1), match.group(2), match.group(3), int(parts[0])] = int(parts[1])
    return levels


def load_run(run, folder=RUNS):
    """
    Returns:
        list[Cell]: Every slot crop the run saved, empty if the run is not there.
    """
    path = os.path.join(folder, run)
    if not os.path.exists(os.path.join(path, 'report.txt')):
        return []
    with open(os.path.join(path, 'report.txt'), encoding='utf-8') as f:
        levels = report_levels(f.read())
    cells = []
    for name in sorted(os.listdir(path)):
        match = re.match(r'(\S+)_fleet_(\d+)_(\d+)_slot(\d)_.*\.png$', name)
        if not match:
            continue
        stage, fleet, number, slot = match.group(1), match.group(2), match.group(3), int(match.group(4))
        if (stage, fleet, number, slot) not in levels:
            logger.warning('No correct level in the report of %s for %s, skipped' % (run, name))
            continue
        group = '%s %s fleet %s #%s' % (run, stage, fleet, number)
        cells.append(Cell(DATA_RUNS.get(run, run), group, slot, load_image(os.path.join(path, name)),
                          levels[stage, fleet, number, slot]))
    return cells


# The sidebar runs of #29, which saved every slot: data for #30, kept apart from the data of #28
# to check a fix tuned on the data of #28 on slots it has not seen.
HELD_OUT_RUNS = {
    '20261207_034331': '#29',
    '20261207_042652': '#29',
}


def load_held_out():
    """
    Returns:
        list[Cell]: Every slot of the runs of HELD_OUT_RUNS, empty if they are not there.
    """
    cells = []
    for run, ticket in HELD_OUT_RUNS.items():
        for cell in load_run(run):
            cell.source = ticket
            cells.append(cell)
    return cells


# Dock runs with every card's correct level labelled by hand from its crops, in labels.json beside report.txt:
# key 'page N', value the 14 levels of the page, the top row of 7 cards first.
# #29: the ship list not filtered, sorted by level, 5 pages, levels 103 to 125.
# #31: the ship list not filtered, sorted by level ascending, 5 pages: the ships in fleets first, 70 to 120,
# then Lv.1, 76 and 80 to 85; a page scrolls past cards, so the account may have levels 2 to 69 not read here.
# Its crops were cut again after the run, with the JP grid and the page 2 offset fixed, see recrop.txt in the run.
DOCK_RUNS = {
    '20261207_153749': '#29 dock',
    '20261208_225710': '#31 dock',
}


def load_dock_run(run, folder=RUNS):
    """
    Returns:
        list[Cell]: Every card crop of the pages labels.json has, empty if the run or its labels are not there.
    """
    path = os.path.join(folder, run)
    if not os.path.exists(os.path.join(path, 'labels.json')):
        return []
    with open(os.path.join(path, 'labels.json'), encoding='utf-8') as f:
        labels = json.load(f)
    cells = []
    for name in sorted(os.listdir(path)):
        match = re.match(r'page_(\d+)_(\d+)_slot(\d+)\.png$', name)
        if not match:
            continue
        page, number, slot = match.group(1), match.group(2), int(match.group(3))
        levels = labels.get('page %s' % page)
        if levels is None:
            logger.warning('No labels in %s for page %s, %s skipped' % (run, page, name))
            continue
        group = '%s page %s #%s' % (run, page, number)
        cells.append(Cell(DOCK_RUNS.get(run, run), group, slot, load_image(os.path.join(path, name)),
                          levels[slot], kind='dock'))
    return cells


def load_dock():
    """
    Returns:
        list[Cell]: Every labelled card of the runs of DOCK_RUNS.
    """
    cells = []
    for run in DOCK_RUNS:
        cells += load_dock_run(run)
    return cells


# Width of the level crop on a JP dock card, #35: card x 74 to 135, where CARD_LEVEL_GRIDS of JP is 74 to 136.
# Some cards have a gold frame whose corner comes in from card x 130, crop column 56; the text ends by column 55,
# both on darkest_channel() above 165. At 62 px the whole reading and the second pass read the corner
# as a 4th digit on 15 crops of the #29 dock, 3 cards on 5 screenshots: Lv.120 as '1201' and Lv.125 as '-1251';
# is_occupied() takes 34 crops of 7 cards as empty.
# Over the #29 dock, every width from 55 to 61 reads every crop right with the whole reading and is_occupied(),
# but only 61 with digit_count_crop_text_fallback: from 55 to 60 the second pass of the dark Lv.104
# reads its lone '4' as '1', a wrong level, where at 61 and 62 it reads '' and the scheme falls back to 104.
# At 61 the frame still has up to 5 columns in the crop, 56 to 60, in rows 0 to 5.
DOCK_LEVEL_WIDTH = 61


def narrow_dock(cells, width=DOCK_LEVEL_WIDTH):
    """
    Args:
        cells (list[Cell]): Dock cards as the run cropped them, from load_dock().
        width (int): Columns to keep from the left.

    Returns:
        list[Cell]: The same cards cut to width, as a source, kind and groups of their own,
            like '#29 dock 61px', 'dock 61px' and '20261207_153749 61px page 1 #1'.
    """
    narrowed = []
    for cell in cells:
        run, _, rest = cell.group.partition(' ')
        narrowed.append(Cell('%s %dpx' % (cell.source, width), '%s %dpx %s' % (run, width, rest), cell.slot,
                             cell.image[:, :width], cell.expected, kind='%s %dpx' % (cell.kind, width)))
    return narrowed


def screenshot_of(cell):
    """
    Returns:
        str: The screenshot the slot was cropped from, the group without the width of narrow_dock():
            '20261207_153749 page 1 #1' for a card of that group and of '20261207_153749 61px page 1 #1'.
    """
    return re.sub(r' \d+px ', ' ', cell.group, count=1)


def load_cells():
    """
    Returns:
        list[Cell]: The 25 screenshots, then the runs of DATA_RUNS.
    """
    cells = load_captures()
    for run in DATA_RUNS:
        cells += load_run(run)
    return cells


# The data split of #71, which replaces that of #36. Research runs on the small data set alone, the screenshots
# small.py chose and wrote to SMALL. It is the tuning set; everything else is HELD_OUT, read only by
# evaluate.py --full to check the scheme chosen at the end, and any run added later.
TUNING = 'tuning'
HELD_OUT = 'held-out'
SMALL = os.path.join(os.path.dirname(__file__), 'small.json')
_small = None


def load_small(path=SMALL):
    """
    Returns:
        set[str]: The screenshots of the small data set, as screenshot_of() names them, empty if path is not there.
    """
    if not os.path.exists(path):
        return set()
    with open(path, encoding='utf-8') as f:
        return set(json.load(f)['screenshots'])


def split_of(cell, small=None):
    """
    Args:
        cell (Cell):
        small (set[str]): From load_small(), load_small() itself if None.

    Returns:
        str: TUNING or HELD_OUT. A dock card is on the same side at any crop width.
    """
    global _small
    if small is None:
        if _small is None:
            _small = load_small()
        small = _small
    if screenshot_of(cell) in small:
        return TUNING
    else:
        return HELD_OUT


def find_cell(cells, group, slot):
    for cell in cells:
        if cell.group == group and cell.slot == slot:
            return cell
    raise KeyError('%s slot %s' % (group, slot))
