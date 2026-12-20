---
name: world-character-builder
description: >-
  Create or import worlds and characters into library/ and initialize new
  campaigns in campaigns/<slug>/. Use when the user asks to create a world,
  design or import a character/OC, roll stats, or set up a new RPG/Story campaign.
---

# World, Character & Campaign Builder

Read [generators.md](../../../prompts/generators.md) when expanding brief ideas or extracting from uploaded/local text files.

## 1. Create or Import a World (`library/worlds/<slug>.md`)
1. Copy the structure from [world.template.md](../../../library/templates/world.template.md).
2. If the user gave a brief idea: expand creatively, matching their requested tone (never force dark/gritty unless asked). Include 2–5 concrete **Factions** (with `Stance`) and 2–5 named **World NPCs**.
3. If the user gave an existing doc/file: extract faithfully without inventing lore.
4. Save to `library/worlds/<slug>.md` (UTF-8) and show the user a concise summary.

## 2. Create or Import a Character (`library/characters/<slug>.md`)
1. Copy the structure from [character.template.md](../../../library/templates/character.template.md).
2. Always include a distinct **`Voice & Behavior`** section (used by anti-generic checks and AI roleplay).
3. Roll deterministic stats with:
   ```powershell
   python engine/rpg_engine.py roll-stats --class <class> --level <level>
   ```
   (Or use user-specified stats if provided; keep `hp`, `maxHp`, `ac`, `level`, `xp`, `feats`, `inventory`, `conditions`.)
4. Optionally draft 1 starting feat with 1–2 sentences of flavor + concrete positive-trigger mechanic.
5. Save to `library/characters/<slug>.md` (UTF-8).

## 3. Initialize a New Campaign (`campaigns/<slug>/`)
Ask for any missing choices (if not already clear):
- Title & slug
- World file (from `library/worlds/` or custom `--scenario`)
- Characters (from `library/characters/`), and which are `human`, `ai`, or `chaos`
- Mode (`RPG` or `STORY`) and language (`en` or `zh`)
- Optional: opening `startingScenario`, `mainStoryline` (use `##do not change## ... ##do not change end##` for locked beats), `maxRounds`

Run:
```powershell
python engine/rpg_engine.py init-campaign `
  --title "<Title>" `
  --slug "<slug>" `
  --world "library/worlds/<world>.md" `
  --characters "library/characters/<c1>.md" "library/characters/<c2>.md" `
  --human "<HumanCharName>" `
  --mode RPG `
  --lang en `
  --scenario "<Opening scenario>"
```
Verify with `python engine/rpg_engine.py status --campaign <slug>`. Offer to start Round 1 via the `rpg-gm` skill.
