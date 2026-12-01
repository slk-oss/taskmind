from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from taskmind.domain.events import Event


type Action = tuple[str, str, str]


@dataclass(frozen=True, order=True)
class Occurrence:
    case_id: str
    start: int
    end: int


@dataclass(frozen=True)
class Pattern:
    actions: tuple[Action, ...]
    occurrences: tuple[Occurrence, ...]
    case_count: int


def discover(events: Iterable[Event], length: int = 3, min_cases: int = 2) -> list[Pattern]:
    """Find overlapping windows supported by at least min_cases distinct cases.

    Bounds are inclusive source sequence numbers, including when numbers have gaps.
    """
    if length < 1 or min_cases < 1:
        raise ValueError("length and min_cases must be positive")

    cases: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        cases[event.case_id].append(event)

    matches: dict[tuple[Action, ...], list[Occurrence]] = defaultdict(list)
    for case_id in sorted(cases):
        trace = sorted(cases[case_id], key=lambda event: event.sequence_number)
        actions = [(event.application, event.event_type, event.element_id) for event in trace]
        for start in range(len(trace) - length + 1):
            stop = start + length
            window = tuple(actions[start:stop])
            matches[window].append(
                Occurrence(case_id, trace[start].sequence_number, trace[stop - 1].sequence_number)
            )

    patterns = []
    for window, occurrences in matches.items():
        count = len({item.case_id for item in occurrences})
        if count >= min_cases:
            patterns.append(Pattern(window, tuple(occurrences), count))
    return sorted(patterns, key=lambda pattern: (-pattern.case_count, pattern.actions))
