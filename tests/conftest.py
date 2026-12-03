"""How the tests are ordered when they run on several cores at once.

When the tests run on several cores (``-n``), the longest start first, by the times in
``.test_durations``, so that no long test starts when the others are nearly done. A test with
no time there comes after those that have one. Run on one core, the tests keep their order.
"""

import json
from collections.abc import Generator
from pathlib import Path

import pytest

DURATIONS = Path(__file__).parent.parent / ".test_durations"


@pytest.hookimpl(wrapper=True)
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> Generator[None]:
    yield
    if not config.getoption("numprocesses", None) or not DURATIONS.exists():
        return
    durations: dict[str, float] = json.loads(DURATIONS.read_text())
    items.sort(key=lambda item: -durations.get(item.nodeid, 0.0))
