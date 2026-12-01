import argparse
from pathlib import Path

from taskmind.automation.generator import candidate_id, generate_robot
from taskmind.discovery.fragments import Occurrence, discover
from taskmind.discovery.semantic import MODEL_DIR, MiniLM, group_actions
from taskmind.evaluation.occurrences import evaluate, read_labels
from taskmind.ingestion.json_reader import read_events


def format_span(span: Occurrence) -> str:
    return f"{span.case_id}[{span.start}..{span.end}]"


def main() -> None:
    parser = argparse.ArgumentParser(prog="taskmind")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("discover", "evaluate", "generate"):
        command = commands.add_parser(name)
        command.add_argument("log", type=Path)
        command.add_argument("--length", type=int, default=3)
        command.add_argument("--min-cases", type=int, default=2)
        command.add_argument("--mode", choices=("exact", "semantic", "semantic-gap"), default="exact")
        command.add_argument("--threshold", type=float, default=0.70)
        command.add_argument("--model-dir", type=Path, default=MODEL_DIR)
        if name == "evaluate":
            command.add_argument("labels", type=Path)
        elif name == "generate":
            command.add_argument("--candidate", required=True)
            command.add_argument("--output", type=Path, required=True)
        else:
            command.add_argument("--show-spans", action="store_true")

    args = parser.parse_args()
    try:
        events = read_events(args.log)
        action_map = None
        if args.mode != "exact":
            action_map = group_actions(events, MiniLM(args.model_dir), args.threshold)
        patterns = discover(
            events, args.length, args.min_cases, action_map=action_map,
            allow_gap=args.mode == "semantic-gap",
        )
        if args.command == "generate":
            selected = next((p for p in patterns if candidate_id(p) == args.candidate), None)
            if selected is None:
                raise ValueError("candidate not found; use discover with the same log and options")
            generate_robot(selected, args.output)
            print(f"Generated {args.output} from {args.candidate}")
            return

        if args.command == "evaluate":
            spans = (span for pattern in patterns for span in pattern.occurrences)
            score = evaluate(spans, read_labels(args.labels))
            print(f"TP={score.hits} FP={len(score.false_positives)} FN={len(score.misses)}")
            print(f"precision={score.precision:.3f} recall={score.recall:.3f} F1={score.f1:.3f}")
            for label, errors in [("FP", score.false_positives), ("FN", score.misses)]:
                if errors:
                    print(f"{label} example: {format_span(errors[0])}")
            return

        total = len({event.case_id for event in events})
        print(f"cases={total} patterns={len(patterns)}")
        for pattern in patterns:
            chain = " -> ".join("/".join(action) for action in pattern.actions)
            print(f"{candidate_id(pattern)} {chain} | occurrences={len(pattern.occurrences)} cases={pattern.case_count}/{total}")
            if args.show_spans:
                print("  " + ", ".join(map(format_span, pattern.occurrences)))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
