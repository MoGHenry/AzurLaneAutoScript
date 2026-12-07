"""Card alignment of the dock mode, fed with JP ship list screenshots.

The screenshots are gitignored: collection/level_ocr_test/dock/page_<n>.png, page 1 as the dock opens,
page 2 after one scroll, with its cards 48 px lower, checked by eye on the "Lv." text.
"""
import os

import pytest

from module.base.utils import load_image
from module.level_ocr_test.dock import card_offset, level_template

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
