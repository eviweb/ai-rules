import json
from pathlib import Path

import pytest

from ai_rules.generator import (
    antigravity_globs,
    check_rule_files,
    condense_content,
    expected_rule_files,
    generate_flat_file,
    generate_rule_files,
    provenance_header,
    render_antigravity_rule,
    resolve_imports,
    verify_flat_file,
)


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    rules = root / "rules"
    rules.mkdir()
    (rules / "language.md").write_text("# Language\n\nWrite in English.\n")
    (rules / "principles.md").write_text("# Principles\n\nKeep it simple.\n")
    return root


def test_resolve_imports_inlines_rule_file(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("# Rules\n\n@rules/language.md\n")
    result = resolve_imports(source, repo_root)
    assert "# Language" in result
    assert "Write in English." in result
    assert "@rules/language.md" not in result


def test_resolve_imports_multiple_files(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n@rules/principles.md\n")
    result = resolve_imports(source, repo_root)
    assert "Write in English." in result
    assert "Keep it simple." in result


def test_resolve_imports_preserves_non_import_lines(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("# Title\n\nSome text.\n\n@rules/language.md\n")
    result = resolve_imports(source, repo_root)
    assert "# Title" in result
    assert "Some text." in result


def test_resolve_imports_empty_source(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("")
    result = resolve_imports(source, repo_root)
    assert result == "\n"


def test_generate_flat_file_writes_output(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    generate_flat_file(repo_root, source, output)
    assert output.exists()
    assert "# Language" in output.read_text()


def test_generate_flat_file_creates_parent_dirs(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "deep" / "nested" / "AGENTS.md"
    generate_flat_file(repo_root, source, output)
    assert output.exists()


def test_condense_content_removes_fenced_code_blocks() -> None:
    content = "# Rule\n\nDo this.\n\n```bash\necho hello\n```\n\nNot that.\n"
    result = condense_content(content)
    assert "echo hello" not in result
    assert "Do this." in result
    assert "Not that." in result


def test_condense_content_collapses_extra_blank_lines() -> None:
    content = "# Rule\n\n\n```bash\nfoo\n```\n\n\nNext section.\n"
    result = condense_content(content)
    assert "\n\n\n" not in result


def test_condense_content_keeps_inline_code() -> None:
    content = "Use `set -euo pipefail` at the top.\n"
    result = condense_content(content)
    assert "`set -euo pipefail`" in result


def test_condense_content_handles_multiple_fences() -> None:
    content = "A.\n\n```json\n{}\n```\n\nB.\n\n```yaml\nkey: val\n```\n\nC.\n"
    result = condense_content(content)
    assert "{}" not in result
    assert "key: val" not in result
    assert "A." in result
    assert "B." in result
    assert "C." in result


def test_condense_content_empty_input() -> None:
    assert condense_content("") == "\n"


def test_generate_flat_file_condense_strips_code_blocks(repo_root: Path) -> None:
    (repo_root / "rules" / "shell.md").write_text(
        "# Shell\n\nUse strict mode.\n\n```bash\nset -euo pipefail\n```\n"
    )
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/shell.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    generate_flat_file(repo_root, source, output, condense=True)
    text = output.read_text()
    assert "Use strict mode." in text
    assert "set -euo pipefail" not in text


def test_generate_flat_file_no_condense_keeps_code_blocks(repo_root: Path) -> None:
    (repo_root / "rules" / "shell.md").write_text(
        "# Shell\n\nUse strict mode.\n\n```bash\nset -euo pipefail\n```\n"
    )
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/shell.md\n")
    output = repo_root / "agents" / "claude" / "CLAUDE.md"
    generate_flat_file(repo_root, source, output, condense=False)
    assert "set -euo pipefail" in output.read_text()


def test_verify_flat_file_returns_true_when_in_sync(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    generate_flat_file(repo_root, source, output)
    assert verify_flat_file(repo_root, source, output) is True


def test_verify_flat_file_returns_false_when_stale(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    generate_flat_file(repo_root, source, output)
    (repo_root / "rules" / "language.md").write_text("# Language\n\nUpdated.\n")
    assert verify_flat_file(repo_root, source, output) is False


def test_verify_flat_file_returns_false_when_missing(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    assert verify_flat_file(repo_root, source, output) is False


def test_verify_flat_file_respects_condense_flag(repo_root: Path) -> None:
    (repo_root / "rules" / "shell.md").write_text(
        "# Shell\n\nUse strict mode.\n\n```bash\nset -euo pipefail\n```\n"
    )
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/shell.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    generate_flat_file(repo_root, source, output, condense=True)
    assert verify_flat_file(repo_root, source, output, condense=True) is True
    assert verify_flat_file(repo_root, source, output, condense=False) is False


def test_generate_flat_file_overwrites_existing(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"
    output.parent.mkdir(parents=True)
    output.write_text("old content")
    generate_flat_file(repo_root, source, output)
    assert "old content" not in output.read_text()
    assert "# Language" in output.read_text()


def test_resolve_imports_inlines_core_file(repo_root: Path) -> None:
    core = repo_root / "core"
    core.mkdir()
    (core / "git.md").write_text("# Git\n\nUse merge commits.\n")
    source = repo_root / "CLAUDE.md"
    source.write_text("@core/git.md\n@rules/language.md\n")

    result = resolve_imports(source, repo_root)

    assert "Use merge commits." in result
    assert "Write in English." in result
    assert "@core/git.md" not in result


def test_resolve_imports_strips_frontmatter_and_states_where_the_rule_applies(
    repo_root: Path,
) -> None:
    (repo_root / "rules" / "shell.md").write_text(
        '---\npaths:\n  - "**/*.sh"\n  - "bin/**"\n---\n# Shell\n\nUse strict mode.\n'
    )
    source = repo_root / "AGENTS.src.md"
    source.write_text("@rules/shell.md\n")

    result = resolve_imports(source, repo_root)

    assert "paths:" not in result
    assert "---" not in result
    assert result.startswith("# Shell\n\n*Applies when working on: `**/*.sh`, `bin/**`.*\n")
    assert "Use strict mode." in result


def test_resolve_imports_inlines_skill_file_without_its_frontmatter(repo_root: Path) -> None:
    skill = repo_root / "skills" / "ai-rules-demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: ai-rules-demo\ndescription: Use when demo\n---\n# Demo\n\nBody.\n")
    source = repo_root / "FLAT.src.md"
    source.write_text("@skills/ai-rules-demo/SKILL.md\n")

    result = resolve_imports(source, repo_root)

    assert result == "# Demo\n\nBody.\n"


def test_resolve_imports_keeps_files_without_frontmatter_unchanged(repo_root: Path) -> None:
    source = repo_root / "CLAUDE.md"
    source.write_text("@rules/language.md\n")

    assert resolve_imports(source, repo_root) == "# Language\n\nWrite in English.\n"


def test_resolve_imports_accepts_the_entry_point_relative_form(repo_root: Path) -> None:
    core = repo_root / "core"
    core.mkdir()
    (core / "git.md").write_text("# Git\n\nUse merge commits.\n")
    source = repo_root / "CLAUDE.md"
    source.write_text("@../../core/git.md\n")

    assert "Use merge commits." in resolve_imports(source, repo_root)


# --- Antigravity rule files (spec 0003, A2-A5, H1) ---

REPO_ROOT = Path(__file__).resolve().parent.parent
HEADER_PREFIX = "<!-- Generated by ai-rules from "


def test_antigravity_globs_prefixes_relative_patterns() -> None:
    assert (
        antigravity_globs(["**/*.sh", "**/*.bash", "bin/**", "scripts/**"])
        == "**/*.sh, **/*.bash, **/bin/**, **/scripts/**"
    )


def test_antigravity_globs_expands_braces() -> None:
    assert antigravity_globs(["**/*.{js,ts,tsx}"]) == "**/*.js, **/*.ts, **/*.tsx"


def test_antigravity_globs_prefixes_plain_file_names() -> None:
    assert antigravity_globs(["VERSION"]) == "**/VERSION"


def test_antigravity_globs_drops_duplicates() -> None:
    assert antigravity_globs(["tests/**", "**/tests/**", "**/*.{py,py}"]) == "**/tests/**, **/*.py"


def test_provenance_header_names_the_source_and_holds_no_version() -> None:
    assert provenance_header("rules/shell.md") == (
        '<!-- Generated by ai-rules from rules/shell.md. Do not edit: change the source, '
        'then run "ai-rules generate". -->'
    )


def test_render_core_rule_is_always_on_with_header() -> None:
    rendered = render_antigravity_rule("core/language.md", "# Language\n\nWrite in English.\n")
    assert rendered == (
        "---\ntrigger: always_on\n---\n"
        + provenance_header("core/language.md")
        + "\n\n# Language\n\nWrite in English.\n"
    )


def test_render_scoped_rule_has_glob_description_and_header() -> None:
    text = (REPO_ROOT / "rules" / "shell.md").read_text()
    rendered = render_antigravity_rule("rules/shell.md", text)
    assert rendered.startswith(
        '---\ntrigger: glob\ndescription: "Shell Scripts"\n'
        "globs: **/*.sh, **/*.bash, **/bin/**, **/scripts/**\n---\n"
        + provenance_header("rules/shell.md")
        + "\n\n# Shell Scripts\n"
    )


def test_every_scoped_rule_description_is_a_quoted_string() -> None:
    """A title such as "Naming: Python" is not valid YAML unquoted."""
    descriptions = {}
    for name, (source, content) in expected_rule_files(REPO_ROOT).items():
        if source.startswith("rules/"):
            _, frontmatter, _ = content.split("---\n", 2)
            key, value = frontmatter.splitlines()[1].split(": ", 1)
            assert key == "description", name
            descriptions[name] = value

    assert descriptions
    assert [name for name, value in descriptions.items() if not value.startswith('"')] == []
    assert all(json.loads(value) for value in descriptions.values())


def test_render_keeps_the_body_without_source_frontmatter() -> None:
    text = "---\npaths:\n  - \"**/*.py\"\n---\n# Python\n\nBody.\n"
    rendered = render_antigravity_rule("rules/python.md", text)
    assert "paths:" not in rendered
    assert rendered.endswith("# Python\n\nBody.\n")


def test_render_unquotes_patterns_with_braces() -> None:
    text = '---\npaths:\n  - "**/openapi*.{yml,yaml,json}"\n---\n# API Design\n'
    rendered = render_antigravity_rule("rules/api.md", text)
    assert "globs: **/openapi*.yml, **/openapi*.yaml, **/openapi*.json\n" in rendered


def _antigravity_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "core").mkdir(parents=True)
    (root / "rules").mkdir()
    (root / "core" / "language.md").write_text("# Language\n\nEnglish.\n")
    (root / "rules" / "shell.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n# Shell\n')
    return root


def test_expected_rule_files_maps_each_source_to_its_file(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    expected = expected_rule_files(root)
    assert sorted(expected) == ["ai-rules-language.md", "ai-rules-shell.md"]
    assert expected["ai-rules-shell.md"][0] == "rules/shell.md"


def test_generate_rule_files_writes_one_file_per_source(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    output = root / "agents" / "antigravity" / "rules"

    generate_rule_files(root, output)

    assert sorted(p.name for p in output.iterdir()) == ["ai-rules-language.md", "ai-rules-shell.md"]
    assert (output / "ai-rules-shell.md").read_text() == expected_rule_files(root)["ai-rules-shell.md"][1]


def test_generate_rule_files_deletes_orphans(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    output = root / "agents" / "antigravity" / "rules"
    output.mkdir(parents=True)
    (output / "ai-rules-gone.md").write_text("old\n")
    (output / "notes.txt").write_text("not ours\n")

    changes = generate_rule_files(root, output)

    assert not (output / "ai-rules-gone.md").exists()
    assert (output / "notes.txt").exists()
    assert "deleted ai-rules-gone.md" in changes


def test_flat_file_starts_with_the_provenance_header(repo_root: Path) -> None:
    source = repo_root / "agents" / "codex" / "AGENTS.src.md"
    source.parent.mkdir(parents=True)
    source.write_text("@rules/language.md\n")
    output = repo_root / "agents" / "codex" / "AGENTS.md"

    generate_flat_file(repo_root, source, output)

    assert output.read_text().startswith(provenance_header("agents/codex/AGENTS.src.md") + "\n\n")


def test_verify_flat_file_detects_a_missing_header(repo_root: Path) -> None:
    source = repo_root / "AGENTS.src.md"
    source.write_text("@rules/language.md\n")
    output = repo_root / "AGENTS.md"
    output.write_text(resolve_imports(source, repo_root))

    assert verify_flat_file(repo_root, source, output) is False


# --- verify: Antigravity rule files (spec 0003, V1-V3) ---


def _rule_repo(tmp_path: Path) -> tuple[Path, Path]:
    root = _antigravity_repo(tmp_path)
    output = root / "agents" / "antigravity" / "rules"
    generate_rule_files(root, output)
    return root, output


def _sized_source(root: Path, directory: str, stem: str, size: int) -> None:
    """Write a source whose generated Antigravity file is exactly *size* bytes."""
    source = root / directory / f"{stem}.md"
    head = '---\npaths:\n  - "**/*.sh"\n---\n' if directory == "rules" else ""
    source.write_text(head + "# T\n")
    base = len(render_antigravity_rule(f"{directory}/{stem}.md", source.read_text()).encode())
    source.write_text(head + "# T\n" + "x" * (size - base - 1) + "\n")


def test_check_rule_files_accepts_files_in_sync(tmp_path: Path) -> None:
    root, output = _rule_repo(tmp_path)
    assert check_rule_files(root, output) == []


def test_check_rule_files_reports_a_stale_file(tmp_path: Path) -> None:
    root, output = _rule_repo(tmp_path)
    (root / "rules" / "shell.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n# Shell\n\nChanged.\n')
    assert check_rule_files(root, output) == ["ai-rules-shell.md: out of date"]


def test_check_rule_files_reports_a_missing_file(tmp_path: Path) -> None:
    root, output = _rule_repo(tmp_path)
    (output / "ai-rules-shell.md").unlink()
    assert check_rule_files(root, output) == ["ai-rules-shell.md: missing"]


def test_check_rule_files_reports_an_orphan(tmp_path: Path) -> None:
    root, output = _rule_repo(tmp_path)
    (output / "ai-rules-gone.md").write_text("old\n")
    assert check_rule_files(root, output) == ["ai-rules-gone.md: no source"]


def test_check_rule_files_accepts_a_rule_of_24000_bytes(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    _sized_source(root, "rules", "big", 24_000)
    output = root / "out"
    generate_rule_files(root, output)
    assert (output / "ai-rules-big.md").stat().st_size == 24_000
    assert check_rule_files(root, output) == []


def test_check_rule_files_rejects_a_rule_over_24000_bytes(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    _sized_source(root, "rules", "big", 24_001)
    output = root / "out"
    generate_rule_files(root, output)
    assert check_rule_files(root, output) == [
        "ai-rules-big.md: 24001 bytes, over the 24000-byte limit"
    ]


def _always_on_total(root: Path, total: int) -> None:
    """Core sources whose generated always_on files weigh *total* bytes together."""
    (root / "core" / "language.md").unlink()
    _sized_source(root, "core", "a", 18_000)
    _sized_source(root, "core", "b", 18_000)
    _sized_source(root, "core", "c", total - 36_000)


def test_check_rule_files_accepts_always_on_at_the_token_budget(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    _always_on_total(root, 54_000)
    output = root / "out"
    generate_rule_files(root, output)
    assert check_rule_files(root, output) == []


def test_check_rule_files_rejects_always_on_over_the_token_budget(tmp_path: Path) -> None:
    root = _antigravity_repo(tmp_path)
    _always_on_total(root, 54_001)
    output = root / "out"
    generate_rule_files(root, output)
    assert check_rule_files(root, output) == [
        "always_on rules: ~20001 tokens, over the 20000-token budget"
    ]
