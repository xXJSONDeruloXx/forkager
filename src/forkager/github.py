from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .errors import GitHubAPIError


class GitHubClient:
    def __init__(
        self,
        *,
        api_url: str = "https://api.github.com",
        token: str | None = None,
        timeout: float = 30.0,
        user_agent: str = "forkager/0.1",
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.user_agent = user_agent

    def request(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        query = urllib.parse.urlencode(
            {key: value for key, value in (params or {}).items() if value is not None}
        )
        url = f"{self.api_url}{path}"
        if query:
            url = f"{url}?{query}"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": self.user_agent,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                parsed = {}
            message = parsed.get("message") or f"GitHub API returned HTTP {error.code}"
            retryable = error.code == 429 or error.code >= 500
            if error.code == 403 and "rate limit" in message.lower():
                retryable = True
            raise GitHubAPIError(
                "github_api_error",
                message,
                status=error.code,
                retryable=retryable,
                details={
                    "path": path,
                    "documentation_url": parsed.get("documentation_url"),
                },
            ) from error
        except urllib.error.URLError as error:
            raise GitHubAPIError(
                "github_network_error",
                f"Could not reach GitHub: {error.reason}",
                retryable=True,
                details={"path": path},
            ) from error
        except TimeoutError as error:
            raise GitHubAPIError(
                "github_timeout",
                f"GitHub request timed out after {self.timeout:g}s",
                retryable=True,
                details={"path": path},
            ) from error

    def get_repository(self, owner: str, name: str) -> dict[str, Any]:
        return self.request(f"/repos/{quote(owner)}/{quote(name)}")

    def list_forks(self, owner: str, name: str, *, max_items: int | None = None) -> list[dict[str, Any]]:
        return self._list_pages(
            f"/repos/{quote(owner)}/{quote(name)}/forks",
            max_items=max_items,
            params={"sort": "newest"},
        )

    def list_branches(self, owner: str, name: str, *, max_items: int | None = None) -> list[dict[str, Any]]:
        return self._list_pages(
            f"/repos/{quote(owner)}/{quote(name)}/branches",
            max_items=max_items,
        )

    def get_branch(self, owner: str, name: str, branch: str) -> dict[str, Any]:
        return self.request(
            f"/repos/{quote(owner)}/{quote(name)}/branches/{quote(branch)}"
        )

    def compare(
        self,
        base_owner: str,
        base_name: str,
        base_ref: str,
        head_owner: str,
        head_ref: str,
        *,
        include_files: bool = False,
    ) -> dict[str, Any]:
        path = (
            f"/repos/{quote(base_owner)}/{quote(base_name)}/compare/"
            f"{quote(base_ref)}...{quote(f'{head_owner}:{head_ref}')}"
        )
        # The compare endpoint returns files on its normal JSON representation.
        # The service drops them unless the caller explicitly requests them.
        return self.request(path, params={"per_page": 100})

    def get_commit(self, owner: str, name: str, sha: str) -> dict[str, Any]:
        return self.request(
            f"/repos/{quote(owner)}/{quote(name)}/commits/{quote(sha)}"
        )

    def _list_pages(
        self,
        path: str,
        *,
        max_items: int | None,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        page = 1
        per_page = 100
        items: list[dict[str, Any]] = []
        while True:
            page_params = dict(params or {})
            page_params.update({"page": page, "per_page": per_page})
            batch = self.request(path, params=page_params)
            if not isinstance(batch, list):
                raise GitHubAPIError(
                    "github_shape_error",
                    f"Expected a list from {path}",
                    details={"path": path},
                )
            items.extend(item for item in batch if isinstance(item, dict))
            if max_items is not None and len(items) >= max_items:
                return items[:max_items]
            if len(batch) < per_page:
                return items
            page += 1


def quote(value: str) -> str:
    return urllib.parse.quote(value, safe="")
