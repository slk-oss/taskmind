import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from taskmind.discovery.fragments import Action, Pattern


ENTER_ID = ("crm", "input", "client_id")
SEARCH = ("crm", "click", "client_search")
OPEN_CONTRACTS = ("crm", "navigate", "contracts")

# This catalog targets the local demo CRM. Only these literals enter the Robot source.
KEYWORDS: dict[Action, str] = {
    ENTER_ID: "Fill Field    css=#client-id    ${CLIENT_ID}",
    SEARCH: "Click Element    css=#client-search",
    OPEN_CONTRACTS: "Click Element    css=#open-contracts",
}


def candidate_id(pattern: Pattern) -> str:
    """Identify an ordered action sequence independently of rank and occurrence count."""
    encoded = json.dumps(pattern.actions, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def generate_robot(pattern: Pattern, destination: Path) -> None:
    """Validate all actions and the supported end state before replacing the output."""
    if destination.suffix != ".robot":
        raise ValueError("output must have the .robot extension")
    for action in pattern.actions:
        if action not in KEYWORDS:
            raise ValueError(f"unsupported CRM action: {'/'.join(action)}")
    if pattern.actions != (ENTER_ID, SEARCH, OPEN_CONTRACTS):
        raise ValueError("only the client search followed by opening contracts is supported")

    lines = [
        "*** Settings ***",
        "Library    taskmind.automation.browser.CrmBrowser",
        "Test Setup    Open CRM    ${URL}",
        "Test Teardown    Close CRM",
        "",
        "*** Test Cases ***",
        "Open contracts for requested client",
        *("    " + KEYWORDS[action] for action in pattern.actions),
        "    Verify Contracts    ${CLIENT_ID}",
        "",
    ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
    try:
        temporary.write_text("\n".join(lines), encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
