"""The Antigravity scoped-rules hook (spec 0005)."""

from __future__ import annotations

import importlib.util
import json
import os
import resource
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "antigravity-scoped-rules.py"
RULES_DIR = REPO_ROOT / "agents" / "antigravity" / "rules"

# The script name has hyphens: load it by path.
_spec = importlib.util.spec_from_file_location("antigravity_scoped_rules", HOOK)
assert _spec is not None and _spec.loader is not None
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


# --- K4: globs ---

# Every glob of the generated rules -> (a path it matches, a path it does not).
GLOB_SAMPLES = {
    "**/api/**": ("src/api/users.py", "src/apis/users.py"),
    "**/*.bash": ("lib/env.bash", "lib/env.bashrc"),
    "**/*.bats": ("test/a.bats", "test/a.bat"),
    "**/bin/**": ("bin/tool", "cabin/tool"),
    "**/Cargo.lock": ("Cargo.lock", "Cargo.lock.orig"),
    "**/Cargo.toml": ("crates/a/Cargo.toml", "crates/a/cargo.toml"),
    "**/CHANGELOG.md": ("CHANGELOG.md", "OLD-CHANGELOG.md"),
    "**/cli.*": ("src/cli.py", "src/client.py"),
    "**/docs/**": ("docs/specs/a.md", "mydocs/a.md"),
    "**/.forgejo/workflows/**": (".forgejo/workflows/ci.yml", "forgejo/workflows/ci.yml"),
    "**/.github/workflows/**": (".github/workflows/ci.yml", ".github/ci.yml"),
    "**/*.go": ("cmd/main.go", "cmd/main.gox"),
    "**/go.mod": ("go.mod", "cargo.mod"),
    "**/go.sum": ("go.sum", "go.sums"),
    "**/*.js": ("web/app.js", "web/app.json"),
    "**/__main__.py": ("pkg/__main__.py", "pkg/main.py"),
    "**/openapi*.json": ("openapi.v1.json", "api-openapi.json"),
    "**/openapi*.yaml": ("spec/openapi.yaml", "spec/openapi/a.yaml"),
    "**/openapi*.yml": ("openapi.yml", "openapi.yaml"),
    "**/package.json": ("web/package.json", "web/package.jsonc"),
    "**/package-lock.json": ("package-lock.json", "package.lock.json"),
    "**/*.php": ("src/A.php", "src/A.phpt"),
    "**/*.py": ("a.py", "a.pyc"),
    "**/pyproject.toml": ("pyproject.toml", "pyproject.toml.bak"),
    "**/README.md": ("README.md", "README.mdx"),
    "**/requirements*.txt": ("requirements-dev.txt", "dev-requirements.txt"),
    "**/routes/**": ("app/routes/a.ts", "app/router/a.ts"),
    "**/*.rs": ("src/lib.rs", "src/lib.rss"),
    "**/scripts/**": ("scripts/x/build.sh", "typescripts/build.sh"),
    "**/*.sh": ("build.sh", "build.sha"),
    "**/*_test.go": ("a_test.go", "a_tests.go"),
    "**/*.test.js": ("a.test.js", "atest.js"),
    "**/*Test.php": ("tests/UserTest.php", "src/Testing.php"),
    "**/test_*.py": ("tests/test_a.py", "tests/a_test.py"),
    "**/tests/**": ("tests/data/a.json", "latests/a.json"),
    "**/tests/**/*.php": ("tests/A.php", "src/A.php"),
    "**/tests/**/*.py": ("tests/unit/test_b.py", "src/a.py"),
    "**/tests.rs": ("src/tests.rs", "src/mytests.rs"),
    "**/tests/**/*.rs": ("tests/a.rs", "src/a.rs"),
    "**/*.test.ts": ("a.test.ts", "a.test.tsx"),
    "**/TODO.md": ("TODO.md", "TODO.txt"),
    "**/*.ts": ("a.ts", "a.tsx"),
    "**/*.tsx": ("a.tsx", "a.ts"),
    "**/uv.lock": ("uv.lock", "uv.locks"),
    "**/VERSION": ("VERSION", "VERSION.txt"),
}


def generated_globs() -> set[str]:
    return {
        glob
        for rule in RULES_DIR.glob("*.md")
        for line in rule.read_text().splitlines()[:5]
        if line.startswith("globs: ")
        for glob in line.removeprefix("globs: ").split(", ")
    }


def test_every_generated_glob_has_a_sample() -> None:
    assert generated_globs() == set(GLOB_SAMPLES)


@pytest.mark.parametrize("pattern", sorted(GLOB_SAMPLES))
def test_glob_matches_relative_and_absolute_paths_and_rejects_neighbours(pattern: str) -> None:
    matching, other = GLOB_SAMPLES[pattern]
    regex = hook.glob_regex(pattern)

    assert regex.fullmatch(matching)
    assert regex.fullmatch(f"/w/{matching}")
    assert not regex.fullmatch(other)


def test_glob_double_star_directory_matches_zero_directories() -> None:
    assert hook.glob_regex("**/tests/**/*.py").fullmatch("/w/tests/test_a.py")


# --- K4: workspace-relative paths ---


@pytest.mark.parametrize(
    ("path", "workspaces", "expected"),
    [
        ("/home/u/docs/project/src/app.py", ["/home/u/docs/project"], "src/app.py"),
        ("/home/u/docs/project/src/app.py", ["/home/u/docs/project/"], "src/app.py"),
        ("/w/b/a.py", ["/w/a", "/w/b"], "a.py"),
        ("/elsewhere/a.py", ["/w"], "/elsewhere/a.py"),
        ("/w-other/a.py", ["/w"], "/w-other/a.py"),
        ("/w/a.py", [], "/w/a.py"),
    ],
)
def test_match_path_is_relative_to_the_workspace_holding_it(
    path: str, workspaces: list[str], expected: str
) -> None:
    assert hook.match_path(path, workspaces) == expected


@pytest.mark.parametrize("through_link", ["workspace", "path"])
def test_match_path_follows_a_symlinked_workspace(tmp_path: Path, through_link: str) -> None:
    real = tmp_path / "docs" / "project"
    real.mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(real)
    path, workspace = (real, link) if through_link == "workspace" else (link, real)

    assert hook.match_path(f"{path}/src/app.py", [str(workspace)]) == "src/app.py"


def test_match_path_keeps_a_workspace_file_linked_from_outside(tmp_path: Path) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "build.sh").symlink_to(tmp_path / "shared-build.sh")

    assert hook.match_path(f"{workspace}/build.sh", [str(workspace)]) == "build.sh"


# --- K3: rule selection ---

PYTHON_RULES = [
    f"ai-rules-{name}.md"
    for name in (
        "error-handling-python",
        "error-handling",
        "logging-python",
        "logging",
        "naming-python",
        "naming",
    )
]


def test_select_rules_returns_the_rules_matching_a_python_file_in_name_order() -> None:
    selected = hook.select_rules(RULES_DIR, ["src/app.py"], injected=set())

    assert [name for name, _, _ in selected] == PYTHON_RULES


def test_select_rules_returns_bodies_without_frontmatter() -> None:
    bodies = [body for _, body, _ in hook.select_rules(RULES_DIR, ["src/app.py"], injected=set())]

    assert all(body.startswith("<!-- Generated by ai-rules from rules/") for body in bodies)
    assert not any(line.startswith(("trigger:", "globs:")) for body in bodies for line in body.splitlines())


def test_select_rules_skips_the_rules_already_injected() -> None:
    injected = {"ai-rules-naming.md", "ai-rules-error-handling.md"}

    names = [name for name, _, _ in hook.select_rules(RULES_DIR, ["scripts/build.sh"], injected)]

    assert "ai-rules-shell.md" in names
    assert not injected & set(names)


def test_select_rules_never_returns_an_always_on_rule() -> None:
    names = [name for name, _, _ in hook.select_rules(RULES_DIR, ["README.md"], injected=set())]

    assert "ai-rules-docs.md" in names
    assert "ai-rules-language.md" not in names


# --- K1, K2, K6: protocol and state ---

NOW = 1_800_000_000.0
NOTHING = {"injectSteps": []}


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    return tmp_path / "antigravity-state"


def tool_call(
    path: str, tool: str = "read_file", conversation: str = "c-1", **fields: object
) -> dict[str, object]:
    return {
        "hookEventName": "PostToolUse",
        "conversationId": conversation,
        "workspacePaths": ["/w"],
        "toolCall": {"name": tool, "args": {"Path": path}},
        **fields,
    }


def invocation(conversation: str = "c-1") -> dict[str, object]:
    return {"hookEventName": "PreInvocation", "conversationId": conversation, "workspacePaths": ["/w"]}


def run(payload: dict[str, object], state_dir: Path, now: float = NOW) -> dict[str, object]:
    return hook.handle(payload, RULES_DIR, state_dir, now)


def injected_text(output: dict) -> str:
    [step] = output["injectSteps"]
    return step["systemMessage"]["systemMessage"]


def rule_titles(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("# ")]


def test_pre_invocation_injects_the_rules_of_a_recorded_file_once(state_dir: Path) -> None:
    assert run(tool_call("/w/src/app.py"), state_dir) == {}

    text = injected_text(run(invocation(), state_dir))

    assert text.startswith("Rules for src/app.py:\n")
    assert "# Naming: Python" in text
    assert len(rule_titles(text)) >= len(PYTHON_RULES)
    assert "globs:" not in text
    assert run(invocation(), state_dir) == NOTHING


def test_pre_invocation_with_nothing_recorded_injects_nothing(state_dir: Path) -> None:
    assert run(invocation(), state_dir) == NOTHING


def test_a_later_file_adds_only_the_rules_not_yet_injected(state_dir: Path) -> None:
    run(tool_call("/w/src/app.py"), state_dir)
    run(invocation(), state_dir)
    run(tool_call("/w/scripts/build.sh", tool="write_file"), state_dir)

    text = injected_text(run(invocation(), state_dir))

    assert text.startswith("Rules for scripts/build.sh:\n")
    assert "# Shell Scripts" in text
    assert "# Naming Conventions" not in text


def test_header_names_only_the_paths_that_triggered_a_rule(state_dir: Path) -> None:
    for path in ("/w/notes.txt", "/w/a.py", "/w/b.sh"):
        run(tool_call(path), state_dir)

    assert injected_text(run(invocation(), state_dir)).startswith("Rules for a.py, b.sh:\n")


def test_edit_file_is_recorded(state_dir: Path) -> None:
    run(tool_call("/w/a.py", tool="edit_file"), state_dir)

    assert "# Naming: Python" in injected_text(run(invocation(), state_dir))


def test_another_tool_records_nothing(state_dir: Path) -> None:
    run(tool_call("/w/a.py", tool="run_command"), state_dir)

    assert run(invocation(), state_dir) == NOTHING


def test_a_failed_file_tool_call_still_records_its_path(state_dir: Path) -> None:
    run(tool_call("/w/a.py", error="file does not exist"), state_dir)

    assert run(invocation(), state_dir) != NOTHING


@pytest.mark.parametrize(
    "call",
    [None, {"name": "read_file"}, {"name": "read_file", "args": {}}, {"name": "read_file", "args": {"Path": 3}}],
)
def test_a_tool_call_without_a_path_records_nothing(state_dir: Path, call: object) -> None:
    assert run(tool_call("/w/a.py", toolCall=call), state_dir) == {}
    assert run(invocation(), state_dir) == NOTHING


def test_conversations_do_not_share_their_paths(state_dir: Path) -> None:
    run(tool_call("/w/a.py", conversation="first"), state_dir)

    assert run(invocation(conversation="second"), state_dir) == NOTHING


@pytest.mark.parametrize("conversation", ["../escape", "a/b", "", "a.b"])
def test_a_conversation_id_that_is_not_a_safe_file_name_is_refused(
    tmp_path: Path, state_dir: Path, conversation: str
) -> None:
    with pytest.raises(ValueError, match="conversationId"):
        run(tool_call("/w/a.py", conversation=conversation), state_dir)

    assert not state_dir.exists()
    assert not (tmp_path / "escape.json").exists()


def test_writing_a_state_deletes_the_states_older_than_30_days(state_dir: Path) -> None:
    day = 86_400
    for name, age in (("old", 31), ("recent", 29)):
        run(tool_call("/w/a.py", conversation=name), state_dir)
        os.utime(state_dir / f"{name}.json", (NOW - age * day, NOW - age * day))

    run(tool_call("/w/a.py", conversation="current"), state_dir)

    assert sorted(f.name for f in state_dir.iterdir()) == ["current.json", "recent.json"]


def test_an_unknown_event_is_refused(state_dir: Path) -> None:
    with pytest.raises(ValueError, match="Stop"):
        run({**invocation(), "hookEventName": "Stop"}, state_dir)


def test_a_missing_rules_directory_is_an_error_and_keeps_the_pending_paths(
    tmp_path: Path, state_dir: Path
) -> None:
    run(tool_call("/w/a.py"), state_dir)

    with pytest.raises(FileNotFoundError):
        hook.handle(invocation(), tmp_path / "gone", state_dir, NOW)

    assert run(invocation(), state_dir) != NOTHING


def test_tool_calls_recorded_at_the_same_time_are_all_kept(
    state_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Parallel tool calls run one hook process each, on the same conversation state."""
    read_state = hook._read_state

    def slow_read_state(state_file: str) -> dict[str, list[str]]:
        state = read_state(state_file)
        time.sleep(0.05)  # widens the window between reading and writing the state
        return state

    monkeypatch.setattr(hook, "_read_state", slow_read_state)
    errors: list[BaseException] = []

    def record(path: str) -> None:
        try:
            run(tool_call(path), state_dir)
        except OSError as error:
            errors.append(error)

    calls = [threading.Thread(target=record, args=(f"/w/{name}",)) for name in ("a.py", "b.sh", "c.go")]
    for call in calls:
        call.start()
    for call in calls:
        call.join()

    assert errors == []
    assert sorted(json.loads((state_dir / "c-1.json").read_text())["pending"]) == ["a.py", "b.sh", "c.go"]


# --- K5, K7: the script as Antigravity runs it ---


def run_script(stdin: str, script: Path = HOOK) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-S", str(script)], input=stdin, capture_output=True, text=True, check=False
    )


def test_script_run_through_a_symlink_injects_the_repository_rules(
    tmp_path: Path, xdg_state_home: Path
) -> None:
    link = tmp_path / "linked-hook.py"
    link.symlink_to(HOOK)
    run_script(json.dumps(tool_call("/w/a.py")), link)

    result = run_script(json.dumps(invocation()), link)

    assert result.returncode == 0, result.stderr
    assert "# Naming: Python" in injected_text(json.loads(result.stdout))
    assert (xdg_state_home / "ai-rules" / "antigravity" / "c-1.json").is_file()


@pytest.mark.parametrize(
    ("stdin", "cause"),
    [("not json", "JSONDecodeError"), ("[]", "TypeError"), ("{}", "hookEventName")],
)
def test_script_reports_unreadable_input_on_one_line_and_exits_1(stdin: str, cause: str) -> None:
    result = run_script(stdin)

    assert result.returncode == 1
    assert result.stdout == ""
    [line] = result.stderr.splitlines()
    assert line.startswith("ai-rules scoped rules: ")
    assert cause in line


# --- Performance: the hook runs before every model call ---

# Relative to a bare interpreter start, like the pre-tool guard (spec 0001), with a
# higher ceiling: the hook reads every rule and writes its state (spec 0005).
LATENCY_BUDGET_RATIO = 6
LATENCY_RUNS = 40


def child_cpu_milliseconds() -> float:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (usage.ru_utime + usage.ru_stime) * 1000


def hook_cpu_ratio(xdg_state_home: Path, script: Path = HOOK) -> float:
    """p95 CPU time of an injecting call over the median CPU time of a bare interpreter start."""
    state_file = xdg_state_home / "ai-rules" / "antigravity" / "c-1.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    hook_times, baseline_times = [], []
    for _ in range(LATENCY_RUNS):
        state_file.write_text(json.dumps({"pending": ["src/app.py"], "injected": []}))
        before = child_cpu_milliseconds()
        result = run_script(json.dumps(invocation()), script)
        hook_times.append(child_cpu_milliseconds() - before)
        assert "# Naming: Python" in result.stdout, result.stderr
        before = child_cpu_milliseconds()
        subprocess.run([sys.executable, "-I", "-S", "-c", "pass"], check=False)
        baseline_times.append(child_cpu_milliseconds() - before)

    p95 = statistics.quantiles(hook_times, n=20)[-1]
    baseline = statistics.median(baseline_times)
    print(f"scoped-rules hook CPU: p95 {p95:.1f} ms, interpreter start {baseline:.1f} ms, ratio {p95 / baseline:.1f}")
    return p95 / baseline


def test_hook_cpu_p95_stays_within_budget_of_interpreter_startup(xdg_state_home: Path) -> None:
    assert hook_cpu_ratio(xdg_state_home) <= LATENCY_BUDGET_RATIO


def test_hook_cpu_check_detects_a_hook_burning_cpu(tmp_path: Path, xdg_state_home: Path) -> None:
    slower = tmp_path / "hooks" / HOOK.name
    slower.parent.mkdir()
    slower.write_text(
        HOOK.read_text().replace(
            "import json\n", "import json\n\n_count = 0\nwhile _count < 1_000_000:\n    _count += 1\n", 1
        )
    )
    (tmp_path / "agents").symlink_to(REPO_ROOT / "agents")

    assert hook_cpu_ratio(xdg_state_home, script=slower) > LATENCY_BUDGET_RATIO
