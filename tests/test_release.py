"""Version consistency and release decision logic."""

import pytest

import release_meta
from conftest import NODES_DIR, REPO_ROOT

VERSION = release_meta.read_version_field("PYXIS_VERSION")


@pytest.mark.parametrize(
    "path, needle",
    [
        (REPO_ROOT / "Pyxis_engine.lua", f'= "{VERSION}"'),
        (NODES_DIR / "ui" / "version.js", f'PYXIS_VERSION = "{VERSION}"'),
    ],
)
def test_version_is_in_sync(path, needle):
    assert needle in path.read_text(encoding="utf-8")


def test_current_version_has_release_notes():
    assert VERSION in release_meta.build_notes(f"v{VERSION}", "Beta", "o/r")


MERGED = "2027-01-01T12:00:00Z"


def review(state, sha="head", login="ana", kind="User", role="OWNER", at="2027-01-01T11:00:00Z"):
    return {"state": state, "commit_id": sha, "author_association": role, "submitted_at": at,
            "user": {"login": login, "type": kind}}


@pytest.mark.parametrize(
    "reviews, approved",
    [
        ([review("APPROVED")], True),
        ([review("APPROVED"), review("COMMENTED")], True),
        ([], False),
        ([review("APPROVED", sha="old")], False),
        ([review("APPROVED"), review("CHANGES_REQUESTED")], False),
        ([review("APPROVED", kind="Bot")], False),
        ([review("APPROVED", role="NONE")], False),
        ([review("APPROVED", at=MERGED)], True),
        ([review("APPROVED", at="2027-01-01T12:00:01Z")], False),
        ([review("APPROVED"), review("CHANGES_REQUESTED", login="bo")], False),
        ([review("CHANGES_REQUESTED", login="bo"), review("APPROVED", login="bo"), review("APPROVED")], True),
        ([review("APPROVED"), review("CHANGES_REQUESTED", login="bo", role="NONE")], True),
    ],
)
def test_has_approval(reviews, approved):
    assert release_meta.has_approval(reviews, "head", MERGED) is approved


def fake_api(released=False, pulls=True, reviews=(), merge_sha="sha", head_tree="tree"):
    def api(path):
        if "/releases/tags/" in path:
            return {"id": 1} if released else None
        if "/git/ref/" in path:
            return None
        if path.endswith("/pulls"):
            pull = {"number": 7, "base": {"ref": "main"}, "merged_at": MERGED, "merge_commit_sha": merge_sha,
                    "head": {"sha": "head"}}
            return [pull] if pulls else []
        if "/git/commits/" in path:
            return {"tree": {"sha": head_tree if path.endswith("/head") else "tree"}}
        return list(reviews)

    return api


TAG_REF = "refs/tags/v2.0.0"


def decide(api, ref="refs/heads/main", event="push"):
    return release_meta.decide(event, ref, "sha", "o/r", "2.0.0", api)


def test_approved_merge_publishes():
    plan = decide(fake_api(reviews=[review("APPROVED")]))
    assert (plan["build"], plan["publish"], plan["tag"]) == (True, True, "v2.0.0")


@pytest.mark.parametrize("api", [fake_api(released=True), fake_api(pulls=False), fake_api(merge_sha="other")])
def test_main_push_without_new_approved_version_does_nothing(api):
    plan = decide(api)
    assert (plan["build"], plan["publish"]) == (False, False)


def test_unapproved_merge_fails():
    with pytest.raises(SystemExit):
        decide(fake_api())


def test_manual_run_only_builds():
    plan = decide(fake_api(), ref="refs/heads/dev", event="workflow_dispatch")
    assert (plan["build"], plan["publish"]) == (True, False)


def test_annotated_tag_on_same_commit_publishes():
    def api(path):
        if "/git/ref/" in path:
            return {"object": {"type": "tag", "sha": "tagobj"}}
        if "/git/tags/" in path:
            return {"object": {"type": "commit", "sha": "sha"}}
        return fake_api(reviews=[review("APPROVED")])(path)

    assert decide(api)["publish"]


def test_manual_run_on_a_tag_only_builds():
    assert not decide(fake_api(), ref="refs/tags/v9.9.9", event="workflow_dispatch")["publish"]


def test_merge_that_differs_from_the_reviewed_head_fails():
    with pytest.raises(SystemExit, match="sync dev with main"):
        decide(fake_api(reviews=[review("APPROVED")], head_tree="other"))


def test_version_tag_on_an_approved_merge_publishes():
    plan = decide(fake_api(reviews=[review("APPROVED")]), ref=TAG_REF)
    assert (plan["publish"], plan["tag"]) == (True, "v2.0.0")


@pytest.mark.parametrize(
    "api, ref",
    [
        (fake_api(reviews=[review("APPROVED")]), "refs/tags/v9.9.9"),
        (fake_api(), TAG_REF),
        (fake_api(pulls=False), TAG_REF),
        (fake_api(reviews=[review("APPROVED")], merge_sha="other"), TAG_REF),
    ],
)
def test_tag_push_goes_through_the_same_gate(api, ref):
    with pytest.raises(SystemExit):
        decide(api, ref=ref)


def test_tag_push_of_a_released_version_publishes_nothing():
    assert not decide(fake_api(released=True), ref=TAG_REF)["publish"]


def test_notes_are_added_to_the_pr_and_refreshed_until_edited():
    body = release_meta.sync_body("Probar antes de aprobar.", "notas 1")
    assert body.startswith("Probar antes de aprobar.")
    assert release_meta.pr_notes(body) == "notas 1\n"

    refreshed = release_meta.sync_body(body, "notas 2")
    assert release_meta.pr_notes(refreshed) == "notas 2\n"
    assert refreshed.count("Notas de la release") == 1

    edited = refreshed.replace("notas 2", "texto mío").replace("\n", "\r\n")  # the web editor sends CRLF
    assert release_meta.pr_notes(release_meta.sync_body(edited, "notas 3")) == "texto mío\n"


@pytest.mark.parametrize("body", [None, "sin sección", release_meta.sync_body("", release_meta.PLACEHOLDER)])
def test_pr_without_notes_falls_back(body):
    assert release_meta.pr_notes(body) is None


def test_workflow_never_replaces_published_assets():
    workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "--clobber" not in workflow and "gh release upload" not in workflow
    assert "environment: release" in workflow
