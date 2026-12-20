---
name: storyteller-export
description: >-
  Transform raw RPG/Story round logs into published-novel-quality prose in
  story.md, run storyline reviews with protected sections, and export finished
  campaigns. Use when the user asks to write/compile/regenerate story chapters,
  review the storyline arc, or export a finished campaign story.
---

# Storyteller & Storyline Review Workflow

Read [memory-storyline-storyteller.md](../../../prompts/memory-storyline-storyteller.md) before drafting prose or reviewing arcs.

## 1. Compile Story Prose Segment (`story.md`)
1. Read `campaigns/<slug>/rounds.jsonl` for the target round range (e.g. `1-3`).
2. Read the most recent segment of `campaigns/<slug>/story.md` so you pick up seamlessly from its exact endpoint (never re-introduce established context).
3. If round `roundEnd + 1` exists (either in `rounds.jsonl` or `currentRoundState`), peek at its `gmScene` strictly as a **lookahead** so you do NOT write a false ending — never narrate or foreshadow it.
4. Draft continuous **third-person past-tense** novel prose:
   - Synthesize `[GM Scene]`, character actions (converted from first person to third person), and `[Resolution]` into unified beats.
   - ZERO game stats/mechanics (`HP`, `AC`, `DC`, `XP`, `d20`, damage numbers, levels, percentages, `生命值`, `攻击骰`, etc.).
   - No chapter headers, round labels, or meta-commentary.
5. Save with automated stat-leak check:
   ```powershell
   python engine/rpg_engine.py append-story --campaign <slug> --round-range "1-3" --check-stats --file <segment.txt>
   ```
6. If `"statLeakWarning": true`, rewrite the flagged lines as pure physical/narrative description and update the segment (or regenerate `story.md` cleanly if rewriting an earlier chapter).

## 2. Storyline Review (Protected-Section Safe)
1. Extract protected blocks (`##do not change## ... ##do not change end##`):
   ```powershell
   python engine/rpg_engine.py storyline-protect --campaign <slug>
   ```
2. Read `storylineForAI` and the last 5 completed rounds from `rounds.jsonl`.
   - If empty: generate a grounded 3-act arc from existing world forces (Generate Mode).
   - If non-empty: check for drift (oversized stakes, abstract NPC motives, generic templates) and make only minor adjustments while preserving every `[[PROTECTED_N]]` token verbatim.
3. Save via:
   ```powershell
   python engine/rpg_engine.py storyline-update --campaign <slug> --json-file <review.json>
   ```
   (JSON: `{"updatedStoryline": "...", "changelog": "..."}`). If rejected by the 80% length safety guard, reconsider whether content was accidentally dropped.

## 3. Export Finished Story
To produce a clean reader-ready export, strip `<!-- rounds:... -->` HTML comments from `campaigns/<slug>/story.md` into `campaigns/<slug>/<slug>-novel.md` and report the file link and word/character count.
