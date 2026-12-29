from datetime import datetime, timedelta

import module.config.server as server
from module.base.timer import Timer
from module.base.utils import limit_in
from module.config.utils import get_server_last_update, server_time_offset
from module.exercise.assets import *
from module.exercise.combat import ExerciseCombat
from module.exercise.exercise_record import (
    GENERAL_SCORE, JST, exercise_period, format_baseline, parse_baseline, read_exercise_summary, record_exercise, record_patrol,
    sprint_push_text, update_baseline
)
from module.exercise.rank_choice import rank_choice_order, read_exercise_page, read_opponent_titles, score_choice_order
from module.exercise.ranking import ExerciseRanking, RANKING_TOP, opponent_score, ranking_score
from module.handler.login import LoginHandler
from module.logger import logger
from module.notify import handle_notify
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
# Refresh points to sprint at, and hours from each to the end of exercise period.
# Exercise period ends at Monday 00:00, so sun18 is 6 hours before it.
SPRINT_HOURS_TO_PERIOD_END = {
    'fri18': 54,
    'sat0': 48,
    'sat12': 36,
    'sat18': 30,
    'sun0': 24,
    'sun12': 12,
    'sun18': 6,
}
# A sprint starts this long before its refresh point, to use the preserved exercise first
SPRINT_AHEAD = timedelta(minutes=15)
# Within the last refresh point, sun18, all exercise are used, sun18 checked or not
PERIOD_LAST_HOURS = 6

REFRESH_RUN_DELAY_MAX = 120
# After a sprint's refresh point, read exercise remain every few seconds until the refresh adds some,
# and restart the game if it does not in 2 minutes
SPRINT_REFRESH_INTERVAL = 5
SPRINT_REFRESH_TIMEOUT = 120
# An opponent risen this much from its baseline rank is worth an opportunistic attack.
# Hard-coded for now, to be tuned from patrol record.
OPPORTUNISTIC_RISE = 0.25
# From captain up, a patrol attacks by score difference instead, if it gets a win +1 bonus.
# (lowest own score of the title, lowest score difference for +1), from BWiki 演习, see TITLE_BASE.
# A general and a colonel of 1050 and above out of the top 1000 share 35, so own rank is not needed.
# Seen in game: a difference of 40 got +1 (2026-12-19); the other thresholds are not.
BONUS_THRESHOLD = [
    (GENERAL_SCORE, 35),  # General, and colonel of 1050 and above out of the top 1000
    (850, 14),  # Colonel
    (400, 24),  # Captain to Commander
]
# Patrol times, server time, the 3-hour slots between refresh points.
# The refresh run restarts anyway, so 00:00, 12:00 and 18:00 take no patrol.
PATROL_TIMES = [(3, 0), (6, 0), (9, 0), (15, 0), (21, 0)]
# Exercise remain stops at 10, and each refresh point adds 5
EXERCISE_MAX = 10
EXERCISE_REFRESH_ADD = 5
# Refresh opponents up to this many times to find one scored above self, counted again after each fight
OPPONENT_SEARCH_REFRESH = 3
# Patrol fights only with this many exercise left, so at least 4 are kept for the sprint after it
PATROL_REMAIN_MIN = 5


def parse_server_update(server_update):
    """
    Args:
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"

    Returns:
        list[tuple[int, int]]: Hour and minute of each, such as [(0, 0), (12, 0), (18, 0)]
    """
    if isinstance(server_update, str):
        server_update = server_update.replace(' ', '').split(',')
    points = []
    for update in server_update:
        hour, minute = [int(x) for x in update.split(':')]
        points.append((hour, minute))
    return points


def sprint_active(period_remain, sprints):
    """
    A sprint at refresh point R lasts from R-15min to the next refresh point.

    Args:
        period_remain (timedelta): Exercise period remain, from OCR_PERIOD_REMAIN, 0 if unread
        sprints (list[str]): Checked sprints, such as ['sat18', 'sun18']

    Returns:
        str: The sprint now, such as 'sat18', or None if not in a sprint
    """
    # Only the time to period end matters, any period end does
    period_end = datetime(2000, 1, 1)
    now = period_end - period_remain
    for sprint in sprints:
        start, _, end = sprint_window(period_end, sprint)
        if start <= now < end:
            return sprint
    return None


def sprint_window(period_end, sprint):
    """
    Args:
        period_end (datetime): End of exercise period
        sprint (str): Such as 'sat18'

    Returns:
        datetime: Start of the sprint, R-15min
        datetime: Its refresh point R
        datetime: End of the sprint, the next refresh point, or the end of period after sun18
    """
    hours = SPRINT_HOURS_TO_PERIOD_END[sprint]
    point = period_end - timedelta(hours=hours)
    end = period_end
    for other in SPRINT_HOURS_TO_PERIOD_END.values():
        if other < hours:
            end = min(end, period_end - timedelta(hours=other))
    return point - SPRINT_AHEAD, point, end


def sprint_today(now, period_end, sprints):
    """
    Opponent refresh count resets at 00:00 server time, a patrol on the day of a checked sprint leaves it to the sprint.

    Args:
        now (datetime): Server time
        period_end (datetime): End of exercise period, server time
        sprints (list[str]): Checked sprints, such as ['sat18', 'sun18']

    Returns:
        bool: True if the refresh point of a checked sprint is on the server day of now
    """
    for sprint in sprints:
        _, point, _ = sprint_window(period_end, sprint)
        if point.date() == now.date():
            return True
    return False


def fight_after_search(remain):
    """
    After OPPONENT_SEARCH_REFRESH refreshes found no opponent scored above self.
    A sprint chooses by rank, so never gets here.

    Args:
        remain (int): Exercise remain

    Returns:
        bool: True to fight opponents scored below self anyway, only what would overflow at the next refresh point.
    """
    return remain > EXERCISE_MAX - EXERCISE_REFRESH_ADD


def cross_month_in_sprint(cross_month_next_run, period_end, sprint):
    """
    OpsiCrossMonth runs 10 minutes before OpSi resets and waits in its task until then.
    A sprint keeps Exercise busy from R-15min to some minutes after R, which would make OpsiCrossMonth late,
    so Exercise yields to it if it runs then, such as in sat0 or sun0 when the 1st comes at R.
    Later in the sprint, Exercise has finished, and yielding would lose the sprint.

    Args:
        cross_month_next_run (datetime): NextRun of OpsiCrossMonth
        period_end (datetime): End of exercise period, in the same timezone
        sprint (str): Such as 'sat18'

    Returns:
        bool: True if Exercise yields to OpsiCrossMonth
    """
    start, point, _ = sprint_window(period_end, sprint)
    return start <= cross_month_next_run < point + SPRINT_AHEAD


def restart_after_sprint(restart_next_run, period_end, sprint):
    """
    A sprint has restarted the game already, so Restart in the sprint, such as 00:00 in sat0 and sun0,
    goes to the next day.

    Args:
        restart_next_run (datetime): NextRun of Restart
        period_end (datetime): End of exercise period, in the same timezone
        sprint (str): Such as 'sat0'

    Returns:
        datetime: New NextRun of Restart, or None to keep it
    """
    start, _, end = sprint_window(period_end, sprint)
    if start <= restart_next_run < end:
        return restart_next_run + timedelta(days=1)
    return None


def sprint_preserve(period_remain, sprints):
    """
    Args:
        period_remain (timedelta): Exercise period remain, from OCR_PERIOD_REMAIN, 0 if unread
        sprints (list[str]): Checked sprints, such as ['sat18', 'sun18']

    Returns:
        int: Exercise to preserve
    """
    if not sprints:
        return 0
    if not period_remain:
        # Unread, keep the preserved exercise for the sprint
        return 5
    if sprint_active(period_remain, sprints) is not None:
        return 0
    if period_remain <= timedelta(hours=PERIOD_LAST_HOURS):
        return 0
    return 5


def exercise_next_run(now, period_remain, sprints, server_update, delay, patrol=False):
    """
    The next run is the earliest one of:
    - R-15min of the next checked sprint
    - the next refresh run, which is `delay` minutes after a refresh point,
      so opponents who fight as soon as the refresh comes have done so first,
      or at the refresh point itself if it is a checked sprint
    - the next patrol time outside checked sprints, if patrol is on

    Args:
        now (datetime): Server time now, naive.
        period_remain (timedelta): Exercise period remain, from OCR_PERIOD_REMAIN, 0 if unread
        sprints (list[str]): Checked sprints, such as ['sat18', 'sun18']
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"
        delay (int): Minutes after refresh point, limited in 0 to 120
        patrol (bool): True to patrol at PATROL_TIMES

    Returns:
        datetime: Server time of the next run
    """
    delay = limit_in(delay, 0, REFRESH_RUN_DELAY_MAX)

    sprint_points = []
    if period_remain:
        period_end = now + period_remain
        for sprint in sprints:
            sprint_points.append(period_end - timedelta(hours=SPRINT_HOURS_TO_PERIOD_END[sprint]))

    run = []
    for point in sprint_points:
        wake = point - SPRINT_AHEAD
        if wake > now:
            run.append(wake)

    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for day in range(-1, 3):
        for hour, minute in parse_server_update(server_update):
            point = today + timedelta(days=day, hours=hour, minutes=minute)
            trigger = point + timedelta(minutes=delay)
            for sprint_point in sprint_points:
                # A sprint point comes from period remain on screen, read some seconds before now,
                # so it is not exactly on the refresh point. Refresh points are 6 hours apart at least.
                if abs(sprint_point - point) < SPRINT_AHEAD:
                    trigger = point
            if trigger > now:
                run.append(trigger)

    if patrol:
        for day in range(0, 2):
            for hour, minute in PATROL_TIMES:
                time = today + timedelta(days=day, hours=hour, minutes=minute)
                if time <= now:
                    continue
                if period_remain and sprint_active(now + period_remain - time, sprints) is not None:
                    continue
                run.append(time)

    return min(run)


def read_or_none(value):
    """
    Args:
        value (int): A number from Digit, which gives 0 when it reads nothing.

    Returns:
        int: None if unread, for an empty cell in exercise record.
    """
    if value > 0:
        return value
    else:
        return None


def refresh_run_type(now, server_update, delay):
    """
    A run started once the latest refresh point and its delay have passed is the refresh run, a rerun after an error too.
    A run started between a refresh point and its delay, such as one started by hand, is another run.

    Args:
        now (datetime): Server time now, naive.
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"
        delay (int): Minutes after refresh point, limited in 0 to 120

    Returns:
        str: 'refresh' or 'other'
    """
    delay = limit_in(delay, 0, REFRESH_RUN_DELAY_MAX)

    latest = latest_refresh_point(now, server_update)
    if now - latest >= timedelta(minutes=delay):
        return 'refresh'
    else:
        return 'other'


def latest_refresh_point(now, server_update):
    """
    Args:
        now (datetime): Server time now, naive.
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"

    Returns:
        datetime: Server time of the latest refresh point, now included
    """
    latest = None
    for hour, minute in parse_server_update(server_update):
        point = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if point > now:
            point -= timedelta(days=1)
        if latest is None or point > latest:
            latest = point
    return latest


def patrol_due(now, last_run, period_remain, sprints, server_update, delay):
    """
    A run is a patrol if no refresh point has passed since the last run, however many patrol times it missed.
    Past a refresh point, it is the refresh run, without patrol first. A run in a sprint is the sprint.

    A run that ended between the latest refresh point and its delay, such as one woken late for a patrol,
    was not the refresh run, so the refresh run after it is still due.

    Args:
        now (datetime): Server time now, naive.
        last_run (datetime): Server time the last Exercise run ended, naive.
        period_remain (timedelta): Exercise period remain, 0 if unknown
        sprints (list[str]): Checked sprints, such as ['sat18', 'sun18']
        server_update (str, list[str]): Refresh points, such as "00:00, 12:00, 18:00"
        delay (int): Minutes after refresh point, limited in 0 to 120

    Returns:
        bool:
    """
    if sprint_active(period_remain, sprints) is not None:
        return False
    delay = limit_in(delay, 0, REFRESH_RUN_DELAY_MAX)
    refresh_run = latest_refresh_point(now, server_update) + timedelta(minutes=delay)
    return refresh_run <= last_run


def opportunistic_choice(self_rank, ranks, baseline):
    """
    An opponent has risen clearly if its rank now is at least 25% above its baseline rank, and above own rank.
    Such an opponent has fought a lot since, so its score is likely above own score, and a win takes a bonus.

    Args:
        self_rank (int): Own rank, 0 if unreadable
        ranks (list[int]): Rank of each opponent now, 0 if unreadable
        baseline (list[int, None]): Baseline rank of each opponent, None if not read yet

    Returns:
        int: Index of the opponent risen the most, by ratio, leftmost on a tie.
            None if no one has risen clearly, or a rank is unreadable.
    """
    if self_rank <= 0 or min(ranks) <= 0:
        return None

    choice = None
    best = 0
    for index, (rank, base) in enumerate(zip(ranks, baseline)):
        if base is None:
            continue
        if rank >= self_rank:
            continue
        # 0.75 is exact in float, so 600 from 800 is on the boundary
        if rank > base * (1 - OPPORTUNISTIC_RISE):
            continue
        rise = (base - rank) / base
        if rise > best:
            choice = index
            best = rise
    return choice


def bonus_threshold(self_score):
    """
    Lowest score difference (opponent's score - own score) that gets a win +1 bonus, by own title, from BWiki 演习.
    A general and a colonel of 1050 and above out of the top 1000 share the general table, so rank is not needed.

    Args:
        self_score (int): Own score, 0 if unread

    Returns:
        int: None below captain, or if own score is unread
    """
    if self_score <= 0:
        return None
    for lowest, threshold in BONUS_THRESHOLD:
        if self_score >= lowest:
            return threshold
    return None


def patrol_choice(self_score, self_rank, ranks, baseline, scores):
    """
    From captain up, attack the opponent of the largest score difference, if it gets a +1 bonus.
    Below captain, or if own score or all opponent scores are unknown, attack by opportunistic_choice().

    Args:
        self_score (int): Own score, 0 if unread
        self_rank (int): Own rank, 0 if unread
        ranks (list[int]): Rank of each opponent now, 0 if unreadable
        baseline (list[int, None]): Baseline rank of each opponent, None if not read yet
        scores (list[int, None]): Score of each opponent, see opponent_score(). None if unknown.

    Returns:
        int: Index of the opponent to attack, leftmost on a tie. None if no one.
    """
    threshold = bonus_threshold(self_score)
    if threshold is None:
        return opportunistic_choice(self_rank=self_rank, ranks=ranks, baseline=baseline)
    known = False
    for score in scores:
        if score is not None:
            known = True
    if not known:
        # Such as the ranking page unread
        return opportunistic_choice(self_rank=self_rank, ranks=ranks, baseline=baseline)

    choice = None
    best = None
    for index, score in enumerate(scores):
        if score is None:
            continue
        difference = score - self_score
        if difference < threshold:
            continue
        if best is None or difference > best:
            choice = index
            best = difference
    return choice


class Exercise(ExerciseCombat, ExerciseRanking):
    opponent_change_count = 0
    remain = 0
    preserve = 0
    # Type of the fights in this run in exercise record, 'sprint', 'refresh', 'opportunistic' or 'other'
    run_type = 'other'
    # Last reading of page_exercise, None if opponents may have changed since
    page_reading = None
    # Score by rank in the top 100, read on the ranking page as needed in this run, see _ranking_scores().
    # An empty dict once a run starts.
    top_scores = None
    # True if a run stops fighting, as it found no opponent scored above self and keeps exercise for later
    opponent_search_stop = False

    def _new_opponent(self):
        logger.info('New opponent')
        self.appear_then_click(NEW_OPPONENT)
        self.opponent_change_count += 1
        if server.server == 'jp':
            self._reset_baseline()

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

    def _reset_baseline(self):
        """
        Opponents change after Alas fights or refreshes them,
        the next reading of page_exercise records baseline rank again.
        """
        self.page_reading = None
        self.config.Exercise_BaselineRank = format_baseline([None, None, None, None])

    def _read_exercise_page(self):
        """
        Read own score and rank, and rank, main power and title of each opponent on page_exercise.
        Reread 3 times if one is unreadable, and keep what is read then.
        Empty slots of baseline rank take the ranks read.

        Returns:
            dict: Keys are self_score, self_rank, ranks, powers, titles and baseline.
                0 or '' if unreadable, None in baseline if not read yet.

        Pages:
            in: page_exercise
        """
        for n in range(4):
            # Take a new screenshot, opponents may have just changed after a combat or a refresh
            self.device.screenshot()
            self_score, self_rank, ranks, powers = read_exercise_page(self.device.image)
            titles = read_opponent_titles(self.device.image)
            logger.attr('Self_score', self_score)
            logger.attr('Self_rank', self_rank)
            for index in range(4):
                logger.attr(f'OPPONENT_{index}',
                            f'rank {ranks[index]}, main power {powers[index]}, title {titles[index]}')
            if self_score > 0 and self_rank > 0 and min(ranks) > 0 and all(titles):
                break
            logger.warning(f'Unreadable exercise page, read {n + 1}')
        else:
            logger.warning('Exercise page still unreadable after 3 rereads')

        baseline = parse_baseline(self.config.Exercise_BaselineRank)
        baseline = update_baseline(baseline, ranks=ranks)
        logger.attr('Baseline_rank', baseline)
        self.config.Exercise_BaselineRank = format_baseline(baseline)

        self.page_reading = {
            'self_score': self_score, 'self_rank': self_rank, 'ranks': ranks, 'powers': powers, 'titles': titles,
            'baseline': baseline,
        }
        return self.page_reading

    def _get_rank_choice_order(self):
        """
        Order the opponents on page_exercise by rank choice, from ranks and main power.

        Returns:
            list[int]: Opponent index, such as [1, 2, 0, 3]. None if ranks are unreadable.
        """
        reading = self.page_reading
        if reading is None:
            reading = self._read_exercise_page()
        order = rank_choice_order(self_rank=reading['self_rank'], ranks=reading['ranks'], powers=reading['powers'])
        if order is None:
            logger.warning('Rank unreadable')
            return None
        logger.attr('Rank_choice_order', order)
        return order

    def _combat(self, opponent):
        """
        Fight one opponent, and record each fight in exercise record.
        Exercise record reads page_exercise, which is tested on JP only, other servers record nothing.

        Args:
            opponent(int): From left to right. 0 to 3.

        Returns:
            bool: True if wins. False if challenge times exhausted.
        """
        # super()._combat() fights up to Exercise_OpponentTrial times, _combat_execute() collects each result
        self.combat_results = []
        if server.server != 'jp':
            return super()._combat(opponent)

        before = self.page_reading
        if before is None:
            before = self._read_exercise_page()
        # For the record. A sprint chooses by rank and doesn't open the ranking page, so it records no score.
        if self.run_type != 'sprint':
            self._ranking_scores([RANKING_TOP, before['ranks'][opponent]])

        success = super()._combat(opponent)
        results = self.combat_results

        finished = False
        for result in results:
            if result != 'quit':
                finished = True
        if finished:
            # Opponents swap as soon as a finished fight is back on page_exercise, won or lost
            self._reset_baseline()
        # This reads the new set of opponents if they swapped
        after = self._read_exercise_page()

        # A low HP retreat goes back to preparation, not page_exercise, so only the last fight has a reading after
        for index, result in enumerate(results):
            if index == len(results) - 1:
                self._record_combat(opponent, result=result, before=before, after=after)
            else:
                self._record_combat(opponent, result=result, before=before, after=None)
        return success

    def _combat_execute(self):
        success = super()._combat_execute()
        self.combat_results.append(self.combat_result)
        return success

    def _record_combat(self, opponent, result, before, after):
        """
        Args:
            opponent (int): From left to right. 0 to 3.
            result (str): 'win', 'lose', 'quit', or None if unknown
            before (dict): Reading of page_exercise before the fight
            after (dict): Reading of page_exercise after the fight, None if not back on page_exercise
        """
        if after is None:
            after = {'self_rank': 0, 'self_score': 0}

        if result == 'quit':
            # Low HP retreat counts as lose
            result = 'lose'
        elif result is None:
            # Combat ended without S or D rank detected. A win adds score, a loss takes none.
            if before['self_score'] > 0 and after['self_score'] > 0:
                if after['self_score'] > before['self_score']:
                    result = 'win'
                else:
                    result = 'lose'
            logger.info(f'Unknown exercise result, take {result} from score')

        row = {
            'type': self.run_type,
            'opponent': opponent + 1,
            'opponent_rank': read_or_none(before['ranks'][opponent]),
            'opponent_baseline_rank': before['baseline'][opponent],
            'opponent_title': before['titles'][opponent],
            'opponent_main_power': read_or_none(before['powers'][opponent]),
            'self_rank_before': read_or_none(before['self_rank']),
            'self_score_before': read_or_none(before['self_score']),
            'result': result,
            'self_rank_after': read_or_none(after['self_rank']),
            'self_score_after': read_or_none(after['self_score']),
            'opponent_score': ranking_score(self.top_scores, before['ranks'][opponent]),
            'rank100_score': self.top_scores.get(RANKING_TOP),
        }
        logger.attr('Exercise_record', row)
        record_exercise(self.config.config_name, row)

    def _ranking_scores(self, ranks):
        """
        Read the scores of ranks on the ranking page, those not read in this run yet.

        Args:
            ranks (list[int]): Ranks, those out of the top 100 or unread left out

        Returns:
            dict[int, int]: Score by rank, all read in this run.
                If the ranking page fell back to reading the whole top 100, all of it,
                which isn't kept for later, as scores change.
        """
        wanted = [rank for rank in ranks if 1 <= rank <= RANKING_TOP and rank not in self.top_scores]
        if not wanted:
            return self.top_scores
        read = self.ranking_read(wanted)
        for rank in wanted:
            if rank in read:
                self.top_scores[rank] = read[rank]
        logger.attr('Ranking_100_score', self.top_scores.get(RANKING_TOP))
        return {**read, **self.top_scores}

    def _opponent_scores(self, reading, top_scores):
        """
        Args:
            reading (dict): Reading of page_exercise
            top_scores (dict[int, int]): Score by rank, see _ranking_scores()

        Returns:
            list[int, None]: Score of each opponent, see opponent_score()
        """
        scores = []
        for index, rank in enumerate(reading['ranks']):
            score = opponent_score(top_scores, rank, self_rank=reading['self_rank'],
                                   self_score=reading['self_score'])
            if score is None:
                logger.attr(f'OPPONENT_{index}', f'rank {rank}, score unknown')
            else:
                if rank <= RANKING_TOP:
                    source = 'ranking'
                else:
                    source = 'estimated'
                logger.attr(f'OPPONENT_{index}',
                            f'rank {rank}, score {score} ({source}), difference {score - reading["self_score"]}')
            scores.append(score)
        return scores

    def _exercise_score_choice(self):
        """
        Attack opponents scored above self, lowest main power first, as a win over them takes a bonus.
        Refresh up to OPPONENT_SEARCH_REFRESH times to find them.
        If none is found, a refresh run attacks by rank choice only what would overflow.
        If scores are unknown, attack by rank choice.

        Returns:
            bool: True if a fight finished, won or lost.
                False if failed to defeat any opponent and refresh exhausted, or if this run stops searching.
        """
        searched = 0
        while 1:
            reading = self.page_reading
            if reading is None:
                reading = self._read_exercise_page()
            top_scores = self._ranking_scores([RANKING_TOP] + reading['ranks'])
            scores = self._opponent_scores(reading, top_scores)
            order = score_choice_order(self_score=reading['self_score'], scores=scores, powers=reading['powers'])
            # Opponents out of the top 100 are estimated from rank 100
            if order is None or RANKING_TOP not in top_scores:
                logger.info('Opponent scores unknown, attack by rank choice')
                return self._exercise_rank_choice()
            logger.attr('Score_choice_order', order)

            for opponent in order:
                logger.hr(f'Opponent {opponent}', level=2)
                success = self._combat(opponent)
                if success:
                    return success
                for result in self.combat_results:
                    if result != 'quit':
                        # A lost fight swaps the 4 too, so read exercise remain again and search anew
                        return True

            if searched < OPPONENT_SEARCH_REFRESH and self.opponent_change_count < 5:
                logger.info('No opponent scored above self to defeat, refresh')
                self._new_opponent()
                searched += 1
                continue

            logger.info(f'No opponent scored above self to defeat after {searched} refreshes')
            if fight_after_search(remain=self.remain):
                logger.info(f'Attack by rank choice anyway, exercise remain {self.remain}, run {self.run_type}')
                return self._exercise_rank_choice()
            logger.info(f'Keep exercise remain {self.remain} for later')
            self.opponent_search_stop = True
            return False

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

    def _get_sprints(self):
        """
        Returns:
            list[str]: Checked sprints, such as ['sat18', 'sun18']
        """
        sprints = []
        if self.config.ExerciseSprint_Fri18:
            sprints.append('fri18')
        if self.config.ExerciseSprint_Sat0:
            sprints.append('sat0')
        if self.config.ExerciseSprint_Sat12:
            sprints.append('sat12')
        if self.config.ExerciseSprint_Sat18:
            sprints.append('sat18')
        if self.config.ExerciseSprint_Sun0:
            sprints.append('sun0')
        if self.config.ExerciseSprint_Sun12:
            sprints.append('sun12')
        if self.config.ExerciseSprint_Sun18:
            sprints.append('sun18')
        return sprints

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

    def _exercise_to_preserve(self):
        """
        Fight until exercise remain is no more than self.preserve, or opponent refresh exhausted.

        Returns:
            bool: True if exercise remain rose between two reads, which is a refresh point adding exercise.
        """
        refreshed = False
        last = None
        while 1:
            self.remain = OCR_EXERCISE_REMAIN.ocr(self.device.image)
            if last is not None and self.remain > last:
                logger.info(f'Exercise remain rose from {last} to {self.remain}')
                refreshed = True
            last = self.remain
            if self.remain <= self.preserve:
                break

            logger.hr(f'Exercise remain {self.remain}', level=1)
            # Score choice and rank choice are tested on JP only, other servers keep OpponentChooseMode.
            # A sprint chooses by rank, the ranking page is read for the bonus by score outside sprints only
            if server.server == 'jp' and self.run_type == 'sprint':
                success = self._exercise_rank_choice()
            elif server.server == 'jp':
                success = self._exercise_score_choice()
            else:
                success = self._exercise_choose_mode()
            if not success:
                if not self.opponent_search_stop:
                    logger.info('New opponent exhausted')
                break

        return refreshed

    def _sprint_yield_to_cross_month(self, sprints):
        """
        If OpsiCrossMonth runs in the sprint now, delay Exercise after it, without restart or fight.
        This runs before the restart, so the period comes from the date, which is checked on JP only.

        Args:
            sprints (list[str]): Checked sprints

        Returns:
            bool: True if yielded
        """
        if server.server != 'jp' or not sprints:
            return False
        cross_month = self._task_next_run_server('OpsiCrossMonth')
        if cross_month is None:
            return False
        period_end, period_remain = self._period_from_date()
        sprint = sprint_active(period_remain, sprints)
        if sprint is None:
            return False
        # JP server time is JST
        if not cross_month_in_sprint(cross_month, period_end.replace(tzinfo=None), sprint):
            return False

        logger.info(f'OpsiCrossMonth runs at server time {cross_month} in sprint {sprint}, Exercise runs after it')
        # Exercise is after OpsiCrossMonth in SCHEDULER_PRIORITY, so at the same NextRun it runs after OpsiCrossMonth
        self.config.task_delay(target=max(cross_month + server_time_offset(), datetime.now()))
        return True

    def _task_next_run_server(self, task):
        """
        Args:
            task (str): Such as 'Restart'

        Returns:
            datetime: NextRun of the task in server time, None if the task is disabled
        """
        if not self.config.is_task_enabled(task):
            return None
        next_run = self.config.cross_get(keys=f'{task}.Scheduler.NextRun')
        if not isinstance(next_run, datetime):
            return None
        return next_run - server_time_offset()

    def _sprint_delay_restart(self, period_end, sprint):
        """
        A sprint has restarted the game, so Restart in it goes to the next day.

        Args:
            period_end (datetime): End of exercise period, server time
            sprint (str): Such as 'sat0'
        """
        restart = self._task_next_run_server('Restart')
        if restart is None:
            return
        new = restart_after_sprint(restart, period_end, sprint)
        if new is None:
            return
        logger.info(f'Restart at server time {restart} is in sprint {sprint}, delay it to the next day')
        self.config.task_delay(target=new + server_time_offset(), task='Restart')

    def _sprint_wait_refresh_point(self, point):
        """
        Wait in task until the refresh point, as OpsiCrossMonth does.

        Args:
            point (datetime): Refresh point, server time

        Pages:
            in: page_exercise
            out: page_exercise
        """
        logger.hr('Wait until exercise refresh point', level=1)
        logger.warning('ALAS is now waiting for exercise refresh point, please DO NOT touch the game during wait')
        while 1:
            now = datetime.now() - server_time_offset()
            remain = (point - now).total_seconds()
            if remain <= 0:
                break
            logger.info(f'Wait until server time {point}')
            self.device.sleep(min(remain, 60))

        self.device.stuck_record_clear()
        self.device.click_record_clear()

    def _sprint_wait_refresh(self):
        """
        After the refresh point, read exercise remain every few seconds until it changes.
        Restart the game if it does not change in 2 minutes, an unknown popup included.

        Pages:
            in: page_exercise
            out: page_exercise
        """
        logger.hr('Wait exercise refresh', level=1)
        last = self.remain
        timeout = Timer(SPRINT_REFRESH_TIMEOUT).start()
        while 1:
            # Screenshots without clicks for 2 minutes are not stuck
            self.device.stuck_record_clear()
            self.device.screenshot()

            # Exercise remain is read only on page_exercise.
            # An unknown popup covers it, so the remain stays unread until the timeout restarts.
            if self.appear(page_exercise.check_button, offset=(20, 20), interval=SPRINT_REFRESH_INTERVAL):
                remain = OCR_EXERCISE_REMAIN.ocr(self.device.image)
                if remain != last:
                    logger.info(f'Exercise remain changed from {last} to {remain}')
                    return
            if timeout.reached():
                logger.warning('Exercise remain unchanged after refresh point, restart')
                break

        self.page_reading = None
        self._game_restart()
        self.ui_ensure(page_exercise)

    def _sprint_after_refresh(self, point):
        """
        Wait until the refresh point, then fight the exercise it adds without restart.

        Args:
            point (datetime): Refresh point, server time
        """

        def false_func(*args, **kwargs):
            return False

        # Stay in Exercise until the sprint ends
        self.config.task_switched = false_func
        try:
            self._sprint_wait_refresh_point(point)
            self._sprint_wait_refresh()
            # Opponent refresh count resets at 00:00, which sat0 and sun0 have just passed
            self.opponent_change_count = self._get_opponent_change_count()
            logger.attr("Change_opponent_count", self.opponent_change_count)
            self._exercise_to_preserve()
        finally:
            del self.config.task_switched

    def _sprint_push(self, sprint, start, end):
        """
        Push a summary of the sprint with ExerciseSprint_OnePushConfig. Nothing is pushed without it.
        Exercise record is written on JP only, so other servers push nothing.

        Args:
            sprint (str): Such as 'sat18'
            start (datetime): Start of the sprint, server time
            end (datetime): End of the sprint, server time
        """
        if server.server != 'jp':
            return
        # JP server time is JST
        sprint_summary = read_exercise_summary(
            self.config.config_name, start.replace(tzinfo=JST), end.replace(tzinfo=JST), run_type='sprint')
        period_start, period_end = exercise_period(datetime.now(JST))
        period_summary = read_exercise_summary(self.config.config_name, period_start, period_end)
        title, content = sprint_push_text(self.config.config_name, sprint, sprint_summary, period_summary)
        logger.info(f'Sprint push: {title}, {content}')
        handle_notify(self.config.ExerciseSprint_OnePushConfig, title=title, content=content)

    @staticmethod
    def _period_from_date():
        """
        Exercise period from the date, for a run that has not read OCR_PERIOD_REMAIN.
        Checked on JP only, whose server time is JST.

        Returns:
            datetime: End of exercise period, aware
            timedelta: Exercise period remain
        """
        now = datetime.now(JST)
        _, period_end = exercise_period(now)
        return period_end, period_end - now

    def _patrol_on(self):
        """
        Patrol reads ranks, which is tested on JP only.

        Returns:
            bool:
        """
        return server.server == 'jp' and self.config.ExerciseSprint_Patrol

    def _patrol_due(self, sprints):
        """
        Args:
            sprints (list[str]): Checked sprints

        Returns:
            bool: True if this run is a patrol
        """
        if not self._patrol_on():
            return False
        now = datetime.now() - server_time_offset()
        last_run = self.config.Exercise_RunRecord - server_time_offset()
        logger.attr('Exercise_last_run', last_run)
        # This runs before page_exercise, so the period comes from the date
        _, period_remain = self._period_from_date()
        return patrol_due(now, last_run, period_remain, sprints, server_update=self.config.Scheduler_ServerUpdate,
                          delay=self.config.Exercise_RefreshDelay)

    def _opportunistic_attacked(self):
        """
        Returns:
            bool: True if an opportunistic attack has been made since the latest refresh point
        """
        now = datetime.now() - server_time_offset()
        latest = latest_refresh_point(now, self.config.Scheduler_ServerUpdate)
        attacked = self.config.Exercise_OpportunisticRecord - server_time_offset()
        return attacked >= latest

    def _patrol_attack(self, sprints):
        """
        Restart to read fresh ranks, record the patrol, and attack by patrol_choice().
        From captain up, refresh up to OPPONENT_SEARCH_REFRESH times to find an opponent worth a bonus,
        but not on the day of a checked sprint, which shares the refresh count.

        Args:
            sprints (list[str]): Checked sprints

        Returns:
            bool: True if attacked

        Pages:
            in: Any
            out: page_exercise
        """
        self._game_restart()
        self.ui_ensure(page_exercise)
        reading = self._read_exercise_page()

        by_score = bonus_threshold(reading['self_score']) is not None
        refresh = 0
        if by_score:
            self.opponent_change_count = self._get_opponent_change_count()
            logger.attr('Change_opponent_count', self.opponent_change_count)
            # Server time of JP is JST, as _period_from_date() takes
            period_end, _ = self._period_from_date()
            if sprint_today(datetime.now(JST), period_end, sprints):
                logger.info('A checked sprint is today, patrol does not refresh opponents')
            else:
                refresh = OPPONENT_SEARCH_REFRESH

        while 1:
            if by_score:
                top_scores = self._ranking_scores([RANKING_TOP] + reading['ranks'])
                scores = self._opponent_scores(reading, top_scores)
            else:
                scores = [None, None, None, None]
            choice = patrol_choice(self_score=reading['self_score'], self_rank=reading['self_rank'],
                                   ranks=reading['ranks'], baseline=reading['baseline'], scores=scores)
            record_patrol(
                self.config.config_name, self_rank=reading['self_rank'], self_score=reading['self_score'],
                ranks=reading['ranks'], baseline=reading['baseline'], opportunistic=choice)
            if choice is not None:
                break
            if not by_score:
                logger.info('No opponent to attack by rank rise')
                return False
            logger.info('No opponent worth a bonus')
            if refresh <= 0 or self.opponent_change_count >= 5 or RANKING_TOP not in top_scores:
                return False
            self._new_opponent()
            refresh -= 1
            reading = self._read_exercise_page()

        logger.info(f'Attack opponent {choice}')
        # Recorded before the fight, so a rerun after an error does not attack again, as a loss counts too
        self.config.Exercise_OpportunisticRecord = datetime.now().replace(microsecond=0)
        self.run_type = 'opportunistic'
        logger.hr(f'Opponent {choice}', level=2)
        self._combat(choice)
        return True

    def _patrol(self, sprints):
        """
        Patrol: attack once between two refresh points if patrol_choice() finds an opponent,
        and keep at least 4 exercise for the sprint.

        Args:
            sprints (list[str]): Checked sprints
        """
        logger.hr('Exercise patrol', level=1)
        attacked = self._opportunistic_attacked()
        if attacked:
            logger.info('Opportunistic attack made since the latest refresh point, skip patrol')
        else:
            # Exercise remain updates without restart, opponent ranks do not (measured on JP, 2026-12-14, #55)
            self.ui_ensure(page_exercise)
            self.remain = OCR_EXERCISE_REMAIN.ocr(self.device.image)
            if self.remain < PATROL_REMAIN_MIN:
                logger.info(f'Exercise remain {self.remain} is less than {PATROL_REMAIN_MIN}, skip patrol')
            else:
                attacked = self._patrol_attack(sprints)

        # One opportunistic attack at most, so after it the next run is the refresh run or a sprint
        now = datetime.now() - server_time_offset()
        _, period_remain = self._period_from_date()
        next_run = exercise_next_run(
            now, period_remain, sprints, server_update=self.config.Scheduler_ServerUpdate,
            delay=self.config.Exercise_RefreshDelay, patrol=not attacked)
        logger.info(f'Exercise next run at server time {next_run}')
        with self.config.multi_set():
            self.config.Exercise_RunRecord = datetime.now().replace(microsecond=0)
            self.config.task_delay(target=next_run + server_time_offset())

    def run(self):
        self.page_reading = None
        self.top_scores = {}
        self.opponent_search_stop = False
        sprints = self._get_sprints()
        logger.attr('Exercise_sprints', sprints)
        if self._sprint_yield_to_cross_month(sprints):
            return
        if self._patrol_due(sprints):
            self._patrol(sprints)
            return

        # Every run restarts to read fresh ranks, retries included
        self._game_restart()
        self.ui_ensure(page_exercise)

        self.opponent_change_count = self._get_opponent_change_count()
        logger.attr("Change_opponent_count", self.opponent_change_count)

        # Refresh points are server time
        now = datetime.now() - server_time_offset()
        period_remain = OCR_PERIOD_REMAIN.ocr(self.device.image)
        logger.attr('Exercise_period_remain', period_remain)
        period_end = now + period_remain
        if not period_remain:
            logger.warning('Exercise period remain unread')
        sprint = sprint_active(period_remain, sprints)
        if sprint is not None:
            logger.info(f'In sprint {sprint}')
        self.preserve = sprint_preserve(period_remain, sprints)
        logger.info(f'Preserve {self.preserve} exercise')
        if sprint is not None:
            self.run_type = 'sprint'
        else:
            self.run_type = refresh_run_type(
                now, self.config.Scheduler_ServerUpdate, delay=self.config.Exercise_RefreshDelay)
        logger.attr('Exercise_run_type', self.run_type)

        if sprint is not None:
            # Period remain is read some seconds before now, and the period ends on the minute
            sprint_period_end = (period_end + timedelta(seconds=30)).replace(second=0, microsecond=0)
            sprint_start, sprint_point, sprint_end = sprint_window(sprint_period_end, sprint)
            logger.attr('Exercise_sprint_point', sprint_point)

        refreshed = self._exercise_to_preserve()

        if sprint is not None:
            # A run restarted after the refresh point has read the exercise it adds already
            if now < sprint_point and not refreshed:
                self._sprint_after_refresh(sprint_point)
            # After the refresh point only: before it, the next day is more than 24 hours away,
            # and config.limit_next_run() would set Restart to run at once
            self._sprint_delay_restart(sprint_period_end, sprint)
            self._sprint_push(sprint, sprint_start, sprint_end)

        # self.equipment_take_off_when_finished()

        # Scheduler
        with self.config.multi_set():
            self.config.set_record(Exercise_OpponentRefreshValue=self.opponent_change_count)
            if self.remain <= self.preserve or self.opponent_change_count >= 5 or self.opponent_search_stop:
                if self._patrol_on():
                    # The next patrol tells itself from the refresh run by this.
                    # A run delayed to retry below has not finished, so it does not count.
                    self.config.Exercise_RunRecord = datetime.now().replace(microsecond=0)
                delay = self.config.Exercise_RefreshDelay
                logger.attr('Exercise_RefreshDelay', delay)
                now = datetime.now() - server_time_offset()
                if period_remain:
                    # Period remain was read at the start of this run, this run took some time since
                    period_remain = period_end - now
                next_run = exercise_next_run(
                    now, period_remain, sprints, server_update=self.config.Scheduler_ServerUpdate, delay=delay,
                    patrol=self._patrol_on())
                logger.info(f'Exercise next run at server time {next_run}')
                self.config.task_delay(target=next_run + server_time_offset())
            else:
                self.config.task_delay(success=False)
