#!/usr/bin/env python3
"""Exposure, secret and scope scan over this study's text files; exit 1 on any hit.

Scope terms are assembled from fragments so this file does not contain them verbatim. The author's own
contact address is allowed. Absolute home paths are hits, because they leak the build machine's layout.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", "download", ".tools"}
TEXT_EXT = {".py", ".md", ".tex", ".bib", ".txt", ".lock", ".csv", ".json", ".sh", ".gitignore", ""}
SCOPE = [r"\b" + "ama" + "zon", r"\b" + "a" + "ws" + r"\b", "berry" + "essa", r"\b" + "sd" + "ma" + r"\b",
         "employ" + "er", r"\bmid" + r"way\b", r"\bbra" + r"zil\b", "cust" + "omer", "corp" + r"\.", "nebu" + "la",
         "isen" + "gard"]
SECRETS = [r"AKIA[0-9A-Z]{16}", r"ASIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"ghp_[A-Za-z0-9]{30,}",
           r"xox[baprs]-[A-Za-z0-9-]{10,}", r"(?i)(secret|passwd|password|api[_-]?key|token)\s*[:=]\s*['\"][^'\"\s]{8,}",
           r"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\."]
EXPOSURE = [r"\.bind\(", r"\.listen\(", r"0\.0\.0\.0", r"http\.server", r"socketserver", r"/Users/", r"/home/[a-z]"]
EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
ALLOWED_EMAIL = {"rahul.kurpad@gmail.com"}


def main() -> int:
    hits = []
    for f in sorted(ROOT.rglob("*")):
        if not f.is_file() or any(p in SKIP_DIRS for p in f.relative_to(ROOT).parts) or f.name == "scan_repo.py":
            continue
        if f.suffix not in TEXT_EXT:
            continue
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue
        rel = f.relative_to(ROOT)
        for label, pats in (("scope", SCOPE), ("secret", SECRETS), ("exposure", EXPOSURE), ("email", [EMAIL])):
            for pat in pats:
                for m in re.finditer(pat, text, flags=re.I if label == "scope" else 0):
                    if label == "email" and m.group(0) in ALLOWED_EMAIL:
                        continue
                    hits.append(f"{label}: {rel}:{text.count(chr(10), 0, m.start()) + 1}: {m.group(0)[:60]}")
    for h in hits[:200]:
        print(h)
    print(f"scan: {len(hits)} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
