"""Fail-closed local ASC candidate path gate; no credentials or network."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

PREFIX = b"assets/appstore/"
ROOT = Path(__file__).resolve().parents[1]
MAX_DETAILS = 30


def git_paths(root, *args):
    raw = subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.DEVNULL
    )
    if raw and not raw.endswith(b"\0"):
        raise ValueError("invalid Git path stream")
    return set(raw.split(b"\0")) - {b""}


def violations(root):
    # Disable rename collapsing: both source and destination must be checked.
    # Check index AND working tree; include ignored untracked files deliberately.
    groups = {
        "tracked": git_paths(root, "diff", "--no-renames", "--ignore-submodules=none",
                             "--name-only", "-z", "HEAD", "--"),
        "staged": git_paths(root, "diff", "--cached", "--no-renames",
                            "--ignore-submodules=none", "--name-only", "-z", "HEAD", "--"),
        "unstaged": git_paths(root, "diff", "--no-renames", "--ignore-submodules=none",
                              "--name-only", "-z", "--"),
        "untracked": git_paths(root, "ls-files", "--others", "-z", "--"),
    }
    return {path: sorted(kind for kind, paths in groups.items() if path in paths)
            for path in sorted(set().union(*groups.values()))
            if not path.startswith(PREFIX)}


def safe_detail(path, kinds, tracked):
    # Never echo arbitrary filenames, file content, env, or Git error output.
    # Exact paths may be displayed only for existing tracked source names or
    # standard bytecode derived from a tracked Python source under tools/.
    known = path in tracked and re.fullmatch(rb"[A-Za-z0-9_./-]{1,200}", path)
    cache = re.fullmatch(rb"tools/__pycache__/([A-Za-z0-9_]+)\.cpython-[0-9]{2,4}(?:\.opt-[12])?\.pyc", path)
    if cache and b"tools/" + cache.group(1) + b".py" in tracked:
        known = True
    result = {"kinds": kinds, "class": "python-bytecode" if b"__pycache__/" in path or path.endswith(b".pyc") else "other"}
    if known:
        result["path"] = path.decode("ascii")
    else:
        result["pathSha256"] = hashlib.sha256(path).hexdigest()
    return result


def check(root=ROOT):
    try:
        bad = violations(root)
        if bad:
            tracked = git_paths(root, "ls-tree", "-r", "--name-only", "-z", "HEAD")
            print(json.dumps({"candidateBoundary": "FAIL", "count": len(bad),
                              "details": [safe_detail(p, bad[p], tracked)
                                          for p in list(bad)[:MAX_DETAILS]],
                              "omitted": max(0, len(bad) - MAX_DETAILS)}, sort_keys=True))
            return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print('{"candidateBoundary":"FAIL","code":"GIT_INSPECTION_FAILED"}')
        return 1
    print("Local candidate only; no GitHub write, Pages deploy, Apple write or Telegram send")
    return 0


if __name__ == "__main__":
    raise SystemExit(check())
