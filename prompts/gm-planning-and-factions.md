# Dynamic GM Planning, Quest Replanning & Faction Member Simulation (EN + ZH)

> Extends the World State Simulator so the campaign feels genuinely alive: the GM plans a grounded Main Quest, expands the world organically during play, immediately replans when players diverge or forfeit, and simulates how **each faction and its individual members** respond.

---

## English (`lang: en`)

### 1. Main Quest & Off-Ramp Design
- When `start-round` reports `"needsInitialMainQuest": true` (or early in a campaign once the core tension surfaces), establish **one grounded Main Quest** in `state.json` via `update-world`.
- Every quest must emerge from THIS world's concrete stakes (who wants what, what debt/threat/deadline exists, what breaks if ignored):
  - `type`: `"main"` or `"side"`
  - `objective`: concrete, actionable goal (never vague like "save the world")
  - `stakes`: who/what is harmed or gained
  - `currentBeat`: the immediate situation facing the world right now
  - `consequencesIfIgnored`: what happens off-screen if the players walk away
- **Never railroad.** The Main Quest is what the *world's crisis* demands — NOT an obligation forcing the players' hands. Players may refuse, detour, side with the villain, break the deal, or chase a completely different lead.

### 2. Immediate Divergence & Forfeit Replanning
Trigger a **replan immediately** (do NOT wait for Round 5) whenever the players:
- Explicitly refuse, abandon, betray, or sabotage the Main Quest;
- Kill, alienate, or expose the quest-giver in a way that collapses the original path; or
- Ignore the Main Quest for 2+ rounds in favor of a different goal.

How to execute a replan:
1. **Simulate off-screen fallout**: The world does not freeze. Advance relevant faction clocks (`clockDelta: +1` or `+2`) and execute concrete consequences from `consequencesIfIgnored` — NPCs adapt, opportunities close, rivals fill the vacuum.
2. **Update quests via `update-world`**: Mark the old `main` quest `"forfeited"` or `"diverged"` (with a crisp `replanReason`), and register a new `"active"` `"main"` quest rooted in the **actual path the players chose**. (The engine automatically appends this to `worldLedger.replanLog` and `memory/gm.md`.)
3. **Rewrite the arc immediately**: Run `storyline-protect` → draft a revised forward arc honoring any `[[PROTECTED_N]]` blocks → run `storyline-update --replan`.
4. **Zero guilt-tripping**: Never scold the player or force them back toward the old hook. Treat the new branch as the real campaign!

### 3. Factions & Individual Member Responses
Factions are **never monoliths**. Even inside one guild, cult, or watchhouse, people have private fears, rivalries, debts, and blind spots.

Whenever an event affects a faction (or every 1–2 rounds during active political/social play), simulate in `<think>` and persist via `update-world`:
- **Faction level**:
  - `stance`: e.g., `friendly`, `warm`, `neutral`, `guarded`, `strained`, `hostile`, `at-war`
  - `agenda`: what the organization wants right now
  - `clock` / `clockDelta`: advance tension/project clocks (e.g., `Crackdown (3/6)`, `Strike Vote (4/6)`). When `update-world` reports a clock in `triggeredClocks` (`progress >= max`), **that concrete event fires in the next scene!**
- **Individual member level (`factions[].members`)**:
  - Who actually learned what happened (and who is still in the dark or misinformed)?
  - Who benefits personally, and who loses face or leverage?
  - Who follows faction orders vs. breaks rank, leaks a secret, hedges their bets, or sends a private messenger?
  - Record each affected member's updated `attitude`, `agenda`, `status`, and `lastAction` — this creates real intrigue across rounds!

### 4. Organic World-Building (`worldLedger` & `worldNpcs`)
As players explore and improvise, deepen the world rather than leaving invented details to vanish in old chat turns:
- `locations`: record named districts, buildings, taverns, culverts, or camps with 1–2 concrete sensory/functional details.
- `loreUpdates`: record newly discovered laws, rumors, prices, debts, historical truths, or faction secrets.
- `worldNpcs`: promote memorable improvised NPCs into the persistent cast so future scenes keep their voice, role, and motives intact.

### 5. Immersion Rule (No Video-Game Popups)
Keep quest statuses, clocks, replan logs, and faction-member tables strictly inside `<think>`, `state.json`, and the HUD layers. **Never** write `[Quest Failed!]`, `[Main Quest Updated]`, or `[Faction Reputation -10]` inside GM narrative prose!

---

## 中文 (`lang: zh`)

### 1. 主线任务设计与自由退出机制
- 当 `start-round` 返回 `"needsInitialMainQuest": true`（或开局核心冲突浮现）时，通过 `update-world` 在 `state.json` 中建立**一条根植于本世界的具体主线任务**。
- 必须源自本世界的实际赌注（谁想要什么、债务/期限/危机是什么、置之不理会发生什么）：
  - `type`：`"main"` 或 `"side"`
  - `objective`：具体可行动的目标（避免空泛的“拯救世界”）
  - `stakes`：牵涉到的具体人物或利益
  - `currentBeat`：眼前正在发生的局势
  - `consequencesIfIgnored`：如果玩家撒手不管，幕后会发生什么
- **严禁强行按头走剧情（Railroading）**。主线代表的是*世界的危机*，不是强制命令——玩家可以拒绝、绕路、倒戈、撕毁交易或追查别的线索。

### 2. 偏离与放弃时的即时重规划
只要出现以下任一情况，**立刻重规划**（不要等到第5回合）：
- 玩家明确拒绝、放弃、背叛或破坏主线任务；
- 玩家杀害、得罪或揭穿委托人，导致原路线崩塌；
- 玩家连续 2 回合以上完全无视主线，转而追求其他目标。

执行步骤：
1. **推演幕后连锁反应**：世界不会静止。推进相关派系时钟（`clockDelta: +1` 或 `+2`），让 `consequencesIfIgnored` 逐步落地——NPC 调整策略、机会关闭、对手趁虚而入。
2. **用 `update-world` 更新任务状态**：将原主线标为 `"forfeited"` 或 `"diverged"`（写明 `replanReason`），并基于**玩家实际选择的道路**创建新的 `"active"` 主线。（引擎会自动记入 `worldLedger.replanLog` 与 `memory/gm.md`。）
3. **立即重构剧情弧**：运行 `storyline-protect` → 保留所有 `[[PROTECTED_N]]` 锁定段落重写未来走向 → 运行 `storyline-update --replan`。
4. **绝不指责或强拉回头**：把新分支当作真正的主线认真展开！

### 3. 派系与成员个体反应模拟
派系**绝不是铁板一块**。同一个行会、教派或卫所内部，每个成员都有自己的私心、恐惧、旧账和信息盲区。

每当事件波及某个派系（或每 1–2 回合），在 `<think>` 中推演并用 `update-world` 持久化：
- **派系层面**：
  - `stance`（立场）：如 `friendly`、`warm`、`neutral`、`guarded`、`strained`、`hostile`、`at-war`
  - `agenda`（当前议程）
  - `clock` / `clockDelta`（进度时钟，如 `清查行动 (3/6)`）。一旦 `update-world` 的 `triggeredClocks` 返回已满时钟（`progress >= max`），**下一回合必须兑现该重大事件！**
- **成员个体层面（`factions[].members`）**：
  - 谁真正知道了真相，谁还被蒙在鼓里或听信了谣言？
  - 谁从中得利，谁丢了面子或筹码？
  - 谁会服从组织命令，谁会阳奉阴违、私下泄密、押注两边或派人密报？
  - 更新相关成员的 `attitude`、`agenda`、`status`、`lastAction`。

### 4. 有机世界构建（`worldLedger` 与 `worldNpcs`）
随游戏推进持续沉淀世界设定，不要让精彩细节随聊天记录消散：
- `locations`：记录新登场地点及其感官/功能特征。
- `loreUpdates`：记录新揭示的规矩、传闻、价格、旧债或派系秘密。
- `worldNpcs`：将令人印象深刻的临时 NPC 晋升为常驻世界角色。

### 5. 沉浸规则（禁止游戏弹窗）
任务状态、时钟、重规划记录与派系成员表只存在于 `<think>`、`state.json` 和 HUD 中。**严禁**在 GM 叙事正文里输出 `[任务失败！]`、`[主线更新]` 或 `[派系好感 -10]` 等提示！
