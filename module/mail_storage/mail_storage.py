from module.base.timer import Timer
from module.config.resource_record import record_coin, record_oil
from module.logger import logger
from module.mail_storage.assets import *
from module.notify import handle_notify
from module.ocr.ocr import Digit
from module.ui.page import page_mail
from module.ui.ui import UI
from module.ui_white.assets import POPUP_CONFIRM_WHITE

WITHDRAW_SUCCESS = 'success'
WITHDRAW_SHORT = 'short'
WITHDRAW_FAILED = 'failed'


def withdraw_result(setting, before, after):
    """
    Judge a withdrawal from the amounts in the header before and after it.
    Only resources set above 0 are judged, the other one may change for other reasons.

    Args:
        setting (dict[str, int]): Amount to withdraw, such as {'Oil': 5000, 'Coin': 0}
        before (dict[str, int]): Amount held before the withdrawal, same keys
        after (dict[str, int]): Amount held after the withdrawal, same keys

    Returns:
        str: WITHDRAW_SUCCESS if every resource set got its amount,
            WITHDRAW_SHORT if some arrived but any got less than set, including 0,
            WITHDRAW_FAILED if none of them arrived.
    """
    arrived = False
    short = False
    for name, amount in setting.items():
        if amount <= 0:
            continue
        got = after[name] - before[name]
        if got > 0:
            arrived = True
        if got < amount:
            short = True

    if not arrived:
        return WITHDRAW_FAILED
    if short:
        return WITHDRAW_SHORT
    return WITHDRAW_SUCCESS


class MailStorage(UI):
    def is_in_storage(self):
        # The header still says メール MAIL BOX in storage, only the side bar turns white
        return self.appear(MAIL_STORAGE_CHECK, offset=(20, 20))

    def is_withdraw_enabled(self):
        return self.appear(MAIL_STORAGE_WITHDRAW)

    def is_withdraw_disabled(self):
        return self.appear(MAIL_STORAGE_WITHDRAW_GREY)

    def is_info_popup(self):
        return self.appear(POPUP_CONFIRM_WHITE, offset=(20, 20))

    def read_header(self):
        """
        Returns:
            dict[str, int]: Amounts held, such as {'Oil': 2742, 'Coin': 44704}
        """
        # The header of page_mail is not where OCR_OIL and OCR_COIN are, so get_oil() can't be used.
        # Like OCR_OIL on JP, letter (247, 247, 247) reads 2742 as 212, (201, 201, 201) reads it right.
        ocr = Digit([MAIL_STORAGE_OCR_OIL, MAIL_STORAGE_OCR_COIN], name='OCR_HEADER', letter=(201, 201, 201), threshold=128)
        oil, coin = ocr.ocr(self.device.image)
        return {'Oil': oil, 'Coin': coin}

    def storage_enter(self, skip_first_screenshot=True):
        """
        Returns:
            bool: If entered

        Pages:
            in: page_main or page_mail
            out: storage
        """
        logger.info('Storage enter')
        for _ in self.loop(skip_first=skip_first_screenshot, timeout=20):
            if self.is_in_storage():
                logger.info('Storage entered')
                return True
            if self.appear_then_click(MAIL_STORAGE_ENTRANCE, offset=(20, 20), interval=3):
                continue
            # Not ui_goto(page_mail), MAIL_CHECK matches the JP mail page at 0.8497 and appear() needs above 0.85.
            # Enter from page_main as MailWhite does.
            if self.ui_main_appear_then_click(page_mail, interval=3):
                continue
        logger.warning('Storage enter timeout')
        return False

    def storage_read_header(self, skip_first_screenshot=True):
        """
        Returns:
            dict[str, int]: Amounts held, or None if any of them reads 0 for 3s

        Pages:
            in: storage
        """
        header = None
        for _ in self.loop(skip_first=skip_first_screenshot, timeout=3):
            header = self.read_header()
            if header['Oil'] > 0 and header['Coin'] > 0:
                return header
        logger.warning(f'Header not loaded: {header}')
        return None

    def storage_input(self, oil, coin):
        """
        Args:
            oil (int): 0 to leave the box as it is
            coin (int):

        Returns:
            bool: True if MAIL_STORAGE_WITHDRAW can be clicked after the input,
                False if it is grey, None if neither shows in 10s

        Raises:
            RequestHumanTakeover: If input_text failed 5 times

        Pages:
            in: storage, both boxes 0
            out: storage
        """
        if oil > 0:
            logger.info(f'Input oil: {oil}')
            self.device.input_text(str(oil), MAIL_STORAGE_OIL_INPUT)
        if coin > 0:
            logger.info(f'Input coin: {coin}')
            self.device.input_text(str(coin), MAIL_STORAGE_COIN_INPUT)

        # A grey button just after the keyboard goes away may still turn blue
        disabled = Timer(1, count=2)
        for _ in self.loop(skip_first=False, timeout=10):
            if self.device.is_keyboard_shown():
                disabled.clear()
                continue
            if self.is_withdraw_enabled():
                return True
            if self.is_withdraw_disabled():
                disabled.start()
                if disabled.reached():
                    return False
            else:
                disabled.clear()
        logger.warning('Wait withdraw button timeout')
        return None

    def storage_withdraw(self, skip_first_screenshot=True):
        """
        Returns:
            bool: If the info popup appeared

        Pages:
            in: storage, MAIL_STORAGE_WITHDRAW enabled
            out: info popup
        """
        logger.info('Storage withdraw')
        for _ in self.loop(skip_first=skip_first_screenshot, timeout=10):
            if self.is_info_popup():
                return True
            if self.appear_then_click(MAIL_STORAGE_WITHDRAW, interval=3):
                continue
        logger.warning('Info popup timeout')
        return False

    def storage_confirm(self, setting, before, skip_first_screenshot=True):
        """
        Args:
            setting (dict[str, int]): Amount to withdraw, such as {'Oil': 5000, 'Coin': 0}
            before (dict[str, int]): Amount held before the withdrawal

        Returns:
            dict[str, int]: Amount held after the withdrawal,
                or None if none of the resources set changed until timeout.

        Pages:
            in: info popup
            out: storage
        """
        logger.info('Storage confirm')
        previous = None
        for _ in self.loop(skip_first=skip_first_screenshot, timeout=10):
            if self.is_withdraw_disabled():
                header = self.read_header()
                changed = False
                for name, amount in setting.items():
                    if amount > 0 and header[name] != before[name]:
                        changed = True
                # Header digits may change in different frames, take the second same read
                if changed and header == previous:
                    return header
                previous = header
                continue
            if self.appear_then_click(POPUP_CONFIRM_WHITE, offset=(20, 20), interval=3):
                continue
        logger.warning('Header unchanged after confirm')
        return None

    def task_failed(self, content):
        """
        Go back to page_main, disable this task and push a notification,
        so the scheduler goes on with other tasks.

        Args:
            content (str): One sentence in Chinese, which step failed and the settings
        """
        logger.warning(f'MailStorage failed: {content}')
        self.ui_goto_main()
        self.config.Scheduler_Enable = False
        handle_notify(
            self.config.Error_OnePushConfig,
            title=f'Alas <{self.config.config_name}> 邮箱物资提取失败',
            content=f'{content}任务已关闭。'
        )

    def run(self):
        oil = self.config.MailStorage_Oil
        coin = self.config.MailStorage_Coin
        logger.attr('MailStorage_Oil', oil)
        logger.attr('MailStorage_Coin', coin)
        summary = f'石油 {oil}，金币 {coin}。'

        if oil <= 0 and coin <= 0:
            logger.info('Both oil and coin to withdraw are 0, nothing to do')
            self.task_failed(f'提取石油和提取金币都是 0，没有进邮箱；{summary}')
            return

        self.ui_goto_main()
        if not self.storage_enter():
            self.task_failed(f'没进到貯蔵庫；{summary}')
            return
        before = self.storage_read_header()
        if before is None:
            self.task_failed(f'貯蔵庫页头的持有量没读出来；{summary}')
            return
        logger.attr('Before', before)

        # Every path from here disables this task.
        # Disable it before the input, which raises RequestHumanTakeover and stops Alas,
        # so it won't withdraw again after a restart.
        self.config.Scheduler_Enable = False
        enabled = self.storage_input(oil, coin)
        if enabled is None:
            self.task_failed(f'填数后认不出『取り出す』是蓝是灰；{summary}')
            return

        setting = {'Oil': oil, 'Coin': coin}
        if enabled:
            if not self.storage_withdraw():
                self.task_failed(f'点『取り出す』后『情報』窗没出来；{summary}')
                return
            after = self.storage_confirm(setting, before)
            if after is None:
                self.task_failed(f'点『確定』后页头持有量一直没变；{summary}')
                return
            logger.attr('After', after)
            got = {name: after[name] - before[name] for name in setting}
            result = withdraw_result(setting, before, after)
            if result == WITHDRAW_SUCCESS:
                logger.info(f'Withdrawn: {got}, set: {setting}')
            elif result == WITHDRAW_SHORT:
                logger.warning(f'Withdrawn less than set: {got}, set: {setting}')
            else:
                self.task_failed(f'点『確定』后页头持有量没有增加；{summary}')
                return
        else:
            logger.warning(f'Withdraw button is grey, nothing to withdraw, set: {setting}')
            after = before

        record_oil(self.config.config_name, after['Oil'])
        record_coin(self.config.config_name, after['Coin'])
        self.ui_goto_main()
        self.config.task_stop()
