#!/usr/bin/env python3
"""Fake `docker pull` for workflow step tests.

State file ($FAKE_GH_STATE, shared with the fake gh): the key "images" is {"registry/name:tag": digest}.
"""

import json
import os
import sys
from pathlib import Path


def main(args):
    if args[0] != "pull":
        raise SystemExit(f"fake docker: unsupported call {args}")
    image = args[-1]
    if image not in json.loads(Path(os.environ["FAKE_GH_STATE"]).read_text())["images"]:
        print(f"ERROR: {image}: not found", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
