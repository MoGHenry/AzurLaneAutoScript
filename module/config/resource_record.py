import json

from deploy.atomic import atomic_read_text, atomic_write


def filepath_resource(config_name):
    """
    Args:
        config_name (str): Name of the Alas instance

    Returns:
        str: A file beside the instance config.
            It holds one line of JSON, which is YAML too. The name can't end with `.json`
            because GUI lists every `config/<name>.<mod>.json` as an instance of a mod,
            and `config/*.yaml` is in .gitignore already.
    """
    return f'./config/{config_name}.resource.yaml'


def read_resource(config_name):
    """
    Args:
        config_name (str):

    Returns:
        dict: Amounts that Alas read last time, such as {'Oil': 12345, 'Coin': 67890}.
            A resource that was never read is absent.
    """
    try:
        data = json.loads(atomic_read_text(filepath_resource(config_name)))
    except (OSError, ValueError):
        return {}
    if isinstance(data, dict):
        return data
    else:
        return {}


def record_resource(config_name, name, amount):
    """
    Keep an amount that Alas just read from the game, for GUI to show.

    Args:
        config_name (str):
        name (str): 'Oil' or 'Coin'
        amount (int):
    """
    data = read_resource(config_name)
    if data.get(name) == amount:
        return
    data[name] = amount
    try:
        atomic_write(filepath_resource(config_name), json.dumps(data))
    except OSError:
        # Only for display, Alas must not stop for it
        pass


def record_oil(config_name, amount):
    """
    Keep an oil amount, if it is one that Alas takes as read right.
    get_oil() and get_coin() retry on an amount below 100, so a smaller one is a wrong OCR result here too.

    Args:
        config_name (str):
        amount (int):
    """
    if amount >= 100:
        record_resource(config_name, 'Oil', amount)


def record_coin(config_name, amount):
    """
    Keep a coin amount, with the same limit as record_oil().

    Args:
        config_name (str):
        amount (int):
    """
    if amount >= 100:
        record_resource(config_name, 'Coin', amount)
