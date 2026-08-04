from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any

from .errors import ForkagerError, InputError
from .github import GitHubClient
from .models import DEFAULT_MAX_PATCH_BYTES
from .service import ForkagerService


class ForkagerArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = ForkagerArgumentParser(
        prog="forkager",
        description="Explore GitHub fork networks and unmerged prior art without cloning every fork.",
    )
    parser.add_argument("--version", action="version", version="forkager 0.1.0")
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        parser_class=ForkagerArgumentParser,
    )

    scan = subparsers.add_parser("scan", help="Discover forks and compare default branches")
    add_connection_options(scan)
    scan.add_argument("repository", help="owner/name or a GitHub repository URL")
    scan.add_argument("--network", choices=("direct", "network"), default="direct")
    scan.add_argument("--max-repositories", type=int, default=100)
    scan.add_argument("--workers", type=int, default=8)
    scan.add_argument("--include-branches", action="store_true")
    scan.add_argument("--max-branches", type=int)
    compare_defaults = scan.add_mutually_exclusive_group()
    compare_defaults.add_argument(
        "--compare-defaults",
        dest="compare_defaults",
        action="store_true",
        default=True,
        help="Compare discovered default branches (the default)",
    )
    compare_defaults.add_argument(
        "--no-compare",
        dest="compare_defaults",
        action="store_false",
        help="Skip default-branch comparisons",
    )
    scan.add_argument("--files", action="store_true", help="Include changed-file patches")
    scan.add_argument("--max-patch-bytes", type=int, default=DEFAULT_MAX_PATCH_BYTES)
    scan.add_argument("--format", choices=("text", "json"), default="text")

    branches = subparsers.add_parser("branches", help="List every branch in one repository")
    add_connection_options(branches)
    branches.add_argument("repository", help="owner/name or a GitHub repository URL")
    branches.add_argument("--max-branches", type=int)
    branches.add_argument("--format", choices=("text", "json"), default="text")

    compare = subparsers.add_parser("compare", help="Compare two explicit repository refs")
    add_connection_options(compare)
    compare.add_argument("base", help="owner/name:ref")
    compare.add_argument("head", help="owner/name:ref")
    compare.add_argument("--files", action="store_true")
    compare.add_argument("--max-patch-bytes", type=int, default=DEFAULT_MAX_PATCH_BYTES)
    compare.add_argument("--format", choices=("text", "json"), default="text")

    inspect = subparsers.add_parser("inspect", help="Inspect one commit and its changed files")
    add_connection_options(inspect)
    inspect.add_argument("commit", help="owner/name@sha")
    inspect.add_argument("--path", help="Only return files below this path")
    inspect.add_argument("--patch", action="store_true", help="Include line-level patch text")
    inspect.add_argument("--max-patch-bytes", type=int, default=DEFAULT_MAX_PATCH_BYTES)
    inspect.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def add_connection_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--token", help="GitHub token; otherwise use GITHUB_TOKEN, GH_TOKEN, or gh auth")
    parser.add_argument("--api-url", default=os.environ.get("FORKAGER_API_URL", "https://api.github.com"))
    parser.add_argument("--timeout", type=float, default=30.0)


def token_from_environment(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    for variable in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(variable)
        if value:
            return value
    try:
        result = subprocess.run(
            ["gh", "auth", "token"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    return None


def print_result(result: dict[str, Any], output_format: str) -> None:
    if output_format == "json":
        json.dump(result, sys.stdout, indent=2, sort_keys=False)
        sys.stdout.write("\n")
        return
    kind = result.get("kind", "forkager.result")
    if kind == "forkager.scan":
        root = result.get("root") or {}
        print(f"Forkager scan: {root.get('full_name', 'unknown')}")
        for comparison in result.get("comparisons") or []:
            head = comparison.get("head") or {}
            print(
                f"  {head.get('repository')}:{head.get('ref')} "
                f"{comparison.get('status')} "
                f"+{comparison.get('ahead_by', '?')} -{comparison.get('behind_by', '?')}"
            )
        print(
            f"{result.get('stats', {}).get('repositories', 0)} repositories, "
            f"{result.get('stats', {}).get('warnings', 0)} warnings"
        )
    elif kind == "forkager.branches":
        repo = result.get("repository") or {}
        print(f"Branches: {repo.get('full_name', 'unknown')}")
        for branch in result.get("branches") or []:
            marker = "*" if branch.get("is_default") else " "
            print(f"{marker} {branch.get('name')} {branch.get('sha') or '?'}")
    elif kind == "forkager.compare":
        comparison = result.get("comparison") or {}
        print(
            f"{comparison.get('base', {}).get('repository')}:{comparison.get('base', {}).get('ref')} "
            f"→ {comparison.get('head', {}).get('repository')}:{comparison.get('head', {}).get('ref')}"
        )
        print(
            f"{comparison.get('status')} "
            f"+{comparison.get('ahead_by', '?')} -{comparison.get('behind_by', '?')}"
        )
        if comparison.get("files", {}).get("state") != "deferred":
            for file in comparison.get("files", {}).get("items", []):
                print(f"  {file.get('status')} {file.get('filename')}")
    elif kind == "forkager.inspect":
        commit = result.get("commit") or {}
        print(f"{commit.get('repository')}@{commit.get('sha')}")
        print((commit.get("message") or "").splitlines()[0])
        for file in commit.get("files", {}).get("items", []):
            print(f"  {file.get('status')} {file.get('filename')}")
    else:
        print(json.dumps(result, indent=2))
    for warning in result.get("warnings") or []:
        print(f"warning: {warning.get('code')}: {warning.get('message')}", file=sys.stderr)


def output_format_from_argv(argv: list[str]) -> str:
    for index, value in enumerate(argv):
        if value == "--format" and index + 1 < len(argv):
            if argv[index + 1] in {"text", "json"}:
                return argv[index + 1]
        if value.startswith("--format="):
            candidate = value.split("=", 1)[1]
            if candidate in {"text", "json"}:
                return candidate
    return "text"


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    output_format = output_format_from_argv(raw_argv)
    try:
        args = parser.parse_args(raw_argv)
        output_format = getattr(args, "format", output_format)
        client = GitHubClient(
            api_url=args.api_url,
            token=token_from_environment(args.token),
            timeout=args.timeout,
        )
        service = ForkagerService(client, workers=getattr(args, "workers", 8))
        if args.command == "scan":
            result = service.scan(
                args.repository,
                network=args.network,
                max_repositories=args.max_repositories,
                include_branches=args.include_branches,
                max_branches=args.max_branches,
                compare_defaults=args.compare_defaults,
                include_files=args.files,
                max_patch_bytes=args.max_patch_bytes,
            )
        elif args.command == "branches":
            result = service.branches(args.repository, max_branches=args.max_branches)
        elif args.command == "compare":
            result = service.compare(
                args.base,
                args.head,
                include_files=args.files,
                max_patch_bytes=args.max_patch_bytes,
            )
        elif args.command == "inspect":
            result = service.inspect(
                args.commit,
                path=args.path,
                include_patch=args.patch,
                max_patch_bytes=args.max_patch_bytes,
            )
        else:
            parser.error(f"Unknown command {args.command}")
            return 2
        print_result(result, output_format)
        return 0
    except ForkagerError as error:
        error_result = {
            "schema_version": "0.1",
            "kind": "forkager.error",
            "error": error.as_dict(),
        }
        if output_format == "json":
            json.dump(error_result, sys.stdout, indent=2)
            sys.stdout.write("\n")
        else:
            print(f"forkager: {error.message}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("forkager: interrupted", file=sys.stderr)
        return 130


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
