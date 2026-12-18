"""The small workflow a repository copies, and how it fits the reusable workflow it calls.

It holds the event it listens to, the one job that calls the shared workflow, the permissions
that job grants and the settings that are the repository's own. Everything that decides who
may start a run, and what each job may touch, is in the shared workflow
(tests/test_implement_template.py); here both the example template and this repository's own
caller workflows are checked against the shared workflow and actions."""

import re
from pathlib import Path

import implement
import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_CALLER = (ROOT / "implement" / "example-workflow.yml").read_text(
    encoding="utf-8"
)
REPO_CALLER = (ROOT / ".github" / "workflows" / "implement-issue.yml").read_text(
    encoding="utf-8"
)
CALLERS = [
    pytest.param(EXAMPLE_CALLER, id="example-workflow"),
    pytest.param(REPO_CALLER, id="implement-issue"),
]
SHARED = (ROOT / ".github" / "workflows" / "implement.yml").read_text(encoding="utf-8")
TRIAGE_WORKFLOW = (ROOT / ".github" / "workflows" / "issue-triage.yml").read_text(
    encoding="utf-8"
)
TRIAGE_ACTION = (ROOT / "triage" / "action.yml").read_text(encoding="utf-8")
PR_REVIEW_WORKFLOW = (ROOT / ".github" / "workflows" / "pr-review.yml").read_text(
    encoding="utf-8"
)


def _block(text: str, key: str, indent: int) -> str:
    """The lines under `key:` at this indent, up to the next key at the same indent."""
    pad = " " * indent
    match = re.search(rf"(?ms)^{pad}{key}:[^\n]*\n(.*?)(?=^{pad}\S|\Z)", text)
    assert match, f"no {key}: at indent {indent}"
    return match.group(1)


def _passed(caller: str, section: str) -> set[str]:
    return set(re.findall(r"(?m)^      (\w+):", _block(caller, section, 4)))


def _declared(section: str) -> dict[str, str]:
    """The inputs (or secrets) the shared workflow declares, with their body text."""
    block = _block(_block(SHARED, "on", 0), "workflow_call", 2)
    body = _block(block, section, 4)
    parts = re.split(r"(?m)^      (?=\w+:\n)", body)
    return {
        match.group(1): part for part in parts if (match := re.match(r"(\w+):\n", part))
    }


# --- what it listens to ---


@pytest.mark.parametrize("caller", CALLERS)
def test_one_run_per_issue_and_none_is_cancelled_halfway(caller: str) -> None:
    assert "group: implement-issue-${{ github.event.issue.number }}" in caller
    assert "cancel-in-progress: false" in caller


@pytest.mark.parametrize("caller", CALLERS)
def test_only_new_and_labelled_issues_are_events_it_listens_to(caller: str) -> None:
    assert re.search(r"(?m)^on:\n  issues:\n    types: \[opened, labeled\]\n", caller)
    code = re.sub(r"#.*", "", caller)
    events = _block(code, "on", 0)
    for banned in (
        "pull_request",
        "issue_comment",
        "workflow_run",
        "workflow_dispatch",
        "schedule",
    ):
        assert banned not in events
    assert "pull_request_target" not in code


@pytest.mark.parametrize("caller", CALLERS)
def test_nothing_the_issue_author_wrote_is_used_in_an_expression(caller: str) -> None:
    for banned in ("issue.title", "issue.body", "github.head_ref", "comment.body"):
        assert banned not in caller


# --- what it grants ---


@pytest.mark.parametrize("caller", CALLERS)
def test_nothing_is_granted_by_default(caller: str) -> None:
    assert re.search(r"(?m)^permissions: \{\}\s*$", caller)


def _grants(text: str) -> dict[str, str]:
    return dict(re.findall(r"(?m)^      ([\w-]+): (read|write)\s*$", text))


@pytest.mark.parametrize("caller", CALLERS)
def test_the_call_grants_the_most_the_shared_jobs_ask_for_between_them(
    caller: str,
) -> None:
    """A called job can only narrow what its caller grants, so the call must grant at least
    the union of what the jobs ask for, and no more: a permission nobody uses would be one
    more for a compromised step to hold."""
    granted = _grants(
        _block(_block(caller, "jobs", 0), "implement", 2).split("uses:")[0]
    )
    asked: dict[str, str] = {}
    jobs = _block(SHARED, "jobs", 0)
    for name in ("assess", "report", "fix", "review", "finish", "notify"):
        body = _block(jobs, name, 2)
        for scope, level in re.findall(
            r"(?m)^      ([\w-]+): (read|write)\s*$",
            _block(body, "permissions", 4),
        ):
            if asked.get(scope) != "write":
                asked[scope] = level
    assert granted == asked


@pytest.mark.parametrize("caller", CALLERS)
def test_no_permission_can_touch_workflows_or_mint_tokens(caller: str) -> None:
    for banned in (
        "workflows:",
        "id-token:",
        "actions:",
        "packages:",
        "write-all",
        "read-all",
    ):
        assert banned not in caller


# --- the call itself ---


@pytest.mark.parametrize("caller", CALLERS)
def test_it_calls_the_shared_workflow_of_this_repository(caller: str) -> None:
    assert re.search(
        r"(?m)^    uses: menil/issue-and-pr-agent-actions/\.github/workflows/implement\.yml@\S+$",
        caller,
    )


@pytest.mark.parametrize("caller", CALLERS)
def test_it_passes_only_inputs_the_shared_workflow_declares(caller: str) -> None:
    declared = _declared("inputs")
    passed = _passed(caller, "with")
    assert passed <= set(declared), passed - set(declared)


@pytest.mark.parametrize("caller", CALLERS)
def test_it_passes_every_input_the_shared_workflow_requires(caller: str) -> None:
    required = {
        name for name, text in _declared("inputs").items() if "required: true" in text
    }
    passed = _passed(caller, "with")
    assert required <= passed, required - passed


@pytest.mark.parametrize("caller", CALLERS)
def test_it_passes_only_secrets_the_shared_workflow_declares(caller: str) -> None:
    declared = _declared("secrets")
    passed = _passed(caller, "secrets")
    assert passed <= set(declared), passed - set(declared)


@pytest.mark.parametrize("caller", CALLERS)
def test_it_passes_every_secret_the_shared_workflow_requires(caller: str) -> None:
    required = {
        name for name, text in _declared("secrets").items() if "required: true" in text
    }
    passed = _passed(caller, "secrets")
    assert required <= passed, required - passed


@pytest.mark.parametrize("caller", CALLERS)
def test_the_two_repository_variables_are_passed_as_plain_inputs(caller: str) -> None:
    assert "agent_auto: ${{ vars.AGENT_AUTO }}" in caller
    assert "daily_cap: ${{ vars.AGENT_DAILY_CAP }}" in caller


@pytest.mark.parametrize("caller", CALLERS)
def test_only_the_claude_token_and_the_optional_fallback_key_are_handed_over(
    caller: str,
) -> None:
    assert set(re.findall(r"secrets\.(\w+)", caller)) == {
        "CLAUDE_CODE_OAUTH_TOKEN",
        "OPENROUTER_API_KEY",
    }
    assert "inherit" not in caller  # never every secret of the repository


@pytest.mark.parametrize("caller", CALLERS)
def test_the_commands_in_the_caller_pass_the_check_they_will_meet(caller: str) -> None:
    """Caller commands must not be refused by check_command_tools."""
    tools = re.findall(r"_command_tools: '([^']*)'", caller)
    assert len(tools) == 2
    for value in tools:
        assert implement.check_command_tools(value) == [], value


@pytest.mark.parametrize("name", ["assess_command_tools", "fix_command_tools"])
def test_the_commands_the_caller_gives_are_what_the_model_steps_receive(
    name: str,
) -> None:
    assert f"command_tools: ${{{{ inputs.{name} }}}}" in SHARED


def test_the_optional_settings_it_mentions_all_exist() -> None:
    for name in re.findall(r"(?m)^      #   (\w+):", EXAMPLE_CALLER):
        assert name in _declared("inputs"), name


def test_repo_implement_workflow_avoids_shadowed_bare_python_commands() -> None:
    """implement/{assess,fix} runs actions/setup-python after setup_command, shadowing bare
    `python` on PATH; this repo's workflow must invoke Nix-wrapped binaries directly."""
    for tool in re.findall(r"_command_tools: '([^']*)'", REPO_CALLER):
        assert "python " not in tool
        assert "just test" not in tool
        assert "just validate" not in tool


def test_repo_pr_review_workflow_skips_agent_issue_branches() -> None:
    """implement.yml reviews agent/issue-* PRs directly, so pr-review.yml must skip them."""
    assert (
        "!(startsWith(github.head_ref, 'agent/issue-') "
        "&& github.event.pull_request.head.repo.full_name == github.repository)"
    ) in PR_REVIEW_WORKFLOW


def test_repo_issue_triage_workflow_matches_triage_action_contract() -> None:
    assert re.search(
        r"(?m)^on:\n  issues:\n    types: \[opened\]\n",
        TRIAGE_WORKFLOW,
    )
    assert "group: issue-triage-${{ github.event.issue.number }}" in TRIAGE_WORKFLOW
    assert "cancel-in-progress: false" in TRIAGE_WORKFLOW
    assert re.search(r"(?m)^permissions:\n  issues: write\n\n", TRIAGE_WORKFLOW)
    assert re.search(r"(?m)^    timeout-minutes: \d+\s*$", TRIAGE_WORKFLOW)
    assert "uses: menil/issue-and-pr-agent-actions/triage@v1" in TRIAGE_WORKFLOW
    for banned in ("issue.title", "issue.body", "github.head_ref", "comment.body"):
        assert banned not in TRIAGE_WORKFLOW
    declared_inputs = set(
        re.findall(r"(?m)^  (\w+):\n", _block(TRIAGE_ACTION, "inputs", 0))
    )
    passed_inputs = set(
        re.findall(r"(?m)^          (\w+):", _block(TRIAGE_WORKFLOW, "with", 8))
    )
    assert passed_inputs <= declared_inputs, passed_inputs - declared_inputs
