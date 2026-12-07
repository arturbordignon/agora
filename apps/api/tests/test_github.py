"""The GitHub pull request reader, against recorded-shape responses (no network)."""

import httpx
import pytest

from agora.bounties.github import GitHubPullRequests, GitHubUnavailable, PullRequestNotFound

PULL = {
    "number": 7,
    "user": {"login": "octocat"},
    "merged_at": "2026-12-01T10:00:00Z",
    "merge_commit_sha": "deadbeef",
    "body": "Adds the adapter.\n\nagora-claim-0123456789",
    "base": {"repo": {"full_name": "arturbordignon/agora"}},
}


def reader(status=200, payload=None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload if payload is not None else PULL)

    return GitHubPullRequests(token="t0k3n", transport=httpx.MockTransport(handler))


def test_parses_a_merged_pull_request():
    seen = []
    pull = reader(seen=seen).fetch("arturbordignon/agora", 7)
    assert pull.author_login == "octocat"
    assert pull.merged_at is not None and pull.merged_at.year == 2026
    assert pull.merge_commit_sha == "deadbeef"
    assert "agora-claim-0123456789" in pull.body
    assert seen[0].url.path == "/repos/arturbordignon/agora/pulls/7"
    assert seen[0].headers["authorization"] == "Bearer t0k3n"


def test_unmerged_pull_request_has_no_merge_commit():
    pull = reader(payload={**PULL, "merged_at": None}).fetch("arturbordignon/agora", 7)
    assert pull.merged_at is None
    assert pull.merge_commit_sha is None


def test_missing_and_rate_limited():
    with pytest.raises(PullRequestNotFound):
        reader(status=404, payload={}).fetch("arturbordignon/agora", 7)
    with pytest.raises(GitHubUnavailable):
        reader(status=403, payload={}).fetch("arturbordignon/agora", 7)
