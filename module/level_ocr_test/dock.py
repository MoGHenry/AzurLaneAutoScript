"""
Dock mode of LevelOcrTest: read the levels on the cards of the ship list, page by page.
LevelOcr reads dock cards too, in LevelScanner of retirement and in adding tactical class students.

Only the filter is changed, and reset at the end; no card is tapped.
The dock has no correct levels to compare with, the crops are labelled by hand afterwards.
"""
import os

from module.base.button import Button
from module.base.timer import Timer
from module.base.utils import save_image
from module.exception import RequestHumanTakeover
from module.level_ocr_test.readings import compare_readings
from module.level_ocr_test.report import format_dock_report, save_slot_crops, write_report
from module.logger import logger
from module.retire.assets import DOCK_CHECK, SHIP_DETAIL_CHECK
from module.retire.dock import CARD_GRIDS, CARD_LEVEL_GRIDS, DOCK_SCROLL, Dock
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

# All 14 cards, to wait until they stop moving
DOCK_CARDS = Button(area=grid_area(CARD_GRIDS), color=(), button=grid_area(CARD_GRIDS), name='DOCK_CARDS')


class LevelOcrDock(Dock):
    def dock_enter(self):
        """
        Open the ship list, filtered to enhanceable ships.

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
        # Sorting and favourite stay as they are in game
        self.dock_filter_set(extra='enhanceable')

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
        Reset the filter, as other tasks expect the dock unfiltered, and go to page_main.

        Pages:
            in: page_dock
            out: page_main
        """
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
        # The cards don't snap to the grid after a scroll, crops of later pages may cut through cards.
        # The whole page is saved, to crop again offline.
        DOCK_SCROLL.next_page(main=self)
        return True

    def run(self, pages, folder, meta):
        """
        Args:
            pages (int): Pages to read, from parse_pages().
            folder (str): Output folder of this run.
            meta (dict[str, str]): Head of the report.

        Pages:
            in: any
            out: page_main
        """
        os.makedirs(folder, exist_ok=True)
        self.dock_enter()
        meta['Mode'] = 'dock'
        results = []
        for page in range(1, pages + 1):
            logger.hr(f'Dock page {page}', level=2)
            if page > 1 and not self.dock_next_page():
                break
            images = self.dock_screenshots()
            if page == 1:
                height, width = images[0].shape[:2]
                meta['Resolution'] = f'{width}x{height}'
            for index, image in enumerate(images):
                label = f'page {page} #{index + 1}'
                save_image(image, os.path.join(folder, f'page_{page}_{index + 1}.png'))
                records = compare_readings(image, CARD_LEVEL_GRIDS, [None] * len(CARD_LEVEL_GRIDS.buttons))
                levels = [record.value for record in records if record.reading == 'master']
                logger.attr(label, levels)
                save_slot_crops(folder, label, image, CARD_LEVEL_GRIDS, records)
                results.append((label, records))
            meta['Pages'] = f'{page} of {pages}, {SHOTS} screenshots each'
            # Write after each page, so a run that stops early keeps what it got
            write_report(folder, meta, results, formatter=format_dock_report)
        logger.info(f'Results saved to {folder}')

        self.dock_leave()
