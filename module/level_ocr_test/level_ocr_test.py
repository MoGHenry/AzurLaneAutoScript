"""
LevelOcrTest, a tool task in two modes.
Sidebar: enter stages in order, screenshot the fleet sidebar of each fleet,
compare the readings of the levels, and withdraw without any battle.
Dock: read the levels on the cards of the retire page, in dock.py.

The guide for testers is README.md in this folder.
"""
import os
from datetime import datetime

import module.config.server as server
from module.base.button import Button
from module.base.timer import Timer
from module.base.utils import save_image
from module.campaign.run import CampaignRun
from module.exception import CampaignEnd, GameTooManyClickError, RequestHumanTakeover, ScriptEnd
from module.handler.fast_forward import AUTO_SEARCH, CLEAR_MODE
from module.level_ocr_test.dock import SHOTS, LevelOcrDock
from module.level_ocr_test.live import WIDE_LV_GRID, read_live
from module.level_ocr_test.readings import compare_readings
from module.level_ocr_test.report import save_slot_crops, write_report
from module.level_ocr_test.settings import SettingError, parse_fleets, parse_pages, parse_stages
from module.logger import logger

OUTPUT_FOLDER = './log/level_ocr_test'


class LevelOcrTest(CampaignRun):
    def get_settings(self):
        """
        Returns:
            tuple[list[str], list[str], dict[int, list[int]], int, int]: Stages in order, like ['12-4', '13-4'],
                the items skipped as not a stage,
                the 6 levels of each fleet to test, keyed by fleet index in map, 1 or 2,
                and the fleet numbers of fleet 1 and fleet 2, 0 for fleet 2 if it is not tested.

        Raises:
            RequestHumanTakeover: If a setting is wrong, before any game operation.
        """
        try:
            stages, invalid = parse_stages(self.config.LevelOcrTest_Stage, self.config.LevelOcrTest_All)
            fleets = parse_fleets(
                self.config.LevelOcrTest_Fleet1, self.config.LevelOcrTest_Fleet1Level,
                self.config.LevelOcrTest_Fleet2, self.config.LevelOcrTest_Fleet2Level,
            )
        except SettingError as e:
            logger.critical(e)
            raise RequestHumanTakeover
        for item in invalid:
            logger.warning(f'Skip "{item}", not a main stage from 1-4 to 15-4')
        logger.attr('Stages', ' > '.join(stages))
        for index, levels in fleets.items():
            logger.attr(f'Fleet{index}Level', levels)
        fleet1 = self.config.LevelOcrTest_Fleet1
        if 2 in fleets:
            fleet2 = self.config.LevelOcrTest_Fleet2
        else:
            fleet2 = 0
        return stages, invalid, fleets, fleet1, fleet2

    def get_dock_pages(self):
        """
        Returns:
            int: Dock pages to read.

        Raises:
            RequestHumanTakeover: If the setting is wrong, before any game operation.
        """
        try:
            pages = parse_pages(self.config.LevelOcrTest_DockPages)
        except SettingError as e:
            logger.critical(e)
            raise RequestHumanTakeover
        logger.attr('DockPages', pages)
        return pages

    def map_preparation_open(self, skip_first_screenshot=True):
        """
        Click the stage until its map preparation shows, with the map info loaded.

        Returns:
            bool: If opened, False if the stage didn't open after 5 clicks on it.

        Pages:
            in: stage page, with self.campaign.ENTRANCE found
            out: MAP_PREPARATION, or stage page if failed
        """
        campaign = self.campaign
        campaign.map_clear_percentage_prev = -1
        campaign.map_clear_percentage_timer.reset()
        click_timer = Timer(5)
        click_count = 0
        for _ in campaign.loop(skip_first=skip_first_screenshot, timeout=Timer(60, count=120)):
            if campaign.handle_map_preparation():
                break
            if click_count >= 5:
                logger.warning(f'Failed to open map preparation of {campaign.ENTRANCE}, the stage may be locked')
                return False
            if click_timer.reached() and campaign.appear_then_click(campaign.ENTRANCE):
                click_count += 1
                click_timer.reset()
                continue
        else:
            logger.critical(f'Map preparation of {campaign.ENTRANCE} did not show in 60s')
            raise RequestHumanTakeover
        campaign.map_get_info()
        return True

    def auto_search_get(self, clear_mode):
        """
        Args:
            clear_mode (str): In-game clear mode, from CLEAR_MODE.get().

        Returns:
            str: In-game auto search, 'on', 'off', or 'unknown' if the stage doesn't show it.

        Pages:
            in: MAP_PREPARATION
        """
        campaign = self.campaign
        # AUTO_SEARCH shows only when clear mode is on, after a short animation
        if clear_mode == 'on':
            campaign.map_wait_auto_search()
        state = AUTO_SEARCH.get(main=campaign)
        logger.attr('AUTO_SEARCH', state)
        return state

    def campaign_load(self, stage):
        """
        Args:
            stage (str): Like '1-4'.
        """
        name = 'campaign_' + stage.replace('-', '_')
        self.config.override(Campaign_Name=name)
        self.load_campaign(name, folder='campaign_main')

    def campaign_ensure(self, stage):
        """
        Args:
            stage (str): Like '1-4'.

        Raises:
            ScriptEnd: If the stage is not found on its chapter, like a locked stage.
            GameTooManyClickError: If the chapter doesn't switch, like a locked chapter.

        Pages:
            in: any
            out: stage page, with self.campaign.ENTRANCE found
        """
        if not self.device.has_cached_image:
            self.device.screenshot()
        self.campaign.device.image = self.device.image
        if self.campaign.is_in_map():
            logger.info('Already in map, retreating.')
            try:
                self.campaign.withdraw()
            except CampaignEnd:
                pass
        self.campaign.ensure_campaign_ui(name=stage, mode='normal')
        self.campaign.ENTRANCE.area = self.campaign.ENTRANCE.button

    def stage_open(self, stage):
        """
        Args:
            stage (str): Like '1-4'.

        Returns:
            bool: If the map preparation of the stage opened, False if the stage can't be reached.

        Pages:
            in: any
            out: MAP_PREPARATION, or a campaign page if failed
        """
        self.campaign_load(stage)
        try:
            self.campaign_ensure(stage)
        except (ScriptEnd, GameTooManyClickError) as e:
            logger.warning(f'Failed to reach stage {stage}, the stage or its chapter may be locked, '
                           f'or the game is stuck: {e}')
            return False
        return self.map_preparation_open()

    def sidebar_screenshots(self, grid):
        """
        Wait for the fleet sidebar to stop moving, then take SHOTS screenshots, 1s apart.

        Args:
            grid (ButtonGrid): Level grid of the server.

        Returns:
            list[np.ndarray]:

        Pages:
            in: IN_MAP
        """
        first = grid.buttons[0].area
        last = grid.buttons[-1].area
        area = (first[0], first[1], last[2], last[3])
        sidebar = Button(area=area, color=(), button=area, name='LEVEL_SIDEBAR')
        self.campaign.wait_until_stable(sidebar, timer=Timer(1, count=2), timeout=Timer(10, count=20))

        images = []
        interval = Timer(1)
        for image in self.campaign.loop():
            if interval.reached():
                images.append(image.copy())
                interval.reset()
                logger.info(f'Sidebar screenshot {len(images)}/{SHOTS}')
            if len(images) >= SHOTS:
                break
        return images

    def compare_shots(self, folder, prefix, levels, images, grid):
        """
        Args:
            folder (str): Output folder of this run.
            prefix (str): Like '12-4 fleet 2'.
            levels (list[int]): Correct levels of the fleet.
            images (list[np.ndarray]): Sidebar screenshots.
            grid (ButtonGrid): Level grid of the server.

        Returns:
            list[tuple[str, list[Record]]]: Label and records of each screenshot.
        """
        shots = []
        os.makedirs(folder, exist_ok=True)
        for index, image in enumerate(images):
            label = f'{prefix} #{index + 1}'
            save_image(image, os.path.join(folder, f'sidebar_{label.replace(" #", "_").replace(" ", "_")}.png'))
            read_live(image, grid, WIDE_LV_GRID, label)
            # The copies of older readings are made for the wide grid
            records = compare_readings(image, WIDE_LV_GRID, levels)
            wrong = sum(not record.correct for record in records)
            logger.attr(label, f'{wrong} misread of {len(records)}')
            save_slot_crops(folder, label, image, WIDE_LV_GRID, records)
            shots.append((label, records))
        return shots

    def stage_test(self, stage, fleets, folder):
        """
        Enter the stage, screenshot the sidebar of each fleet, and withdraw.

        Args:
            stage (str): Like '1-4'.
            fleets (dict[int, list[int]]): Levels of each fleet to test, keyed by fleet index in map.
            folder (str): Output folder of this run.

        Returns:
            tuple[list[tuple[str, list[Record]]], np.ndarray, list[str]]: Label and records of each screenshot,
                the first screenshot, and the fleets skipped, like ['1-4 fleet 2'].

        Pages:
            in: MAP_PREPARATION
            out: stage page
        """
        skipped = []
        # Stages that take one fleet, like 1-4, have FLEET_2 = 0 in their map config,
        # and fleet preparation leaves fleet 2 out
        if 2 in fleets and not self.campaign.config.FLEET_2:
            logger.warning(f'Stage {stage} takes one fleet only, skip fleet 2')
            skipped.append(f'{stage} fleet 2')
            fleets = {1: fleets[1]}

        # Keep in-game clear mode as it is, enter_map() would set it to Campaign_UseClearMode
        clear_mode = CLEAR_MODE.get(main=self.campaign)
        logger.attr('CLEAR_MODE', clear_mode)
        self.campaign.config.override(Campaign_UseClearMode=clear_mode == 'on')
        self.campaign.enter_map(self.campaign.ENTRANCE, mode='normal')

        grid = self.campaign._lv_grid()
        shots = []
        first_image = None
        for index, levels in fleets.items():
            # With fleet 1 alone there is nothing to switch to
            if len(fleets) > 1:
                self.campaign.fleet_set(index)
            images = self.sidebar_screenshots(grid)
            if first_image is None:
                first_image = images[0]
            shots += self.compare_shots(folder, f'{stage} fleet {index}', levels, images, grid)

        try:
            self.campaign.withdraw()
        except CampaignEnd:
            pass
        return shots, first_image, skipped

    def auto_search_restore(self, stage):
        """
        Turn in-game auto search back on, from the map preparation of a stage that shows it.

        Args:
            stage (str): Like '1-4'.

        Pages:
            in: any
            out: stage page
        """
        logger.hr('Restore auto search')
        if not self.stage_open(stage):
            logger.warning(f'Failed to open stage {stage} again, turn auto search back on in game by hand')
            return
        self.auto_search_get(CLEAR_MODE.get(main=self.campaign))
        AUTO_SEARCH.set('on', main=self.campaign)
        self.campaign.enter_map_cancel()

    def report_write(self, folder, meta, shots, skipped, skipped_fleets):
        """
        Args:
            folder (str): Output folder of this run.
            meta (dict[str, str]): Head of the report.
            shots (list[tuple[str, list[Record]]]): Label and records of each screenshot so far.
            skipped (list[str]): Stages skipped so far, mistyped ones first.
            skipped_fleets (list[str]): Fleets skipped so far, like ['1-4 fleet 2'].
        """
        if skipped:
            meta['Skipped stages'] = ' > '.join(skipped)
        else:
            meta['Skipped stages'] = '-'
        if skipped_fleets:
            meta['Skipped fleets'] = ', '.join(skipped_fleets)
        else:
            meta['Skipped fleets'] = '-'
        write_report(folder, meta, shots)

    def run(self):
        folder = os.path.join(OUTPUT_FOLDER, datetime.now().strftime('%Y%m%d_%H%M%S'))
        meta = {
            'Server': server.server,
            'Screenshot method': self.config.Emulator_ScreenshotMethod,
        }
        mode = self.config.LevelOcrTest_Mode
        logger.attr('LevelOcrTest_Mode', mode)
        if mode == 'dock':
            pages = self.get_dock_pages()
            extra = self.config.LevelOcrTest_DockFilter
            logger.attr('DockFilter', extra)
            sort = self.config.LevelOcrTest_DockSort
            logger.attr('DockSort', sort)
            LevelOcrDock(config=self.config, device=self.device).run(pages, extra, sort, folder, meta)
        elif mode == 'sidebar':
            self.sidebar_run(folder, meta)
        else:
            logger.critical(f'Unknown LevelOcrTest_Mode: {mode}')
            raise RequestHumanTakeover

    def sidebar_run(self, folder, meta):
        """
        Args:
            folder (str): Output folder of this run.
            meta (dict[str, str]): Head of the report.

        Pages:
            in: any
            out: page_main
        """
        stages, invalid, fleets, fleet1, fleet2 = self.get_settings()

        # Leave other in-game settings as they are.
        # With the default fleet order, fleet index 1 in map is LevelOcrTest_Fleet1
        self.config.override(
            Campaign_Event='campaign_main',
            Campaign_Mode='normal',
            Campaign_UseAutoSearch=False,
            Campaign_Use2xBook=False,
            StopCondition_MapAchievement='non_stop',
            Fleet_Fleet1=fleet1,
            Fleet_Fleet2=fleet2,
            Fleet_FleetOrder='fleet1_mob_fleet2_boss',
            Submarine_Fleet=0,
        )

        shots = []
        # Mistyped stages are skipped too, list them in the report
        skipped = list(invalid)
        # Fleets that couldn't be switched to, like fleet 2 of a stage that takes one fleet
        skipped_fleets = []
        # In-game auto search before the test, and a stage that shows it, to restore it from
        auto_search = 'unknown'
        auto_search_stage = None
        for stage in stages:
            logger.hr(f'Stage {stage}', level=1)
            if not self.stage_open(stage):
                logger.warning(f'Skip stage {stage}')
                skipped.append(stage)
                # Locked chapter clicks CHAPTER_NEXT many times, don't count them for the next stage
                self.device.click_record_clear()
                continue

            if auto_search_stage is None:
                state = self.auto_search_get(CLEAR_MODE.get(main=self.campaign))
                if state in ['on', 'off']:
                    auto_search = state
                    auto_search_stage = stage
                    logger.info(f'In-game auto search is {auto_search}, turn it off for the test')
                    if auto_search == 'on':
                        # Restored only when the run finishes, a run that stops early leaves it off
                        logger.warning('If this run stops before the end, turn auto search back on in game by hand')

            stage_shots, image, stage_skipped = self.stage_test(stage, fleets, folder)
            skipped_fleets += stage_skipped
            if not shots:
                # One full screenshot of the run, to show the screen of the tester
                save_image(image, os.path.join(folder, 'example.png'))
                height, width = image.shape[:2]
                meta['Resolution'] = f'{width}x{height}'
            shots += stage_shots
            # Write after each stage, so a run that stops early keeps what it got
            self.report_write(folder, meta, shots, skipped, skipped_fleets)

        if shots:
            # Again for the stages skipped after the last one tested
            self.report_write(folder, meta, shots, skipped, skipped_fleets)
            logger.info(f'Results saved to {folder}')
        else:
            logger.warning('No stage was tested')

        if auto_search == 'on':
            self.auto_search_restore(auto_search_stage)

        self.ui_goto_main()
