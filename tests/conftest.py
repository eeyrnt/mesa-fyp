import os

# Tests never read the real DAIC-WOZ download (set before ml.config is imported).
os.environ["MESA_DAIC_DIR"] = "/nonexistent/daic-woz-for-tests"

import pytest


@pytest.fixture(autouse=True)
def _no_real_exclusions(monkeypatch):
    """The real exclusion list names real codes (e.g. STU122) that synthetic tests also create."""
    from ml import config
    monkeypatch.setattr(config, "EXCLUDED", {})
