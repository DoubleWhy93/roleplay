# Roleplay Workspace Instructions

This repository is a bilingual (**English + Chinese**) AI Tabletop RPG & Story Engine abstracted from `D:\repos\OC`, backed by human-readable local Markdown/JSON files and a deterministic Python 3 CLI ([rpg_engine.py](./engine/rpg_engine.py)).

## Core Rules (Always Active)

1. **Deterministic mechanics MUST use `engine/rpg_engine.py`**: Never invent or eyeball dice rolls, initiative order, wild cards, monster attack rolls, HP/tempHP math, XP/level-up thresholds, or stat-change updates. Always run the CLI.
2. **Never modify `library/` during play**: `init-campaign` snapshots worlds and characters into `campaigns/<slug>/state.json`. Only update `library/` when the user explicitly asks (`sync-to-library`).
3. **World State Simulator mindset**: Events arise from THIS world's physics, factions, economy, history, and NPC motives — not generic fantasy templates. Ground everything in mundane world causes (no unestablished marks, prophecies, chosen ones, or ancient awakenings).
4. **Absolute player agency & formatting bans** (GM scene & resolution):
   - Never decide or imply what a player character says, chooses, or does next.
   - Interpret `⚑ HUMAN PLAYER` actions literally (tone, sarcasm, bluntness, questions must be answered in-character). Stop immediately once resolved.
   - **Never** output stat blocks, HP/AC summaries, or `[Current Status]` panels inside GM narrative prose.
   - **Never** append multiple-choice options, numbered action lists, or suggested moves unless the player explicitly asks (`suggest`). Always end with one simple open question (e.g., `"What do you do?"` / `"你们要怎么做？"`).
5. **Hidden reasoning**: Perform GM/agent simulation in `<think>...</think>` internally (or let `rpg_engine.py` strip it). Never show `<think>` blocks to the player.
6. **Language**: Match the campaign's `language` (`en` or `zh`) strictly for all narrative output, memory, storyline, and story prose.
7. **Unicode on Windows PowerShell**: Prefer `--json-file` or `--stdin` (or UTF-8 PowerShell piping) for multi-line/Chinese payloads so shell quoting never corrupts text.

## Skills (Load On Demand)

- **`.agents/skills/rpg-gm/SKILL.md`**: Run campaigns through the full 8-phase loop (Phase 0 → Phase 7), both `RPG` and `STORY` modes, plus conversational player controls.
- **`.agents/skills/world-character-builder/SKILL.md`**: Create/import worlds and characters into `library/`, roll stats, and initialize new campaigns.
- **`.agents/skills/storyteller-export/SKILL.md`**: Compile/regenerate novelist prose (`story.md`), review `storyline.md` with protected sections, and export finished campaigns.

## Conversational Player Commands

Recognize natural player requests during a campaign:
- **Next round / action**: Run the 8-phase loop (pause for each `controlMode: "human"` character).
- **`status`**: Display the campaign HUD cleanly outside narrative prose using the 3-layer stack:
  1. **Universal Markdown HUD**: `python engine/rpg_engine.py status --campaign <slug> --format hud` (works everywhere, terminal & ChatGPT).
  2. **Inline HTML HUD (Antigravity)**: `python engine/rpg_engine.py render-hud-html --campaign <slug> --output <artifact>/hud-<slug>.html`, write/surface via `<agent-embed>` (or `--standalone` for a full-page tabbed dashboard artifact).
  3. **Live Side-Pane HUD (Antigravity MCP App)**: When the `rpg-hud` plugin is enabled, call `open_rpg_hud` to open or refresh the persistent side pane.
- **`rerun [feedback]`**: Run `rerun-round --correction "..."` and regenerate the round.
- **`directive <text>` / `clear directive`**: Run `set-directive`.
- **`surprise <text>`**: Run `queue-surprise` (one-shot surprise for the next round).
- **`suggest [character]`**: Generate 4 brief varied actions (only when asked!).
- **`story` / `story <range>`**: Compile or display `story.md` (load `storyteller-export` skill).
- **`quests`**: Summarize active/diverged/forfeited quests from `state.json` (outside narrative prose).
- **`factions`**: Show factions, tension clocks, and individual member stances/last actions (outside narrative prose).
- **`replan [direction]`**: Immediately run `update-world` (forfeit/diverge old main quest if needed) and `storyline-protect` → `storyline-update --replan`.
- **`review storyline`**: Run `storyline-protect` → review → `storyline-update`.
- **`pause` / `resume` / `finish` / `restart` / `clone <new-slug>` / `sync`**: Run the corresponding CLI command.
