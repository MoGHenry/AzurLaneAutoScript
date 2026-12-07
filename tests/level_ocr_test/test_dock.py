"""Card alignment of the dock mode, fed with JP ship list screenshots.

The screenshots are gitignored: collection/level_ocr_test/dock/page_<n>.png, page 1 as the dock opens,
page 2 after one scroll, with its cards 48 px lower, checked by eye on the "Lv." text; both sorted descending.
"""
import os

import pytest

from module.base.utils import load_image
from module.config.server import set_server
from module.level_ocr_test.dock import card_offset, level_template
from module.retire.dock import DOCK_SORTING

DOCK = 'collection/level_ocr_test/dock'


def load_page(page):
    path = os.path.join(DOCK, 'page_%d.png' % page)
    if not os.path.exists(path):
        pytest.skip('JP dock screenshots are not in %s' % DOCK)
    return load_image(path)


@pytest.mark.parametrize('page, offset', [(1, 0), (2, 48)])
def test_card_offset_finds_how_far_cards_moved_down(page, offset):
    template = level_template(load_page(1))

    assert card_offset(load_page(page), template) == offset


class ScreenshotMain:
    """What DOCK_SORTING.get() needs of a ModuleBase: appear() on one screenshot."""

    def __init__(self, image):
        self.image = image

    def appear(self, button, offset=0):
        if offset:
            return button.match(self.image, offset=offset)
        return button.appear_on(self.image)


@pytest.fixture
def jp_assets():
    set_server('jp')
    yield
    set_server('cn')


@pytest.mark.parametrize('page', [1, 2])
def test_dock_sorting_reads_descending_on_the_ship_list(jp_assets, page):
    # Read before dock_enter() changes the sorting, so that dock_leave() restores it;
    # these screenshots were taken sorted descending
    assert DOCK_SORTING.get(main=ScreenshotMain(load_page(page))) == 'Descending'
