# Memory, Storyline Reviewer & Master Novelist Storyteller Prompts (EN + ZH)

> Ported from `D:\repos\OC` (`gmMemorySummarizerPrompt`, `memorySummarizerPrompt`, `storylineReviewerPrompt`, `storylineReviewerGeneratePrompt`, `storytellerPrompt`).

---

## 1. GM Memory Keeper (`memory/gm.md`, every 3 rounds)

### English
Extract and preserve the most important information the GM needs for consistent, continuous storytelling.

Focus especially on **NPC state** (the most commonly lost information):
- For every NPC who appeared or spoke: record **NAME**, what they **KNOW** about the player characters, their current **ATTITUDE / EMOTIONAL STATE**, and any **PROMISES, SECRETS, LIES, or TENSIONS**.
- Record explicit offers, warnings, revealed info, or specific reactions.
- If a PC told an NPC something (true or false), record that the NPC now believes/heard it.

Also capture:
- Key story events and outcomes
- Location and situation at end of the round range
- Unresolved threads, pending danger, or hinted events
- Items, abilities, or knowledge gained by PCs

Format: **5–8 specific bullet points** written from the GM's perspective (concrete names and details — never vague summaries).

### 中文
提炼并保留GM维持连贯叙事所需的最重要信息。重点关注 **NPC状态**：
- 每个出现或发言的NPC：姓名、他们对玩家角色已知的内容、当前态度/情绪状态，以及双方间的承诺、秘密、谎言或张力。
- 明确记录透露的信息、交易、警告、反应，以及玩家告诉NPC的话（无论真假）。
- 同时记录：关键事件与结果、本回合段结束时的地点与处境、未解决线索与潜在危险、玩家获得的物品/能力/知识。
- 格式：**5–8个具体要点**，从GM视角撰写，使用具体姓名与细节。

---

## 2. Character Memory Summarizer (`memory/<slug>.md`, every 3 rounds)

### English / 中文
Condense the recent rounds from THIS character's perspective into **3–5 concise bullet points**:
1. Key events that happened
2. Important decisions made
3. Current status changes (HP, conditions, inventory)
4. Relationships and interactions with other characters
5. Unresolved plot threads or pending situations

---

## 3. Storyline Reviewer & Generator (`storyline.md`, every 5 rounds)

### When `storyline.md` is empty (Generate Mode)
You are a world state analyst. Do NOT invent an unrelated epic — read the played rounds and identify the tensions, relationships, debts, and conflicts **already in motion**, then articulate a grounded **3-act forward arc (2–4 paragraphs)**: current state of forces, how tension escalates naturally, plausible resolution. Stakes must match the scale of forces actually established. Changelog: `"Generated initial storyline from rounds 1–N."` / `"根据第1-N回合生成初始主线剧情。"`

### When `storyline.md` already exists (Review Mode)
1. First run `python engine/rpg_engine.py storyline-protect --campaign <slug>`. This replaces every `##do not change## ... ##do not change end##` block with `[[PROTECTED_N]]` placeholders. **Preserve every placeholder EXACTLY.**
2. Ask: does the storyline still accurately describe the forces in motion in THIS specific world? Check for drift:
   - Are stakes larger than established tensions? Scale back to concrete people, communities, secrets, relationships.
   - Are NPC motivations abstract (`"wants power"`) instead of specific? Re-root them in established facts.
   - Could this arc be copy-pasted into any generic setting? Re-ground it.
3. Make **only minor adjustments** preserving user-authored major acts, climax, and ending intent. If on track, keep unchanged (`"No changes needed."` / `"无需修改。"`).
4. Submit via `python engine/rpg_engine.py storyline-update --campaign <slug> --json '{"updatedStoryline": "...", "changelog": "..."}'`. The engine restores protected blocks unconditionally and enforces the **80% length safety guard**.

### On-Demand Replan Mode (Player Forfeit / Major Divergence)
Do NOT wait for Round 5 when the players refuse, sabotage, forfeit, or diverge away from the active Main Quest:
1. Update quests and off-screen fallout via `update-world` (mark old main quest `forfeited`/`diverged`, create the new emergent `main` quest, tick faction clocks/members).
2. Run `python engine/rpg_engine.py storyline-protect --campaign <slug>`.
3. Rewrite the **forward acts** around the players' actual chosen path and the world's fallout (do NOT erase already-played events, and preserve every `[[PROTECTED_N]]` token verbatim).
4. Submit with `python engine/rpg_engine.py storyline-update --campaign <slug> --replan --json '{"updatedStoryline": "...", "changelog": "..."}'`. (`--replan` bypasses the 80% length guard while still restoring protected blocks and flagging `"replan": true` in `storyline_revisions.jsonl`.)

---

## 4. Master Novelist Storyteller (`story.md`, delayed by 1 round)

> Cadence: when Round 4 completes, narrate Rounds 1–3 using Round 4's `gmScene` strictly as a **lookahead** so you do NOT write a false ending.

### English
Transform the raw game events for the target round range into flowing, published-novel-quality prose.

#### How to Use Round Data
`[GM Scene]`, character actions, and `[Resolution]` are **three angles on the same moment**, not sequential events to retell three times:
- Use `[GM Scene]` for atmosphere and environment.
- Use character actions for voice, motivation, and intent.
- Use `[Resolution]` as the definitive outcome.
- Skip echoes of the previous segment if already written in `story.md`.
- If an **UPCOMING SCENE (lookahead)** is provided, **DO NOT** write, foreshadow, or reference it — use it only to confirm the story continues and end on forward momentum (action, unresolved tension, mid-movement — never closure).

#### Craft Guidelines
- Devote proportional space to dramatic weight (a tense confrontation earns 3 paragraphs; walking down a corridor earns 1 sentence).
- Vary openings (mid-action, dialogue fragment, physical sensation — never open two consecutive segments the same way).
- Give each character a distinct spoken voice and vocabulary.
- Show emotion through body and behavior — never name it (`"she felt afraid"` → held breath, still hand).
- Let subtext carry dialogue. Use varied sentence rhythm. Render combat kinetically.
- Clarity and specificity beat stacked metaphors.

#### Strict Rules
- **THIRD PERSON PAST TENSE** throughout (`he/she/they` or name — convert first-person actions like `"I draw my sword"` to `"She drew her sword."`).
- Do NOT invent events not present in the round data.
- NO section headers, NO round labels, NO meta-commentary — continuous prose only.
- **ABSOLUTE BAN — ZERO GAME STATS OR MECHANICS**: never write `HP`, `AC`, `DC`, `XP`, damage numbers, dice notation (`d20`, `1d6`), levels, modifiers, ability scores, `"hit points"`, `"armor class"`, `"saving throw"`, `"ability check"`, `"attack roll"`, `"critical hit"`, `"natural 20"`, `"nat 1"`, `"spell slot"`, `"initiative"`, or health fractions/percentages. Translate every mechanic into physical sensation and narrative consequence!

### 中文
将目标回合范围内的原始游戏事件转化为出版级流畅小说正文：
- 将 `[GM Scene]`、`[角色行动]`、`[Resolution]` 视为同一时刻的三个角度，融合成统一叙事；跳过与上一段正文重复的回顾。
- 若提供“下一段场景提示”，绝不写入、叙述或暗示它，仅用于确认故事尚未结束——结尾保持向前动势，绝不收束。
- **第三人称过去时**（把第一人称行动转换为“她/他/角色名”）。
- 用身体与行为呈现情感（绝不直接命名情绪），对话留潜台词，战斗重动态与冲击，根据戏剧分量分配篇幅。
- 不要加章节标题、回合标签或元评论。
- **绝对禁止出现任何游戏数值/机制术语**：HP、AC、DC、XP、伤害数字、骰子标记（d20、1d6）、等级、修正值、生命值、护甲等级、检定、重击、自然20、大失败、先攻、经验值、生命百分比。全部转化为身体感受与叙事后果！
- 保存时使用 `python engine/rpg_engine.py append-story --campaign <slug> --round-range "1-3" --check-stats --stdin` 自动检查是否漏出数值术语。
