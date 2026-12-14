from module.logger import logger
from module.notify import handle_notify
from module.ui.ui import UI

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
    def task_failed(self, content):
        """
        Disable this task and push a notification, so the scheduler goes on with other tasks.

        Args:
            content (str): One sentence in Chinese, which step failed and the settings
        """
        logger.warning(f'MailStorage failed: {content}')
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
        settings = f'石油 {oil}，金币 {coin}。'

        if oil <= 0 and coin <= 0:
            logger.info('Both oil and coin to withdraw are 0, nothing to do')
            self.task_failed(f'提取石油和提取金币都是 0，没有进邮箱；{settings}')
            return

        logger.warning('Withdrawal from mail storage is not implemented yet')
        self.task_failed(f'从貯蔵庫取出还没有实现；{settings}')
