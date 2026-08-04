from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import re
from typing import Any

from .errors import ForkagerError, InputError
from .models import (
    DEFAULT_MAX_PATCH_BYTES,
    SCHEMA_VERSION,
    compact_repository,
    normalize_branch,
    normalize_compare,
    normalize_repository,
    observed_at,
    split_full_name,
)


class ForkagerService:
    def __init__(self, client: Any, *, workers: int = 8) -> None:
        self.client = client
        self.workers = max(1, workers)

    def scan(
        self,
        input_value: str,
        *,
        network: str = "direct",
        max_repositories: int = 100,
        include_branches: bool = False,
        max_branches: int | None = None,
        compare_defaults: bool = True,
        include_files: bool = False,
        max_patch_bytes: int = DEFAULT_MAX_PATCH_BYTES,
    ) -> dict[str, Any]:
        if network not in {"direct", "network"}:
            raise InputError("network must be direct or network")
        if max_repositories < 1:
            raise InputError("max_repositories must be at least 1")
        if max_branches is not None and max_branches < 1:
            raise InputError("max_branches must be at least 1 when provided")
        self._validate_patch_budget(max_patch_bytes)

        input_owner, input_name = split_full_name(input_value)
        input_payload = self.client.get_repository(input_owner, input_name)
        input_repo = normalize_repository(input_payload, f"{input_owner}/{input_name}")

        anchor_repo = input_repo
        if network == "network" and input_repo.get("source"):
            source_owner, source_name = split_full_name(input_repo["source"])
            if input_repo["full_name"] != input_repo["source"]:
                anchor_repo = normalize_repository(
                    self.client.get_repository(source_owner, source_name),
                    input_repo["source"],
                )

        warnings: list[dict[str, Any]] = []
        discovered: list[dict[str, Any]] = []
        seen = {anchor_repo["full_name"]}
        pending = [anchor_repo]
        truncated = False

        while pending:
            parent = pending.pop(0)
            parent_owner, parent_name = split_full_name(parent["full_name"])
            remaining = max_repositories - len(discovered)
            if remaining <= 0:
                # Direct scans can be complete when the final page ended exactly
                # at the configured cap. Recursive scans still have queued nodes
                # whose descendants have not been inspected.
                truncated = network == "network" and bool(pending)
                break
            try:
                forks = self.client.list_forks(parent_owner, parent_name, max_items=remaining + 1)
            except ForkagerError as error:
                warnings.append(self._warning(error, scope=parent["full_name"]))
                continue
            if len(forks) > remaining:
                truncated = True
                forks = forks[:remaining]
            for fork_payload in forks:
                try:
                    fork = normalize_repository(fork_payload)
                except ForkagerError as error:
                    warnings.append(self._warning(error, scope=parent["full_name"]))
                    continue
                full_name = fork["full_name"]
                if full_name in seen:
                    continue
                seen.add(full_name)
                fork["relation"] = (
                    "direct-fork" if parent["full_name"] == anchor_repo["full_name"] else "network-fork"
                )
                if fork.get("parent") is None:
                    fork["parent"] = parent["full_name"]
                discovered.append(fork)
                if network == "network":
                    pending.append(fork)
                if len(discovered) >= max_repositories:
                    break
            if truncated:
                break

        if truncated:
            warnings.append({
                "code": "network_limit",
                "message": f"Stopped after {max_repositories} discovered repositories",
                "scope": "network",
                "retryable": False,
                "next_action": "Increase --max-repositories or use a selected repository.",
            })

        repositories = [anchor_repo]
        if input_repo["full_name"] != anchor_repo["full_name"]:
            input_repo["relation"] = "input"
            if not any(repo["full_name"] == input_repo["full_name"] for repo in discovered):
                repositories.append(input_repo)
        repositories.extend(discovered)

        branches_truncated = self._populate_default_branches(
            anchor_repo,
            repositories,
            warnings,
            include_branches=include_branches,
            max_branches=max_branches,
        )

        comparisons: list[dict[str, Any]] = []
        if compare_defaults and anchor_repo.get("default_branch"):
            comparison_targets = list(discovered)
            if input_repo["full_name"] != anchor_repo["full_name"] and not any(
                repo["full_name"] == input_repo["full_name"]
                for repo in comparison_targets
            ):
                comparison_targets.append(input_repo)
            comparisons = self._compare_defaults(
                anchor_repo,
                comparison_targets,
                warnings,
                include_files=include_files,
                max_patch_bytes=max_patch_bytes,
            )
        elif compare_defaults:
            warnings.append({
                "code": "missing_default_branch",
                "message": "The anchor repository has no default branch to compare.",
                "scope": anchor_repo["full_name"],
                "retryable": False,
                "next_action": "Supply explicit refs with compare.",
            })

        by_name = {repo["full_name"]: repo for repo in repositories}
        for comparison in comparisons:
            head_name = comparison["head"]["repository"]
            if head_name in by_name and comparison["head"].get("sha"):
                by_name[head_name]["default_sha"] = comparison["head"]["sha"]
            base_sha = comparison["base"].get("sha")
            if anchor_repo["full_name"] == comparison["base"]["repository"] and base_sha:
                anchor_repo["default_sha"] = base_sha

        return {
            "schema_version": SCHEMA_VERSION,
            "kind": "forkager.scan",
            "observed_at": observed_at(),
            "request": {
                "input": input_value,
                "network": network,
                "max_repositories": max_repositories,
                "include_branches": include_branches,
                "max_branches": max_branches,
                "compare_defaults": compare_defaults,
                "include_files": include_files,
                "max_patch_bytes": max_patch_bytes,
            },
            "root": compact_repository(anchor_repo),
            "input_repository": compact_repository(input_repo),
            "repositories": [compact_repository(repo) for repo in repositories],
            "comparisons": comparisons,
            "truncated": {
                "repositories": truncated,
                "branches": branches_truncated,
            },
            "warnings": sorted(
                warnings,
                key=lambda warning: (
                    str(warning.get("scope", "")),
                    str(warning.get("code", "")),
                    str(warning.get("message", "")),
                ),
            ),
            "stats": {
                "repositories": len(repositories),
                "discovered_forks": len(discovered),
                "comparisons": len(comparisons),
                "warnings": len(warnings),
                "partial": bool(warnings),
            },
        }

    def branches(self, input_value: str, *, max_branches: int | None = None) -> dict[str, Any]:
        if max_branches is not None and max_branches < 1:
            raise InputError("max_branches must be at least 1 when provided")
        owner, name = split_full_name(input_value)
        payload = self.client.get_repository(owner, name)
        repo = normalize_repository(payload, f"{owner}/{name}")
        request_limit = max_branches + 1 if max_branches is not None else None
        branch_payloads = self.client.list_branches(owner, name, max_items=request_limit)
        branches_truncated = max_branches is not None and len(branch_payloads) > max_branches
        if branches_truncated:
            branch_payloads = branch_payloads[:max_branches]
        branches = [
            normalize_branch(branch, repo.get("default_branch"))
            for branch in branch_payloads
        ]
        warnings = []
        default = next((branch for branch in branches if branch["is_default"]), None)
        if default and default.get("sha"):
            repo["default_sha"] = default["sha"]
        elif repo.get("default_branch"):
            try:
                default_payload = self.client.get_branch(owner, name, repo["default_branch"])
                repo["default_sha"] = (default_payload.get("commit") or {}).get("sha")
            except ForkagerError as error:
                warnings.append(self._warning(error, scope=repo["full_name"]))
        if branches_truncated:
            warnings.append({
                "code": "branch_list_truncated",
                "message": f"Branch output was limited to {max_branches} branches.",
                "scope": repo["full_name"],
                "retryable": False,
                "next_action": "Increase --max-branches or omit the limit.",
            })
        return {
            "schema_version": SCHEMA_VERSION,
            "kind": "forkager.branches",
            "observed_at": observed_at(),
            "request": {"repository": repo["full_name"], "max_branches": max_branches},
            "repository": compact_repository(repo),
            "branches": branches,
            "warnings": warnings,
            "truncated": {"branches": branches_truncated},
            "stats": {"branches": len(branches), "partial": branches_truncated},
        }

    def compare(
        self,
        base_spec: str,
        head_spec: str,
        *,
        include_files: bool = False,
        max_patch_bytes: int = DEFAULT_MAX_PATCH_BYTES,
    ) -> dict[str, Any]:
        self._validate_patch_budget(max_patch_bytes)
        base_repo, base_ref = parse_ref_spec(base_spec)
        head_repo, head_ref = parse_ref_spec(head_spec)
        base_owner, base_name = split_full_name(base_repo)
        head_owner, _ = split_full_name(head_repo)
        try:
            payload = self.client.compare(
                base_owner,
                base_name,
                base_ref,
                head_owner,
                head_ref,
                include_files=include_files,
            )
        except ForkagerError as error:
            if not self._is_unavailable_comparison_error(error):
                raise
            comparison = self._unavailable_comparison(
                base_repo,
                base_ref,
                head_repo,
                head_ref,
                relation="same-repository" if base_repo == head_repo else "cross-repository",
                error=error,
            )
            return {
                "schema_version": SCHEMA_VERSION,
                "kind": "forkager.compare",
                "observed_at": observed_at(),
                "request": {
                    "base": base_spec,
                    "head": head_spec,
                    "include_files": include_files,
                    "max_patch_bytes": max_patch_bytes,
                },
                "comparison": comparison,
                "warnings": [self._comparison_unavailable_warning(error, scope=f"{base_spec}...{head_spec}")],
            }
        comparison = normalize_compare(
            payload,
            base_repository=base_repo,
            base_ref=base_ref,
            head_repository=head_repo,
            head_ref=head_ref,
            include_files=include_files,
            max_patch_bytes=max_patch_bytes,
        )
        comparison["relation"] = (
            "same-repository" if base_repo == head_repo else "cross-repository"
        )
        warnings = self._comparison_warnings(comparison)
        self._fill_missing_shas(comparison, warnings)
        return {
            "schema_version": SCHEMA_VERSION,
            "kind": "forkager.compare",
            "observed_at": observed_at(),
            "request": {
                "base": base_spec,
                "head": head_spec,
                "include_files": include_files,
                "max_patch_bytes": max_patch_bytes,
            },
            "comparison": comparison,
            "warnings": warnings,
        }

    def inspect(
        self,
        commit_spec: str,
        *,
        path: str | None = None,
        include_patch: bool = False,
        max_patch_bytes: int = DEFAULT_MAX_PATCH_BYTES,
    ) -> dict[str, Any]:
        self._validate_patch_budget(max_patch_bytes)
        repository, sha = parse_commit_spec(commit_spec)
        owner, name = split_full_name(repository)
        payload = self.client.get_commit(owner, name, sha)
        stats = payload.get("stats") or {}
        files = []
        remaining_patch_bytes = max_patch_bytes
        patches_truncated = False
        patches_unavailable = False
        for file in payload.get("files") or []:
            if path:
                normalized_path = path.strip("/")
                candidates = {
                    str(file.get("filename", "")).strip("/"),
                    str(file.get("previous_filename", "")).strip("/"),
                }
                if not any(
                    candidate == normalized_path
                    or candidate.startswith(normalized_path + "/")
                    for candidate in candidates
                    if candidate
                ):
                    continue
            item = {
                "filename": file.get("filename"),
                "previous_filename": file.get("previous_filename"),
                "status": file.get("status"),
                "additions": file.get("additions"),
                "deletions": file.get("deletions"),
                "changes": file.get("changes"),
                "blob_url": file.get("blob_url"),
                "raw_url": file.get("raw_url"),
            }
            if include_patch:
                patch = file.get("patch")
                patch_state = "available" if isinstance(patch, str) else "unavailable"
                if patch_state == "unavailable":
                    patches_unavailable = True
                else:
                    patch_bytes = patch.encode("utf-8")
                    if len(patch_bytes) > remaining_patch_bytes:
                        patch = patch_bytes[:remaining_patch_bytes].decode("utf-8", errors="ignore")
                        item["patch_truncated"] = True
                        patches_truncated = True
                        patch_state = "truncated"
                        remaining_patch_bytes = 0
                    else:
                        remaining_patch_bytes -= len(patch_bytes)
                item["patch_state"] = patch_state
                item["patch"] = patch
            files.append(item)
        warnings = []
        if len(files) >= 300:
            warnings.append({
                "code": "file_list_may_be_truncated",
                "message": "GitHub may cap commit file details at 300 files.",
                "scope": commit_spec,
                "retryable": False,
                "next_action": "Use a narrower path or compare a smaller range.",
            })
        if patches_truncated:
            warnings.append({
                "code": "patch_output_truncated",
                "message": "Patch output was cut at the configured byte budget.",
                "scope": commit_spec,
                "retryable": False,
                "next_action": "Increase --max-patch-bytes or narrow the path.",
            })
        if patches_unavailable:
            warnings.append({
                "code": "patch_unavailable",
                "message": "The provider did not include patch text for one or more files.",
                "scope": commit_spec,
                "retryable": False,
                "next_action": "Inspect the file/blob directly; binary, generated, or large files may omit patches.",
            })
        return {
            "schema_version": SCHEMA_VERSION,
            "kind": "forkager.inspect",
            "observed_at": observed_at(),
            "request": {
                "commit": commit_spec,
                "path": path,
                "include_patch": include_patch,
                "max_patch_bytes": max_patch_bytes,
            },
            "commit": {
                "repository": repository,
                "sha": payload.get("sha", sha),
                "html_url": payload.get("html_url"),
                "message": (payload.get("commit") or {}).get("message"),
                "author": ((payload.get("commit") or {}).get("author") or {}).get("name"),
                "date": ((payload.get("commit") or {}).get("author") or {}).get("date"),
                "stats": stats,
                "files": {
                    "state": "complete" if len(files) < 300 else "truncated",
                    "items": files,
                    "count": len(files),
                },
                "truncated": {
                    "files": len(files) >= 300,
                    "patches": patches_truncated,
                },
                "unavailable": {
                    "patches": patches_unavailable,
                },
            },
            "warnings": warnings,
        }

    @staticmethod
    def _validate_patch_budget(max_patch_bytes: int) -> None:
        if max_patch_bytes < 0:
            raise InputError("max_patch_bytes must be at least 0")

    def _populate_default_branches(
        self,
        anchor: dict[str, Any],
        repositories: list[dict[str, Any]],
        warnings: list[dict[str, Any]],
        *,
        include_branches: bool,
        max_branches: int | None,
    ) -> bool:
        branches_truncated = False
        if not include_branches:
            targets = [anchor]
            if not anchor.get("default_branch"):
                return False
            owner, name = split_full_name(anchor["full_name"])
            try:
                branch = self.client.get_branch(owner, name, anchor["default_branch"])
                anchor["default_sha"] = (branch.get("commit") or {}).get("sha")
            except ForkagerError as error:
                warnings.append(self._warning(error, scope=anchor["full_name"]))
            return False

        targets_by_name = {anchor["full_name"]: anchor}
        targets_by_name.update(
            {repo["full_name"]: repo for repo in repositories}
        )
        targets = list(targets_by_name.values())

        def load(repo: dict[str, Any]) -> tuple[str, list[dict[str, Any]] | None, ForkagerError | None, bool]:
            owner, name = split_full_name(repo["full_name"])
            try:
                request_limit = max_branches + 1 if max_branches is not None else None
                payload = self.client.list_branches(owner, name, max_items=request_limit)
                is_truncated = max_branches is not None and len(payload) > max_branches
                return repo["full_name"], payload[:max_branches] if is_truncated else payload, None, is_truncated
            except ForkagerError as error:
                return repo["full_name"], None, error, False

        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            futures = [executor.submit(load, repo) for repo in targets]
            for future in as_completed(futures):
                full_name, payload, error, is_truncated = future.result()
                repo = next(item for item in targets if item["full_name"] == full_name)
                if error:
                    warnings.append(self._warning(error, scope=full_name))
                    continue
                if is_truncated:
                    branches_truncated = True
                    warnings.append({
                        "code": "branch_list_truncated",
                        "message": f"Branch output was limited to {max_branches} branches.",
                        "scope": full_name,
                        "retryable": False,
                        "next_action": "Increase --max-branches or omit the limit.",
                    })
                repo["branches"] = [
                    normalize_branch(branch, repo.get("default_branch"))
                    for branch in payload or []
                ]
                default = next(
                    (branch for branch in repo["branches"] if branch["is_default"]),
                    None,
                )
                if default and default.get("sha"):
                    repo["default_sha"] = default["sha"]
                elif repo.get("default_branch"):
                    owner, name = split_full_name(repo["full_name"])
                    try:
                        default_payload = self.client.get_branch(owner, name, repo["default_branch"])
                        repo["default_sha"] = (default_payload.get("commit") or {}).get("sha")
                    except ForkagerError as error:
                        warnings.append(self._warning(error, scope=full_name))
        return branches_truncated

    def _compare_defaults(
        self,
        anchor: dict[str, Any],
        repositories: list[dict[str, Any]],
        warnings: list[dict[str, Any]],
        *,
        include_files: bool,
        max_patch_bytes: int,
    ) -> list[dict[str, Any]]:
        base_owner, base_name = split_full_name(anchor["full_name"])
        base_ref = anchor["default_branch"]

        def compare_one(repo: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None, ForkagerError | None]:
            head_ref = repo.get("default_branch")
            if not head_ref:
                return None, repo["full_name"], ForkagerError(
                    "missing_default_branch",
                    "Fork has no default branch.",
                    details={"repository": repo["full_name"]},
                )
            head_owner, _ = split_full_name(repo["full_name"])
            try:
                payload = self.client.compare(
                    base_owner,
                    base_name,
                    base_ref,
                    head_owner,
                    head_ref,
                    include_files=include_files,
                )
                comparison = normalize_compare(
                    payload,
                    base_repository=anchor["full_name"],
                    base_ref=base_ref,
                    head_repository=repo["full_name"],
                    head_ref=head_ref,
                    include_files=include_files,
                    max_patch_bytes=max_patch_bytes,
                )
                comparison["relation"] = "cross-fork-default"
                for warning in self._comparison_warnings(comparison):
                    warning["scope"] = repo["full_name"]
                    warnings.append(warning)
                self._fill_missing_shas(comparison, warnings, scope=repo["full_name"])
                return comparison, repo["full_name"], None
            except ForkagerError as error:
                if self._is_unavailable_comparison_error(error):
                    comparison = self._unavailable_comparison(
                        anchor["full_name"],
                        base_ref,
                        repo["full_name"],
                        head_ref,
                        relation="cross-fork-default",
                        error=error,
                    )
                    warnings.append(self._comparison_unavailable_warning(error, scope=repo["full_name"]))
                    return comparison, repo["full_name"], None
                return None, repo["full_name"], error

        results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            futures = [executor.submit(compare_one, repo) for repo in repositories]
            for future in as_completed(futures):
                comparison, scope, error = future.result()
                if error:
                    warnings.append(self._warning(error, scope=scope))
                elif comparison:
                    results.append(comparison)
        results.sort(key=lambda item: item["head"]["repository"])
        return results

    def _fill_missing_shas(
        self,
        comparison: dict[str, Any],
        warnings: list[dict[str, Any]],
        *,
        scope: str = "comparison",
    ) -> None:
        for side in ("base", "head"):
            ref_info = comparison.get(side) or {}
            if ref_info.get("sha"):
                continue
            repository = ref_info.get("repository")
            ref = ref_info.get("ref")
            if not repository or not ref:
                continue
            if re.fullmatch(r"[0-9a-fA-F]{7,64}", str(ref)):
                ref_info["sha"] = ref
                continue
            owner, name = split_full_name(repository)
            try:
                branch = self.client.get_branch(owner, name, ref)
                ref_info["sha"] = (branch.get("commit") or {}).get("sha")
            except ForkagerError as error:
                warnings.append({
                    "code": "ref_sha_unresolved",
                    "message": error.message,
                    "scope": scope,
                    "retryable": error.retryable,
                    "provider_status": error.status,
                    "next_action": "Inspect the ref directly or retry with an exact SHA.",
                })

    @staticmethod
    def _warning(error: ForkagerError, *, scope: str) -> dict[str, Any]:
        return {
            "code": error.code,
            "message": error.message,
            "scope": scope,
            "retryable": error.retryable,
            "provider_status": error.status,
            "next_action": (
                "Retry the request or narrow the scan."
                if error.retryable
                else "Inspect the affected repository or supply an explicit ref."
            ),
        }

    @staticmethod
    def _is_unavailable_comparison_error(error: ForkagerError) -> bool:
        return error.status in {404, 409}

    @staticmethod
    def _comparison_unavailable_warning(error: ForkagerError, *, scope: str) -> dict[str, Any]:
        warning = {
            "code": "comparison_unavailable",
            "message": error.message,
            "scope": scope,
            "retryable": error.retryable,
            "next_action": "Verify that both refs exist and belong to the same GitHub fork network; inspect each ref directly when needed.",
        }
        if error.status is not None:
            warning["provider_status"] = error.status
        return warning

    @staticmethod
    def _unavailable_comparison(
        base_repository: str,
        base_ref: str,
        head_repository: str,
        head_ref: str,
        *,
        relation: str,
        error: ForkagerError,
    ) -> dict[str, Any]:
        def sha_hint(ref: str) -> str | None:
            return ref if re.fullmatch(r"[0-9a-fA-F]{7,64}", ref) else None

        return {
            "relation": relation,
            "base": {
                "repository": base_repository,
                "ref": base_ref,
                "sha": sha_hint(base_ref),
            },
            "head": {
                "repository": head_repository,
                "ref": head_ref,
                "sha": sha_hint(head_ref),
            },
            "merge_base_sha": None,
            "status": "unavailable",
            "unavailable_reason": error.code,
            "ahead_by": None,
            "behind_by": None,
            "total_commits": None,
            "commits": [],
            "files": {"state": "deferred"},
            "urls": {
                "compare": f"https://github.com/{base_repository}/compare/{base_ref}...{head_repository}:{head_ref}",
            },
            "truncated": {
                "commits": False,
                "files": False,
                "patches": False,
            },
            "unavailable": {
                "comparison": True,
                "patches": False,
            },
        }

    @staticmethod
    def _comparison_warnings(comparison: dict[str, Any]) -> list[dict[str, Any]]:
        warnings: list[dict[str, Any]] = []
        if comparison.get("status") == "unavailable":
            warnings.append({
                "code": "comparison_unavailable",
                "message": "GitHub did not provide a comparable commit graph.",
                "scope": "comparison",
                "retryable": False,
                "next_action": "Verify that both refs exist and belong to the same fork network.",
            })
        if comparison.get("truncated", {}).get("commits"):
            warnings.append({
                "code": "commit_list_truncated",
                "message": "The visible commit list is smaller than the reported total.",
                "scope": "comparison",
                "retryable": False,
                "next_action": "Use a narrower ref range or inspect selected commits.",
            })
        if comparison.get("truncated", {}).get("files"):
            warnings.append({
                "code": "file_list_truncated",
                "message": "GitHub may cap changed-file details at 300 files.",
                "scope": "comparison",
                "retryable": False,
                "next_action": "Narrow by path or inspect smaller ranges.",
            })
        if comparison.get("truncated", {}).get("patches"):
            warnings.append({
                "code": "patch_output_truncated",
                "message": "Patch output was cut at the configured byte budget.",
                "scope": "comparison",
                "retryable": False,
                "next_action": "Increase --max-patch-bytes or narrow the selected work.",
            })
        if comparison.get("unavailable", {}).get("patches"):
            warnings.append({
                "code": "patch_unavailable",
                "message": "The provider did not include patch text for one or more files.",
                "scope": "comparison",
                "retryable": False,
                "next_action": "Inspect the file/blob directly; binary, generated, or large files may omit patches.",
            })
        return warnings


def parse_ref_spec(value: str) -> tuple[str, str]:
    if ":" not in value:
        raise InputError(f"Expected repository ref as owner/name:ref, received {value!r}")
    repository, ref = value.split(":", 1)
    if not repository or not ref:
        raise InputError(f"Expected repository ref as owner/name:ref, received {value!r}")
    split_full_name(repository)
    return repository, ref


def parse_commit_spec(value: str) -> tuple[str, str]:
    if "@" not in value:
        raise InputError(f"Expected commit as owner/name@sha, received {value!r}")
    repository, sha = value.rsplit("@", 1)
    if not repository or not sha:
        raise InputError(f"Expected commit as owner/name@sha, received {value!r}")
    split_full_name(repository)
    return repository, sha
