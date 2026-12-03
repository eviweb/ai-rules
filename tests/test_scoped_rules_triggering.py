"""Which scoped rules a Claude Code session loads when it touches a file.

Measured on 2026-11-24 (docs/metrics/0.8.0.md): scoped rules arrive as a
system reminder when a matching file is read, and cost more than the file
itself. These tests pin the triggers and bound the cost of common files.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ai_rules.generator import split_frontmatter

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = REPO_ROOT / "rules"

# Budget in bytes of the rules loaded by reading one file of that kind.
SHELL_SCRIPT_BUDGET = 12 * 1024
CHANGELOG_BUDGET = 7 * 1024
# naming, error-handling and logging loaded by reading one non-test .py file (spec 0004, T1)
PYTHON_FILE_BUDGET = 8 * 1024


def _expand_braces(pattern: str) -> list[str]:
    match = re.search(r"\{([^{}]*)\}", pattern)
    if match is None:
        return [pattern]
    head, tail = pattern[: match.start()], pattern[match.end() :]
    return [
        expanded
        for option in match.group(1).split(",")
        for expanded in _expand_braces(head + option + tail)
    ]


def _glob_to_regex(glob: str) -> re.Pattern[str]:
    out = ""
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(f"^{out}$")


def rules_loaded_by(path: str) -> dict[str, int]:
    """Scoped rules whose ``paths:`` match *path*, with their size in bytes."""
    loaded: dict[str, int] = {}
    for rule in sorted(RULES_DIR.glob("*.md")):
        globs = [g for p in split_frontmatter(rule.read_text())[0] for g in _expand_braces(p)]
        if any(_glob_to_regex(g).match(path) for g in globs):
            loaded[rule.stem] = rule.stat().st_size
    return loaded


def _topic_rules(*languages: str) -> set[str]:
    """The four split topics, each with its common file and the files of *languages* (spec 0004, L1)."""
    topics = ("naming", "error-handling", "logging")
    return {name for topic in topics for name in (topic, *(f"{topic}-{language}" for language in languages))}


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            "scripts/measure-context.sh",
            {"shell", "cli", "naming", "naming-shell", "error-handling", "error-handling-shell"},
        ),
        (".github/workflows/ci.yml", {"ci", "compatibility"}),
        ("CHANGELOG.md", {"docs", "changelog", "versioning"}),
        ("VERSION", {"docs", "changelog", "versioning"}),
        ("src/ai_rules/cli.py", {"cli"} | _topic_rules("python")),
        ("src/app.ts", _topic_rules("js-ts")),
        ("cmd/main.go", {"naming", "naming-go", "error-handling", "error-handling-go", "logging"}),
        ("src/Greeter.php", _topic_rules("php")),
        ("src/lib.rs", _topic_rules("rust")),
        ("pyproject.toml", {"dependencies", "compatibility"}),
    ],
)
def test_file_loads_exactly_the_expected_rules(path: str, expected: set[str]) -> None:
    assert set(rules_loaded_by(path)) == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_app.py", {"tdd", "testing", "testing-python"} | _topic_rules("python")),
        ("tests/app.test.ts", {"tdd", "testing", "testing-js-ts"} | _topic_rules("js-ts")),
        ("pkg/app_test.go", {"tdd", "testing", "testing-go", "naming", "naming-go", "error-handling",
                             "error-handling-go", "logging"}),
        ("tests/GreeterTest.php", {"tdd", "testing", "testing-php"} | _topic_rules("php")),
        ("tests/greeter.rs", {"tdd", "testing", "testing-rust"} | _topic_rules("rust")),
        ("src/tests.rs", {"testing", "testing-rust"} | _topic_rules("rust")),
        ("tests/run.bats", {"tdd", "testing", "testing-shell"}),
    ],
)
def test_test_file_loads_the_testing_rules_of_its_language(path: str, expected: set[str]) -> None:
    assert set(rules_loaded_by(path)) == expected


def test_a_python_file_never_loads_the_rules_of_another_language() -> None:
    loaded = rules_loaded_by("src/ai_rules/cli.py")
    other = ("shell", "js-ts", "go", "php", "rust")

    assert [name for name in loaded if name.rsplit("-", 1)[-1] in other] == []


def test_reading_a_python_file_stays_within_the_rule_budget_of_the_split_topics() -> None:
    loaded = rules_loaded_by("src/ai_rules/cli.py")

    assert sum(size for name, size in loaded.items() if name.split("-")[0] in ("naming", "error", "logging")) <= (
        PYTHON_FILE_BUDGET
    )


def test_every_rule_is_imported_by_the_codex_template() -> None:
    template = (REPO_ROOT / "agents" / "codex" / "AGENTS.src.md").read_text()
    imported = {line.removeprefix("@rules/").removesuffix(".md") for line in template.splitlines()
                if line.startswith("@rules/")}

    assert sorted({rule.stem for rule in RULES_DIR.glob("*.md")} - imported) == []


def test_reading_a_shell_script_stays_within_its_rule_budget() -> None:
    assert sum(rules_loaded_by("scripts/some-script.sh").values()) <= SHELL_SCRIPT_BUDGET


def test_reading_the_changelog_stays_within_its_rule_budget() -> None:
    assert sum(rules_loaded_by("CHANGELOG.md").values()) <= CHANGELOG_BUDGET


def test_application_logging_is_not_loaded_for_shell_scripts() -> None:
    assert "logging" not in rules_loaded_by("scripts/some-script.sh")


def test_release_workflow_is_not_loaded_by_reading_the_changelog() -> None:
    assert "release" not in rules_loaded_by("CHANGELOG.md")


def test_php_and_rust_files_are_at_most_one_kilobyte() -> None:
    too_big = [
        f"{rule.name} ({rule.stat().st_size} bytes)"
        for rule in sorted(RULES_DIR.glob("*-php.md")) + sorted(RULES_DIR.glob("*-rust.md"))
        if rule.stat().st_size > 1024
    ]

    assert too_big == []


def test_the_project_style_wins_over_the_php_naming_and_error_handling_rules() -> None:
    notice = "A style imposed by the project (for example the Moodle coding style) wins over this file"

    holders = sorted(rule.stem for rule in RULES_DIR.glob("*-php.md") if notice in rule.read_text())

    assert holders == ["error-handling-php", "naming-php"]
