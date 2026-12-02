import pytest

from roster import notify


@pytest.fixture(autouse=True)
def clean_roster_env(monkeypatch):
    """Tests must not depend on (or leak) the developer's roster/.env or exported variables."""
    for k in notify.KEYS + ["ROSTER_START_DATE", "ROSTER_STATE_FILE"]:
        monkeypatch.delenv(k, raising=False)
    yield
