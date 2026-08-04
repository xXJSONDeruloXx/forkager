from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .errors import InputError


SCHEMA_VERSION = "0.1"
DEFAULT_MAX_PATCH_BYTES = 50_000


def observed_at() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def full_name_from_payload(payload: dict[str, Any]) -> str:
    full_name = payload.get("full_name")
    if isinstance(full_name, str) and "/" in full_name:
        return full_name
    owner = payload.get("owner") or {}
    owner_name = owner.get("login") or owner.get("name")
    name = payload.get("name")
    if isinstance(owner_name, str) and isinstance(name, str) and owner_name and name:
        return f"{owner_name}/{name}"
    raise InputError("GitHub response did not contain a repository owner and name")


def split_full_name(value: str) -> tuple[str, str]:
    cleaned = value.strip().strip("/")
    if cleaned.startswith("https://github.com/"):
        cleaned = cleaned.removeprefix("https://github.com/").split("/", 2)[0:2]
        cleaned = "/".join(cleaned)
    elif cleaned.startswith("http://github.com/"):
        cleaned = cleaned.removeprefix("http://github.com/").split("/", 2)[0:2]
        cleaned = "/".join(cleaned)
    elif cleaned.startswith("git@github.com:"):
        cleaned = cleaned.removeprefix("git@github.com:")
    cleaned = cleaned.removesuffix(".git").strip("/")
    parts = cleaned.split("/")
    if len(parts) != 2 or not all(parts):
        raise InputError(f"Expected a GitHub repository as owner/name, received {value!r}")
    return parts[0], parts[1]


def nested_full_name(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    full_name = value.get("full_name")
    if isinstance(full_name, str) and "/" in full_name:
        return full_name
    owner = value.get("owner") or {}
    login = owner.get("login")
    name = value.get("name")
    if isinstance(login, str) and isinstance(name, str) and login and name:
        return f"{login}/{name}"
    return None


def normalize_repository(payload: dict[str, Any], fallback: str | None = None) -> dict[str, Any]:
    full_name = payload.get("full_name") or fallback or full_name_from_payload(payload)
    owner, name = split_full_name(str(full_name))
    owner_payload = payload.get("owner") or {}
    parent = nested_full_name(payload.get("parent"))
    source = nested_full_name(payload.get("source"))
    return {
        "id": payload.get("id") or f"{owner}/{name}",
        "full_name": f"{owner}/{name}",
        "owner": owner,
        "name": name,
        "html_url": payload.get("html_url") or f"https://github.com/{owner}/{name}",
        "api_url": payload.get("url") or f"https://api.github.com/repos/{owner}/{name}",
        "default_branch": payload.get("default_branch"),
        "fork": bool(payload.get("fork", False)),
        "parent": parent,
        "source": source,
        "relation": None,
        "activity": {
            "pushed_at": payload.get("pushed_at"),
            "created_at": payload.get("created_at"),
            "updated_at": payload.get("updated_at"),
            "stars": payload.get("stargazers_count"),
            "forks": payload.get("forks_count"),
            "open_issues": payload.get("open_issues_count"),
            "size": payload.get("size"),
            "archived": payload.get("archived"),
            "disabled": payload.get("disabled"),
        },
        "owner_type": owner_payload.get("type"),
    }


def compact_repository(repo: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in repo.items() if value is not None}


def normalize_branch(payload: dict[str, Any], default_branch: str | None = None) -> dict[str, Any]:
    commit = payload.get("commit") or {}
    name = payload.get("name")
    return {
        "name": name,
        "sha": commit.get("sha"),
        "commit_url": commit.get("url"),
        "protected": payload.get("protected"),
        "is_default": name == default_branch if default_branch else False,
    }


def normalize_compare(
    payload: dict[str, Any],
    *,
    base_repository: str,
    base_ref: str,
    head_repository: str,
    head_ref: str,
    include_files: bool,
    max_patch_bytes: int = DEFAULT_MAX_PATCH_BYTES,
) -> dict[str, Any]:
    base_commit = payload.get("base_commit") or {}
    head_commit = payload.get("head_commit") or {}
    merge_base = payload.get("merge_base_commit") or {}
    commits = []
    for commit in payload.get("commits") or []:
        commit_info = commit.get("commit") or {}
        author = commit_info.get("author") or {}
        commits.append({
            "sha": commit.get("sha"),
            "html_url": commit.get("html_url"),
            "message": commit_info.get("message"),
            "author": author.get("name"),
            "date": author.get("date"),
        })

    result: dict[str, Any] = {
        "relation": "comparison",
        "base": {
            "repository": base_repository,
            "ref": base_ref,
            "sha": base_commit.get("sha"),
        },
        "head": {
            "repository": head_repository,
            "ref": head_ref,
            "sha": head_commit.get("sha"),
        },
        "merge_base_sha": merge_base.get("sha"),
        "status": payload.get("status") or "unavailable",
        "ahead_by": payload.get("ahead_by"),
        "behind_by": payload.get("behind_by"),
        "total_commits": payload.get("total_commits"),
        "commits": commits,
        "files": {"state": "deferred"},
        "urls": {
            "compare": payload.get(
                "html_url",
                f"https://github.com/{base_repository}/compare/{base_ref}...{head_repository}:{head_ref}",
            ),
        },
        "truncated": {
            "commits": bool(payload.get("commits") and payload.get("total_commits") is not None
                             and len(payload.get("commits") or []) < payload.get("total_commits")),
            "files": False,
            "patches": False,
        },
        "unavailable": {
            "patches": False,
        },
    }
    if include_files:
        files = []
        remaining_patch_bytes = max(0, max_patch_bytes)
        patches_unavailable = False
        for file in payload.get("files") or []:
            patch = file.get("patch")
            patch_truncated = False
            patch_state = "available" if isinstance(patch, str) else "unavailable"
            if patch_state == "unavailable":
                patches_unavailable = True
            else:
                patch_bytes = patch.encode("utf-8")
                if len(patch_bytes) > remaining_patch_bytes:
                    patch = patch_bytes[:remaining_patch_bytes].decode("utf-8", errors="ignore")
                    patch_truncated = True
                    patch_state = "truncated"
                    remaining_patch_bytes = 0
                else:
                    remaining_patch_bytes -= len(patch_bytes)
            files.append({
                "filename": file.get("filename"),
                "previous_filename": file.get("previous_filename"),
                "status": file.get("status"),
                "additions": file.get("additions"),
                "deletions": file.get("deletions"),
                "changes": file.get("changes"),
                "patch": patch,
                "patch_state": patch_state,
                **({"patch_truncated": True} if patch_truncated else {}),
                "blob_url": file.get("blob_url"),
                "raw_url": file.get("raw_url"),
            })
        result["files"] = {
            "state": "complete" if len(files) < 300 else "truncated",
            "items": files,
            "count": len(files),
        }
        result["truncated"]["files"] = len(files) >= 300
        result["truncated"]["patches"] = any(file.get("patch_truncated") for file in files)
        result["unavailable"]["patches"] = patches_unavailable
    return result
