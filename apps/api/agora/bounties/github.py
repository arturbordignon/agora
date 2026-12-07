"""Reading pull requests from GitHub to verify bounty claims.

Verification needs no OAuth app: AGORA gives each claim a code, the
contributor puts it in the pull request description (which only the PR
author and repository maintainers can edit), and AGORA reads the pull request
from GitHub's public API. An optional ``github_token`` secret raises the API
rate limit; it needs no scopes for public repositories.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import httpx

API = "https://api.github.com"


@dataclass(frozen=True)
class PullRequest:
    repository: str  # owner/name of the base repository
    number: int
    author_login: str
    merged_at: datetime | None
    merge_commit_sha: str | None
    body: str


class PullRequestNotFound(Exception):
    pass


class GitHubUnavailable(Exception):
    pass


class PullRequestSource(Protocol):
    def fetch(self, repository: str, number: int) -> PullRequest: ...


class GitHubPullRequests:
    def __init__(
        self,
        token: str | None = None,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agora-bounty-verifier",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = httpx.Client(
            base_url=API, headers=headers, timeout=timeout, transport=transport
        )

    def fetch(self, repository: str, number: int) -> PullRequest:
        try:
            response = self._client.get(f"/repos/{repository}/pulls/{number}")
        except httpx.HTTPError as exc:
            raise GitHubUnavailable(f"could not reach GitHub: {exc}") from exc
        if response.status_code == 404:
            raise PullRequestNotFound(f"{repository}#{number} does not exist or is private")
        if response.status_code in (403, 429):
            raise GitHubUnavailable("GitHub rate limit reached; try again later")
        if response.is_error:
            raise GitHubUnavailable(f"GitHub answered {response.status_code}")
        data = response.json()
        merged_at = data.get("merged_at")
        return PullRequest(
            repository=data["base"]["repo"]["full_name"],
            number=int(data["number"]),
            author_login=data["user"]["login"],
            merged_at=datetime.fromisoformat(merged_at.replace("Z", "+00:00"))
            if merged_at
            else None,
            merge_commit_sha=data.get("merge_commit_sha") if merged_at else None,
            body=data.get("body") or "",
        )
