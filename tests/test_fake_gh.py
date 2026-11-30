"""The test harness of spec 0002: a project with a bare remote and a stand-in gh."""

from __future__ import annotations

import json

from tests.forge_fixtures import Project


def test_project_starts_on_main_pushed_to_its_bare_remote(project: Project) -> None:
    assert project.git("branch", "--show-current").strip() == "main"
    assert project.remote_sha("refs/heads/main") == project.head()


def test_fake_gh_creates_lists_and_merges_a_pull_request_with_a_real_merge_commit(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    branch_head = project.head()

    number = project.open_pull_request("feat/x", title="feat: x")
    listed = json.loads(project.gh("pr", "list", "--head", "feat/x", "--state", "all",
                                   "--json", "number,state,headRefOid").stdout)
    project.gh("pr", "merge", "1", "--merge", "--subject", "Merge pull request from acme/feat/x",
               "--body", "feat: x")

    assert number == 1
    assert project.state()["prs"][0]["url"] == "https://github.com/acme/project/pull/1"
    assert listed == [{"number": 1, "state": "OPEN", "headRefOid": branch_head}]
    merge = project.remote_sha("refs/heads/main")
    parents = project.git("--git-dir", str(project.remote), "rev-list", "--parents", "-n", "1", merge).split()
    assert parents[2] == branch_head
    merged = json.loads(project.gh("pr", "list", "--head", "feat/x", "--state", "all",
                                   "--json", "state,mergeCommit").stdout)
    assert merged == [{"state": "MERGED", "mergeCommit": {"oid": merge}}]


def test_fake_gh_rejects_an_unknown_call(project: Project) -> None:
    result = project.gh("issue", "list", check=False)

    assert result.returncode == 2
    assert "issue list" in result.stderr


def test_fake_gh_reports_tags_from_the_bare_remote(project: Project) -> None:
    project.git("tag", "-a", "1.0.0", "-m", "1.0.0")
    project.git("push", "-q", "github", "1.0.0")

    ref = json.loads(project.gh("api", "repos/acme/project/git/ref/tags/1.0.0").stdout)
    tag = json.loads(project.gh("api", f"repos/acme/project/git/tags/{ref['object']['sha']}").stdout)
    missing = project.gh("api", "repos/acme/project/git/ref/tags/2.0.0", check=False)

    assert ref["object"]["type"] == "tag"
    assert tag["object"]["sha"] == project.head()
    assert missing.returncode == 1
    assert "HTTP 404" in missing.stderr


def test_fake_gh_serves_check_snapshots_in_order_and_keeps_the_last(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    project.open_pull_request("feat/x")
    project.set_state(checks={"1": [[], ["PENDING"], ["SUCCESS"]]})

    seen = [json.loads(project.gh("pr", "view", "1", "--json", "statusCheckRollup").stdout)["statusCheckRollup"]
            for _ in range(4)]

    assert [len(s) for s in seen] == [0, 1, 1, 1]
    assert seen[1][0]["status"] == "IN_PROGRESS"
    assert seen[3][0] == {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}


def test_fake_gh_fails_the_next_matching_call_once(project: Project) -> None:
    project.set_state(fail_next={"match": "auth status", "stderr": "not logged in"})

    first = project.gh("auth", "status", check=False)
    second = project.gh("auth", "status", check=False)

    assert (first.returncode, second.returncode) == (1, 0)
    assert "not logged in" in first.stderr


def test_git_and_gh_calls_are_recorded(project: Project) -> None:
    project.git_calls()  # drop the setup calls
    project.git("status")
    project.gh("auth", "status")

    assert ["status"] in project.git_calls()
    assert ["auth", "status"] in project.gh_calls()
