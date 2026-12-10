#!/usr/bin/env python3
"""Network-free Git adapter for black-box tests; all objects are real Git objects."""
import json
import os
import subprocess
import sys


def effective_config_has_rewrite(real_git: str) -> bool:
    """Mirror the URL rewrite that the retry ladder is expected to strip."""
    path = os.environ.get("GIT_CONFIG_GLOBAL")
    if path:
        try:
            with open(path, encoding="utf-8", errors="ignore") as handle:
                return "insteadof" in handle.read().lower()
        except OSError:
            return False
    result = subprocess.run([real_git, "config", "--global", "--list"],
                            text=True, encoding="utf-8", capture_output=True)
    return "insteadof" in result.stdout.lower()


def dump_config(args: list) -> None:
    """Record the config each network attempt runs with, for credential-retention assertions."""
    if not os.environ.get("TEST_GIT_DUMP_CONFIG"):
        return
    if not any(name in args for name in ("fetch", "ls-remote")):
        return
    path = os.environ.get("GIT_CONFIG_GLOBAL")
    content = ""
    if path:
        try:
            with open(path, encoding="utf-8", errors="ignore") as handle:
                content = handle.read()
        except OSError:
            content = ""
    with open(os.environ["TEST_GIT_DUMP_CONFIG"], "a", encoding="utf-8") as output:
        output.write(json.dumps({"args": args, "config": path, "content": content}) + "\n")


def main():
    args = sys.argv[1:]
    real_git = os.environ["TEST_REAL_GIT"]
    sources = json.loads(os.environ["TEST_GIT_SOURCES"])
    original = list(args)
    log = os.environ.get("TEST_GIT_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as output:
            output.write(json.dumps(original) + "\n")
    dump_config(original)
    if "fetch" in args:
        clean_room = os.environ.get("GIT_CONFIG_NOSYSTEM") == "1"
        if os.environ.get("TEST_GIT_FAIL_ALL_CONFIGS"):
            should_fail = not clean_room
        elif os.environ.get("TEST_GIT_FAIL_FIRST_FETCH") or os.environ.get("TEST_GIT_FAIL_WHEN_REWRITE"):
            should_fail = not clean_room and effective_config_has_rewrite(real_git)
        else:
            should_fail = False
        if should_fail:
            sys.stderr.write("Simulated rewritten Git remote failure\n")
            return 128
    for i, arg in enumerate(args):
        if arg in sources:
            args[i] = sources[arg]
        elif arg.rstrip("/")[:-4] in sources and arg.rstrip("/").endswith(".git"):
            args[i] = sources[arg.rstrip("/")[:-4]]
        elif arg.startswith(("https://", "http://", "ssh://", "git@")):
            sys.stderr.write("Test Git adapter refuses unmapped network source\n")
            return 91
    # A fetched checkout can keep its public URL as origin without reaching it.
    if "fetch" in args and "origin" in args:
        cmd_index = args.index("fetch")
        prefix = args[:cmd_index]
        result = subprocess.run([real_git, *prefix, "remote", "get-url", "origin"], text=True, encoding="utf-8", capture_output=True)
        if result.returncode == 0:
            origin = result.stdout.strip().rstrip("/")
            normalized = origin[:-4] if origin.endswith(".git") else origin
            if normalized in sources:
                args[args.index("origin", cmd_index)] = sources[normalized]
            elif origin.startswith(("https://", "http://", "ssh://", "git@")):
                sys.stderr.write("Test Git adapter refuses unmapped origin\n")
                return 91
    return subprocess.run([real_git, *args]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
