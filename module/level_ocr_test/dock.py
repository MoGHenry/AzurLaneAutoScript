"""
Dock mode of LevelOcrTest: read the levels on the cards of the retire page, page by page.
LevelOcr reads dock cards too, in LevelScanner of retirement and in adding tactical class students.

Nothing is selected or confirmed, no ship is retired.
The dock has no correct levels to compare with, the crops are labelled by hand afterwards.
"""
import os

from module.base.button import Button
from module.base.timer import Timer
from module.base.utils import save_image
from module.exception import RequestHumanTakeover
from module.gacha.ui import GachaUI
from module.level_ocr_test.readings import compare_readings
from module.level_ocr_test.report import format_dock_report, save_slot_crops, write_report
from module.logger import logger
from module.retire.assets import IN_RETIREMENT_CHECK
from module.retire.dock import CARD_GRIDS, CARD_LEVEL_GRIDS, DOCK_SCROLL
from module.retire.retirement import Retirement
from module.ui.page import page_build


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


# All 14 cards, to wait until they stop moving
DOCK_CARDS = Button(area=grid_area(CARD_GRIDS), color=(), button=grid_area(CARD_GRIDS), name='DOCK_CARDS')


class LevelOcrDock(GachaUI, Retirement):
    def retire_page_enter(self):
        """
        Open the retire page from the side navbar of the build page, where retire is the bottom item.
        GachaUI.gacha_side_navbar_ensure() doesn't go there, as the retire page has no GACHA_LOAD_ENSURE_BUTTONS.

        Pages:
            in: any
            out: IN_RETIREMENT_CHECK
        """
        logger.hr('Retire page enter')
        self.ui_ensure(page_build)
        click_timer = Timer(3)
        click_count = 0
        for _ in self.loop(timeout=30):
            if self.appear(IN_RETIREMENT_CHECK, offset=(20, 20)):
                break
            if click_timer.reached():
                # Checked when the next click is due, so the 5th click has as long to work as the others
                if click_count >= 5:
                    logger.critical('Failed to open the retire page after 5 clicks')
                    raise RequestHumanTakeover
                _, _, bottom = self._gacha_side_navbar.get_info(main=self)
                if bottom is None:
                    continue
                self.device.click(self._gacha_side_navbar.grids.buttons[bottom])
                click_count += 1
                click_timer.reset()
                continue
        else:
            logger.critical('Retire page did not show in 30s')
            raise RequestHumanTakeover
        # Cards slide in after the page shows
        self.handle_dock_cards_loading()

    def dock_screenshot(self):
        """
        Wait for the cards to stop moving, and return the screenshot.

        Returns:
            np.ndarray:

        Pages:
            in: IN_RETIREMENT_CHECK
        """
        self.wait_until_stable(DOCK_CARDS, timer=Timer(1, count=2), timeout=Timer(10, count=20))
        return self.device.image.copy()

    def dock_next_page(self):
        """
        Returns:
            bool: If scrolled, False if the dock has no more page.

        Pages:
            in: IN_RETIREMENT_CHECK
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
        self.retire_page_enter()
        meta['Mode'] = 'dock'
        results = []
        for page in range(1, pages + 1):
            logger.hr(f'Dock page {page}', level=2)
            if page > 1 and not self.dock_next_page():
                break
            image = self.dock_screenshot()
            label = f'page {page}'
            save_image(image, os.path.join(folder, f'page_{page}.png'))
            if page == 1:
                height, width = image.shape[:2]
                meta['Resolution'] = f'{width}x{height}'
            records = compare_readings(image, CARD_LEVEL_GRIDS, [None] * len(CARD_LEVEL_GRIDS.buttons))
            levels = [record.value for record in records if record.reading == 'master']
            logger.attr(label, levels)
            save_slot_crops(folder, label, image, CARD_LEVEL_GRIDS, records)
            results.append((label, records))
            meta['Pages'] = f'{len(results)} of {pages}'
            # Write after each page, so a run that stops early keeps what it got
            write_report(folder, meta, results, formatter=format_dock_report)
        logger.info(f'Results saved to {folder}')

        self._retirement_quit()
        self.ui_goto_main()
