#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys


PATTERNS = {
    "openrouter_key": r"sk-or-v1-[A-Za-z0-9_-]{20,}",
    "generic_sk_key": r"\bsk-[A-Za-z0-9_-]{20,}\b",
    "digitalocean_token": r"\bdop_v1_[A-Za-z0-9]{20,}\b",
    "aws_access_key": r"\bAKIA[0-9A-Z]{16}\b",
    "private_key": r"-----BEGIN (RSA |EC |OPENSSH |DSA |)PRIVATE KEY-----",
}


def run_git_grep(ref: str | None, pattern: str) -> list[str]:
    cmd = ["git", "grep", "-nI", "-E", pattern]
    if ref is not None:
        cmd.append(ref)
    cmd.extend(["--", "."])
    result = subprocess.run(cmd, text=True, capture_output=True, check=False)
    if result.returncode == 1:
        return []
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git grep failed")
    return [line for line in result.stdout.splitlines() if line.strip()]


def rev_list_all() -> list[str]:
    result = subprocess.run(["git", "rev-list", "--all"], text=True, capture_output=True, check=True)
    return [line for line in result.stdout.splitlines() if line.strip()]


def redact_finding(line: str) -> str:
    redacted = line
    for pattern in PATTERNS.values():
        redacted = re.sub(pattern, "[REDACTED_SECRET]", redacted)
    return redacted


def main() -> int:
    parser = argparse.ArgumentParser(description="High-confidence secret scanner for tracked repository content.")
    parser.add_argument("--all-history", action="store_true", help="Scan every commit reachable from all refs.")
    args = parser.parse_args()

    combined_pattern = "|".join(f"({pattern})" for pattern in PATTERNS.values())
    findings: list[str] = []
    refs = rev_list_all() if args.all_history else [None]
    for ref in refs:
        for finding in run_git_grep(ref, combined_pattern):
            findings.append(finding if ref is None else f"{ref}:{finding}")

    if findings:
        print("Secret scan failed. Redacted findings:", file=sys.stderr)
        for finding in findings[:100]:
            print(redact_finding(finding), file=sys.stderr)
        if len(findings) > 100:
            print(f"... {len(findings) - 100} more findings omitted", file=sys.stderr)
        return 1
    print("Secret scan passed: no high-confidence credentials found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
