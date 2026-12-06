"""
Parse the settings of the LevelOcrTest task, before it enters any map.
"""
import re

from module.level_ocr_test.readings import MAX_LEVEL

SLOTS = 6
MAX_PAGES = 100


class SettingError(Exception):
    pass


def parse_levels(text):
    """
    Args:
        text (str | None): Levels of one fleet from top to bottom of the sidebar, separated by spaces,
            like '120 1 75 0 0 0', 0 for an empty slot. None if the GUI box was never filled.

    Returns:
        list[int]: 6 levels.

    Raises:
        SettingError: If not 6 integers, or any is above MAX_LEVEL.
    """
    if text is None:
        text = ''
    words = text.split()
    if len(words) != SLOTS:
        raise SettingError(f'Need {SLOTS} levels separated by spaces, got {len(words)}: "{text}"')
    levels = []
    for word in words:
        if not re.fullmatch(r'[0-9]+', word):
            raise SettingError(f'Level "{word}" is not a whole number: "{text}"')
        level = int(word)
        if level > MAX_LEVEL:
            raise SettingError(f'Level {level} is above {MAX_LEVEL}: "{text}"')
        levels.append(level)
    return levels


def parse_stages(text, all_stages):
    """
    Args:
        text (str | None): Main stages N-4, N from 1 to 15, separated by '>', like '12-4 > 13-4'.
            None if the GUI box was never filled.
        all_stages (bool): Test every stage from 1-4 to 15-4, and ignore text.

    Returns:
        tuple[list[str], list[str]]: Stages to test in order, like ['12-4', '13-4'],
            and the items that are not a stage, to warn about.

    Raises:
        SettingError: If no stage to test.
    """
    if all_stages:
        stages = [f'{chapter}-4' for chapter in range(1, 16)]
        return stages, []

    if text is None:
        text = ''
    # Chinese input methods type the full-width '＞'
    text = text.replace('＞', '>')
    stages = []
    invalid = []
    for item in text.split('>'):
        stage = item.strip()
        if not stage:
            continue
        if re.fullmatch(r'([1-9]|1[0-5])-4', stage):
            stages.append(stage)
        else:
            invalid.append(stage)
    if not stages:
        raise SettingError(f'Need at least one main stage from 1-4 to 15-4, separated by ">", got "{text}"')
    return stages, invalid


def parse_fleets(fleet1, level1, fleet2, level2):
    """
    Args:
        fleet1 (int): Fleet number of fleet 1, 1 to 6.
        level1 (str | None): Levels of fleet 1, as parse_levels() reads.
        fleet2 (int): Fleet number of fleet 2, 0 to 6, 0 for none.
        level2 (str | None): Levels of fleet 2, empty to test fleet 1 alone.

    Returns:
        dict[int, list[int]]: Key is the fleet index in map, 1 or 2, value is its 6 levels.
            Fleet 2 is there only if its levels are filled.

    Raises:
        SettingError: If levels are wrong, or fleet 2 has levels but no fleet number of its own.
    """
    fleets = {1: parse_levels(level1)}
    if level2 is None or not level2.strip():
        return fleets

    if fleet2 == 0:
        raise SettingError('Fleet 2 levels are filled, but fleet 2 number is 0')
    if fleet2 == fleet1:
        raise SettingError(f'Fleet 2 levels are filled, but fleet 2 number is the same as fleet 1: {fleet1}')
    fleets[2] = parse_levels(level2)
    return fleets


def parse_pages(pages):
    """
    Args:
        pages (int | None): Dock pages to read, from the GUI.

    Returns:
        int: Page count, 1 to MAX_PAGES.

    Raises:
        SettingError: If not an integer from 1 to MAX_PAGES.
    """
    if not isinstance(pages, int) or not 1 <= pages <= MAX_PAGES:
        raise SettingError(f'Dock pages must be a whole number from 1 to {MAX_PAGES}, got {pages}')
    return pages
