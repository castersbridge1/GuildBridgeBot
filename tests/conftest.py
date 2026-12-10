"""
Shared test setup.

``core.config`` loads (and writes) ``config.json`` as soon as it is imported, so
the environment has to be prepared here, before any test module imports it.
"""
import os
import sys
import tempfile
from unittest.mock import MagicMock

# Drop any real bot settings so tests behave the same on every machine.
for name in [n for n in os.environ if n.startswith("BRIDGE_")]:
    del os.environ[name]

os.environ["BRIDGE_USE_ENV_CONFIG"] = "true"
os.environ["BRIDGE_ACCOUNT_EMAIL"] = "test@example.com"
os.environ["BRIDGE_DISCORD_TOKEN"] = "test-token"
os.environ["BRIDGE_DISCORD_CHANNEL"] = "1"

# Importing the real ``javascript`` package starts a Node.js process.
sys.modules["javascript"] = MagicMock()


def pytest_sessionstart(session):
    # Run from an empty directory so no real config.json is read or overwritten.
    # This happens after pytest has resolved its paths, but before test modules
    # (and with them ``core.config``) are imported.
    os.chdir(tempfile.mkdtemp(prefix="bridge-bot-tests-"))
