#!/usr/bin/env python3
"""Fake `gh` for workflow step tests: records each call and keeps release state in a JSON file.

State file ($FAKE_GH_STATE): {"tags": {tag: sha}, "releases": {tag: {"prerelease": bool, "assets": [names]}}}
Call log ($FAKE_GH_LOG): one JSON list of arguments per line.
$FAKE_GH_FAIL: a command prefix (for example "release upload") that exits 1 without changing state.
"""

import json
import os
import sys
from pathlib import Path

DEFAULT_BRANCH_SHA = "default-branch-head"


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

    if cmd == ["run", "download"]:
        return 0
    if cmd[0] == "api":
        # gh api [-X METHOD] repos/<owner>/<repo>/git/ref(s)/tags/<tag> [-f sha=..]
        path = next(a for a in args[1:] if a.startswith("repos/"))
        tag = path.split("/tags/", 1)[1]
        if _flag(args, "-X") == "PATCH":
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
    elif cmd[1] == "view":
        tag = args[2]
        if tag not in releases:
            print("release not found", file=sys.stderr)
            return 1
        if _flag(args, "--json") == "assets":
            print("\n".join(releases[tag]["assets"]))
    elif cmd[1] == "create":
        tag = args[2]
        tags.setdefault(tag, _flag(args, "--target") or DEFAULT_BRANCH_SHA)
        releases[tag] = {"prerelease": "--prerelease" in args, "assets": []}
    elif cmd[1] == "edit":
        if "--prerelease" in args:
            releases[args[2]]["prerelease"] = True
    elif cmd[1] == "upload":
        assets = releases[args[2]]["assets"]
        for name in (Path(a).name for a in args[3:] if not a.startswith("--")):
            if name not in assets:
                assets.append(name)
    elif cmd[1] == "delete-asset":
        releases[args[2]]["assets"].remove(args[3])
    else:
        raise SystemExit(f"fake gh: unsupported call {args}")

    state_file.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
