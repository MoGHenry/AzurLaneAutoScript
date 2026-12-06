"""
Parse the settings of the LevelOcrTest task, before it enters any map.
"""
import re

from module.level_ocr_test.readings import MAX_LEVEL

SLOTS = 6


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


def parse_stage(text):
    """
    Args:
        text (str | None): A main stage N-4, N from 1 to 15, like '12-4'. None if the GUI box was never filled.

    Returns:
        str: The stage, like '12-4'.

    Raises:
        SettingError: If not N-4 with N from 1 to 15.
    """
    if text is None:
        text = ''
    stage = text.strip()
    if re.fullmatch(r'([1-9]|1[0-5])-4', stage):
        return stage
    else:
        raise SettingError(f'Stage must be one main stage from 1-4 to 15-4, got "{text}"')
