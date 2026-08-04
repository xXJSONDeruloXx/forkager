from __future__ import annotations

import unittest

from forkager.errors import GitHubAPIError, InputError
from forkager.service import ForkagerService, parse_commit_spec, parse_ref_spec


class FakeClient:
    def __init__(self) -> None:
        self.repositories = {
            "upstream/project": {
                "id": 1,
                "full_name": "upstream/project",
                "owner": {"login": "upstream"},
                "name": "project",
                "default_branch": "main",
                "html_url": "https://github.com/upstream/project",
                "fork": False,
            },
            "alice/project": {
                "id": 2,
                "full_name": "alice/project",
                "owner": {"login": "alice"},
                "name": "project",
                "default_branch": "main",
                "parent": {"full_name": "upstream/project"},
                "source": {"full_name": "upstream/project"},
                "fork": True,
                "stargazers_count": 4,
            },
            "bob/project": {
                "id": 3,
                "full_name": "bob/project",
                "owner": {"login": "bob"},
                "name": "project",
                "default_branch": "trunk",
                "parent": {"full_name": "alice/project"},
                "source": {"full_name": "upstream/project"},
                "fork": True,
                "stargazers_count": 9,
            },
        }
        self.forks = {
            "upstream/project": [self.repositories["alice/project"]],
            "alice/project": [self.repositories["bob/project"], self.repositories["alice/project"]],
            "bob/project": [],
        }
        self.branches = {
            "upstream/project": [
                {"name": "main", "commit": {"sha": "base-main"}, "protected": True},
                {"name": "release", "commit": {"sha": "base-release"}, "protected": False},
            ],
            "alice/project": [
                {"name": "main", "commit": {"sha": "alice-main"}, "protected": False},
                {"name": "feature/auth", "commit": {"sha": "alice-auth"}, "protected": False},
            ],
            "bob/project": [
                {"name": "trunk", "commit": {"sha": "bob-trunk"}, "protected": False},
            ],
        }

    def get_repository(self, owner: str, name: str):
        return self.repositories[f"{owner}/{name}"]

    def list_forks(self, owner: str, name: str, *, max_items=None):
        values = list(self.forks[f"{owner}/{name}"])
        return values[:max_items] if max_items else values

    def list_branches(self, owner: str, name: str, *, max_items=None):
        values = list(self.branches[f"{owner}/{name}"])
        return values[:max_items] if max_items else values

    def get_branch(self, owner: str, name: str, branch: str):
        for candidate in self.branches[f"{owner}/{name}"]:
            if candidate["name"] == branch:
                return candidate
        raise GitHubAPIError("missing_branch", f"Missing branch {branch}")

    def compare(self, base_owner, base_name, base_ref, head_owner, head_ref, *, include_files=False):
        head_sha = {
            "alice/main": "alice-main",
            "bob/trunk": "bob-trunk",
        }[f"{head_owner}/{head_ref}"]
        result = {
            "status": "diverged" if head_owner == "bob" else "ahead",
            "ahead_by": 3 if head_owner == "bob" else 1,
            "behind_by": 2 if head_owner == "bob" else 0,
            "total_commits": 3 if head_owner == "bob" else 1,
            "base_commit": {"sha": "base-main"},
            "head_commit": {"sha": head_sha},
            "merge_base_commit": {"sha": "merge-base"},
            "html_url": "https://github.com/upstream/project/compare/main...fork",
            "commits": [
                {
                    "sha": "fix-1",
                    "html_url": "https://github.com/fork/commit/fix-1",
                    "commit": {
                        "message": "Fix auth",
                        "author": {"name": "Alice", "date": "2026-01-01T00:00:00Z"},
                    },
                }
            ],
            "files": [
                {
                    "filename": "src/auth.py",
                    "status": "modified",
                    "additions": 2,
                    "deletions": 1,
                    "changes": 3,
                    "patch": "@@ -1 +1 @@",
                }
            ] if include_files else [],
        }
        if head_owner == "bob":
            result["head_commit"] = {}
        return result

    def get_commit(self, owner, name, sha):
        return {
            "sha": sha,
            "html_url": f"https://github.com/{owner}/{name}/commit/{sha}",
            "commit": {
                "message": "Fix auth\n\nDetails",
                "author": {"name": "Alice", "date": "2026-01-01T00:00:00Z"},
            },
            "stats": {"additions": 2, "deletions": 1, "total": 3},
            "files": [
                {
                    "filename": "src/auth.py",
                    "status": "modified",
                    "additions": 2,
                    "deletions": 1,
                    "changes": 3,
                    "patch": "@@ -1 +1 @@",
                },
                {
                    "filename": "README.md",
                    "status": "modified",
                    "additions": 1,
                    "deletions": 0,
                    "changes": 1,
                    "patch": "@@ -1 +1 @@",
                },
            ],
        }


class MissingPatchClient(FakeClient):
    def compare(self, *args, **kwargs):
        result = super().compare(*args, **kwargs)
        if kwargs.get("include_files") and result["files"]:
            result["files"][0]["patch"] = None
        return result


class UnavailableComparisonClient(FakeClient):
    def compare(self, *args, **kwargs):
        raise GitHubAPIError("github_api_error", "Not Found", status=404)


class DefaultLastClient(FakeClient):
    def list_branches(self, owner: str, name: str, *, max_items=None):
        values = list(self.branches[f"{owner}/{name}"])
        if f"{owner}/{name}" == "upstream/project":
            values = values[1:] + values[:1]
        return values[:max_items] if max_items else values


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = ForkagerService(FakeClient(), workers=2)

    def test_direct_scan_compares_default_branches_and_keeps_sha_provenance(self):
        result = self.service.scan("upstream/project", network="direct")
        self.assertEqual(result["kind"], "forkager.scan")
        self.assertEqual(result["stats"]["discovered_forks"], 1)
        self.assertEqual(result["root"]["full_name"], "upstream/project")
        self.assertEqual(result["root"]["default_sha"], "base-main")
        self.assertEqual(result["comparisons"][0]["head"]["repository"], "alice/project")
        self.assertEqual(result["comparisons"][0]["head"]["sha"], "alice-main")
        self.assertEqual(result["comparisons"][0]["ahead_by"], 1)
        self.assertEqual(result["comparisons"][0]["behind_by"], 0)
        self.assertEqual(result["comparisons"][0]["files"]["state"], "deferred")

    def test_direct_scan_exact_repository_cap_is_not_marked_partial(self):
        result = self.service.scan(
            "upstream/project",
            max_repositories=1,
            compare_defaults=False,
        )
        self.assertEqual(result["stats"]["discovered_forks"], 1)
        self.assertFalse(result["truncated"]["repositories"])
        self.assertFalse(any(warning["code"] == "network_limit" for warning in result["warnings"]))

    def test_unavailable_comparison_does_not_erase_root_sha(self):
        service = ForkagerService(UnavailableComparisonClient(), workers=2)
        result = service.scan("upstream/project")
        self.assertEqual(result["root"]["default_sha"], "base-main")
        self.assertEqual(result["comparisons"][0]["status"], "unavailable")

    def test_network_scan_deduplicates_fork_cycles_and_preserves_parent(self):
        result = self.service.scan(
            "alice/project",
            network="network",
            max_repositories=5,
            compare_defaults=False,
        )
        names = [repo["full_name"] for repo in result["repositories"]]
        self.assertEqual(names.count("alice/project"), 1)
        self.assertIn("upstream/project", names)
        self.assertIn("bob/project", names)
        bob = next(repo for repo in result["repositories"] if repo["full_name"] == "bob/project")
        self.assertEqual(bob["parent"], "alice/project")

    def test_scan_can_include_branch_inventory(self):
        result = self.service.scan(
            "upstream/project",
            include_branches=True,
            compare_defaults=False,
        )
        root = result["root"]
        self.assertEqual(root["default_sha"], "base-main")
        self.assertEqual([branch["name"] for branch in root["branches"]], ["main", "release"])
        fork = result["repositories"][1]
        self.assertEqual([branch["name"] for branch in fork["branches"]], ["main", "feature/auth"])

    def test_scan_branch_limit_is_explicitly_truncated(self):
        result = self.service.scan(
            "upstream/project",
            include_branches=True,
            max_branches=1,
            compare_defaults=False,
        )
        self.assertTrue(result["truncated"]["branches"])
        self.assertTrue(any(warning["code"] == "branch_list_truncated" for warning in result["warnings"]))

    def test_branch_limit_is_explicitly_truncated(self):
        result = self.service.branches("upstream/project", max_branches=1)
        self.assertEqual(len(result["branches"]), 1)
        self.assertTrue(result["truncated"]["branches"])
        self.assertTrue(result["stats"]["partial"])
        self.assertEqual(result["warnings"][0]["code"], "branch_list_truncated")

    def test_branch_cap_falls_back_for_default_sha_when_default_is_not_in_prefix(self):
        service = ForkagerService(DefaultLastClient(), workers=2)
        result = service.branches("upstream/project", max_branches=1)
        self.assertEqual(result["repository"]["default_sha"], "base-main")
        scan = service.scan(
            "upstream/project",
            include_branches=True,
            max_branches=1,
            compare_defaults=False,
        )
        self.assertEqual(scan["root"]["default_sha"], "base-main")

    def test_compare_includes_files_only_when_requested(self):
        deferred = self.service.compare(
            "upstream/project:main",
            "alice/project:main",
        )
        self.assertEqual(deferred["comparison"]["files"]["state"], "deferred")
        detailed = self.service.compare(
            "upstream/project:main",
            "alice/project:main",
            include_files=True,
        )
        self.assertEqual(detailed["comparison"]["files"]["state"], "complete")
        self.assertEqual(detailed["comparison"]["files"]["items"][0]["filename"], "src/auth.py")

    def test_compare_marks_patches_truncated_at_the_configured_budget(self):
        result = self.service.compare(
            "upstream/project:main",
            "alice/project:main",
            include_files=True,
            max_patch_bytes=5,
        )
        file_result = result["comparison"]["files"]["items"][0]
        self.assertTrue(result["comparison"]["truncated"]["patches"])
        self.assertTrue(file_result["patch_truncated"])
        self.assertLessEqual(len(file_result["patch"].encode("utf-8")), 5)
        self.assertEqual(result["warnings"][0]["code"], "patch_output_truncated")

    def test_compare_labels_provider_omitted_patches(self):
        service = ForkagerService(MissingPatchClient(), workers=2)
        result = service.compare(
            "upstream/project:main",
            "alice/project:main",
            include_files=True,
        )
        file_result = result["comparison"]["files"]["items"][0]
        self.assertEqual(file_result["patch_state"], "unavailable")
        self.assertTrue(result["comparison"]["unavailable"]["patches"])
        self.assertEqual(result["warnings"][0]["code"], "patch_unavailable")

    def test_compare_labels_provider_unavailable_comparisons(self):
        service = ForkagerService(UnavailableComparisonClient(), workers=2)
        result = service.compare(
            "upstream/project:main",
            "alice/project:main",
        )
        self.assertEqual(result["comparison"]["status"], "unavailable")
        self.assertTrue(result["comparison"]["unavailable"]["comparison"])
        self.assertEqual(result["warnings"][0]["code"], "comparison_unavailable")

    def test_compare_fills_a_missing_head_sha_from_branch_metadata(self):
        result = self.service.compare(
            "upstream/project:main",
            "bob/project:trunk",
        )
        self.assertEqual(result["comparison"]["head"]["sha"], "bob-trunk")
        self.assertFalse(any(warning["code"] == "ref_sha_unresolved" for warning in result["warnings"]))

    def test_inspect_filters_path_and_can_include_patch(self):
        result = self.service.inspect(
            "alice/project@fix-1",
            path="src",
            include_patch=True,
        )
        self.assertEqual(result["commit"]["files"]["count"], 1)
        self.assertEqual(result["commit"]["files"]["items"][0]["filename"], "src/auth.py")
        self.assertIn("patch", result["commit"]["files"]["items"][0])

    def test_inspect_marks_patches_truncated_at_the_configured_budget(self):
        result = self.service.inspect(
            "alice/project@fix-1",
            include_patch=True,
            max_patch_bytes=5,
        )
        self.assertTrue(result["commit"]["truncated"]["patches"])
        self.assertTrue(result["commit"]["files"]["items"][0]["patch_truncated"])
        self.assertEqual(result["warnings"][0]["code"], "patch_output_truncated")

    def test_negative_patch_budget_is_rejected(self):
        with self.assertRaises(InputError):
            self.service.compare(
                "upstream/project:main",
                "alice/project:main",
                max_patch_bytes=-1,
            )

    def test_ref_parsers_are_explicit(self):
        self.assertEqual(parse_ref_spec("owner/repo:feature/auth"), ("owner/repo", "feature/auth"))
        self.assertEqual(parse_commit_spec("owner/repo@abc123"), ("owner/repo", "abc123"))
        with self.assertRaises(Exception):
            parse_ref_spec("owner/repo")
        with self.assertRaises(Exception):
            parse_commit_spec("owner/repo")


if __name__ == "__main__":
    unittest.main()
