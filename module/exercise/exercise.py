from datetime import timedelta

import module.config.server as server
from module.base.utils import limit_in
from module.config.utils import get_server_last_update
from module.exercise.assets import *
from module.exercise.combat import ExerciseCombat
from module.exercise.rank_choice import rank_choice_order, read_exercise_page
from module.handler.login import LoginHandler
from module.logger import logger
from module.ocr.ocr import Digit, Ocr, OcrYuv
from module.ui.page import page_exercise


class DatedDuration(Ocr):
    def __init__(self, buttons, lang='cnocr', letter=(255, 255, 255), threshold=128, alphabet='0123456789:IDS天日d',
                 name=None):
        super().__init__(buttons, lang=lang, letter=letter, threshold=threshold, alphabet=alphabet, name=name)

    def after_process(self, result):
        result = super().after_process(result)
        result = result.replace('I', '1').replace('D', '0').replace('S', '5')
        return result

    def ocr(self, image, direct_ocr=False):
        """
        Do OCR on a dated duration, such as `10d 01:30:30` or `7日01:30:30`.
        
        Args:
            image:
            direct_ocr:
            
        Returns:
            list, datetime.timedelta: timedelta object, or a list of it.
        """
        result_list = super().ocr(image, direct_ocr=direct_ocr)
        if not isinstance(result_list, list):
            result_list = [result_list]
        result_list = [self.parse_time(result) for result in result_list]
        if len(self.buttons) == 1:
            result_list = result_list[0]
        return result_list

    @staticmethod
    def parse_time(string):
        """
        Args: 
            string (str): `10d 01:30:30` or `7日01:30:30`
        
        Returns:
            datetime.timedelta:
        """
        import re
        result = re.search(r'(\d{1,2})\D?(\d{1,2}):?(\d{2}):?(\d{2})', string)
        if result:
            result = [int(s) for s in result.groups()]
            return timedelta(days=result[0], hours=result[1], minutes=result[2], seconds=result[3])
        else:
            logger.warning(f'Invalid dated duration: {string}')
            return timedelta(days=0, hours=0, minutes=0, seconds=0)


class DatedDurationYuv(DatedDuration, OcrYuv):
    pass


OCR_EXERCISE_REMAIN = Digit(OCR_EXERCISE_REMAIN, letter=(173, 247, 74), threshold=128)
OCR_PERIOD_REMAIN = DatedDuration(OCR_PERIOD_REMAIN, letter=(255, 255, 255), threshold=128)
ADMIRAL_TRIAL_HOUR_INTERVAL = {
    # "aggressive": [336, 0]
    "sun18": [6, 0],
    "sun12": [12, 6],
    "sun0": [24, 12],
    "sat18": [30, 24],
    "sat12": [36, 30],
    "sat0": [48, 36],
    "fri18": [56, 48]
}

REFRESH_RUN_DELAY_MAX = 120


def refresh_run_trigger(server_update, delay):
    """
    Refresh run starts `delay` minutes after each refresh point,
    so opponents who fight as soon as the refresh comes have done so first.

    Args:
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"
        delay (int): Minutes after refresh point, limited in 0 to 120

    Returns:
        list[str]: Such as ["01:00", "13:00", "19:00"]
    """
    delay = limit_in(delay, 0, REFRESH_RUN_DELAY_MAX)
    if isinstance(server_update, str):
        server_update = server_update.replace(' ', '').split(',')

    trigger = []
    for update in server_update:
        hour, minute = [int(x) for x in update.split(':')]
        total = (hour * 60 + minute + delay) % 1440
        trigger.append(f'{total // 60:02d}:{total % 60:02d}')
    return trigger


class Exercise(ExerciseCombat):
    opponent_change_count = 0
    remain = 0
    preserve = 0

    def _new_opponent(self):
        logger.info('New opponent')
        self.appear_then_click(NEW_OPPONENT)
        self.opponent_change_count += 1

        logger.attr("Change_opponent_count", self.opponent_change_count)
        self.config.set_record(Exercise_OpponentRefreshValue=self.opponent_change_count)

        self.ensure_no_info_bar(timeout=3)

    def _opponent_fleet_check_all(self):
        if self.config.Exercise_OpponentChooseMode != 'leftmost':
            super()._opponent_fleet_check_all()

    def _opponent_sort(self, method=None):
        if method is None:
            method = self.config.Exercise_OpponentChooseMode
        if method != 'leftmost':
            return super()._opponent_sort(method=method)
        else:
            return [0, 1, 2, 3]

    def _exercise_once(self):
        """Execute exercise once.

        This method handles exercise refresh and exercise failure.

        Returns:
            bool: True if success to defeat one opponent. False if failed to defeat any opponent and refresh exhausted.
        """
        self._opponent_fleet_check_all()
        while 1:
            for opponent in self._opponent_sort():
                logger.hr(f'Opponent {opponent}', level=2)
                success = self._combat(opponent)
                if success:
                    return success

            if self.opponent_change_count >= 5:
                return False

            self._new_opponent()
            self._opponent_fleet_check_all()

    def _exercise_easiest_else_exp(self):
        """Try easiest first, if unable to beat easiest opponent then switch to max exp opponent and accept the loss.

        This method handles exercise refresh and exercise failure.

        Returns:
            bool: True if success to defeat one opponent. False if failed to defeat any opponent and refresh exhausted.
        """
        method = "easiest_else_exp"
        restore = self.config.Exercise_LowHpThreshold
        threshold = self.config.Exercise_LowHpThreshold
        self._opponent_fleet_check_all()
        while 1:
            opponents = self._opponent_sort(method=method)
            logger.hr(f'Opponent {opponents[0]}', level=2)
            self.config.override(Exercise_LowHpThreshold=threshold)
            success = self._combat(opponents[0])
            if success:
                self.config.override(Exercise_LowHpThreshold=restore)
                return success
            else:
                if self.opponent_change_count < 5:
                    logger.info("Cannot beat calculated easiest opponent, refresh")
                    self._new_opponent()
                    self._opponent_fleet_check_all()
                    continue
                else:
                    logger.info("Cannot beat calculated easiest opponent, MAX EXP then")
                    method = "max_exp"
                    threshold = 0

    def _exercise_choose_mode(self):
        """
        Exercise once by Exercise_OpponentChooseMode, as upstream does.

        Returns:
            bool: True if success to defeat one opponent. False if failed to defeat any opponent and refresh exhausted.
        """
        if self.config.Exercise_OpponentChooseMode == "easiest_else_exp":
            return self._exercise_easiest_else_exp()
        else:
            return self._exercise_once()

    def _get_rank_choice_order(self):
        """
        Read ranks and main power on page_exercise, and order the opponents by rank choice.
        Reread 3 times if a rank is unreadable.

        Returns:
            list[int]: Opponent index, such as [1, 2, 0, 3]. None if ranks are unreadable.
        """
        for n in range(4):
            # Take a new screenshot, opponents may have just changed after a combat or a refresh
            self.device.screenshot()
            self_score, self_rank, ranks, powers = read_exercise_page(self.device.image)
            logger.attr('Self_score', self_score)
            logger.attr('Self_rank', self_rank)
            for index in range(4):
                logger.attr(f'OPPONENT_{index}', f'rank {ranks[index]}, main power {powers[index]}')
            order = rank_choice_order(self_rank=self_rank, ranks=ranks, powers=powers)
            if order is not None:
                logger.attr('Rank_choice_order', order)
                return order
            logger.warning(f'Unreadable rank, read {n + 1}')

        logger.warning('Rank still unreadable after 3 rereads')
        return None

    def _exercise_rank_choice(self):
        """
        Attack opponents by rank choice. After a low HP retreat, attack the next one.
        Refresh opponents only when all 4 failed.
        If ranks are unreadable, this exercise falls back to Exercise_OpponentChooseMode.

        Returns:
            bool: True if success to defeat one opponent. False if failed to defeat any opponent and refresh exhausted.
        """
        while 1:
            order = self._get_rank_choice_order()
            if order is None:
                logger.info('Fall back to OpponentChooseMode')
                return self._exercise_choose_mode()

            for opponent in order:
                logger.hr(f'Opponent {opponent}', level=2)
                success = self._combat(opponent)
                if success:
                    return success

            if self.opponent_change_count >= 5:
                return False

            self._new_opponent()

    def _get_opponent_change_count(self):
        """
        Same day, count set to last known change count or 6 i.e. no refresh
        New day, count set to 0 i.e. can change up to 5 times

        Returns:
            int:
        """
        record = self.config.Exercise_OpponentRefreshRecord
        update = get_server_last_update('00:00')
        if record.date() == update.date():
            # Same Day
            return self.config.Exercise_OpponentRefreshValue
        else:
            # New Day
            self.config.set_record(Exercise_OpponentRefreshValue=0)
            return 0

    def _get_exercise_reset_remain(self):
        """
        Returns:
            datetime.timedelta
        """
        result = OCR_PERIOD_REMAIN.ocr(self.device.image)
        return result

    def _get_exercise_strategy(self):
        """
        Returns:
            int: ExercisePreserve, X times to remain
            list, int: Admiral trial time period
        """
        if self.config.Exercise_ExerciseStrategy == "aggressive":
            preserve = 0
            admiral_interval = None
        else:
            preserve = 5
            admiral_interval = ADMIRAL_TRIAL_HOUR_INTERVAL[self.config.Exercise_ExerciseStrategy]

        return preserve, admiral_interval

    def _game_restart(self):
        """
        Restart the game, as opponent ranks on page_exercise update only after a restart,
        not after re-entering the page (measured on JP, 2026-12-14).

        Restart manually rather than LoginHandler.app_restart(),
        which delays the current task, Exercise, to the next server update.

        Pages:
            in: Any
            out: page_main
        """
        logger.hr('Exercise restart', level=1)
        self.device.app_stop()
        self.device.app_start()
        LoginHandler(self.config, self.device).handle_app_login()

    def run(self):
        # Every run is a refresh run for now, retries included, so every run restarts to read fresh ranks
        self._game_restart()
        self.ui_ensure(page_exercise)

        self.opponent_change_count = self._get_opponent_change_count()
        logger.attr("Change_opponent_count", self.opponent_change_count)
        logger.attr('Exercise_ExerciseStrategy', self.config.Exercise_ExerciseStrategy)
        self.preserve, admiral_interval = self._get_exercise_strategy()

        remain_time = OCR_PERIOD_REMAIN.ocr(self.device.image)
        logger.info(f'Exercise period remain: {remain_time}')

        if admiral_interval is not None and remain_time:
            admiral_start, admiral_end = admiral_interval

            if admiral_start > int(remain_time.total_seconds() // 3600) >= admiral_end:  # set time for getting admiral
                logger.info('Reach set time for admiral trial, using all attempts.')
                self.preserve = 0
            elif int(remain_time.total_seconds() // 3600) < 6:  # if not set to "sun18", still depleting at sunday 18pm.
                logger.info('Exercise period remain less than 6 hours, using all attempts.')
                self.preserve = 0
            else:
                logger.info(f'Preserve {self.preserve} exercise')

        while 1:
            self.remain = OCR_EXERCISE_REMAIN.ocr(self.device.image)
            if self.remain <= self.preserve:
                break

            logger.hr(f'Exercise remain {self.remain}', level=1)
            # Rank choice is tested on JP only, other servers keep OpponentChooseMode
            if server.server == 'jp':
                success = self._exercise_rank_choice()
            else:
                success = self._exercise_choose_mode()
            if not success:
                logger.info('New opponent exhausted')
                break

        # self.equipment_take_off_when_finished()

        # Scheduler
        with self.config.multi_set():
            self.config.set_record(Exercise_OpponentRefreshValue=self.opponent_change_count)
            if self.remain <= self.preserve or self.opponent_change_count >= 5:
                delay = self.config.Exercise_RefreshDelay
                logger.attr('Exercise_RefreshDelay', delay)
                trigger = refresh_run_trigger(self.config.Scheduler_ServerUpdate, delay=delay)
                self.config.task_delay(server_update=trigger)
            else:
                self.config.task_delay(success=False)
