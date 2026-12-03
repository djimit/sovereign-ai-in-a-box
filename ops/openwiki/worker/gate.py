"""Gate a staged snapshot, emit an explicit allowlist, and never write Git."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PAGE = re.compile(r"openwiki/(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)*[A-Za-z0-9][A-Za-z0-9_.-]*\.md\Z")
CLAIM = re.compile(r"openwiki/\.claims/(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)*[A-Za-z0-9][A-Za-z0-9_.-]*\.json\Z")
STATE = {"openwiki/.last-update.json", "openwiki/.run.json"}

class Denied(Exception):
    pass

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

def page(path):
    return isinstance(path, str) and PAGE.fullmatch(path) and not path.endswith("/INSTRUCTIONS.md")

def classify(repo, receipt):
    # The receipt is written by a supervisor outside the generator's writable mounts.
    base = receipt.get("base_sha")
    if not isinstance(base, str) or not re.fullmatch(r"[a-f0-9]{40}", base):
        raise Denied("invalid_base")
    if git(repo, "rev-parse", "HEAD").strip().decode() != base:
        raise Denied("base_changed")
    if any(receipt.get(k) is not True for k in ("finished", "quality_passed")):
        raise Denied("quality_failed")

    planned, completed = receipt.get("planned"), receipt.get("completed")
    for group in (planned, completed):
        if not isinstance(group, list) or not all(page(p) for p in group) or len(set(group)) != len(group):
            raise Denied("invalid_page_receipt")
    planned = set(planned)
    if planned != set(completed):
        raise Denied("incomplete_plan")
    if receipt.get("skipped") != []:
        raise Denied("incomplete_plan")

    raw = git(repo, "diff", "--cached", "--name-status", "-z", "--no-renames", base, "--")
    fields = raw.decode("utf-8").split("\0")[:-1]
    if len(fields) % 2:
        raise Denied("invalid_diff")
    pages, claims = set(), set()
    for change, path in zip(fields[::2], fields[1::2]):
        if path in STATE:
            continue
        if change not in {"A", "M"} or not (page(path) or CLAIM.fullmatch(path)):
            raise Denied("unexpected_path_or_change")
        mode = git(repo, "ls-files", "--stage", "-z", "--", path)
        if not mode.startswith(b"100644 ") or mode.count(b"\0") != 1:
            raise Denied("unexpected_file_mode")
        new = git(repo, "show", ":" + path)
        if len(new) > 1024 * 1024 or b"\0" in new:
            raise Denied("unexpected_file_content")
        text = new.decode("utf-8")
        if page(path):
            previous = b"" if change == "A" else git(repo, "show", base + ":" + path)
            # Ignore newline encoding alone. Do not ignore Markdown-significant whitespace.
            if new.replace(b"\r\n", b"\n") != previous.replace(b"\r\n", b"\n"):
                pages.add(path)
        else:
            json.loads(text)
            claims.add(path)
    if not pages:
        return {"result": "no_change", "publish_paths": []}
    if not pages <= planned:
        raise Denied("unplanned_page")
    # Claims are allowed only as companion evidence to an allowed changed page.
    if any("openwiki/" + path.removeprefix("openwiki/.claims/").removesuffix(".json") + ".md"
           not in pages for path in claims):
        raise Denied("unmatched_claim")
    return {"result": "candidate_validated", "publish_paths": sorted(pages | claims)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict):
            raise Denied("invalid_receipt")
        result = classify(args.repo, receipt)
    except Denied as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError):
        print("invalid_input_or_git_snapshot", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0

if __name__ == "__main__":
    sys.exit(main())
