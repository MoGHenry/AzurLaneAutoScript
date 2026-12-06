"""
LevelOcrTest, a tool task: enter a stage, screenshot the fleet sidebar, compare the readings
of the levels, and withdraw without any battle.
"""
import os
from datetime import datetime

import module.config.server as server
from module.base.button import Button
from module.base.timer import Timer
from module.base.utils import save_image
from module.campaign.run import CampaignRun
from module.exception import CampaignEnd, RequestHumanTakeover
from module.handler.fast_forward import AUTO_SEARCH, CLEAR_MODE
from module.level_ocr_test.readings import compare_readings
from module.level_ocr_test.report import save_misread_crops, write_report
from module.level_ocr_test.settings import SettingError, parse_levels, parse_stage
from module.logger import logger

OUTPUT_FOLDER = './log/level_ocr_test'
SHOTS = 3


class LevelOcrTest(CampaignRun):
    def get_settings(self):
        """
        Returns:
            tuple[str, list[int]]: Stage, like '1-4', and the 6 levels of fleet 1.

        Raises:
            RequestHumanTakeover: If a setting is wrong, before any game operation.
        """
        try:
            stage = parse_stage(self.config.LevelOcrTest_Stage)
            levels = parse_levels(self.config.LevelOcrTest_Fleet1Level)
        except SettingError as e:
            logger.critical(e)
            raise RequestHumanTakeover
        logger.attr('Stage', stage)
        logger.attr('Fleet1Level', levels)
        return stage, levels

    def map_preparation_open(self, skip_first_screenshot=True):
        """
        Click the stage until its map preparation shows, with the map info loaded.

        Pages:
            in: stage page, with self.campaign.ENTRANCE found
            out: MAP_PREPARATION
        """
        campaign = self.campaign
        campaign.map_clear_percentage_prev = -1
        campaign.map_clear_percentage_timer.reset()
        click_timer = Timer(5)
        click_count = 0
        for _ in campaign.loop(skip_first=skip_first_screenshot, timeout=Timer(60, count=120)):
            if campaign.handle_map_preparation():
                break
            if click_count > 5:
                logger.critical(f'Failed to open map preparation of {campaign.ENTRANCE}')
                logger.critical('Possible reason #1: The stage is not unlocked')
                raise RequestHumanTakeover
            if click_timer.reached() and campaign.appear_then_click(campaign.ENTRANCE):
                click_count += 1
                click_timer.reset()
                continue
        else:
            logger.critical(f'Map preparation of {campaign.ENTRANCE} did not show in 60s')
            raise RequestHumanTakeover
        campaign.map_get_info()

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

    def campaign_ensure(self, stage):
        """
        Args:
            stage (str): Like '1-4'.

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

    def save_results(self, folder, meta, stage, levels, images, grid):
        """
        Args:
            folder (str): Output folder of this run.
            meta (dict[str, str]): Head of the report, server and screenshot method.
            stage (str):
            levels (list[int]): Correct levels of fleet 1.
            images (list[np.ndarray]): Sidebar screenshots.
            grid (ButtonGrid): Level grid of the server.
        """
        os.makedirs(folder, exist_ok=True)
        save_image(images[0], os.path.join(folder, f'{stage}_fleet_1.png'))
        shots = []
        for index, image in enumerate(images):
            label = f'{stage} fleet 1 #{index + 1}'
            records = compare_readings(image, grid, levels)
            wrong = sum(not record.correct for record in records)
            logger.attr(label, f'{wrong} misread of {len(records)}')
            save_misread_crops(folder, label, image, grid, records)
            shots.append((label, records))
        height, width = images[0].shape[:2]
        meta['Resolution'] = f'{width}x{height}'
        write_report(folder, meta, shots)

    def run(self):
        stage, levels = self.get_settings()
        folder = os.path.join(OUTPUT_FOLDER, datetime.now().strftime('%Y%m%d_%H%M%S'))

        name = 'campaign_' + stage.replace('-', '_')
        # Enter with fleet 1 alone, and leave other in-game settings as they are
        self.config.override(
            Campaign_Name=name,
            Campaign_Event='campaign_main',
            Campaign_Mode='normal',
            Campaign_UseAutoSearch=False,
            Campaign_Use2xBook=False,
            StopCondition_MapAchievement='non_stop',
            Fleet_Fleet1=self.config.LevelOcrTest_Fleet1,
            Fleet_Fleet2=0,
            Submarine_Fleet=0,
        )
        self.load_campaign(name, folder='campaign_main')
        self.campaign_ensure(stage)

        self.map_preparation_open()
        clear_mode = CLEAR_MODE.get(main=self.campaign)
        logger.attr('CLEAR_MODE', clear_mode)
        auto_search = self.auto_search_get(clear_mode)
        logger.info(f'In-game auto search is {auto_search}, turn it off for the test')
        if auto_search == 'on':
            # Restored only when the run finishes, a run that stops early leaves it off
            logger.warning('If this run stops before the end, turn auto search back on in game by hand')
        # Keep in-game clear mode as it is, enter_map() would set it to Campaign_UseClearMode
        self.campaign.config.override(Campaign_UseClearMode=clear_mode == 'on')
        self.campaign.enter_map(self.campaign.ENTRANCE, mode='normal')

        grid = self.campaign._lv_grid()
        images = self.sidebar_screenshots(grid)
        meta = {
            'Server': server.server,
            'Screenshot method': self.config.Emulator_ScreenshotMethod,
        }
        self.save_results(folder, meta, stage, levels, images, grid)
        logger.info(f'Results saved to {folder}')

        try:
            self.campaign.withdraw()
        except CampaignEnd:
            pass

        if auto_search == 'on':
            logger.hr('Restore auto search')
            self.campaign_ensure(stage)
            self.map_preparation_open()
            self.auto_search_get(CLEAR_MODE.get(main=self.campaign))
            AUTO_SEARCH.set('on', main=self.campaign)
            self.campaign.enter_map_cancel()

        self.ui_goto_main()
