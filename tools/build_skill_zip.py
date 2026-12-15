#!/usr/bin/env python3
"""Build intentscout-skill.zip for upload in Claude.ai (Settings > Capabilities > Skills).
The zip holds one top-level folder, intentscout/, with SKILL.md inside. The Claude Code-only
`allowed-tools` line is removed (chat has no permission questions). Stdlib only.
Usage: build_skill_zip.py [OUT.zip]"""
import os, re, sys, zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "intentscout")
SKIP_DIRS = {"__pycache__"}

def chat_skill_md(text):
    return re.sub(r"^allowed-tools:.*\n", "", text, count=1, flags=re.M)

def build(out):
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith((".pyc", ".pyo")): continue
                full = os.path.join(dirpath, name)
                arc = "intentscout/" + os.path.relpath(full, ROOT).replace(os.sep, "/")
                if arc == "intentscout/SKILL.md":
                    with open(full, encoding="utf-8") as f: z.writestr(arc, chat_skill_md(f.read()))
                else:
                    z.write(full, arc)
                n += 1
    return n

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "intentscout-skill.zip"
    print(f"Wrote {out} ({build(out)} files)")
