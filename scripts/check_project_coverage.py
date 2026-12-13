# -*- coding: utf-8 -*-
"""Re-check declared requirements against a built pages.json from disk."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_source import check_coverage


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--pages", type=Path, required=True)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    source = json.loads(a.source.read_text(encoding="utf-8-sig"))
    catalog = json.loads(a.pages.read_text(encoding="utf-8-sig"))
    result = check_coverage(source, catalog)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print("status=%s mapped=%d deferred=%d errors=%d" % (
        result["status"], result["mapped"], result["deferred"], len(result["errors"])))
    for error in result["errors"]:
        print("  - " + error)
    return 0 if result["status"] == "complete" else 3 if result["status"] == "partial" else 1


if __name__ == "__main__":
    sys.exit(main())
