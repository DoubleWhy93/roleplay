#!/usr/bin/env python3
"""Package a ready-to-upload ChatGPT Project / Custom GPT bundle."""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sys
import zipfile

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "chatgpt" / "dist"
CUSTOM_INSTRUCTIONS = REPO_ROOT / "chatgpt" / "CUSTOM_INSTRUCTIONS.md"
CUSTOM_GPT_LIMIT = 8000


def build_bundle(campaign_slug: str | None = None) -> tuple[pathlib.Path, pathlib.Path, int]:
    inst_text = CUSTOM_INSTRUCTIONS.read_text(encoding="utf-8")
    inst_len = len(inst_text)
    if inst_len > CUSTOM_GPT_LIMIT:
        raise ValueError(f"CUSTOM_INSTRUCTIONS.md is {inst_len} chars (exceeds ChatGPT Custom GPT {CUSTOM_GPT_LIMIT}-char limit).")

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    flat_dir = DIST_DIR / "files"
    flat_dir.mkdir(parents=True, exist_ok=True)

    # Copy flat files suitable for ChatGPT Knowledge / Project uploads
    entries: list[tuple[pathlib.Path, str]] = [
        (REPO_ROOT / "engine" / "rpg_engine.py", "rpg_engine.py"),
        (CUSTOM_INSTRUCTIONS, "CUSTOM_INSTRUCTIONS.md"),
    ]
    for md in sorted((REPO_ROOT / "prompts").glob("*.md")):
        entries.append((md, md.name))
    for md in sorted((REPO_ROOT / "library" / "templates").glob("*.md")):
        entries.append((md, md.name))
    for md in sorted((REPO_ROOT / "library" / "worlds").glob("*.md")):
        entries.append((md, f"world-{md.name}"))
    for md in sorted((REPO_ROOT / "library" / "characters").glob("*.md")):
        entries.append((md, f"character-{md.name}"))

    for src, flat_name in entries:
        shutil.copy2(src, flat_dir / flat_name)

    zip_path = DIST_DIR / "roleplay-chatgpt-bundle.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(REPO_ROOT / "engine" / "rpg_engine.py", arcname="engine/rpg_engine.py")
        zf.write(CUSTOM_INSTRUCTIONS, arcname="CUSTOM_INSTRUCTIONS.md")
        zf.write(REPO_ROOT / "chatgpt" / "SETUP_GUIDE.md", arcname="SETUP_GUIDE.md")
        for folder in ("prompts", "library"):
            base = REPO_ROOT / folder
            for f in sorted(base.rglob("*")):
                if f.is_file():
                    zf.write(f, arcname=f.relative_to(REPO_ROOT).as_posix())
        if campaign_slug:
            cdir = REPO_ROOT / "campaigns" / campaign_slug
            if not cdir.exists():
                raise FileNotFoundError(f"Campaign not found: {cdir}")
            for f in sorted(cdir.rglob("*")):
                if f.is_file():
                    zf.write(f, arcname=f.relative_to(REPO_ROOT).as_posix())
                    if f.parent == cdir:
                        shutil.copy2(f, flat_dir / f"campaign-{campaign_slug}-{f.name}")

    return flat_dir, zip_path, inst_len


def main() -> int:
    p = argparse.ArgumentParser(description="Build ChatGPT Project / Custom GPT upload bundle")
    p.add_argument("--campaign", default=None, help="Optional campaign slug under campaigns/ to include")
    args = p.parse_args()
    flat_dir, zip_path, inst_len = build_bundle(args.campaign)
    print(f"OK — Built ChatGPT bundle")
    print(f"  CUSTOM_INSTRUCTIONS.md length: {inst_len} / {CUSTOM_GPT_LIMIT} chars")
    print(f"  Flat upload folder: {flat_dir} ({len(list(flat_dir.iterdir()))} files)")
    print(f"  Zip archive:        {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
