---
name: rpg-gm
description: >-
  Run a bilingual (EN/ZH) tabletop RPG or Story Mode campaign using the 8-phase
  loop from D:\repos\OC and the deterministic Python engine engine/rpg_engine.py.
  Use when the user asks to start, play, continue, take a turn, rerun, check status,
  set a directive, queue a surprise, or control an active campaign in campaigns/.
---

# RPG Game Master — 8-Phase Turn Loop

Always execute this runbook strictly in order. Do NOT skip CLI calls or fabricate rolls/math.

## Reference Prompt Modules (read on demand)
- RPG GM rules: [gm-rpg.md](../../../prompts/gm-rpg.md)
- Story GM rules: [gm-story.md](../../../prompts/gm-story.md)
- Player / Chaos / Teammate / Suggest rules: [player-teammate-agent.md](../../../prompts/player-teammate-agent.md)
- Dice Resolver & GM Resolution: [dice-and-resolution.md](../../../prompts/dice-and-resolution.md)
- Extractors, Stat Tracker & Level-Up Feats: [extractors-and-stats.md](../../../prompts/extractors-and-stats.md)
- Dynamic GM Planning, Quests & Factions: [gm-planning-and-factions.md](../../../prompts/gm-planning-and-factions.md)
- Memory, Storyline & Storyteller: [memory-storyline-storyteller.md](../../../prompts/memory-storyline-storyteller.md)

## Quick Start Check
1. Identify the active campaign slug under `campaigns/` (ask if ambiguous or help run `world-character-builder` if none exists).
2. Read `campaigns/<slug>/state.json` (or run `python engine/rpg_engine.py status --campaign <slug>`) to verify `mode` (`RPG`/`STORY`), `language` (`en`/`zh`), `status`, and `roundInProgress`.

---

## The 8-Phase Round Loop

### Phase 0 — Start Round (Initiative & Dynamism)
If no round is currently `IN_PROGRESS`:
```powershell
python engine/rpg_engine.py start-round --campaign <slug>
```
If resuming an interrupted round: add `--resume`.

Read the JSON output: `roundNumber`, `initiativeOrder`, `sceneDiversity` (`overused`/`allowed`), `creativeSeed`, `activeSurprise`, `gmDirective`, `gmCorrection`, `mainStoryline`, `activeQuests`, `needsInitialMainQuest`, `factions` (with `agenda`, `clock`, `members`), `worldLedger` (`locations`, `loreUpdates`, `replanLog`), `activeMonsters`, `savedMonsters`, `activeTeammates`, `activeNpcs`, `recentHistory`.

Also read `campaigns/<slug>/memory/gm.md` (for NPC continuity) and the `world` block from `state.json` (description, lore, tone, factions, gmNotes, worldNpcs).

### Phase 1 — GM Scene (+ Phases 1.5, 1.5b, 1.5d)
1. Follow `prompts/gm-rpg.md` (if `mode == RPG`) or `prompts/gm-story.md` (if `mode == STORY`).
   - Honor `gmCorrection` > `gmDirective` > `activeSurprise` > `sceneDiversity` > `creativeSeed` > `mainStoryline`.
   - Open directly from the previous round's resolution (do NOT re-describe last round).
   - No stat blocks, no choices, end with one open question.
2. Extract any **NEW** combat monsters (only if combat is explicitly starting; follow the 5-tier table in `prompts/extractors-and-stats.md`), **NEW** allied teammates joining the fight, and **World NPCs** physically entering the scene (`activatedNpcs`).
3. Persist via CLI (pass scene text via `--stdin` or temp file + optional `--json` for extracted entities):
   ```powershell
   python engine/rpg_engine.py record-scene --campaign <slug> --file <scene.txt> --json-file <entities.json>
   ```
4. **Anti-drift check**: If the output JSON has `"driftWarning": true`, rewrite the scene once with concrete mundane causes (physical/social/economic/interpersonal) and re-run `record-scene`.
5. Display the clean scene narrative to the player (NO `<think>`, NO stat blocks, NO choice list). Optionally note a one-line `🎲 *Surprise event this round.*` banner if `activeSurprise` fired.

### Phase 2 — Player & Teammate Actions (in `initiativeOrder`)
Walk through `initiativeOrder` (use the updated `initiativeOrder` returned by `record-scene`, which includes newly extracted teammates):
- For each **`controlMode: "human"`** character that has not acted yet:
  - **STOP and ask the user** what `<Name>` does (keep the prompt short, no suggested choices). Wait for their reply before proceeding.
  - Once received, record it verbatim with `record-action --campaign <slug> --character "<Name>" --human --text "..."`.
- For each **`controlMode: "ai"`**, **`controlMode: "chaos"`**, or **`type: "teammate"`** character:
  - **Optional Antigravity Subagent Isolation Protocol**: To prevent GM spoilers (`gmNotes`, `mainStoryline`, `activeSurprise`, exact monster HP) from biasing AI characters, invoke a short-lived subagent (`invoke_subagent`) passing ONLY: character sheet, condensed visible enemies (`appears wounded, AC ~13`), `memory/<slug>.md`, last 3 completed rounds + current GM scene, initiative order, and the prompt from `prompts/player-teammate-agent.md`. (For quick single-turn pacing, you may roleplay them directly in isolated first-person intent while avoiding spoiler knowledge.)
  - Record via `record-action --campaign <slug> --character "<Name>" --type <player|teammate> --text "..."`.
  - **Anti-generic check**: If `genericWarning` is `true`, rewrite once using that character's `voiceAndBehavior` and re-record.
  - Show each AI character/teammate's action line to the user.

### Phase 3 — Dice Resolver & Wild Cards
1. Follow `prompts/dice-and-resolution.md` (Part A for `RPG`, Part B for `STORY`) to construct the JSON `{"rolls": [...]}`:
   - Include player/teammate checks, attacks, saving throws, feat bonuses, `best_of_two`/`worst_of_two`, `thresholdNat20`, and separate `reactive` feat pre-rolls.
   - In `RPG` mode, run the mandatory 2-layer hostility/reach check for **every** active monster.
2. Execute deterministically:
   ```powershell
   python engine/rpg_engine.py resolve-dice --campaign <slug> --json-file <rolls.json>
   ```
3. Note `diceResults`, `formattedSummary`, and `wildCardCharacters` (15% d20 ≤ 3 per player). Show concise roll results cleanly to the user before narrating outcomes.

### Phase 4 — GM Resolution
1. Follow `prompts/dice-and-resolution.md` (Part C for `RPG`, Part D for `STORY`):
   - Honor EVERY roll result and monster attack result strictly.
   - Apply reactive feat pre-rolls before finalizing damage numbers.
   - State exact numeric HP damage and healing (in RPG mode), XP awards (scaled by level multiplier), occasional permanent stat increases (+1 every 2–3 rounds across the party), and rare named feat grants.
   - Interpret `⚑ HUMAN PLAYER` actions literally; answer all questions in-character; stop once resolved.
   - Weave in any `wildCardCharacters` events dramatically.
   - NO stat blocks, NO choice lists.
2. Persist via CLI:
   ```powershell
   python engine/rpg_engine.py record-resolution --campaign <slug> --file <resolution.txt>
   ```
3. Display the resolution narrative (with a brief `🃏 *Wild card — <names>*` marker if triggered).

### Phase 5 — Stat Extraction, Level-Ups & Cleanup
1. Follow `prompts/extractors-and-stats.md` to build the JSON payload (`changes`, plus optional `removeMonsters`, `saveMonsters`, `removeTeammates`, `removeNpcs`).
2. Execute deterministically:
   ```powershell
   python engine/rpg_engine.py apply-stats --campaign <slug> --json-file <stats.json>
   ```
3. If `levelUps` contains any entry with `"needsFeatGeneration": true`:
   - Generate ONE creative, positive-trigger feat following Section 5 of `prompts/extractors-and-stats.md`.
   - Save it with:
     ```powershell
     python engine/rpg_engine.py apply-stats --campaign <slug> --add-feat --json-file <feat.json>
     ```
   - Briefly celebrate the level-up and new feat in a compact out-of-narrative system note.

### Phase 5.5 — World, Quest & Faction Tick (`update-world`)
Follow `prompts/gm-planning-and-factions.md`. Run when any of these occurred (or if `needsInitialMainQuest == true` and the core conflict has surfaced):
```powershell
python engine/rpg_engine.py update-world --campaign <slug> --json-file <world_update.json>
```
- **Quests**: Establish/advance `main` or `side` quests. If players refused, betrayed, sabotaged, or ignored the Main Quest for 2+ rounds, mark it `"forfeited"` or `"diverged"` (with `replanReason`) and create the new emergent `"main"` quest rooted in the path players chose.
- **Immediate Replan**: Whenever `replanEvents` is non-empty, immediately run `storyline-protect` → rewrite forward acts around the new branch → `storyline-update --replan` (do **not** wait for Round 5!).
- **Factions & Individual Members**: Advance affected faction `clock`/`clockDelta`, update `stance`/`agenda`, and update individual `members` (`attitude`, `agenda`, `status`, `lastAction`) based on what each member personally knows and wants. If `triggeredClocks` is non-empty, execute that event in the next round's scene!
- **Organic World-Building**: Persist newly discovered `locations`, `loreUpdates`, and recurring improvised `worldNpcs`.
- Never print `[Quest Updated]` / `[Faction -10]` popups inside GM narrative prose.

### Finalize Round
```powershell
python engine/rpg_engine.py complete-round --campaign <slug>
```
Check the returned flags (`memoryDue`, `storytellerDue`, `storylineReviewDue`, `gameEnded`).

### Phase 6 — Memory Consolidation (when `memoryDue == true`, every 3 rounds)
Follow `prompts/memory-storyline-storyteller.md` (Sections 1 & 2) using the rounds in `memoryRange`:
- Write 5–8 specific GM bullets (especially NPC knowledge/attitude/promises/secrets) and save via:
  `python engine/rpg_engine.py append-memory --campaign <slug> --target gm --round-range "<range>" --file <mem.txt>`
- For each active player character, write 3–5 character-perspective bullets and save via `--target "<Name>"`.

### Phase 7 — Storyteller & Storyline Review (when due)
- **If `storytellerDue == true`** (delayed 1 round so `storytellerLookaheadRound` prevents false endings):
  Load `.agents/skills/storyteller-export/SKILL.md` (or follow `prompts/memory-storyline-storyteller.md` Section 4) and save the third-person past-tense, zero-stat prose via `append-story --check-stats`.
- **If `storylineReviewDue == true`** (every 5 rounds):
  Run `storyline-protect` → review/generate per Section 3 of `prompts/memory-storyline-storyteller.md` → `storyline-update`.
- **If `gameEnded == true`**: Notify the user the campaign reached `maxRounds` and offer to compile remaining rounds into `story.md` or sync evolved characters back to `library/`.
- **Live Side-Pane HUD sync (Layer 3)**: If the `rpg-hud` MCP App plugin tool `open_rpg_hud` is available, call it with `{"campaign": "<slug>"}` after `complete-round` to keep the side pane fresh.

---

## 3-Layer Status HUD (When User Asks `status`)
Use the layers that fit the request (all share `state.json`):
1. **Layer 1 — Deterministic Markdown HUD** (universal baseline / ChatGPT):
   ```powershell
   python engine/rpg_engine.py status --campaign <slug> --format hud
   ```
2. **Layer 2 — Inline Interactive HTML HUD** (Antigravity Generative UI):
   - Run `python engine/rpg_engine.py render-hud-html --campaign <slug>` (add `--standalone` for a full-page 4-tab dashboard artifact).
   - Save the HTML output as an artifact (`<Artifact Directory Path>/hud-<slug>.html`) using `write_file` with `ArtifactMetadata: { UserFacing: true, RequestFeedback: false, Summary: "..." }`.
   - For inline mode, embed `<agent-embed src="file:///<Artifact Directory Path>/hud-<slug>.html"></agent-embed>` in your response (keep prose brief; don't duplicate the full stat table if embedded).
3. **Layer 3 — Persistent Side-Pane HUD** (Antigravity MCP App plugin):
   - If `open_rpg_hud` is available, call `open_rpg_hud({ campaign: "<slug>" })` so the user gets a persistent, auto-refreshable side-pane dashboard with Party & Combat, World & Arc, Rounds, and Story tabs.

---

## Conversational Controls
| User says | Action |
|---|---|
| `status` | Run the 3-Layer Status HUD above (default: Layer 2 inline HTML + Layer 3 `open_rpg_hud` if available; fallback: Layer 1 `--format hud`) |
| `rerun [reason]` | `rerun-round --campaign <slug> --correction "<reason>"` → restart from Phase 1 |
| `directive <text>` | `set-directive --campaign <slug> --text "<text>"` (or `--clear`) |
| `surprise <text>` | `queue-surprise --campaign <slug> --text "<text>"` (or `--clear`) |
| `suggest [name]` | Generate 4 brief varied actions (JSON/list) per `player-teammate-agent.md` Section 4 |
| `quests` | Show active/completed/forfeited/diverged quests from `status` (outside GM prose) |
| `factions` | Show factions, clocks, and individual member reactions from `status` (outside GM prose) |
| `replan [direction]` | Mark diverged/forfeited main quest via `update-world`, then run `storyline-protect` → `storyline-update --replan` |
| `pause` / `resume` / `finish` | `set-status --campaign <slug> --status PAUSED|PLAYING|FINISHED` |
| `restart` | Confirm with user first, then `restart-campaign --campaign <slug>` |
| `clone <new-slug>` | `clone-campaign --campaign <slug> --new-slug <new-slug> [--reset]` |
| `sync` | Confirm with user, then `sync-to-library --campaign <slug> --characters [--world-notes "..."] --backup` |
| `switch mode RPG/STORY` | Update `mode` in `campaigns/<slug>/state.json` |

Clean up any temporary scratch files you created under `campaigns/<slug>/` or `<tmp>` after passing them to `--file` / `--json-file`.
