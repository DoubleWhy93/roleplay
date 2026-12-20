# Extractors, Stat Tracker & Level-Up Feat Prompts (EN + ZH)

> Ported from `D:\repos\OC` (`monsterExtractorPrompt`, `monsterCleanupPrompt`, `teammateExtractorPrompt`, `teammateCleanupPrompt`, `worldCharacterExtractorPrompt`, `worldCharacterCleanupPrompt`, `statExtractorPrompt`, and level-up feat generator).

---

## 1. Monster Extractor (Phase 1.5 — passed via `record-scene --json`)

Extract **only** when ALL three are true:
1. Scene has explicit combat-initiation language (attacking, ambush, fight breaking out, hostile weapons drawn).
2. Enemies are NEW (not already in `activeMonsters`).
3. No already-active monsters (unless explicit second wave / reinforcements).

When in doubt → omit `newMonsters` (default empty).

### Tier Scaling Table (mandatory — calibrate to party level)
| Party Level | Minion HP | Standard HP | Elite HP | Boss HP | Legendary HP | Legendary AC |
|---|---|---|---|---|---|---|
| 1 | 3–6 | 6–10 | 10–18 | 18–28 | 35–60 | 15–17 |
| 2 | 4–8 | 8–14 | 14–22 | 22–35 | 45–80 | 15–17 |
| 3–4 | 6–12 | 12–20 | 20–35 | 35–55 | 70–120 | 16–18 |
| 5–6 | 10–18 | 18–30 | 30–55 | 55–90 | 110–180 | 16–19 |
| 7–9 | 16–28 | 28–48 | 48–80 | 80–140 | 180–280 | 17–20 |
| 10+ | 25–45 | 45–80 | 80–140 | 140–250 | 280–500 | 18–22 |

**Tier Cues**:
- **Minion / 小卒**: nameless grunts, guards, skeletons, zombies, horde.
- **Standard / 标准**: typical named/mid-tier foes.
- **Elite / 精英**: champion, veteran, captain, alpha, elder, 副官/老兵/队长/首领.
- **Boss**: boss, lord, king, queen, commander, warlord, 领主/王/指挥官/军阀.
- **Legendary / 传奇**: ancient, godlike, divine, demon lord, final boss, immortal, primordial, avatar, true form, 远古/传奇/神明/魔王/不朽/始祖/真形态 (ignores normal HP caps).

**Balance Constraints**:
- Minion/Standard HP ≤ 150% of one party member's max HP.
- Boss HP ≤ `(party size × avg party max HP × 1.5)`.
- Non-Legendary damage per hit ≤ 20–30% of a party member's max HP.
- Unique names (`"Goblin Warrior 1"`, `"骷髅卫士1"`).

```json
{
  "newMonsters": [
    {
      "name": "Goblin Warrior 1",
      "hp": 7, "maxHp": 7, "ac": 13,
      "str": 8, "dex": 14, "con": 10, "int": 8, "wis": 8, "cha": 6,
      "attacks": [{ "name": "Scimitar", "damage": "1d6", "bonus": 1 }],
      "xpValue": 50
    }
  ]
}
```

---

## 2. Teammate Extractor (Phase 1.5d — passed via `record-scene --json`)

Extract **only** allied NPCs who clearly and explicitly join or fight alongside the party (NOT enemies or passive bystanders). Do NOT duplicate any existing active teammate (partial name match counts as same person, e.g. `"Elder Mira"` == `"Mira"` / `"米拉长老"` == `"米拉"`). Scale stats to party level (default level 3 if unclear); `attacks` must have at least one entry; avoid all-10s.

```json
{
  "newTeammates": [
    {
      "name": "Exact Name As Written",
      "class": "Fighter",
      "personality": "1-2 sentences",
      "voice": "1 sentence speech pattern",
      "stats": {
        "str": 14, "dex": 12, "con": 13, "int": 10, "wis": 11, "cha": 12,
        "hp": 20, "maxHp": 20, "ac": 16, "level": 3,
        "attacks": [{ "name": "Longsword", "damage": "1d8+2", "bonus": 4 }]
      }
    }
  ]
}
```

---

## 3. World NPC Extractor (Phase 1.5b — passed via `record-scene --json`)

Only add names from `world.worldNpcs` that are **physically present and active** in the current scene (NOT mentioned only as lore/rumor). Pass exact matching names:
```json
{
  "activatedNpcs": ["Exact World NPC Name"]
}
```

---

## 4. Stat Extractor (Phase 5 — passed to `rpg_engine.py apply-stats --json`)

Extract every mechanical change from the GM resolution narrative and dice results:
- **Player HP**: negative for damage, positive for healing. Translate descriptive words when numbers were omitted (`"fully healed"`/`"完全恢复"` → `+100`, `"minor scratch"`/`"轻微擦伤"` → `-2`, `"severe wound"`/`"严重/重击"` → `-10` or more). Watch for natural rest/sleep healing.
- **Temp HP**: positive `tempHpChange` (does NOT heal regular HP; engine keeps higher value and absorbs damage first).
- **Monsters & Teammates**: use EXACT tracked name. If defeated/slain/dead/collapsed/fallen (`死亡/被杀/被击败/倒下`), pass negative `hpChange` large enough to drop HP to `≤ 0`. Do NOT put `xpChange`, `attributes`, or `featGrant` on monsters/teammates.
- **XP**: positive `xpChange` (engine handles multi-level-up automatically at `level * (level + 1) * 500`, `+12` HP/maxHp, `+1` primary stat, recalculated AC with `level // 4`).
- **Attributes**: permanent integer changes to `str, dex, con, int, wis, cha, ac` (no 20 cap). Apply for explicit statements or strong earned growth (`+1` standard, `+2` extraordinary), negative for curses/drain.
- **Rare Feat Grant (`featGrant`)**: ONLY when the GM explicitly named and imparted a new ability/technique. Format: `{"name": "...", "description": "1-2 sentences flavor. Mechanical effect: ..."}`.
- **Extensions**: `inventoryAdd`, `inventoryRemove`, `conditionsAdd`, `conditionsRemove`.

### Cleanup Arrays (Phase 5b / 5b.5 / 5c)
- **`removeMonsters`**: remove aggressively if unmentioned & not fighting, party moved away, enemy fled, or encounter ended.
- **`saveMonsters`**: move an escaped/recurring foe to `saved` status so the GM can reintroduce them later.
- **`removeTeammates`**: only if clearly departed/fled/dismissed (defeated HP 0 is handled automatically by `hpChange`).
- **`removeNpcs`**: only when unambiguously left behind, departed, died, or major time skip.

```json
{
  "changes": [
    {
      "characterName": "Exact Name",
      "hpChange": -5,
      "tempHpChange": 0,
      "xpChange": 100,
      "attributes": { "str": 1 },
      "featGrant": { "name": "Feat Name", "description": "Flavor. Mechanical effect: ..." },
      "inventoryAdd": ["Silver Key"],
      "inventoryRemove": [],
      "conditionsAdd": ["poisoned"],
      "conditionsRemove": [],
      "reason": "brief summary"
    }
  ],
  "removeMonsters": [{ "name": "Exact Name", "reason": "fled" }],
  "saveMonsters": [{ "name": "Recurring Villain", "reason": "escaped for later" }],
  "removeTeammates": [{ "name": "Exact Name", "reason": "stayed behind" }],
  "removeNpcs": [{ "name": "Exact Name", "reason": "left the tavern" }]
}
```

---

## 5. Level-Up Feat Generator (triggered when `apply-stats` returns `levelUps[].needsFeatGeneration == true`)

### English
Generate **ONE** creative, evocative feat/ability tailored to the character's lore, class, and existing feats, then save it with:
`python engine/rpg_engine.py apply-stats --campaign <slug> --add-feat --json '{"characterName":"...","name":"...","description":"..."}'`

**Rules**:
- 1–2 sentences of narrative/flavor description followed immediately by the **concrete mechanical effect** immediately adjudicable by a GM.
- **Positive natural triggers only** (`"when you hit"`, `"when you make a STR check"`, `"when you are attacked"`). **NEVER** create inverted conditions like `"when you fail / miss DC X, treat as nat 20"`.
- **NO** per-combat resource counters, stacking states across rounds, or feats that modify other feats.
- Match power to character tier (ordinary: `+2` check / `+1d6` dmg / advantage on one roll type; legendary: advantage on all attacks / damage immunity).

### 中文
为升级角色生成 **1个** 符合其背景、职业和已有专长风格的创意专长，并用 `--add-feat` 保存。
- 1–2句叙事风格描写 + 清晰无歧义的具体机制效果。
- 触发条件必须正向自然（“当你命中目标时”“当你受到攻击时”），**严禁**“当你失败/未达到DC时视为自然20”这类逻辑反转条件。
- **不要**创建需要跨回合追踪使用次数、叠加状态或修改其他专长的专长。
