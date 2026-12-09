"""Repository policy checks for the CI workflows."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

WORKFLOWS = sorted((Path(__file__).parents[1] / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"^\s*-?\s*uses:\s*(?P<ref>\S+)", re.MULTILINE)


def test_there_are_workflows() -> None:
    assert WORKFLOWS


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_actions_are_pinned_to_full_commit_shas(workflow: Path) -> None:
    refs = USES.findall(workflow.read_text())

    assert refs
    for ref in refs:
        assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), ref


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_workflow_token_is_read_only(workflow: Path) -> None:
    text = workflow.read_text()

    assert re.search(r"^permissions:\s*\n\s+contents:\s*read\s*$", text, re.MULTILINE)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_checkout_does_not_persist_the_token(workflow: Path) -> None:
    # Otherwise later steps (pip packages, third-party actions) can read the
    # job token from .git/config.
    steps = re.split(r"\n\s*- ", workflow.read_text())
    checkouts = [step for step in steps if "actions/checkout@" in step]

    assert checkouts
    for step in checkouts:
        assert re.search(r"persist-credentials:\s*false", step), step
