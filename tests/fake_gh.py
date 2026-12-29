#!/usr/bin/env python3
"""Fake `gh` for workflow step tests: records each call and keeps release state in a JSON file.

State file ($FAKE_GH_STATE): {"tags": {tag: sha}, "releases": {tag: {"prerelease": bool, "assets": [names]}}}
A release can also have "draft": true. `release list` applies the --exclude flags and prints the tag names.
A release can also have "body" (its notes): `--notes-file` sets it, `view --json body` prints it.
Call log ($FAKE_GH_LOG): one JSON list of arguments per line.
$FAKE_GH_FAIL: a command prefix (for example "release upload") that exits 1 without changing state.
$FAKE_GH_DROP_UPLOAD: an asset name that `release upload` reports as uploaded but does not store.
A release with "immutable": true refuses `release upload`. $FAKE_GH_IMMUTABLE makes each created release immutable.
Like the real gh, a positional argument that starts with "-" is an unknown flag unless it follows "--".
"""

import json
import os
import re
import sys
from pathlib import Path

DEFAULT_BRANCH_SHA = "default-branch-head"
VALUE_FLAGS = {
    "--json",
    "--jq",
    "--title",
    "--notes-file",
    "--target",
    "--repo",
    "--name",
    "--dir",
    "--limit",
    "-X",
    "-f",
    "-F",
}
BOOL_FLAGS = {"--prerelease", "--clobber", "--yes", "--exclude-drafts", "--exclude-pre-releases"}


def _positionals(args):
    """Positional arguments after the subcommand; exits like gh on an unknown flag."""
    result, rest = [], iter(args)
    for arg in rest:
        if arg == "--":
            return result + list(rest)
        if arg in VALUE_FLAGS:
            next(rest)
        elif arg not in BOOL_FLAGS:
            if arg.startswith("-"):
                print(f"unknown shorthand flag: {arg!r}", file=sys.stderr)
                raise SystemExit(1)
            result.append(arg)
    return result


def _stored_name(name):
    """GitHub replaces special characters in asset names."""
    return re.sub(r"\.+", ".", re.sub(r"[^A-Za-z0-9._-]+", ".", name))


def _flag(args, name):
    return args[args.index(name) + 1] if name in args else None


def main(args):
    state_file = Path(os.environ["FAKE_GH_STATE"])
    with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\n")
    fail = os.environ.get("FAKE_GH_FAIL", "")
    if fail and " ".join(args).startswith(fail):
        print(f"fake gh: {fail} failed", file=sys.stderr)
        return 1

    state = json.loads(state_file.read_text())
    tags, releases = state["tags"], state["releases"]
    cmd = args[:2]
    pos = _positionals(args[2:]) if cmd[0] == "release" else []

    if cmd == ["run", "download"]:
        return 0
    if cmd[0] == "api":
        # gh api [-X METHOD] repos/<owner>/<repo>/git/ref(s)/tags/<tag> [-f sha=..]
        path = next(a for a in args[1:] if a.startswith("repos/"))
        if _flag(args, "-X") == "POST":  # create a ref: -f ref=refs/tags/<tag> -f sha=..
            fields = dict(a.split("=", 1) for a in args if a.startswith(("ref=", "sha=")))
            tags[fields["ref"].removeprefix("refs/tags/")] = fields["sha"]
            state_file.write_text(json.dumps(state))
            return 0
        tag = path.split("/tags/", 1)[1]
        if "/matching-refs/" in path:  # no match is an empty list, not HTTP 404
            print(tags.get(tag, ""))
        elif "/commits/refs/tags/" in path:
            print(tags[tag])
        elif _flag(args, "-X") == "PATCH":
            if tag not in tags:
                return 1
            tags[tag] = next(a for a in args if a.startswith("sha="))[4:]
        elif tag not in tags:
            print("gh: Not Found (HTTP 404)", file=sys.stderr)
            return 1
        else:
            print(json.dumps({"ref": f"refs/tags/{tag}", "object": {"sha": tags[tag]}}))
    elif cmd[0] != "release":
        raise SystemExit(f"fake gh: unsupported call {args}")
    elif cmd[1] == "list":
        for tag, release in releases.items():
            hidden = release.get("draft") and "--exclude-drafts" in args
            if not hidden and not (release.get("prerelease") and "--exclude-pre-releases" in args):
                print(tag)
    elif cmd[1] == "view":
        tag = pos[0]
        if tag not in releases:
            print("release not found", file=sys.stderr)
            return 1
        if _flag(args, "--json") == "assets":
            print("\n".join(releases[tag]["assets"]))
        elif _flag(args, "--json") == "body":
            print(releases[tag].get("body", ""))
    elif cmd[1] == "create":
        tag = pos[0]
        tags.setdefault(tag, _flag(args, "--target") or DEFAULT_BRANCH_SHA)
        # Like the real gh, `create <tag> <files>` uploads the files before it publishes the release.
        assets = [_stored_name(Path(a).name) for a in pos[1:]]
        releases[tag] = {"prerelease": "--prerelease" in args, "assets": assets}
        if os.environ.get("FAKE_GH_IMMUTABLE"):
            releases[tag]["immutable"] = True
        if "--notes-file" in args:
            releases[tag]["body"] = Path(_flag(args, "--notes-file")).read_text(encoding="utf-8")
    elif cmd[1] == "edit":
        if "--prerelease" in args:
            releases[pos[0]]["prerelease"] = True
        if "--notes-file" in args:
            releases[pos[0]]["body"] = Path(_flag(args, "--notes-file")).read_text(encoding="utf-8")
    elif cmd[1] == "upload":
        if releases[pos[0]].get("immutable"):
            print("Cannot delete asset from an immutable release", file=sys.stderr)
            return 1
        assets = releases[pos[0]]["assets"]
        for name in (_stored_name(Path(a).name) for a in pos[1:]):
            if name not in assets and name != os.environ.get("FAKE_GH_DROP_UPLOAD"):
                assets.append(name)
    elif cmd[1] == "delete-asset":
        if len(pos) != 2:
            print(f"accepts 2 arg(s), received {len(pos)}", file=sys.stderr)
            return 1
        releases[pos[0]]["assets"].remove(pos[1])
    else:
        raise SystemExit(f"fake gh: unsupported call {args}")

    state_file.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
