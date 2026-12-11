import pytest

from core import config
from core.errors import InvalidConfig


def make_key(*args, **kwargs):
    key = config.ConfigKey(*args, **kwargs)
    # normally filled in by the config class that owns the key
    key.key = "name"
    key.basekey = "section"
    return key


def test_case_insensitive_dict_ignores_key_case():
    data = config.CaseInsensitiveDict()
    data["WebhookURL"] = "x"

    assert data["webhookurl"] == "x"
    assert data.get("WEBHOOKURL") == "x"
    assert "webhookUrl" in data


def test_environment_variables_are_loaded():
    assert config.DiscordConfig.token == "test-token"
    assert config.DiscordConfig.channel == 1
    assert config.AccountConfig.email == "test@example.com"


def test_defaults_are_applied():
    assert config.ServerConfig.host == "mc.hypixel.net"
    assert config.ServerConfig.port == 25565
    assert config.DiscordConfig.prefix == "!"


def test_missing_required_value_raises():
    with pytest.raises(InvalidConfig):
        make_key(str).validate("")


def test_missing_optional_value_uses_default():
    assert make_key(int, 5).validate("") == 5


def test_value_is_converted_to_declared_type():
    assert make_key(int).validate("123") == 123


def test_list_items_are_converted():
    assert make_key(list, [], list_type=int).validate(["1", "2"]) == [1, 2]


def test_unconvertible_value_raises():
    with pytest.raises(InvalidConfig):
        make_key(int).validate("not a number")


def test_list_type_requires_list():
    with pytest.raises(ValueError):
        config.ConfigKey(str, list_type=int)
