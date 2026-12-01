"""Run from the repository root with the semantic and generation extras installed."""
import json
import subprocess
import sys
from dataclasses import asdict
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import mkdtemp
from threading import Thread

from taskmind.automation.feedback import Attempt, classify, run_case


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE = "2a0eb70a31bb3e68af7a3ff28783c7d00970672da8a9bb8e049da28e9458536d"
CLIENT = "CRM-101"


def main() -> int:
    base = ROOT / "results/feedback"
    base.mkdir(parents=True, exist_ok=True)
    run = Path(mkdtemp(prefix="run-", dir=base))
    suite = run / "contracts.robot"
    subprocess.run([
        sys.executable, "-m", "taskmind.interfaces.cli", "generate",
        "simulation/abstraction/final/events.json", "--mode", "semantic-gap",
        "--candidate", CANDIDATE, "--output", str(suite),
    ], cwd=ROOT, check=True)
    print(f"candidate={CANDIDATE}", flush=True)
    summary = {"candidate": CANDIDATE, "client": CLIENT, "suite": suite.name,
               "sha256": sha256(suite.read_bytes()).hexdigest(), "cases": {}}
    expected = {"normal": "passed", "renamed": "recovered", "wrong-id": "failed"}
    ok = True
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "demo_app"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            for variant, expected_status in expected.items():
                url = f"http://127.0.0.1:{server.server_port}/?variant={variant}"
                reports = []

                def execute(fallback: bool) -> Attempt:
                    folder = run / variant / ("retry" if fallback else "initial")
                    command = [sys.executable, "-m", "robot", "--outputdir", str(folder),
                               "--variable", f"URL:{url}", "--variable", f"CLIENT_ID:{CLIENT}"]
                    if fallback:
                        command.extend(["--variable", "CONTRACTS_FALLBACK:enabled"])
                    result = subprocess.run([*command, str(suite)], capture_output=True, text=True)
                    attempt = classify(folder / "output.xml", result.returncode)
                    reports.append({**asdict(attempt), "exit_code": result.returncode,
                                    "fallback_enabled": fallback,
                                    "xml": str((folder / "output.xml").relative_to(run)),
                                    "report": str((folder / "report.html").relative_to(run))})
                    if not (folder / "output.xml").exists():
                        print(result.stderr or result.stdout, file=sys.stderr)
                    return attempt

                status, attempts = run_case(execute)
                summary["cases"][variant] = {"status": status, "attempts": reports}
                print(f"{variant}: step={attempts[0].step} reason={attempts[0].reason} "
                      f"retry={len(attempts) == 2} final={status}", flush=True)
                ok &= status == expected_status
                if variant == "wrong-id":
                    ok &= attempts[0].reason == "verification_failed"
        finally:
            server.shutdown()
    path = run / "summary.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
