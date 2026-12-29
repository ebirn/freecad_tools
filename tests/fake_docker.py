#!/usr/bin/env python3
"""Fake `docker` for workflow step tests: keeps image tags in the state file of the fake gh.

State file ($FAKE_GH_STATE): the key "images" is {"registry/name:tag": digest}.
Call log ($FAKE_GH_LOG): shared with the fake gh, so tests see the order. Each entry starts with "docker".
$FAKE_DOCKER_FAIL: a text in the arguments of a call that exits 1 like a registry rate limit.
"""

import json
import os
import sys
from pathlib import Path


def main(args):
    state_file = Path(os.environ["FAKE_GH_STATE"])
    with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(["docker", *args]) + "\n")
    fail = os.environ.get("FAKE_DOCKER_FAIL", "")
    if fail and fail in " ".join(args):
        print("ERROR: unexpected status from HEAD request: 429 Too Many Requests", file=sys.stderr)
        return 1

    state = json.loads(state_file.read_text())
    images = state["images"]
    if args[:3] == ["buildx", "imagetools", "create"]:
        # create --tag <image:tag> <image@digest>: a single index is copied, the digest stays
        _, _, _, flag, target, source = args
        assert flag == "--tag"
        name, digest = source.split("@")
        assert any(k.startswith(f"{name}:") and v == digest for k, v in images.items()), source
        images[target] = digest
        state_file.write_text(json.dumps(state))
        return 0
    image = args[-1]
    if args[:3] == ["buildx", "imagetools", "inspect"] or args[0] == "pull":
        if image not in images:
            print(f"ERROR: {image}: not found", file=sys.stderr)
            return 1
        print(images[image])
        return 0
    raise SystemExit(f"fake docker: unsupported call {args}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
