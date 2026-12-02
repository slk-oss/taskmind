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


def discover(
    events: Iterable[Event], length: int = 3, min_cases: int = 2, *,
    action_map: dict[Action, Action] | None = None, allow_gap: bool = False,
) -> list[Pattern]:
    """Find overlapping windows supported by at least min_cases distinct cases.

    Bounds are inclusive source sequence numbers, including when numbers have gaps.
    """
    if length < 1 or min_cases < 1:
        raise ValueError("length and min_cases must be positive")

    if allow_gap and length != 3:
        raise ValueError("gap mode requires length 3")

    cases: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        cases[event.case_id].append(event)

    matches: dict[tuple[Action, ...], set[Occurrence]] = defaultdict(set)
    for case_id in sorted(cases):
        trace = sorted(cases[case_id], key=lambda event: event.sequence_number)
        actions = [(event.application, event.event_type, event.element_id) for event in trace]
        if action_map is not None:
            actions = [action_map[key] for key in actions]
        for start in range(len(trace) - length + 1):
            stop = start + length
            window = tuple(actions[start:stop])
            matches[window].add(
                Occurrence(case_id, trace[start].sequence_number, trace[stop - 1].sequence_number)
            )

            if allow_gap and stop < len(trace):
                span = Occurrence(case_id, trace[start].sequence_number, trace[stop].sequence_number)
                for middle in (start + 1, start + 2):
                    matches[(actions[start], actions[middle], actions[stop])].add(span)

    patterns = []
    for window, occurrences in matches.items():
        count = len({item.case_id for item in occurrences})
        if count >= min_cases:
            patterns.append(Pattern(window, tuple(sorted(occurrences)), count))
    patterns.sort(key=lambda pattern: (-pattern.case_count, pattern.actions))
    if not allow_gap:
        return patterns

    # Competing alignments can claim the same four-event span. Prefer stronger candidates.
    claimed: set[Occurrence] = set()
    unique = []
    for pattern in patterns:
        available = tuple(span for span in pattern.occurrences if span not in claimed)
        count = len({span.case_id for span in available})
        if count >= min_cases:
            unique.append(Pattern(pattern.actions, available, count))
            claimed.update(available)
    return sorted(unique, key=lambda pattern: (-pattern.case_count, pattern.actions))
