from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Attempt:
    step: str
    reason: str
    detail: str = ""


def classify(output: Path, exit_code: int) -> Attempt:
    """Interpret one generated test's Robot XML. Only an isolated missing contracts button is retryable."""
    try:
        root = ET.parse(output)
    except (OSError, ET.ParseError) as error:
        return Attempt("Robot", "run_error", str(error))
    tests = root.findall("./suite/test")
    if len(tests) != 1 or root.findall("./errors/msg[@level='ERROR']"):
        return Attempt("Robot", "run_error", "Expected one test and no execution errors")
    test = tests[0]
    verified = test.find("kw[@name='Verify Contracts']/status[@status='PASS']")
    if exit_code == 0 and verified is not None and test.find("status[@status='PASS']") is not None:
        return Attempt("Verify Contracts", "verified")

    failed = [kw for kw in test.findall("kw") if kw.find("status[@status='FAIL']") is not None]
    if exit_code != 1 or len(failed) != 1 or test.find("status[@status='FAIL']") is None:
        return Attempt("Robot", "run_error", f"exit={exit_code}; failed keywords={len(failed)}")
    kw = failed[0]
    name = kw.get("name", "")
    detail = kw.findtext("status") or ""
    if (name == "Click Element" and kw.findtext("arg") == "css=#open-contracts"
            and any(msg.text == "TASKMIND_LOCATOR_ABSENT" for msg in kw.findall("msg"))):
        return Attempt("3: Click Element css=#open-contracts", "locator_absent", detail)
    if name == "Verify Contracts":
        return Attempt(name, "verification_failed", detail)
    return Attempt(name, "run_error", detail)


def run_case(run_attempt: Callable[[bool], Attempt]) -> tuple[str, list[Attempt]]:
    """Run once and allow one full retry only for the missing primary contracts locator."""
    first = run_attempt(False)
    if first.reason == "verified":
        return "passed", [first]
    if first.reason != "locator_absent":
        return "failed", [first]
    second = run_attempt(True)
    return ("recovered" if second.reason == "verified" else "failed"), [first, second]
