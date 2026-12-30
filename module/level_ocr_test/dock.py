"""
Dock mode of LevelOcrTest: read the levels on the cards of the ship list, page by page.
LevelOcr reads dock cards too, in LevelScanner of retirement and in adding tactical class students.

Only the filter and the sorting are changed, and reset at the end; no card is tapped.
The dock has no correct levels to compare with, the crops are labelled by hand afterwards.
"""
import os

import cv2
import numpy as np

import module.config.server as server
from module.base.button import Button
from module.base.timer import Timer
from module.base.utils import crop, rgb2luma, save_image
from module.exception import RequestHumanTakeover
from module.level_ocr_test.live import dock_wide_grid, read_live
from module.level_ocr_test.readings import compare_readings
from module.level_ocr_test.report import format_dock_report, save_slot_crops, write_report
from module.logger import logger
from module.retire.assets import DOCK_CHECK, SHIP_DETAIL_CHECK
from module.retire.dock import CARD_GRIDS, CARD_LEVEL_GRIDS, DOCK_SCROLL, DOCK_SORTING, Dock
from module.ui.page import page_dock


def grid_area(grid):
    """
    Args:
        grid (ButtonGrid):

    Returns:
        tuple[int, int, int, int]: Area that covers every button of the grid.
    """
    first = grid.buttons[0].area
    last = grid.buttons[-1].area
    return first[0], first[1], last[2], last[3]


# Screenshots of each dock page and of each fleet sidebar, each read by every reading
SHOTS = 5

# CARD_LEVEL_GRIDS of this branch cuts "Lv." off on JP (#73), level_template() needs it
if server.server == 'jp':
    WIDE_LEVEL_GRIDS = dock_wide_grid()
else:
    WIDE_LEVEL_GRIDS = CARD_LEVEL_GRIDS

# Distance between the tops of two card rows
CARD_PITCH = CARD_LEVEL_GRIDS.buttons[7].area[1] - CARD_LEVEL_GRIDS.buttons[0].area[1]
# Width of "Lv." on the left of a level crop, the same on every card
TEMPLATE_WIDTH = 24
# The template match slides from this far left of a level crop to its right edge. The level is right-aligned,
# so "Lv." moves right as the level gets shorter: 10 px from "Lv.70" to "Lv.1". Slid only 3 px each way,
# it found no "Lv." on a page of Lv.1 and put the crops 14 px too low (#31).
TEMPLATE_LEFT_MARGIN = 3


def level_template(image):
    """
    Args:
        image (np.ndarray): Screenshot of the ship list as it opens, cards on the grid.

    Returns:
        np.ndarray: "Lv." of the first card, luma.
    """
    x1, y1, _, y2 = WIDE_LEVEL_GRIDS.buttons[0].area
    return rgb2luma(crop(image, (x1, y1, x1 + TEMPLATE_WIDTH, y2)))


def card_offset(image, template):
    """
    The cards don't snap to the grid after a scroll. Find how far they moved down,
    by matching "Lv." at each card's column, summed over all cards.

    Args:
        image (np.ndarray): Screenshot of the ship list.
        template (np.ndarray): From level_template().

    Returns:
        int: Pixels the cards are below CARD_LEVEL_GRIDS, 0 to CARD_PITCH - 1.
    """
    luma = rgb2luma(image)
    height = template.shape[0]
    total = np.zeros(CARD_PITCH, dtype=np.float32)
    for button in WIDE_LEVEL_GRIDS.buttons:
        x1, y1, x2, _ = button.area
        strip = luma[y1:y1 + CARD_PITCH + height - 1, x1 - TEMPLATE_LEFT_MARGIN:x2]
        result = cv2.matchTemplate(strip, template, cv2.TM_CCOEFF_NORMED)
        total += result.max(axis=1)
    return int(total.argmax())

# All 14 cards, to wait until they stop moving
DOCK_CARDS = Button(area=grid_area(CARD_GRIDS), color=(), button=grid_area(CARD_GRIDS), name='DOCK_CARDS')


class LevelOcrDock(Dock):
    # State of DOCK_SORTING that dock_enter() changed, 'Ascending' or 'Descending', restored by dock_leave();
    # None if dock_enter() kept it, or didn't know it
    sort_before = None

    def dock_enter(self, extra, sort):
        """
        Open the ship list, with the extra filter and the sorting.

        Args:
            extra (str): 'enhanceable' or 'no_limit', from DockFilter.
            sort (str): 'keep', 'ascending' or 'descending', from DockSort.

        Returns:
            str: Sorting the cards are read in, for the report, like 'ascending (was Descending)'.

        Pages:
            in: any
            out: page_dock
        """
        logger.hr('Dock enter')
        self.ui_get_current_page()
        if self.ui_current != page_dock:
            self.ui_goto_main()
            self.dock_tap_once()
        self.dock_confirm()
        # Favourite stays as it is in game
        self.dock_filter_set(extra=extra)
        # Read in every case, so that the report says the order the cards were read in
        self.device.screenshot()
        before = DOCK_SORTING.get(main=self)
        logger.attr('DockSortBefore', before)
        if sort == 'keep':
            return f'keep ({before})'
        if sort == 'ascending':
            descending = False
        elif sort == 'descending':
            descending = True
        else:
            logger.warning(f'Unknown DockSort: {sort}, sorting kept as it is')
            return f'keep ({before})'
        if before == 'unknown':
            logger.warning('Sorting of the ship list is not known, it is not restored at the end')
        else:
            self.sort_before = before
        self.dock_sort_method_dsc_set(descending)
        return f'{sort} (was {before})'

    def dock_tap_once(self):
        """
        Tap the dock entrance of page_main once, and wait for the ship list without tapping again.
        ui_goto taps the entrance again every 5s until the ship list shows: on JP with uiautomator2,
        screenshots lagged seconds behind, so the second tap landed on the open ship list.

        Raises:
            RequestHumanTakeover: If the ship list doesn't show in 30s.

        Pages:
            in: page_main
            out: page_dock
        """
        clicked = False
        for _ in self.loop(timeout=30):
            if self.appear(DOCK_CHECK, offset=(20, 20)):
                return
            if not clicked and self.ui_main_appear_then_click(page_dock):
                clicked = True
        logger.critical('Ship list did not show in 30s after tapping the dock entrance, stop')
        raise RequestHumanTakeover

    def dock_confirm(self):
        """
        Wait until the ship list shows for 1s, before tapping DOCK_FILTER.
        On JP with uiautomator2, screenshots lagged seconds behind: a second tap on the dock entrance
        opened a ship detail page, and DOCK_FILTER then landed on its gem button, opening the gem purchase popup.

        Raises:
            RequestHumanTakeover: If a ship detail page shows, or the ship list doesn't hold for 1s in 10s.

        Pages:
            in: page_dock
            out: page_dock
        """
        confirm = Timer(1, count=3)
        for _ in self.loop(timeout=10):
            if self.appear(SHIP_DETAIL_CHECK, offset=(20, 20)):
                logger.critical('Ship detail page shows instead of the ship list, stop without tapping')
                raise RequestHumanTakeover
            if self.appear(DOCK_CHECK, offset=(20, 20)):
                confirm.start()
                if confirm.reached():
                    return
            else:
                confirm.clear()
        logger.critical('Ship list did not hold for 1s in 10s, stop without tapping')
        raise RequestHumanTakeover

    def dock_leave(self):
        """
        Restore the sorting dock_enter() changed, reset the filter, as other tasks expect the dock unfiltered,
        and go to page_main.

        Pages:
            in: page_dock
            out: page_main
        """
        if self.sort_before is not None:
            self.dock_sort_method_dsc_set(self.sort_before == 'Descending', wait_loading=False)
        self.dock_filter_set(wait_loading=False)
        self.ui_goto_main()

    def dock_screenshots(self):
        """
        Wait for the cards to stop moving, then take SHOTS screenshots, 1s apart.
        Each is read on its own, so a misread from one bad frame shows as a disagreement between shots.

        Returns:
            list[np.ndarray]:

        Pages:
            in: page_dock
        """
        self.wait_until_stable(DOCK_CARDS, timer=Timer(1, count=2), timeout=Timer(10, count=20))
        images = []
        interval = Timer(1)
        for image in self.loop():
            if interval.reached():
                images.append(image.copy())
                interval.reset()
                logger.info(f'Dock screenshot {len(images)}/{SHOTS}')
            if len(images) >= SHOTS:
                break
        return images

    def dock_next_page(self):
        """
        Returns:
            bool: If scrolled, False if the dock has no more page.

        Pages:
            in: page_dock
        """
        if not DOCK_SCROLL.appear(main=self):
            logger.info('Dock has no scroll bar, one page only')
            return False
        if DOCK_SCROLL.at_bottom(main=self):
            logger.info('Dock scroll reached bottom')
            return False
        # The cards don't snap to the grid after a scroll, run() moves the crops by card_offset()
        DOCK_SCROLL.next_page(main=self)
        return True

    def run(self, pages, extra, sort, folder, meta):
        """
        Args:
            pages (int): Pages to read, from parse_pages().
            extra (str): Extra filter of the ship list, from DockFilter.
            sort (str): Sorting of the ship list, from DockSort.
            folder (str): Output folder of this run.
            meta (dict[str, str]): Head of the report.

        Pages:
            in: any
            out: page_main
        """
        os.makedirs(folder, exist_ok=True)
        sorting = self.dock_enter(extra, sort)
        meta['Mode'] = 'dock'
        meta['Filter'] = extra
        meta['Sort'] = sorting
        # Updated after each page, set here to stay above the offsets in the report
        meta['Pages'] = f'0 of {pages}, {SHOTS} screenshots each'
        results = []
        for page in range(1, pages + 1):
            logger.hr(f'Dock page {page}', level=2)
            if page > 1 and not self.dock_next_page():
                break
            images = self.dock_screenshots()
            if page == 1:
                height, width = images[0].shape[:2]
                meta['Resolution'] = f'{width}x{height}'
                # The ship list opens with its cards on the grid
                template = level_template(images[0])
            offsets = []
            for index, image in enumerate(images):
                label = f'page {page} #{index + 1}'
                save_image(image, os.path.join(folder, f'page_{page}_{index + 1}.png'))
                offset = card_offset(image, template)
                offsets.append(offset)
                grid = WIDE_LEVEL_GRIDS.move((0, offset))
                read_live(image, CARD_LEVEL_GRIDS.move((0, offset)), grid, label)
                records = compare_readings(image, grid, [None] * len(grid.buttons))
                levels = [record.value for record in records if record.reading == 'master']
                logger.attr(label, f'offset {offset}, {levels}')
                save_slot_crops(folder, label, image, grid, records)
                results.append((label, records))
            meta[f'Page {page} offset'] = ' '.join(str(offset) for offset in offsets)
            meta['Pages'] = f'{page} of {pages}, {SHOTS} screenshots each'
            # Write after each page, so a run that stops early keeps what it got
            write_report(folder, meta, results, formatter=format_dock_report)
        logger.info(f'Results saved to {folder}')

        self.dock_leave()
