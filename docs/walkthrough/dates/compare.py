"""Compare the two mill classes at each pair of listed starts, without editing the FILE."""

import json
from collections.abc import Iterator, Sequence
from copy import deepcopy
from datetime import datetime
from itertools import product
from pathlib import Path
from typing import Any

from agloe import check, load
from agloe.file import asking

MILL = Path(__file__).parent


def compare(document: dict[str, Any], questions: Sequence[str]) -> Iterator[str]:
    """Each window in the mill programme is one exact start on the same local clock."""
    load(document)
    facts = document["facts"]
    indices = [
        next(i for i, f in enumerate(facts) if f.get("option") == option and "starts_within" in f)
        for option in ("paper", "type")
    ]
    choices = [facts[i]["starts_within"] for i in indices]
    for windows in choices:
        for w in windows:
            if (
                set(w) != {"earliest_start", "latest_start"}
                or w["earliest_start"] != w["latest_start"]
            ):
                raise ValueError("The example needs exact starts.")

    for pair in product(*choices):
        trial = deepcopy(document)
        cells: list[str] = []
        for i, window in zip(indices, pair, strict=True):
            fact = trial["facts"][i]
            fact["starts_within"] = [window]
            fact["source"] = {"text": "Try just this start", "evidence": "assumed"}
            start = datetime.fromisoformat(window["earliest_start"].split("[")[0])
            day = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[start.weekday()]
            cells.append(f"{day} {start.day}")

        result = check(asking(load(trial), questions))
        cells.extend(each.report.answer.value for each in result.variants)
        yield "| " + " | ".join(cells) + " |"


if __name__ == "__main__":
    trip = json.loads((MILL / "trip.json").read_text())
    variants = [(MILL / f"{name}.json").read_text() for name in ("classes", "tour")]
    print("| Paper | Type | Keep both | Also take the tour |")
    print("| --- | --- | --- | --- |")
    print(*compare(trip, variants), sep="\n")
