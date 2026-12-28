import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

from extensions.game_commands import game_commands


def fake_lib(networth):
    lib = MagicMock()
    lib.ProfileNetworthCalculator.return_value.getNetworth.return_value = SimpleNamespace(
        networth=networth, noInventory=False
    )
    return lib


def test_networth_works_after_reconnect(monkeypatch):
    # every reconnect starts a new Node.js process, the old library object is dead by then
    require = MagicMock(side_effect=[fake_lib(1), fake_lib(2)])
    monkeypatch.setattr(sys.modules["javascript"], "require", require)

    assert game_commands._calculate_networth({}, 0) == (1.0, False)
    assert game_commands._calculate_networth({}, 0) == (2.0, False)
