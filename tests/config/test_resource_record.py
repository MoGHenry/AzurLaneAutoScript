import os

import pytest

from module.config.resource_record import filepath_resource, read_resource, record_coin, record_oil, record_resource
from module.config.utils import alas_instance


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    (tmp_path / 'config').mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path / 'config'


def test_never_read_is_empty(config_dir):
    assert read_resource('alas') == {}


def test_record_keeps_each_resource(config_dir):
    record_resource('alas', 'Oil', 12345)
    record_resource('alas', 'Coin', 67890)
    record_resource('alas', 'Oil', 12000)
    assert read_resource('alas') == {'Oil': 12000, 'Coin': 67890}


def test_broken_file_is_empty(config_dir):
    with open(filepath_resource('alas'), 'w') as f:
        f.write('{"Oil": 12')
    assert read_resource('alas') == {}
    record_resource('alas', 'Coin', 500)
    assert read_resource('alas') == {'Coin': 500}


def test_record_is_not_an_instance(config_dir):
    (config_dir / 'alas.json').write_text('{}')
    record_resource('alas', 'Oil', 12345)
    assert os.path.exists(filepath_resource('alas'))
    assert os.listdir('config') == ['alas.json', 'alas.resource.yaml'] \
        or os.listdir('config') == ['alas.resource.yaml', 'alas.json']
    assert alas_instance() == ['alas']


def test_amount_below_100_is_not_kept(config_dir):
    record_oil('alas', 8583)
    record_coin('alas', 50994)
    record_oil('alas', 99)
    record_coin('alas', 0)
    assert read_resource('alas') == {'Oil': 8583, 'Coin': 50994}
    record_oil('alas', 100)
    assert read_resource('alas') == {'Oil': 100, 'Coin': 50994}
