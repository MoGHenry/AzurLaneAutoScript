"""
In-game check of the LevelOcr this branch carries (#74), JP only.

compare_readings() reads with copies of LevelOcr on wide crops. This reads with the class Alas itself uses,
module.combat.level.LevelOcr, on its own grids and in one call for the whole grid, beside the copy of master.
LevelOcrTest calls it on every screenshot it takes, so its log has both. Afterwards, on the saved screenshots:

    python -m module.level_ocr_test.live <run folder> <labels.json>

labels.json holds the levels seen in game, keyed like the screenshots without their shot number:
{"12-4 fleet 1": [6 levels], "page 1": [14 levels]}, 0 for an empty slot, null for one that can't be seen.
"""
import json
import os
import re
import sys

from module.base.button import ButtonGrid
from module.base.utils import crop, load_image
from module.combat.level import LevelOcr
from module.level_ocr_test.readings import MasterLevelOcr, read_or_error
from module.logger import logger

# Grids of upstream master on JP, that the copies of older readings are made for
WIDE_LV_GRID = ButtonGrid(origin=(34, 125), delta=(0, 100), button_shape=(68, 19), grid_shape=(1, 6))
WIDE_CARD_LEVEL = (74, 5, 136, 27)


class RawLevelOcr(LevelOcr):
    """LevelOcr that keeps what the model read, nothing else changes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.raw = []

    def after_process(self, result):
        self.raw.append(result)
        return super().after_process(result)


def read_live(image, grid, wide_grid, label):
    """
    Args:
        image (np.ndarray): Screenshot, RGB.
        grid (ButtonGrid): Level grid of this branch, Level._lv_grid() or CARD_LEVEL_GRIDS.
        wide_grid (ButtonGrid): The same slots on upstream master's grid.
        label (str): For the log, like '12-4 fleet 1 #1'.

    Returns:
        dict[str, list[tuple[str, int]]]: Raw and level of each slot, by 'master' and 'branch'.
    """
    ocr = RawLevelOcr(grid.buttons, name='LevelOcr')
    levels = ocr.ocr(image)
    branch = list(zip(ocr.raw, levels))
    reader = MasterLevelOcr('jp')
    master = [read_or_error(reader, crop(image, button.area)) for button in wide_grid.buttons]
    logger.attr(f'{label} master', master)
    logger.attr(f'{label} branch', branch)
    return {'master': master, 'branch': branch}


def dock_wide_grid():
    # Import late, module.retire.dock picks its grids by the server as it is imported
    from module.retire.dock import CARD_GRIDS
    return CARD_GRIDS.crop(area=WIDE_CARD_LEVEL, name='LEVEL_WIDE')


def read_folder(folder):
    """
    Args:
        folder (str): Output folder of a LevelOcrTest run.

    Returns:
        list[tuple[str, dict[str, list[tuple[str, int]]]]]: Label and read_live() of each screenshot.
    """
    from module.level_ocr_test.dataset import jp_lv_grid
    from module.level_ocr_test.dock import card_offset, level_template
    from module.retire.dock import CARD_LEVEL_GRIDS
    results = []
    template = None
    for file in sorted(os.listdir(folder), key=lambda name: [int(n) for n in re.findall(r'\d+', name)]):
        sidebar = re.match(r'sidebar_(\d+-\d+)_fleet_(\d)_(\d+)\.png$', file)
        dock = re.match(r'page_(\d+)_(\d+)\.png$', file)
        if sidebar:
            image = load_image(os.path.join(folder, file))
            label = '%s fleet %s #%s' % sidebar.groups()
            results.append((label, read_live(image, jp_lv_grid(), WIDE_LV_GRID, label)))
        elif dock:
            image = load_image(os.path.join(folder, file))
            label = 'page %s #%s' % dock.groups()
            if template is None:
                # Page 1 sorts first, the ship list opens with its cards on the grid
                template = level_template(image)
            move = (0, card_offset(image, template))
            results.append((label, read_live(
                image, CARD_LEVEL_GRIDS.move(move), dock_wide_grid().move(move), label)))
    return results


def compare_labels(results, labels):
    """
    Args:
        results (list): From read_folder().
        labels (dict[str, list[int | None]]): Levels seen in game.

    Returns:
        list[str]: Right and total of each reading, then every wrong slot.
    """
    lines = []
    wrong = []
    for reading in ['master', 'branch']:
        total = 0
        right = 0
        for label, readings in results:
            expected = labels[label.split(' #')[0]]
            if len(expected) != len(readings[reading]):
                raise ValueError(f'{label}: {len(expected)} labels for {len(readings[reading])} slots')
            for slot, (level, (raw, value)) in enumerate(zip(expected, readings[reading])):
                if level is None:
                    continue
                total += 1
                if value == level:
                    right += 1
                else:
                    wrong.append(f'{reading}, {label} slot {slot}: Lv.{level} read {raw!r}, gives {value}')
        lines.append(f'{reading}: {right}/{total}')
    return lines + wrong


if __name__ == '__main__':
    import module.config.server as server
    server.server = 'jp'
    with open(sys.argv[2], encoding='utf-8') as f:
        seen = json.load(f)
    print('\n'.join(compare_labels(read_folder(sys.argv[1]), seen)))
