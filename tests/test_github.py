from __future__ import annotations

import unittest

from forkager.github import GitHubClient


class CapturingClient(GitHubClient):
    def __init__(self):
        super().__init__(token="secret")
        self.calls = []

    def request(self, path, *, params=None):
        self.calls.append((path, params))
        return {
            "status": "ahead",
            "ahead_by": 1,
            "behind_by": 0,
            "base_commit": {"sha": "base"},
            "head_commit": {"sha": "head"},
            "merge_base_commit": {"sha": "merge"},
            "commits": [],
            "files": [],
        }


class PagingClient(GitHubClient):
    def __init__(self):
        super().__init__()
        self.calls = []

    def request(self, path, *, params=None):
        self.calls.append((path, params))
        if params["page"] == 1:
            return [{"id": index} for index in range(100)]
        return [{"id": 100}]


class GitHubClientTests(unittest.TestCase):
    def test_compare_encodes_branch_and_cross_fork_head(self):
        client = CapturingClient()
        client.compare(
            "upstream",
            "project",
            "release/v1",
            "alice",
            "feature/auth",
        )
        path, params = client.calls[0]
        self.assertIn("release%2Fv1", path)
        self.assertIn("alice%3Afeature%2Fauth", path)
        self.assertEqual(params, {"per_page": 100})

    def test_get_repository_uses_encoded_segments(self):
        client = CapturingClient()
        client.get_repository("owner", "repo")
        self.assertEqual(client.calls[0][0], "/repos/owner/repo")

    def test_list_pages_fetches_until_a_short_page_and_honors_limit(self):
        client = PagingClient()
        forks = client.list_forks("owner", "repo", max_items=101)
        self.assertEqual(len(forks), 101)
        self.assertEqual([params["page"] for _, params in client.calls], [1, 2])

        limited = client.list_forks("owner", "repo", max_items=3)
        self.assertEqual([item["id"] for item in limited], [0, 1, 2])


if __name__ == "__main__":
    unittest.main()
