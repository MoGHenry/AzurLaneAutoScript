"""
Choose the small data set of #71, which research runs on in a few minutes with no perturbation, and write it to SMALL of dataset.py.

    python -m module.level_ocr_test.small

It reads every labelled slot with the readings still compared, as the slots are, and keeps:
    1. The 25 screenshots whole, the only ones evaluate.py times the sidebar on.
    2. Every screenshot with a slot one of those readings gets wrong, a wrong level or a 0, or a slot the tests name.
       Whole too: the model reads the slots of a screenshot in one batch, and a slot read alone can come out
       otherwise, the dark Lv.104 as '10' where its screenshot gives '101'.
    3. FRACTION of the other screenshots of each source, drawn with SEED.
A dock screenshot is one, cut at 62 px or at DOCK_LEVEL_WIDTH.
"""
import json
import random
from collections import OrderedDict

from module.level_ocr_test.dataset import (
    SMALL, find_cell, load_cells, load_dock, load_held_out, narrow_dock, screenshot_of)
from module.level_ocr_test.detection import build_dock_templates
from module.level_ocr_test.evaluate import NAMES, frame_corner_cards, run_all
from module.logger import logger

FRACTION = 0.1
SEED = 71
# Readings left out of the hard slots: LevelOcr of upstream master, the bug itself, which reads 669 of 3542 slots
# wrong, and the schemes of #28 the later ones replaced, 834 to 926 each, mostly dock cards at 62 px.
# A scheme with another detector, like 'pixel_empty@otsu', goes with its scheme.
# So is the single pass of #71: the small data set was chosen before it, and must not follow its misreads.
LEFT_OUT = ('master', 'single_pass', 'baseline', 'pixel_empty', 'digit_count', 'cross_check', 'template')
COMPARED = tuple(name for name in NAMES if name.split('@')[0] not in LEFT_OUT)
# Slots the tests name, by group and slot: Lv.125 read as '-25', the empty slot read as '1',
# the dark Lv.104 and the Lv.120 read with no dash. The gold frame corner cards come from frame_corner_cards().
NAMED_SLOTS = (
    ('20261206_183700 12-4 fleet 2 #2', 4),
    ('20261206_191139 12-4 fleet 1 #1', 2),
    ('20261207_153749 page 5 #1', 6),
    ('20261207_153749 61px page 2 #1', 0),
)


def source_of(cell):
    """
    Returns:
        str: The source of the screenshot, '#29 dock' for a card cut at any width.
    """
    return cell.source.split(' ')[0] + (' dock' if cell.kind.startswith('dock') else '')


def slot_of(cell):
    """
    Returns:
        tuple[str, int]: The screenshot and slot, the same for a dock card cut at any width.
    """
    return screenshot_of(cell), cell.slot


def wrong_slots(results, names=COMPARED):
    """
    Args:
        results (OrderedDict): From run_all().
        names (tuple[str]): Readings to look at.

    Returns:
        list[tuple[str, int]]: Slots some of names gave another level than the correct one, in the order of results.
    """
    wrong = OrderedDict()
    for name in names:
        for cell, record in results[name]:
            if record.value != cell.expected:
                wrong[slot_of(cell)] = True
    return list(wrong)


def choose(cells, kept, fraction=FRACTION, seed=SEED):
    """
    Args:
        cells (list[Cell]): Every labelled slot.
        kept (list[str]): Screenshots kept whole anyway, not drawn.
        fraction (float): Of the other screenshots of each source, at least 1.
        seed (int):

    Returns:
        list[str]: The screenshots drawn, by source in the order of cells, each in the order of cells.
    """
    kept = set(kept)
    by_source = OrderedDict()
    for cell in cells:
        screenshot = screenshot_of(cell)
        if screenshot not in kept:
            by_source.setdefault(source_of(cell), OrderedDict())[screenshot] = True
    rng = random.Random(seed)
    drawn = []
    for screenshots in by_source.values():
        screenshots = list(screenshots)
        chosen = set(rng.sample(screenshots, max(1, round(fraction * len(screenshots)))))
        drawn += [screenshot for screenshot in screenshots if screenshot in chosen]
    return drawn


def main():
    cards = load_dock()
    cells = load_cells() + load_held_out() + cards + narrow_dock(cards)
    logger.info('Reading %d slots with every reading' % len(cells))
    results = run_all(cells, build_dock_templates(cards))
    named = [find_cell(cells, *slot) for slot in NAMED_SLOTS] + frame_corner_cards(cells)
    kept = list(OrderedDict.fromkeys(
        [screenshot_of(cell) for cell in cells if cell.source == 'captures']
        + [screenshot for screenshot, _ in wrong_slots(results)] + [screenshot_of(cell) for cell in named]))
    screenshots = kept + choose(cells, kept)
    with open(SMALL, 'w', encoding='utf-8') as f:
        json.dump(OrderedDict([('fraction', FRACTION), ('seed', SEED), ('kept', len(kept)),
                               ('screenshots', screenshots)]), f, ensure_ascii=False, indent=1)
        f.write('\n')
    small = set(screenshots)
    chosen = [cell for cell in cells if screenshot_of(cell) in small]
    for source in OrderedDict.fromkeys(source_of(cell) for cell in cells):
        logger.info('%s: %d of %d slots' % (
            source, sum(source_of(cell) == source for cell in chosen), sum(source_of(cell) == source for cell in cells)))
    logger.info('Small data set: %d screenshots, %d kept and %d drawn; %d of %d slots' % (
        len(screenshots), len(kept), len(screenshots) - len(kept), len(chosen), len(cells)))


if __name__ == '__main__':
    main()
