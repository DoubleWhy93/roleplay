# Bilingual AI Tabletop RPG & Story Engine

A portable, file-backed, bilingual (**English + Chinese**) tabletop RPG & Story engine abstracted from `D:\repos\OC` — runnable directly inside **Antigravity** or **ChatGPT** with **zero database** and **zero external dependencies**.

---

## Why Local Markdown + JSON + Python CLI (instead of a Database)?

1. **Human-readable & editable**: You can open, tweak, or version-control every world, character, memory summary, storyline arc, and generated novel chapter in any editor (or git).
2. **AI-native context**: LLMs read Markdown and clean JSON natively with zero ORM/SQL boilerplate — which is essential for progressive disclosure (`AGENTS.md` + skills + `prompts/*.md`) and easy uploading into ChatGPT.
3. **Deterministic where it matters**: A single stdlib Python CLI ([rpg_engine.py](./engine/rpg_engine.py)) handles every piece of math and RNG (initiative, dice, feat rerolls/thresholds, wild cards, temp HP absorption, XP/multi-level-up, AC scaling, anti-drift & anti-generic regex filters, protected storyline sections, and rollback snapshots) so the AI never fudges a roll.
4. **Zero setup & full portability**: Copy one folder or zip file between your machine (Antigravity) and ChatGPT — no PostgreSQL, Docker, or Prisma required.

---

## Antigravity vs. ChatGPT: Similarities & Key Differences

Both use the **exact same** `prompts/*.md`, `engine/rpg_engine.py`, and 8-phase game rules. The three real differences are:

| Aspect | Antigravity | ChatGPT (Project / Custom GPT) |
|---|---|---|
| **File persistence** | Edits `campaigns/<slug>/` directly on disk across chats — automatic save, git-friendly. | Ephemeral Code Interpreter sandbox per chat; say `save` at session end to download a zip snapshot and re-upload to resume. |
| **Instruction loading** | Auto-loads [AGENTS.md](./AGENTS.md) + on-demand skills under `.agents/skills/` (progressive disclosure). | Uses paste-in [CUSTOM_INSTRUCTIONS.md](./chatgpt/CUSTOM_INSTRUCTIONS.md) (<8,000 chars) + uploaded knowledge files. |
| **Context isolation** | Can optionally spawn isolated **subagents** (`invoke_subagent`) for AI party members/teammates so they never see GM secrets, surprises, or exact monster HP. | Single-context thread simulates AI characters via discipline (plus optional pure-chat fallback if Code Interpreter is disabled). |

---

## Quick Start

### In Antigravity
Open `d:\repos\roleplay` as your workspace and talk normally:
- *"Start a new RPG campaign using Ashen Harbor, Kaelen Ward (human), and Lyra Chen (AI)."*
- *"用中文创建一个新世界和两个角色，然后开始故事模式。"*
- *"Create a character: a grumpy alchemist dwarf who collects glass beetles."*

`AGENTS.md` and the three skills (`rpg-gm`, `world-character-builder`, `storyteller-export`) activate automatically.

### In ChatGPT
```powershell
python chatgpt/build_bundle.py
```
Then follow [chatgpt/SETUP_GUIDE.md](./chatgpt/SETUP_GUIDE.md) to paste `chatgpt/CUSTOM_INSTRUCTIONS.md` and upload `chatgpt/dist/files/` into a ChatGPT Project or Custom GPT.

---

## Repository Structure

```text
roleplay/
├── AGENTS.md                        # Antigravity always-on workspace rule
├── .agents/skills/
│   ├── rpg-gm/SKILL.md              # 8-phase RPG & Story turn loop
│   ├── world-character-builder/     # Create/import worlds & characters, init campaigns
│   └── storyteller-export/          # Novel compilation, storyline review, export
├── engine/
│   ├── rpg_engine.py                # Zero-dependency deterministic Python 3 CLI
│   └── test_rpg_engine.py           # Unit + full lifecycle tests
├── prompts/                         # Canonical bilingual prompt modules (EN + ZH)
│   ├── gm-rpg.md
│   ├── gm-story.md
│   ├── gm-planning-and-factions.md
│   ├── player-teammate-agent.md
│   ├── dice-and-resolution.md
│   ├── extractors-and-stats.md
│   ├── memory-storyline-storyteller.md
│   └── generators.md
├── library/                         # Reusable originals (never mutated during play)
│   ├── templates/                   # world.template.md, character.template.md
│   ├── worlds/                      # example-ashen-harbor.md
│   └── characters/                  # example-kaelen.md, example-lyra.md
├── campaigns/                       # Active & archived campaign snapshots
└── chatgpt/
    ├── CUSTOM_INSTRUCTIONS.md       # Paste-ready instructions (<8,000 chars)
    ├── SETUP_GUIDE.md               # ChatGPT Projects / Custom GPT setup
    └── build_bundle.py              # Packages chatgpt/dist/ upload bundle
```

---

## What Was Abstracted from `D:\repos\OC`

- **Full 8-phase round loop**: Initiative (Phase 0) → GM Scene + Monster/NPC/Teammate extraction (Phase 1/1.5) → Player/AI/Chaos/Teammate actions (Phase 2) → Dice Resolver + Wild Cards (Phase 3) → GM Resolution (Phase 4) → Stat Extraction, Level-Ups & Cleanup (Phase 5) → Memory Consolidation every 3 rounds (Phase 6) → Delayed Storyteller (1-round lookahead) + Storyline Reviewer every 5 rounds (Phase 7).
- **Both modes**: `RPG` (full combat/HP/AC/monster attacks) and `STORY` (narrative skill-check focus).
- **Bilingual prompting**: Full EN + ZH parity across GM, player/teammate agents, dice resolver, resolution, extractors, memory, storyline reviewer, storyteller, and generators.
- **Anti-convergence engineering**: Scene diversity enforcement (EN + ZH), 12 EN / 12 ZH creative seeds, 12 EN / 12 ZH auto-surprises (every 4 rounds), manual one-shot surprises, 15% per-character Wild Cards (`d20 <= 3`), narrative drift regex filter, and generic-action regex filter.
- **Exact D&D 3.5 math**: 4d6-drop-lowest, class hit dice, `max(1, hitDie + (lvl-1)*ceil((hitDie+1)/2) + lvl*conMod)`, temp HP absorption, `level*(level+1)*500` XP curve, multi-level-up (`+12` HP/maxHp, `+1` primary stat, AC `10 + dexMod + lvl//4`).
- **Protected Storyline blocks**: `##do not change## ... ##do not change end##` preservation + 80% length safety guard + revision log.
- **Plus a little more**:
  - **Dynamic GM planning & Main Quest replanning** (`update-world` + `storyline-update --replan`): tracks `main`/`side` quests, off-screen `consequencesIfIgnored`, and immediately restructures the arc when players forfeit, sabotage, or diverge from the Main Quest.
  - **Faction & individual member simulation**: tracks each faction's `stance`, `agenda`, tension `clock` (with automatic `triggeredClocks` alerts), and **individual member** attitudes, private agendas, and latest actions — factions are never monoliths.
  - **Organic world-building**: `worldLedger` persists discovered `locations`, `loreUpdates`, `replanLog`, and promotes recurring improvised NPCs into `worldNpcs` (and can export back via `sync-to-library --world-ledger`).
  - Plus `inventory` & `conditions` tracking, bilingual Chinese scene-type detection, story-prose stat-leak linter (`--check-stats`), pre-round rollback snapshot for `rerun-round`, `--seed` reproducibility, and a **3-Layer HUD** (below).

---

## 3-Layer HUD

All three layers read the same `campaigns/<slug>/state.json` snapshot:

1. **Layer 1 — Deterministic Markdown HUD** (universal: terminal, ChatGPT, Antigravity):
   ```powershell
   python engine/rpg_engine.py status --campaign <slug> --format hud
   ```
   Prints bilingual tables with Unicode HP bars (`████████░░`), Temp HP, AC, XP, attributes, feats/conditions/items, enemies, companions, NPCs, and factions.
2. **Layer 2 — Inline & Standalone HTML HUD** (Antigravity Generative UI):
   ```powershell
   python engine/rpg_engine.py render-hud-html --campaign <slug>                # compact inline widget
   python engine/rpg_engine.py render-hud-html --campaign <slug> --standalone   # 4-tab full dashboard
   ```
   Self-contained HTML using Antigravity semantic theme variables (auto adapts to light/dark mode).
3. **Layer 3 — Persistent Side-Pane HUD** (Antigravity MCP App plugin at [`.agents/plugins/rpg-hud/`](./.agents/plugins/rpg-hud/)):
   Stays open beside your chat with live disk refresh, campaign switcher, Party & Combat cards, World & Factions + locked `##do not change##` storyline highlights, Rounds log, and Story reader. Build/rebuild with:
   ```powershell
   cd .agents/plugins/rpg-hud && npm install && npm run build
   ```
   *(Manage/enable it from Antigravity's Customizations/Plugins page if prompted.)*

---

## CLI Quick Reference

```powershell
# Standalone dice & stat generation
python engine/rpg_engine.py roll 2d6+3
python engine/rpg_engine.py roll d20 --modifier 3 --dc 15 --advantage
python engine/rpg_engine.py roll-stats --class wizard --level 1

# Initialize & inspect a campaign
python engine/rpg_engine.py init-campaign --title "Tide-Lock Trouble" --slug tide-lock --world library/worlds/example-ashen-harbor.md --characters library/characters/example-kaelen.md library/characters/example-lyra.md --human "Kaelen Ward" --mode RPG --lang en
python engine/rpg_engine.py status --campaign tide-lock

# Turn loop
python engine/rpg_engine.py start-round --campaign tide-lock
python engine/rpg_engine.py record-scene --campaign tide-lock --file scene.txt --json-file entities.json
python engine/rpg_engine.py record-action --campaign tide-lock --character "Kaelen Ward" --human --text "..."
python engine/rpg_engine.py resolve-dice --campaign tide-lock --json-file rolls.json
python engine/rpg_engine.py record-resolution --campaign tide-lock --file resolution.txt
python engine/rpg_engine.py apply-stats --campaign tide-lock --json-file stats.json
python engine/rpg_engine.py update-world --campaign tide-lock --json-file world_update.json
python engine/rpg_engine.py complete-round --campaign tide-lock

# Controls, memory, storyline, story & lifecycle
python engine/rpg_engine.py rerun-round --campaign tide-lock --correction "Keep it grounded"
python engine/rpg_engine.py set-directive --campaign tide-lock --text "Keep combat brief"
python engine/rpg_engine.py queue-surprise --campaign tide-lock --text "A rival crew cuts the lock rope"
python engine/rpg_engine.py append-memory --campaign tide-lock --target gm --round-range "1-3" --file gm_mem.txt
python engine/rpg_engine.py append-story --campaign tide-lock --round-range "1-3" --check-stats --file ch1.txt
python engine/rpg_engine.py storyline-protect --campaign tide-lock
python engine/rpg_engine.py storyline-update --campaign tide-lock --json-file review.json
python engine/rpg_engine.py storyline-update --campaign tide-lock --replan --json-file replan.json
python engine/rpg_engine.py clone-campaign --campaign tide-lock --new-slug tide-lock-2 --reset
python engine/rpg_engine.py sync-to-library --campaign tide-lock --characters --world-ledger --backup
```

Run tests anytime with:
```powershell
python -m unittest discover -s engine -v
```
