import pytest

from module.mail_storage.mail_storage import WITHDRAW_FAILED, WITHDRAW_SHORT, WITHDRAW_SUCCESS, withdraw_result

BEFORE = {'Oil': 2742, 'Coin': 44704}


@pytest.mark.parametrize('setting, after', [
    pytest.param({'Oil': 1, 'Coin': 1}, {'Oil': 2743, 'Coin': 44705}, id='both'),
    pytest.param({'Oil': 5000, 'Coin': 0}, {'Oil': 7742, 'Coin': 44704}, id='oil_only'),
    pytest.param({'Oil': 0, 'Coin': 1000}, {'Oil': 2742, 'Coin': 45704}, id='coin_only'),
    pytest.param({'Oil': 0, 'Coin': 1000}, {'Oil': 2700, 'Coin': 45704}, id='unset_oil_changed_is_ignored'),
])
def test_withdraw_success(setting, after):
    assert withdraw_result(setting, BEFORE, after) == WITHDRAW_SUCCESS


@pytest.mark.parametrize('setting, after', [
    pytest.param({'Oil': 30000, 'Coin': 0}, {'Oil': 25000, 'Coin': 44704}, id='oil_cut_by_holding_cap'),
    pytest.param({'Oil': 5000, 'Coin': 1000}, {'Oil': 2742, 'Coin': 45704}, id='oil_got_0_coin_in_full'),
    pytest.param({'Oil': 5000, 'Coin': 1000}, {'Oil': 3742, 'Coin': 44804}, id='both_less'),
])
def test_withdraw_short(setting, after):
    assert withdraw_result(setting, BEFORE, after) == WITHDRAW_SHORT


@pytest.mark.parametrize('setting, after', [
    pytest.param({'Oil': 5000, 'Coin': 0}, {'Oil': 2742, 'Coin': 44704}, id='oil_only'),
    pytest.param({'Oil': 5000, 'Coin': 1000}, {'Oil': 2742, 'Coin': 44704}, id='both'),
    pytest.param({'Oil': 5000, 'Coin': 0}, {'Oil': 2742, 'Coin': 46000}, id='only_unset_coin_changed'),
    pytest.param({'Oil': 5000, 'Coin': 0}, {'Oil': 2700, 'Coin': 44704}, id='oil_went_down'),
])
def test_withdraw_failed_when_nothing_requested_arrived(setting, after):
    assert withdraw_result(setting, BEFORE, after) == WITHDRAW_FAILED
