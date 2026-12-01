import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from taskmind.discovery.fragments import Occurrence


def read_labels(path: Path) -> set[Occurrence]:
    """Read annotated task spans; task names are descriptive metadata."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("labels must be a JSON array")
    labels = set()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"label {index}: expected an object")
        case, start, end = row.get("case_id"), row.get("start"), row.get("end")
        if not isinstance(case, str) or not case.strip():
            raise ValueError(f"label {index}: expected a case_id")
        if type(start) is not int or type(end) is not int or not 0 <= start <= end:
            raise ValueError(f"label {index}: expected inclusive sequence bounds")
        labels.add(Occurrence(case, start, end))
    return labels


@dataclass(frozen=True)
class Score:
    hits: int
    false_positives: list[Occurrence]
    misses: list[Occurrence]
    precision: float
    recall: float
    f1: float


def evaluate(predictions: Iterable[Occurrence], labels: set[Occurrence]) -> Score:
    """Match exact spans once. Extra predictions of a matched span are false positives."""
    remaining = labels.copy()
    extra = []
    hits = 0
    for span in predictions:
        if span in remaining:
            hits += 1
            remaining.remove(span)
        else:
            extra.append(span)
    predicted = hits + len(extra)
    expected = len(labels)
    return Score(
        hits, sorted(extra), sorted(remaining),
        hits / predicted if predicted else 0.0,
        hits / expected if expected else 0.0,
        2 * hits / (expected + predicted) if expected + predicted else 0.0,
    )
