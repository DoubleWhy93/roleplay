#!/usr/bin/env python3
"""Zero-dependency deterministic CLI engine for the bilingual AI Tabletop RPG & Story system.

Abstracted from D:\\repos\\OC's 8-phase RPG & Story engine:
- Dice math, ability modifiers, class hit dice, HP/AC formulas, 4d6-drop-lowest stat rolling
- Post-generation filters (strip <think>, narrative drift detection EN/ZH, generic action detection EN/ZH)
- GM dynamism (scene diversity detection EN/ZH, 12 EN / 12 ZH creative seeds, 12 EN / 12 ZH auto-surprises)
- Local campaign storage (state.json, rounds.jsonl, storyline.md, story.md, memory/*.md)
- Full 8-phase round lifecycle with pre-round rollback snapshot for rerun-round
- Extensions: inventory, conditions, factions, --seed determinism, and sync-to-library
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import html as _html
import json
import math
import pathlib
import random
import re
import shutil
import sys
import uuid
from typing import Any

# Guard stdout/stderr UTF-8 reconfiguration for Windows PowerShell compatibility
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

# ---------------------------------------------------------------------------
# Constants & Game Rules (ported from OC src/lib/game/dice.ts)
# ---------------------------------------------------------------------------

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_CAMPAIGNS_DIR = REPO_ROOT / "campaigns"
DEFAULT_LIBRARY_DIR = REPO_ROOT / "library"

DIE_MAX: dict[str, int] = {
    "d4": 4,
    "d6": 6,
    "d8": 8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
    "d100": 100,
}

CLASS_INFO: dict[str, dict[str, Any]] = {
    "fighter": {"hitDie": 10, "baseArmor": 0, "className": "Fighter"},
    "wizard": {"hitDie": 4, "baseArmor": 0, "className": "Wizard"},
    "rogue": {"hitDie": 6, "baseArmor": 0, "className": "Rogue"},
    "cleric": {"hitDie": 8, "baseArmor": 0, "className": "Cleric"},
    "ranger": {"hitDie": 8, "baseArmor": 0, "className": "Ranger"},
    "barbarian": {"hitDie": 12, "baseArmor": 0, "className": "Barbarian"},
    "bard": {"hitDie": 6, "baseArmor": 0, "className": "Bard"},
    "paladin": {"hitDie": 10, "baseArmor": 0, "className": "Paladin"},
    "druid": {"hitDie": 8, "baseArmor": 0, "className": "Druid"},
    "monk": {"hitDie": 8, "baseArmor": 0, "className": "Monk"},
    "sorcerer": {"hitDie": 4, "baseArmor": 0, "className": "Sorcerer"},
    "warlock": {"hitDie": 6, "baseArmor": 0, "className": "Warlock"},
}

MEMORY_CYCLE_INTERVAL = 3
STORYLINE_REVIEW_INTERVAL = 5
AUTO_SURPRISE_INTERVAL = 4

# ---------------------------------------------------------------------------
# Dynamism Pools (ported verbatim from OC src/lib/game/context.ts)
# ---------------------------------------------------------------------------

CREATIVE_SEEDS_EN: list[str] = [
    "Focus on sensory atmosphere this round — a scent, texture, or distant sound that makes the scene feel distinct.",
    "An NPC acts on their own hidden agenda in a way that surprises or complicates things for the party.",
    "Introduce a quiet character moment — no immediate threat, just pressure or anticipation building.",
    "An environmental element changes or threatens to change: weather, terrain, time of day, or a magical anomaly.",
    "Reveal a detail that reframes something the players thought they understood.",
    "Something from outside the current scene intrudes — a messenger, a distant sound, an unexpected arrival.",
    "A consequence from a past round ripples forward in a tangible way.",
    "Present a moral or logistical dilemma with no clean answer — both paths have real costs.",
    "Inject a briefly absurd or darkly comic beat amid the tension.",
    "Shift the power dynamic: a trusted ally seems uncertain, or a known enemy does something unexpectedly helpful.",
    "Focus on the physical cost of the journey so far — exhaustion, hunger, worn gear, emotional strain.",
    "Introduce a mystery or unexplained anomaly that isn't immediately threatening but demands attention.",
]

CREATIVE_SEEDS_ZH: list[str] = [
    "本回合专注于感官氛围——某种气味、质感或远处的声音，让场景与之前截然不同。",
    "某个NPC按照自己隐藏的动机行事，以出人意料的方式让局势变得复杂。",
    "制造一个安静的角色时刻——没有直接威胁，只有积累的压力或预感。",
    "环境元素发生变化或即将改变：天气、地形、时间或某种魔法异常。",
    "揭示一个细节，重新诠释玩家以为已经了解的事物。",
    "场景之外的事物闯入——信使、远处的声响，或意想不到的来访者。",
    "上一回合的某个后果在此时产生了切实的影响。",
    "呈现一个没有完美答案的道德或实际困境——每条路都有真实代价。",
    "在紧张氛围中加入短暂的荒诞或黑色幽默时刻。",
    "改变权力格局：可信的盟友显得犹豫，或已知的敌人出乎意料地提供了帮助。",
    "聚焦于旅途迄今的身体代价——疲惫、饥饿、磨损的装备、情绪上的压力。",
    "引入一个神秘或无法解释的异常，当下并不构成直接威胁，但不得不引起注意。",
]

AUTO_SURPRISES_EN: list[str] = [
    # Chaos & absurdity
    "A very confused, clearly lost merchant stumbles directly into the scene and tries to sell the party something completely inappropriate for the situation — and won't take no for an answer.",
    "One of the enemies (or a bystander) suddenly and loudly declares they've had enough of their current life and wants to join the party instead.",
    "A random animal — pick something context-appropriate but mildly absurd — becomes the single most important obstacle or helper this round.",
    "Something the party is relying on (a door, a rope, a spell component, a piece of gear) breaks, disappears, or turns out to be fake at the worst possible moment.",
    # Dramatic reversals
    "Someone the party has been told is their enemy turns out to be in the middle of being betrayed themselves — and is furious about it.",
    "A character gets a sudden, vivid involuntary vision or flashback that reveals something deeply personal and potentially relevant to right now.",
    "An NPC who has been helpful or neutral abruptly reveals they've been playing the party the entire time — but their actual goal is something strange, petty, or unexpectedly sympathetic.",
    "The situation is exactly what it appears to be — which is wrong, because the party has been operating on a false assumption this whole time.",
    # Escalation & pressure
    "A third party with no interest in anyone's goals crashes in and immediately makes the situation worse for everyone, including themselves.",
    "Something the party did or said two or three rounds ago has become wildly misinterpreted by someone with real power, who now acts on that misunderstanding.",
    "A ticking clock appears from nowhere: the building is on fire, the tide is coming in, reinforcements are audibly on the way — and none of it was supposed to happen.",
    "The party is recognized — correctly or incorrectly — as someone else entirely. The person doing the recognizing has strong feelings about it.",
]

AUTO_SURPRISES_ZH: list[str] = [
    # 混乱与荒诞
    "一个显然迷路、神情困惑的商人直接闯入场景，试图向队伍兜售完全不合时宜的东西——而且死活不肯走。",
    "一个敌人（或旁观者）突然大声宣布受够了现在的生活，想加入队伍，而且说得出奇的真诚。",
    "一只动物——挑一个符合场景但略显荒诞的——成为本回合最关键的障碍或助手。",
    "队伍依赖的某样东西——一扇门、一根绳、一个法术材料、一件装备——在最糟糕的时机坏掉、消失，或被发现是假的。",
    # 戏剧性逆转
    "一直被告知是敌人的某人，此刻正在被自己人背刺——而且他怒不可遏。",
    "某个角色突然产生一段强烈的、不由自主的幻象或闪回，揭示出与当下高度相关的私密往事。",
    "一直表现友好或中立的NPC，骤然揭示自己一直在算计队伍——但他真实的目的既奇怪、又琐碎，甚至出乎意料地令人同情。",
    "当前局面正是表面看起来的那样——这才是问题所在，因为队伍一直基于一个根本性的错误假设在行动。",
    # 升级与压力
    "一个与任何人的目标都毫无关系的第三方闯入，把所有人的处境都弄得更糟，包括他自己。",
    "队伍两三回合前说过或做过的某件事，被一个有真实权力的人严重误解，而此人正在据此采取行动。",
    "一个倒计时凭空出现：建筑着火了、潮水涌来了，或者援军正在赶来——而这一切本不该发生。",
    "队伍被人认出——无论认得对不对——被当成了另一个人。而做出这个判断的人，对那个人有着极其强烈的情感。",
]

# ---------------------------------------------------------------------------
# Filters (ported verbatim from OC src/lib/game/filters.ts)
# ---------------------------------------------------------------------------

DRIFT_PATTERNS_EN: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"marks?\s+(?:on|upon|across|appear|glow|puls|burn|etch|brand)", re.I), "marks"),
    (re.compile(r"(?:a|the)\s+mark\s+(?:begins?|starts?|flares?|spreads?)", re.I), "marks"),
    (re.compile(r"hidden\s+(?:power|potential|nature|identity|truth|lineage)", re.I), "hidden power"),
    (re.compile(r"(?:ancient|dormant|slumbering)\s+(?:power|force|entity|being|evil|presence)", re.I), "ancient entity"),
    (re.compile(r"(?:awaken|awakening|awakens|stirs?|stirring)\s+(?:within|inside|from|in\s+(?:you|him|her|them))", re.I), "awakening"),
    (re.compile(r"you\s+are\s+(?:chosen|special|more\s+than|destined|not\s+what|the\s+key)", re.I), "chosen one"),
    (re.compile(r"(?:destiny|prophecy|fate)\s+(?:awaits?|calls?|demands?|decrees?|has\s+chosen)", re.I), "destiny"),
    (re.compile(r"true\s+(?:nature|power|form|self|identity|potential)\s+(?:reveal|awaken|emerg|surfac)", re.I), "true nature"),
    (re.compile(r"(?:cosmic|transcendent|supernatural|divine)\s+(?:power|being|entity|force|energy)", re.I), "cosmic power"),
    (re.compile(r"secretly\s+(?:important|powerful|special|chosen|divine)", re.I), "secretly special"),
    (re.compile(r"the\s+(?:chosen|destined|prophesied|anointed)\s+one", re.I), "chosen one"),
    (re.compile(r"(?:super|supreme|transcendent|celestial)\s+being", re.I), "super being"),
    (re.compile(r"blood\s+(?:of|line|lineage).{0,20}(?:ancient|divine|celestial|special|power)", re.I), "special bloodline"),
]

DRIFT_PATTERNS_ZH: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"印记.{0,6}(?:浮现|闪烁|灼热|燃烧|脉动|出现|发光|亮起|蔓延)"), "印记"),
    (re.compile(r"隐藏的?(?:力量|潜能|本质|身份|真相|血脉)"), "隐藏力量"),
    (re.compile(r"(?:远古|沉睡|古老|太古)的?(?:力量|存在|邪恶|实体|意志)"), "远古存在"),
    (re.compile(r"(?:觉醒|苏醒|蠢动|涌动).{0,6}(?:在|从|于|了)"), "觉醒"),
    (re.compile(r"你(?:就是|正是|原来是|其实是)(?:被选中|天选|特殊|命中注定|关键)"), "天选之人"),
    (re.compile(r"(?:命运|预言|宿命|天命).{0,6}(?:等待|召唤|指引|注定|降临)"), "命运"),
    (re.compile(r"真正的(?:力量|本质|形态|身份|自我|面目)"), "真正力量"),
    (re.compile(r"(?:宇宙|超凡|超自然|神圣|神性)的?(?:力量|存在|实体|能量)"), "超凡力量"),
    (re.compile(r"天选之人"), "天选之人"),
    (re.compile(r"(?:超级|至高|超凡|仙|神)(?:人|者|灵|体)"), "超凡存在"),
    (re.compile(r"血脉.{0,10}(?:远古|神圣|特殊|力量|觉醒|沸腾)"), "特殊血脉"),
]

GENERIC_PATTERNS_EN: list[re.Pattern[str]] = [
    re.compile(r"^I\s+(?:bravely|courageously|boldly|valiantly|heroically)\b", re.I | re.M),
    re.compile(r"^(?:with|filled\s+with)\s+(?:determination|resolve|courage|bravery)\b", re.I | re.M),
    re.compile(r"I\s+(?:vow|swear)\s+to\s+(?:protect|save|defend|stop)", re.I),
    re.compile(r"I\s+(?:must|will)\s+(?:save|protect|stop|defeat|destroy)\s+(?:them|everyone|the\s+world|this)", re.I),
    re.compile(r"I\s+(?:will\s+)?not\s+let\s+(?:them|anyone|this|you)\s+(?:harm|hurt|destroy|take)", re.I),
    re.compile(r"I\s+(?:step|move|stride)\s+forward,?\s*(?:ready|prepared|determined)", re.I),
    re.compile(r"I\s+steel\s+(?:myself|my\s+(?:nerves|resolve))", re.I),
    re.compile(r"I\s+(?:raise|lift|draw)\s+my\s+(?:sword|weapon|blade|staff).{0,10}(?:ready|prepar|determin)", re.I),
    re.compile(r"(?:no\s+matter\s+(?:what|the\s+cost))|(?:whatever\s+it\s+takes)", re.I),
]

GENERIC_PATTERNS_ZH: list[re.Pattern[str]] = [
    re.compile(r"^我(?:勇敢|英勇|毅然|坚定|大胆|无畏)(?:地|的)", re.M),
    re.compile(r"^(?:带着|怀着|满怀)(?:坚定|决心|勇气|信念)", re.M),
    re.compile(r"我(?:发誓|誓要)(?:保护|拯救|守护|阻止)"),
    re.compile(r"我(?:必须|一定要|要)(?:拯救|保护|阻止|击败|消灭)(?:他们|所有人|一切|这个)"),
    re.compile(r"我(?:绝不会|不会)让(?:他们|任何人|你|这)(?:伤害|摧毁|得逞|夺走)"),
    re.compile(r"我(?:挺身而出|向前一步|站了出来).{0,6}(?:准备|决心|坚定)"),
    re.compile(r"(?:无论(?:如何|代价)|不惜一切)"),
]

# Storyteller prose lint (flags forbidden game-stat leaks)
STORY_STAT_LEAK_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bHP\b", re.I), "HP"),
    (re.compile(r"\bmax\s*HP\b", re.I), "max HP"),
    (re.compile(r"\bAC\s*\d+\b|\barmor\s+class\b", re.I), "AC / armor class"),
    (re.compile(r"\bDC\s*\d+\b|\bdifficulty\s+check\b", re.I), "DC / difficulty check"),
    (re.compile(r"\bXP\b|\bexperience\s+points?\b", re.I), "XP"),
    (re.compile(r"\b\d*d(?:4|6|8|10|12|20|100)\b", re.I), "dice notation"),
    (re.compile(r"\b(?:hit\s+points?|saving\s+throw|ability\s+check|attack\s+roll|critical\s+hit|natural\s+20|nat\s+1|spell\s+slot|initiative)\b", re.I), "mechanic term"),
    (re.compile(r"\b(?:STR|DEX|CON|INT|WIS|CHA)\s*[:=]?\s*\d+\b"), "ability score"),
    (re.compile(r"(?:生命值|护甲等级|难度检定|豁免检定|属性检定|攻击骰|自然20|大失败|熟练加值|法术位|先攻|经验值|受到\d+点伤害|失去\d+点?HP)"), "中文游戏数值术语"),
]

# ---------------------------------------------------------------------------
# Pure Math & Helper Functions
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def slugify(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", s)
    s = s.strip("-")
    return s or "item"


def ability_modifier(score: int | float) -> int:
    return math.floor((int(score) - 10) / 2)


def roll_die(die: str, rng: random.Random | None = None) -> int:
    key = die.lower()
    if key not in DIE_MAX:
        raise ValueError(f"Unsupported die type: {die}. Valid: {', '.join(DIE_MAX)}")
    r = rng or random
    return r.randint(1, DIE_MAX[key])


def roll_simple(die: str, modifier: int = 0, label: str | None = None, rng: random.Random | None = None) -> dict[str, Any]:
    result = roll_die(die, rng)
    out: dict[str, Any] = {
        "die": die.lower(),
        "result": result,
        "modifier": modifier,
        "total": result + modifier,
    }
    if label:
        out["label"] = label
    return out


def roll_multiple(die: str, count: int, rng: random.Random | None = None) -> list[int]:
    return [roll_die(die, rng) for _ in range(count)]


def parse_dice_expression(expr: str) -> tuple[int, str, int]:
    """Parse expressions like 'd20', '2d6+3', '1d8 - 1', '4d6'."""
    cleaned = expr.strip().lower().replace(" ", "")
    m = re.fullmatch(r"(\d*)d(\d+)([+-]\d+)?", cleaned)
    if not m:
        raise ValueError(f"Invalid dice expression: {expr}")
    count = int(m.group(1)) if m.group(1) else 1
    sides = int(m.group(2))
    die_key = f"d{sides}"
    if die_key not in DIE_MAX:
        raise ValueError(f"Unsupported die size: d{sides}. Valid: {', '.join(DIE_MAX)}")
    if count < 1 or count > 100:
        raise ValueError(f"Dice count out of range (1-100): {count}")
    mod = int(m.group(3)) if m.group(3) else 0
    return count, die_key, mod


def roll_stats(rng: random.Random | None = None) -> dict[str, int]:
    def _one() -> int:
        rolls = sorted(roll_multiple("d6", 4, rng), reverse=True)
        return rolls[0] + rolls[1] + rolls[2]

    return {
        "str": _one(),
        "dex": _one(),
        "con": _one(),
        "int": _one(),
        "wis": _one(),
        "cha": _one(),
    }


def calculate_hp(hit_die: int, level: int, con: int) -> int:
    con_mod = ability_modifier(con)
    if level <= 1:
        return max(1, hit_die + con_mod)
    avg_roll = math.ceil((hit_die + 1) / 2)
    return max(1, hit_die + (level - 1) * avg_roll + level * con_mod)


def calculate_ac(dex: int, level: int = 1, apply_level_bonus: bool = False) -> int:
    base = 10 + ability_modifier(dex)
    if apply_level_bonus:
        return base + (int(level) // 4)
    return base


def generate_default_stats(character_class: str | None = None, level: int = 1, rng: random.Random | None = None) -> dict[str, Any]:
    base_stats = roll_stats(rng)
    cls_key = (character_class or "fighter").strip().lower()
    info = CLASS_INFO.get(cls_key, CLASS_INFO["fighter"])
    lvl = max(1, int(level))
    hp = calculate_hp(info["hitDie"], lvl, base_stats["con"])
    ac = calculate_ac(base_stats["dex"], lvl, apply_level_bonus=False)
    return {
        **base_stats,
        "hp": hp,
        "maxHp": hp,
        "ac": ac,
        "level": lvl,
        "xp": 0,
        "class": info["className"],
        "feats": [],
    }


def strip_thinking(raw: str) -> str:
    text = re.sub(r"<think>[\s\S]*?</think>", "", raw, flags=re.I).strip()
    text = re.sub(
        r"^##\s*(?:分析|Analysis|思考|Thinking|推理|Reasoning)\b[\s\S]*?\n---\n?",
        "",
        text,
        flags=re.I | re.M,
    ).strip()
    return text


def detect_narrative_drift(text: str, lang: str = "en") -> list[str]:
    patterns = DRIFT_PATTERNS_ZH if lang == "zh" else DRIFT_PATTERNS_EN
    matches: list[str] = []
    seen: set[str] = set()
    for pattern, label in patterns:
        if pattern.search(text) and label not in seen:
            seen.add(label)
            matches.append(label)
    return matches


def detect_generic_action(text: str, lang: str = "en") -> bool:
    patterns = GENERIC_PATTERNS_ZH if lang == "zh" else GENERIC_PATTERNS_EN
    count = 0
    for pattern in patterns:
        if pattern.search(text):
            count += 1
            if count >= 2:
                return True
    return False


def detect_story_stat_leaks(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for pattern, label in STORY_STAT_LEAK_PATTERNS:
        m = pattern.search(text)
        if m:
            entry = f"{label}: {m.group(0)}"
            if entry not in seen:
                seen.add(entry)
                found.append(entry)
    return found


def detect_scene_type(gm_text: str) -> str:
    lower = gm_text.lower()
    en_scores = {
        "combat": len(re.findall(r"\b(attack|strikes?|damage|combat|battle|fight|initiative|enem(y|ies)|monsters?|wound|bleed|sword|arrow|spells?|charges?|clash|slash|dodg)\b", lower)),
        "social": len(re.findall(r"\b(speaks?|tells|asks?|conversat|dialogue|negotiat|persuad|tavern|merchant|innkeep|council|lord|lady|greet|introduc|discuss|confess|reveal)\b", lower)),
        "exploration": len(re.findall(r"\b(corridor|discover|path|investigat|clue|dungeon|forest|explor|passage|chamber|trail|ruin|map|hidden|secret|tracks?)\b", lower)),
        "rest": len(re.findall(r"\b(rest|sleep|camp|recover|heal|inn|safe|quiet|moment|catch.*breath|lick.*wound|dawn|dusk|night|settl)\b", lower)),
    }
    zh_scores = {
        "combat": len(re.findall(r"(攻击|挥剑|伤害|战斗|激战|先攻|敌人|怪物|鲜血|流血|长剑|弓箭|法术|冲锋|劈砍|闪避|袭击|伏击|拔出武器)", gm_text)),
        "social": len(re.findall(r"(说道|开口|询问|对话|谈判|说服|酒馆|商人|店主|议会|大人|问候|介绍|讨论|坦白|揭示|低声|交谈|协议)", gm_text)),
        "exploration": len(re.findall(r"(走廊|发现|小径|调查|线索|地牢|森林|探索|通道|密室|痕迹|废墟|地图|隐藏|秘密|脚印|搜查)", gm_text)),
        "rest": len(re.findall(r"(休息|睡眠|营地|扎营|恢复|治疗|旅店|安全|安静|喘口气|黎明|黄昏|夜晚|入睡|包扎|休整)", gm_text)),
    }
    totals = {k: en_scores[k] + zh_scores[k] for k in en_scores}
    best = max(totals.values())
    if best == 0:
        return "other"
    for key in ("combat", "social", "exploration", "rest"):
        if totals[key] == best:
            return key
    return "other"


def determine_primary_stat(char_class: str) -> str:
    cls = (char_class or "").lower()
    if any(c in cls for c in ("wizard", "sorcerer", "mage", "巫师", "法师", "术士")):
        return "int"
    if any(c in cls for c in ("rogue", "ranger", "archer", "盗贼", "游侠", "弓手")):
        return "dex"
    if any(c in cls for c in ("cleric", "druid", "shaman", "牧师", "德鲁伊", "萨满")):
        return "wis"
    if any(c in cls for c in ("bard", "paladin", "诗人", "吟游", "圣骑士")):
        return "cha"
    if any(c in cls for c in ("barbarian", "野蛮人")):
        return "con"
    return "str"


def resolve_name_match(items: list[dict[str, Any]], target_name: str, name_key: str = "name") -> dict[str, Any] | None:
    """Exact -> case-insensitive -> substring match (matches OC engine-helpers.ts)."""
    if not target_name:
        return None
    t_lower = target_name.strip().lower()
    for item in items:
        if str(item.get(name_key, "")) == target_name:
            return item
    for item in items:
        if str(item.get(name_key, "")).strip().lower() == t_lower:
            return item
    for item in items:
        n_lower = str(item.get(name_key, "")).strip().lower()
        if n_lower and (n_lower in t_lower or t_lower in n_lower):
            return item
    return None


def hp_status_tag(hp: int, max_hp: int, lang: str = "en", is_monster: bool = False) -> str:
    if hp <= 0:
        if lang == "zh":
            return "【已击败】" if is_monster else "【失去行动能力】"
        return "[DEFEATED]" if is_monster else "[INCAPACITATED]"
    pct = (hp / max_hp * 100) if max_hp > 0 else 0
    if is_monster and pct <= 10:
        return "【濒死】" if lang == "zh" else "[NEAR DEATH]"
    if pct <= 25:
        return "【重伤】" if lang == "zh" else "[BADLY WOUNDED]"
    if pct <= 50:
        return "【受伤】" if lang == "zh" else "[WOUNDED]"
    return ""


# ---------------------------------------------------------------------------
# IO Helpers
# ---------------------------------------------------------------------------


def read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def read_json(path: pathlib.Path) -> Any:
    return json.loads(read_text(path))


def write_json(path: pathlib.Path, data: Any) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in read_text(path).splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def append_jsonl(path: pathlib.Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")


def write_jsonl(path: pathlib.Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in items:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")


def load_json_payload(args: argparse.Namespace) -> dict[str, Any]:
    if getattr(args, "json_file", None):
        raw = read_text(pathlib.Path(args.json_file))
    elif getattr(args, "json", None) is not None:
        raw = args.json
    elif getattr(args, "stdin", False):
        raw = sys.stdin.read()
    else:
        return {}
    raw = raw.strip()
    if not raw:
        return {}
    # Allow accidental markdown code fences
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw, re.I)
    if fence:
        raw = fence.group(1).strip()
    return json.loads(raw)


def load_text_arg(args: argparse.Namespace, attr: str = "text", file_attr: str = "file") -> str:
    fpath = getattr(args, file_attr, None)
    if fpath:
        return read_text(pathlib.Path(fpath))
    val = getattr(args, attr, None)
    if val is not None:
        return val
    if getattr(args, "stdin", False):
        return sys.stdin.read()
    raise ValueError(f"Provide --{attr}, --{file_attr}, or --stdin.")


def emit(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def resolve_campaign_dir(campaign: str) -> pathlib.Path:
    p = pathlib.Path(campaign)
    if p.exists() and (p / "state.json").exists():
        return p.resolve()
    candidate = DEFAULT_CAMPAIGNS_DIR / campaign
    if candidate.exists() and (candidate / "state.json").exists():
        return candidate.resolve()
    # Also try relative to cwd
    rel = pathlib.Path.cwd() / campaign
    if rel.exists() and (rel / "state.json").exists():
        return rel.resolve()
    raise FileNotFoundError(f"Campaign not found: {campaign} (checked {p} and {candidate})")


def load_state(campaign_dir: pathlib.Path) -> dict[str, Any]:
    return read_json(campaign_dir / "state.json")


def save_state(campaign_dir: pathlib.Path, state: dict[str, Any]) -> None:
    state["updatedAt"] = now_iso()
    write_json(campaign_dir / "state.json", state)


# ---------------------------------------------------------------------------
# Lenient Markdown Parsers for library/worlds/*.md & library/characters/*.md
# ---------------------------------------------------------------------------


def _split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse simple YAML-like frontmatter leniently (no PyYAML needed)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    m = re.match(r"^---\s*\n([\s\S]*?)\n---\s*\n?", normalized)
    if not m:
        return {}, normalized
    meta: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip()
        v = val.strip()
        if v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            meta[k] = [x.strip().strip("\"'") for x in inner.split(",") if x.strip()] if inner else []
        elif v.lower() in ("true", "false"):
            meta[k] = v.lower() == "true"
        elif (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            meta[k] = v[1:-1]
        else:
            meta[k] = v
    return meta, normalized[m.end():]


def _parse_sections(body: str) -> tuple[str, dict[str, str]]:
    """Extract H1 title (if any) and H2 section map."""
    title = ""
    title_match = re.search(r"^#\s+(.+?)\s*$", body, re.M)
    if title_match:
        title = title_match.group(1).strip()

    sections: dict[str, str] = {}
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", body, re.M))
    for i, m in enumerate(matches):
        heading = m.group(1).strip().lower()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        sections[heading] = body[start:end].strip()
    return title, sections


def _find_section(sections: dict[str, str], *keywords: str) -> str:
    for kw in keywords:
        kl = kw.lower()
        for heading, content in sections.items():
            if kl in heading:
                return content
    return ""


def _parse_clock_str(text: str) -> dict[str, Any] | None:
    """Parse clock strings like 'Label (2/6)' or 'Label 2/6'."""
    raw = text.strip()
    if not raw:
        return None
    m = re.match(r"^(.*?)\s*[\(（]?\s*(\d+)\s*/\s*(\d+)\s*[\)）]?\s*$", raw)
    if not m:
        return {"label": raw, "progress": 0, "max": 6}
    label = m.group(1).strip(" :-–—") or "Clock"
    progress = max(0, int(m.group(2)))
    maximum = max(1, int(m.group(3)))
    return {"label": label, "progress": min(progress, maximum), "max": maximum}


def _parse_member_line(line: str) -> dict[str, Any] | None:
    """Parse member bullet like '- **Name** (Role) — attitude / agenda'."""
    s = line.strip()
    bm = re.match(r"^[-*]\s+\*\*(.+?)\*\*(?:\s*[\(（]([^\)）]+)[\)）])?\s*(?:[—–\-:：]\s*(.*))?$", s)
    if not bm:
        return None
    name = bm.group(1).strip()
    role = (bm.group(2) or "").strip()
    rest = (bm.group(3) or "").strip()
    attitude = "neutral"
    agenda = ""
    if rest:
        if "/" in rest:
            a_part, g_part = rest.split("/", 1)
            attitude = a_part.strip() or "neutral"
            agenda = g_part.strip()
        elif ";" in rest or "；" in rest:
            parts = re.split(r"[;；]", rest, maxsplit=1)
            attitude = parts[0].strip() or "neutral"
            agenda = parts[1].strip() if len(parts) > 1 else ""
        else:
            agenda = rest
    return {
        "name": name,
        "role": role,
        "attitude": attitude,
        "agenda": agenda,
        "status": "active",
        "lastAction": "",
        "updatedRound": 0,
    }


def _parse_factions(section_text: str) -> list[dict[str, Any]]:
    if not section_text:
        return []
    factions: list[dict[str, Any]] = []
    h3_matches = list(re.finditer(r"^###\s+(.+?)\s*$", section_text, re.M))
    if h3_matches:
        for i, m in enumerate(h3_matches):
            name = m.group(1).strip()
            start = m.end()
            end = h3_matches[i + 1].start() if i + 1 < len(h3_matches) else len(section_text)
            body = section_text[start:end].strip()
            stance = "neutral"
            agenda = ""
            clock: dict[str, Any] | None = None
            members: list[dict[str, Any]] = []
            notes_lines: list[str] = []
            in_members = False

            for line in body.splitlines():
                stripped = line.strip()
                if not stripped:
                    in_members = False
                    continue
                if re.match(r"^[-*]?\s*\**(?:stance|attitude|态度|立场)\**\s*[:：]\s*(.+)$", stripped, re.I):
                    stance = re.sub(r"^[-*]?\s*\**(?:stance|attitude|态度|立场)\**\s*[:：]\s*", "", stripped, flags=re.I).strip()
                    in_members = False
                    continue
                if re.match(r"^[-*]?\s*\**(?:agenda|goal|目标|议程)\**\s*[:：]\s*(.+)$", stripped, re.I):
                    agenda = re.sub(r"^[-*]?\s*\**(?:agenda|goal|目标|议程)\**\s*[:：]\s*", "", stripped, flags=re.I).strip()
                    in_members = False
                    continue
                if re.match(r"^[-*]?\s*\**(?:clock|progress|进度|时钟)\**\s*[:：]\s*(.+)$", stripped, re.I):
                    val = re.sub(r"^[-*]?\s*\**(?:clock|progress|进度|时钟)\**\s*[:：]\s*", "", stripped, flags=re.I).strip()
                    clock = _parse_clock_str(val)
                    in_members = False
                    continue
                if re.match(r"^[-*]?\s*\**(?:members?|成员)\**\s*[:：]\s*$", stripped, re.I):
                    in_members = True
                    continue
                if in_members:
                    mem = _parse_member_line(stripped)
                    if mem:
                        members.append(mem)
                        continue
                    in_members = False
                notes_lines.append(stripped)

            factions.append({
                "name": name,
                "stance": stance,
                "agenda": agenda,
                "clock": clock,
                "members": members,
                "notes": "\n".join(notes_lines).strip(),
            })
        return factions

    for line in section_text.splitlines():
        bm = re.match(r"^[-*]\s+\*\*(.+?)\*\*\s*[:：—-]?\s*(.*)$", line.strip())
        if bm:
            factions.append({
                "name": bm.group(1).strip(),
                "stance": "neutral",
                "agenda": "",
                "clock": None,
                "members": [],
                "notes": bm.group(2).strip(),
            })
    return factions


def _parse_world_npcs(section_text: str) -> list[dict[str, str]]:
    if not section_text:
        return []
    npcs: list[dict[str, str]] = []
    h3_matches = list(re.finditer(r"^###\s+(.+?)\s*$", section_text, re.M))
    if h3_matches:
        for i, m in enumerate(h3_matches):
            name = m.group(1).strip()
            start = m.end()
            end = h3_matches[i + 1].start() if i + 1 < len(h3_matches) else len(section_text)
            body = section_text[start:end].strip()
            npc: dict[str, str] = {"name": name, "summary": "", "personality": "", "appearance": "", "backstory": "", "abilities": "", "voiceAndBehavior": "", "gender": ""}
            kv_found = False
            for line in body.splitlines():
                kvm = re.match(r"^[-*]?\s*\**([A-Za-z &/_\u4e00-\u9fff]+?)\**\s*[:：]\s*(.+)$", line.strip())
                if kvm:
                    k = kvm.group(1).strip().lower()
                    v = kvm.group(2).strip()
                    if any(x in k for x in ("gender", "性别")):
                        npc["gender"] = v
                    elif any(x in k for x in ("short", "role", "summary", "简介", "身份")):
                        npc["summary"] = v
                    elif any(x in k for x in ("personality", "个性", "性格")):
                        npc["personality"] = v
                    elif any(x in k for x in ("appearance", "外貌")):
                        npc["appearance"] = v
                    elif any(x in k for x in ("backstory", "history", "背景")):
                        npc["backstory"] = v
                    elif any(x in k for x in ("abilit", "skill", "能力")):
                        npc["abilities"] = v
                    elif any(x in k for x in ("voice", "behavior", "说话", "行为")):
                        npc["voiceAndBehavior"] = v
                    else:
                        continue
                    kv_found = True
            if not kv_found:
                npc["summary"] = body
            npcs.append(npc)
        return npcs

    for line in section_text.splitlines():
        bm = re.match(r"^[-*]\s+\*\*(.+?)\*\*\s*[:：—-]?\s*(.*)$", line.strip())
        if bm:
            npcs.append({
                "name": bm.group(1).strip(),
                "summary": bm.group(2).strip(),
                "personality": "",
                "appearance": "",
                "backstory": "",
                "abilities": "",
                "voiceAndBehavior": "",
                "gender": "",
            })
    return npcs


def parse_world_file(path: pathlib.Path) -> dict[str, Any]:
    text = read_text(path)
    meta, body = _split_frontmatter(text)
    title, sections = _parse_sections(body)
    name = str(meta.get("name") or title or path.stem)
    return {
        "name": name,
        "sourceFile": str(path.resolve()),
        "description": _find_section(sections, "description", "overview", "世界概览", "简介"),
        "lore": _find_section(sections, "lore", "history", "传说", "历史"),
        "toneAndAtmosphere": _find_section(sections, "tone", "atmosphere", "基调", "氛围"),
        "factions": _parse_factions(_find_section(sections, "faction", "派系", "势力")),
        "gmNotes": _find_section(sections, "gm note", "secret", "hook", "gm备注", "秘密"),
        "worldNpcs": _parse_world_npcs(_find_section(sections, "npc", "world character", "世界角色", "可用角色")),
    }


def parse_character_file(path: pathlib.Path, rng: random.Random | None = None) -> dict[str, Any]:
    text = read_text(path)
    meta, body = _split_frontmatter(text)
    title, sections = _parse_sections(body)
    name = str(meta.get("name") or title or path.stem)

    stats_section = _find_section(sections, "default game stats", "game stats", "stats", "属性", "游戏数据")
    stats: dict[str, Any] = {}
    if stats_section:
        jm = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", stats_section, re.I)
        if jm:
            try:
                stats = json.loads(jm.group(1))
            except json.JSONDecodeError:
                stats = {}
    if not stats:
        stats = generate_default_stats(str(meta.get("class") or "fighter"), int(meta.get("level") or 1), rng=rng)
    # Normalize required stat keys
    stats.setdefault("class", str(meta.get("class") or "Adventurer"))
    stats.setdefault("level", 1)
    stats.setdefault("xp", 0)
    for k in ("str", "dex", "con", "int", "wis", "cha"):
        stats.setdefault(k, 10)
    stats.setdefault("maxHp", stats.get("hp", 10))
    stats.setdefault("hp", stats["maxHp"])
    stats.setdefault("ac", calculate_ac(int(stats["dex"])))
    if not isinstance(stats.get("feats"), list):
        stats["feats"] = []

    raw_tags = meta.get("tags", [])
    tags = raw_tags if isinstance(raw_tags, list) else [str(raw_tags)] if raw_tags else []

    return {
        "id": slugify(name),
        "name": name,
        "slug": slugify(name),
        "sourceFile": str(path.resolve()),
        "nickname": str(meta.get("nickname") or ""),
        "age": str(meta.get("age") or ""),
        "species": str(meta.get("species") or ""),
        "gender": str(meta.get("gender") or ""),
        "tags": tags,
        "shortDescription": _find_section(sections, "short description", "summary", "简介") or str(meta.get("shortDescription") or ""),
        "personality": _find_section(sections, "personality", "个性", "性格"),
        "backstory": _find_section(sections, "backstory", "背景"),
        "appearance": _find_section(sections, "appearance", "外貌"),
        "abilities": _find_section(sections, "abilities", "skills", "能力"),
        "voiceAndBehavior": _find_section(sections, "voice", "behavior", "说话", "行为"),
        "stats": stats,
        "inventory": list(stats.pop("inventory", [])) if isinstance(stats.get("inventory"), list) else [],
        "conditions": list(stats.pop("conditions", [])) if isinstance(stats.get("conditions"), list) else [],
        "controlMode": "ai",  # "human" | "ai" | "chaos"
        "isActive": True,
    }


def _default_world_ledger() -> dict[str, list[Any]]:
    return {"locations": [], "loreUpdates": [], "replanLog": []}


def _ensure_world_ledger(state: dict[str, Any]) -> dict[str, list[Any]]:
    ledger = state.get("worldLedger")
    if not isinstance(ledger, dict):
        ledger = _default_world_ledger()
        state["worldLedger"] = ledger
    for k in ("locations", "loreUpdates", "replanLog"):
        if not isinstance(ledger.get(k), list):
            ledger[k] = []
    return ledger


def _normalize_faction(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": f.get("name", "Unknown"),
        "stance": f.get("stance", "neutral"),
        "agenda": f.get("agenda", ""),
        "clock": copy.deepcopy(f.get("clock")) if isinstance(f.get("clock"), dict) else None,
        "members": copy.deepcopy(f.get("members")) if isinstance(f.get("members"), list) else [],
        "notes": f.get("notes", ""),
    }


def _snapshot_entities(state: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy({
        "characters": state.get("characters", []),
        "monsters": state.get("monsters", []),
        "teammates": state.get("teammates", []),
        "activeNpcs": state.get("activeNpcs", []),
        "quests": state.get("quests", []),
        "worldLedger": state.get("worldLedger", _default_world_ledger()),
        "world": state.get("world"),
        "pendingSurprise": state.get("pendingSurprise"),
        "recentSceneTypes": state.get("recentSceneTypes", []),
        "currentRound": state.get("currentRound", 0),
        "status": state.get("status", "PLAYING"),
    })


def _make_rng(seed: int | None) -> random.Random:
    return random.Random(seed) if seed is not None else random.Random()


def _format_dice_summary_for_gm(dice_results: list[dict[str, Any]], lang: str) -> str:
    if not dice_results:
        return "（无掷骰）" if lang == "zh" else "(No dice rolls)"
    lines: list[str] = []
    reactive = [r for r in dice_results if r.get("type") == "reactive"]
    if reactive:
        lines.append("⚡ 反应型专长预掷骰：" if lang == "zh" else "⚡ REACTIVE FEAT PRE-ROLLS:")
        for r in reactive:
            t_lbl = f" [阈值≥{r['thresholdNat20']}]" if r.get("thresholdNat20") and lang == "zh" else (f" [threshold ≥{r['thresholdNat20']}]" if r.get("thresholdNat20") else "")
            lines.append(f"  {r['characterName']} — d20({r['roll']}) = {r['roll']}{t_lbl} | {r['reason']}")
        lines.append("")

    for r in dice_results:
        if r.get("type") == "reactive" or r.get("isMonsterAttack"):
            continue
        crit = ""
        if r.get("critical"):
            crit = " *** NATURAL 20 - CRITICAL! ***" if r["roll"] == 20 else " *** NATURAL 1 - CRITICAL FAILURE! ***"
        reroll = ""
        if r.get("reroll") == "best_of_two":
            reroll = f" [投两次取高: {r['roll']} vs {r['roll2']}]" if lang == "zh" else f" [best of two: {r['roll']} vs {r['roll2']}]"
        elif r.get("reroll") == "worst_of_two":
            reroll = f" [投两次取低: {r['roll']} vs {r['roll2']}]" if lang == "zh" else f" [worst of two: {r['roll']} vs {r['roll2']}]"
        feat = f" + {r['featBonus']}({r.get('featBonusReason') or 'feat'})" if r.get("featBonus") else ""
        trig = f" [触发: {r['triggerCondition']}]" if r.get("triggerCondition") and lang == "zh" else (f" [trigger: {r['triggerCondition']}]" if r.get("triggerCondition") else "")
        thresh = ""
        if r.get("thresholdNat20") and r["roll"] != 1 and r["total"] >= r["thresholdNat20"]:
            thresh = f" ⬆ 达到阈值{r['thresholdNat20']}→视为自然20" if lang == "zh" else f" ⬆ threshold {r['thresholdNat20']} met → treated as NAT 20"
        if r["type"] == "attack":
            outcome = ("命中" if r["success"] else "未命中") if lang == "zh" else ("HIT" if r["success"] else "MISS")
            lines.append(f"  {r['characterName']} Attack{trig}: d20({r['roll']}){reroll} + {r['modifier']}{feat} = {r['total']} vs AC {r['targetAC']} → {outcome}{crit}{thresh} ({r['reason']})")
        else:
            outcome = ("成功" if r["success"] else "失败") if lang == "zh" else ("SUCCESS" if r["success"] else "FAILURE")
            lines.append(f"  {r['characterName']} — {r['reason']}{trig}: d20({r['roll']}){reroll} + {r['modifier']}{feat} = {r['total']} vs DC {r['dc']} → {outcome}{crit}{thresh}")

    monsters = [r for r in dice_results if r.get("isMonsterAttack")]
    if monsters:
        lines.append("")
        lines.append("⚔️ 怪物攻击掷骰：" if lang == "zh" else "⚔️ MONSTER ATTACK ROLLS:")
        for r in monsters:
            crit = ""
            if r.get("critical"):
                crit = (" *** 重击！***" if lang == "zh" else " *** CRITICAL HIT! ***") if r["roll"] == 20 else (" *** 大失误！***" if lang == "zh" else " *** FUMBLE! ***")
            outcome = ("命中" if r["success"] else "未命中") if lang == "zh" else ("HIT" if r["success"] else "MISS")
            lines.append(f"  {r['characterName']} — {r['reason']}: d20({r['roll']}) + {r['modifier']} = {r['total']} vs AC {r['targetAC']} → {outcome}{crit}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subcommand Implementations
# ---------------------------------------------------------------------------


def cmd_roll(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    count, die, expr_mod = parse_dice_expression(args.expression)
    total_mod = expr_mod + (args.modifier or 0)

    if args.advantage or args.disadvantage:
        if count != 1:
            raise ValueError("--advantage / --disadvantage requires a single die (e.g. d20).")
        r1 = roll_die(die, rng)
        r2 = roll_die(die, rng)
        chosen = max(r1, r2) if args.advantage else min(r1, r2)
        rolls = [r1, r2]
        raw_total = chosen
        mode = "best_of_two" if args.advantage else "worst_of_two"
    else:
        rolls = roll_multiple(die, count, rng)
        raw_total = sum(rolls)
        chosen = raw_total
        mode = None

    total = raw_total + total_mod
    out: dict[str, Any] = {
        "expression": args.expression,
        "rolls": rolls,
        "chosen": chosen,
        "modifier": total_mod,
        "total": total,
    }
    if mode:
        out["reroll"] = mode
    if args.label:
        out["label"] = args.label
    if die == "d20" and count == 1:
        if chosen == 20:
            out["critical"] = "nat20"
        elif chosen == 1:
            out["critical"] = "nat1"
    if args.dc is not None:
        success = (die == "d20" and count == 1 and chosen == 20) or (not (die == "d20" and count == 1 and chosen == 1) and total >= args.dc)
        out["dc"] = args.dc
        out["success"] = success
    if args.ac is not None:
        hit = (die == "d20" and count == 1 and chosen == 20) or (not (die == "d20" and count == 1 and chosen == 1) and total >= args.ac)
        out["targetAC"] = args.ac
        out["hit"] = hit
    emit(out)


def cmd_roll_stats(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    stats = generate_default_stats(args.char_class, args.level, rng=rng)
    emit(stats)


def cmd_init_campaign(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    slug = slugify(args.slug or args.title)
    base_dir = pathlib.Path(args.campaigns_dir).resolve() if args.campaigns_dir else DEFAULT_CAMPAIGNS_DIR
    cdir = base_dir / slug
    if cdir.exists() and not args.overwrite:
        raise FileExistsError(f"Campaign already exists: {cdir} (use --overwrite to replace)")
    if cdir.exists() and args.overwrite:
        shutil.rmtree(cdir)

    world_data: dict[str, Any] | None = None
    if args.world:
        world_data = parse_world_file(pathlib.Path(args.world))

    human_set = {x.strip().lower() for x in (args.human or [])}
    chaos_set = {x.strip().lower() for x in (args.chaos or [])}

    characters: list[dict[str, Any]] = []
    for char_path in args.characters or []:
        char = parse_character_file(pathlib.Path(char_path), rng=rng)
        cname_l = char["name"].lower()
        cslug_l = char["slug"].lower()
        if cname_l in human_set or cslug_l in human_set:
            char["controlMode"] = "human"
        elif cname_l in chaos_set or cslug_l in chaos_set:
            char["controlMode"] = "chaos"
        else:
            char["controlMode"] = "ai"
        characters.append(char)

    scenario = args.scenario or (world_data["description"] if world_data else "")
    storyline = args.storyline or ""
    if args.storyline_file:
        storyline = read_text(pathlib.Path(args.storyline_file)).strip()

    state: dict[str, Any] = {
        "schemaVersion": 1,
        "id": str(uuid.uuid4())[:8],
        "slug": slug,
        "title": args.title,
        "mode": args.mode.upper(),
        "language": args.lang,
        "status": "PLAYING",
        "startingScenario": scenario,
        "gmContext": None,
        "pendingSurprise": None,
        "maxRounds": args.max_rounds,
        "currentRound": 0,
        "hideStoryArc": bool(args.hide_story_arc),
        "intervals": {
            "memory": MEMORY_CYCLE_INTERVAL,
            "storylineReview": STORYLINE_REVIEW_INTERVAL,
            "autoSurprise": AUTO_SURPRISE_INTERVAL,
        },
        "world": world_data,
        "quests": [],
        "worldLedger": _default_world_ledger(),
        "characters": characters,
        "monsters": [],
        "teammates": [],
        "activeNpcs": [],
        "recentSceneTypes": [],
        "currentRoundState": None,
        "createdAt": now_iso(),
        "updatedAt": now_iso(),
    }
    state["initialSnapshot"] = _snapshot_entities(state)

    # Create directory structure
    (cdir / "memory").mkdir(parents=True, exist_ok=True)
    save_state(cdir, state)
    write_text(cdir / "rounds.jsonl", "")
    write_text(cdir / "storyline.md", storyline + ("\n" if storyline else ""))
    write_text(cdir / "storyline_revisions.jsonl", "")
    write_text(cdir / "story.md", f"# {args.title}\n\n")
    write_text(cdir / "memory" / "gm.md", f"# GM Memory — {args.title}\n\n")
    for c in characters:
        write_text(cdir / "memory" / f"{c['slug']}.md", f"# Memory — {c['name']}\n\n")

    emit({
        "ok": True,
        "campaignDir": str(cdir),
        "slug": slug,
        "title": args.title,
        "mode": state["mode"],
        "language": state["language"],
        "world": world_data["name"] if world_data else None,
        "characters": [{"name": c["name"], "controlMode": c["controlMode"], "class": c["stats"].get("class"), "hp": c["stats"].get("hp"), "maxHp": c["stats"].get("maxHp"), "ac": c["stats"].get("ac")} for c in characters],
    })


def render_progress_bar(current: int, maximum: int, width: int = 10) -> str:
    """Render a deterministic Unicode progress bar (e.g. ████████░░)."""
    if maximum <= 0:
        filled = 0
    else:
        ratio = max(0.0, min(1.0, current / maximum))
        filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def _control_badge(mode: str, lang: str = "en") -> str:
    if mode == "human":
        return "⚑"
    if mode == "chaos":
        return "🌀"
    return "🤖"


def _control_label(mode: str, lang: str = "en") -> str:
    if lang == "zh":
        return {"human": "玩家", "chaos": "混沌", "ai": "AI"}.get(mode, "AI")
    return {"human": "Human", "chaos": "Chaos", "ai": "AI"}.get(mode, "AI")


def _esc_md_cell(val: Any) -> str:
    return str(val).replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _safe_json_for_script(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def build_status_payload(cdir: pathlib.Path, state: dict[str, Any]) -> dict[str, Any]:
    lang = state.get("language", "en")
    active_monsters = [m for m in state.get("monsters", []) if m.get("status") == "active"]
    saved_monsters = [m for m in state.get("monsters", []) if m.get("status") == "saved"]
    active_teammates = [t for t in state.get("teammates", []) if t.get("status") == "active"]

    payload: dict[str, Any] = {
        "title": state["title"],
        "slug": state["slug"],
        "campaignDir": str(cdir),
        "status": state["status"],
        "mode": state["mode"],
        "language": lang,
        "currentRound": state["currentRound"],
        "maxRounds": state.get("maxRounds"),
        "roundInProgress": state.get("currentRoundState") is not None,
        "gmContext": state.get("gmContext"),
        "pendingSurprise": state.get("pendingSurprise"),
        "world": state["world"]["name"] if state.get("world") else None,
        "factions": [_normalize_faction(f) for f in (state.get("world") or {}).get("factions", [])],
        "quests": copy.deepcopy(state.get("quests", [])),
        "worldLedger": copy.deepcopy(state.get("worldLedger") or _default_world_ledger()),
        "characters": [],
        "activeMonsters": active_monsters,
        "savedMonsters": saved_monsters,
        "activeTeammates": active_teammates,
        "activeNpcs": state.get("activeNpcs", []),
    }

    for c in state.get("characters", []):
        s = c["stats"]
        lvl = int(s.get("level", 1))
        next_xp = lvl * (lvl + 1) * 500
        hp = int(s.get("hp", 0))
        max_hp = int(s.get("maxHp", 10))
        payload["characters"].append({
            "name": c["name"],
            "controlMode": c.get("controlMode", "ai"),
            "isActive": c.get("isActive", True),
            "class": s.get("class", "Unknown"),
            "level": lvl,
            "xp": int(s.get("xp", 0)),
            "nextLevelXp": next_xp,
            "hp": hp,
            "maxHp": max_hp,
            "tempHp": int(s.get("tempHp", 0)),
            "ac": int(s.get("ac", 10)),
            "hpState": hp_status_tag(hp, max_hp, lang, is_monster=False),
            "str": s.get("str", 10),
            "dex": s.get("dex", 10),
            "con": s.get("con", 10),
            "int": s.get("int", 10),
            "wis": s.get("wis", 10),
            "cha": s.get("cha", 10),
            "feats": s.get("feats", []),
            "inventory": c.get("inventory", []),
            "conditions": c.get("conditions", []),
        })
    return payload


def format_status_hud(payload: dict[str, Any]) -> str:
    """Render a deterministic, bilingual Markdown HUD with Unicode HP bars."""
    lang = payload.get("language", "en")
    zh = lang == "zh"
    round_str = f"{payload['currentRound']}/{payload['maxRounds']}" if payload.get("maxRounds") else str(payload["currentRound"])
    world_part = f" · {_esc_md_cell(payload['world'])}" if payload.get("world") else ""
    status_lbl = f"**{payload['title']}** — " + (
        f"第 {round_str} 回合 · {payload['mode']} · {payload['status']}{world_part}"
        if zh
        else f"Round {round_str} · {payload['mode']} · {payload['status']}{world_part}"
    )

    lines: list[str] = [status_lbl]
    badges: list[str] = []
    if payload.get("roundInProgress"):
        badges.append("⏳ 回合进行中" if zh else "⏳ Round in progress")
    if payload.get("gmContext"):
        badges.append((f"⚡ 指令: {_esc_md_cell(payload['gmContext'])}" if zh else f"⚡ Directive: {_esc_md_cell(payload['gmContext'])}"))
    if payload.get("pendingSurprise"):
        badges.append("🎲 已队列突发事件" if zh else "🎲 Surprise queued")
    if badges:
        lines.append(" · ".join(badges))

    # Party table
    chars = payload.get("characters", [])
    if chars:
        lines.append("")
        lines.append("### 队伍" if zh else "### Party")
        if zh:
            lines.append("| 角色 | 职业/等级 | HP | AC | XP | 属性 (力/敏/体/智/感/魅) |")
        else:
            lines.append("| Character | Class/Lv | HP | AC | XP | Stats (STR/DEX/CON/INT/WIS/CHA) |")
        lines.append("| --- | --- | --- | ---: | --- | --- |")
        detail_lines: list[str] = []
        for c in chars:
            badge = _control_badge(c.get("controlMode", "ai"), lang)
            hp = int(c.get("hp", 0))
            max_hp = int(c.get("maxHp", 1))
            temp_hp = int(c.get("tempHp", 0))
            bar = render_progress_bar(hp, max_hp, 10)
            temp_str = f" (+{temp_hp})" if temp_hp > 0 else ""
            state_str = f" {c['hpState']}" if c.get("hpState") else ""
            stats_str = f"{c['str']}/{c['dex']}/{c['con']}/{c['int']}/{c['wis']}/{c['cha']}"
            lines.append(
                f"| {badge} {_esc_md_cell(c['name'])} | {_esc_md_cell(c['class'])} Lv.{c['level']} "
                f"| `{bar}` {hp}/{max_hp}{temp_str}{state_str} | {c['ac']} | {c['xp']}/{c['nextLevelXp']} | {stats_str} |"
            )
            extras: list[str] = []
            if c.get("feats"):
                feat_names = [f["name"] if isinstance(f, dict) else str(f) for f in c["feats"]]
                extras.append(("专长: " if zh else "Feats: ") + ", ".join(feat_names))
            if c.get("conditions"):
                extras.append(("状态: " if zh else "Conditions: ") + ", ".join(str(x) for x in c["conditions"]))
            if c.get("inventory"):
                extras.append(("物品: " if zh else "Items: ") + ", ".join(str(x) for x in c["inventory"]))
            if extras:
                detail_lines.append(f"- **{_esc_md_cell(c['name'])}**: " + " · ".join(extras))
        if detail_lines:
            lines.append("")
            lines.extend(detail_lines)

    # Active Monsters
    monsters = payload.get("activeMonsters", [])
    saved_monsters = payload.get("savedMonsters", [])
    if monsters or saved_monsters:
        lines.append("")
        lines.append("### 敌人" if zh else "### Enemies")
        if monsters:
            lines.append("| 名称 | HP | AC | 攻击 |" if zh else "| Name | HP | AC | Attacks |")
            lines.append("| --- | --- | ---: | --- |")
            for m in monsters:
                ms = m.get("stats", {})
                hp = int(ms.get("hp", 0))
                max_hp = int(ms.get("maxHp", 1))
                bar = render_progress_bar(hp, max_hp, 8)
                tag = hp_status_tag(hp, max_hp, lang, is_monster=True)
                tag_str = f" {tag}" if tag else ""
                atks = ms.get("attacks") or []
                atk_str = ", ".join(f"{a.get('name', 'Atk')} (+{a.get('bonus', 0)}, {a.get('damage', '1d6')})" for a in atks) if atks else "—"
                lines.append(f"| {_esc_md_cell(m['name'])} | `{bar}` {hp}/{max_hp}{tag_str} | {ms.get('ac', 10)} | {_esc_md_cell(atk_str)} |")
        if saved_monsters:
            names = ", ".join(f"{m['name']} ({m.get('stats', {}).get('hp', 0)}/{m.get('stats', {}).get('maxHp', 0)})" for m in saved_monsters)
            lines.append(("**已保存敌人**: " if zh else "**Saved**: ") + names)

    # Active Teammates
    teammates = payload.get("activeTeammates", [])
    if teammates:
        lines.append("")
        lines.append("### 同伴" if zh else "### Companions")
        lines.append("| 名称 | 职业/等级 | HP | AC |" if zh else "| Name | Class/Lv | HP | AC |")
        lines.append("| --- | --- | --- | ---: |")
        for t in teammates:
            ts = t.get("stats", {})
            hp = int(ts.get("hp", 0))
            max_hp = int(ts.get("maxHp", 1))
            bar = render_progress_bar(hp, max_hp, 8)
            tag = hp_status_tag(hp, max_hp, lang, is_monster=False)
            tag_str = f" {tag}" if tag else ""
            lines.append(f"| {_esc_md_cell(t['name'])} | {_esc_md_cell(ts.get('class', 'Ally'))} Lv.{ts.get('level', 1)} | `{bar}` {hp}/{max_hp}{tag_str} | {ts.get('ac', 10)} |")

    # Quests (Main & Side)
    quests = payload.get("quests", [])
    if quests:
        lines.append("")
        lines.append("### 任务" if zh else "### Quests")
        for q in quests:
            icon = "⭐" if q.get("type") == "main" else "◦"
            qstatus = q.get("status", "active")
            beat = f" — {_esc_md_cell(q['currentBeat'])}" if q.get("currentBeat") else ""
            obj = f" ({_esc_md_cell(q['objective'])})" if q.get("objective") else ""
            lines.append(f"- {icon} **{_esc_md_cell(q.get('title', 'Quest'))}** [{qstatus}]{obj}{beat}")

    # World NPCs & Factions
    npcs = payload.get("activeNpcs", [])
    factions = payload.get("factions", [])
    if npcs or factions:
        lines.append("")
        if npcs:
            lines.append(("**在场 NPC**: " if zh else "**Active NPCs**: ") + ", ".join(_esc_md_cell(n) for n in npcs))
        if factions:
            lines.append("### 派系" if zh else "### Factions")
            for f in factions:
                clk = f.get("clock")
                clk_str = ""
                if isinstance(clk, dict) and clk.get("max"):
                    bar = render_progress_bar(int(clk.get("progress", 0)), int(clk.get("max", 1)), 6)
                    clk_str = f" · `{bar}` {clk.get('progress', 0)}/{clk.get('max', 1)} {_esc_md_cell(clk.get('label', ''))}".rstrip()
                agenda_str = f" — {_esc_md_cell(f['agenda'])}" if f.get("agenda") else ""
                lines.append(f"- **{_esc_md_cell(f['name'])}** ({_esc_md_cell(f.get('stance', 'neutral'))}){clk_str}{agenda_str}")
                for m in f.get("members") or []:
                    m_role = f" ({_esc_md_cell(m['role'])})" if m.get("role") else ""
                    m_att = _esc_md_cell(m.get("attitude", "neutral"))
                    m_last = f"; {_esc_md_cell(m['lastAction'])}" if m.get("lastAction") else (f"; {_esc_md_cell(m['agenda'])}" if m.get("agenda") else "")
                    lines.append(f"  - {_esc_md_cell(m.get('name', 'Member'))}{m_role} — {m_att}{m_last}")

    return "\n".join(lines)


def _hp_bar_color(hp: int, max_hp: int) -> str:
    pct = (hp / max_hp * 100) if max_hp > 0 else 0
    if pct <= 25:
        return "var(--error)"
    if pct <= 50:
        return "var(--warning)"
    return "var(--success)"


def render_hud_html(payload: dict[str, Any], standalone: bool = False, storyline: str = "", story_excerpt: str = "") -> str:
    """Render a self-contained HTML HUD conforming to Antigravity Generative UI rules."""
    esc = _html.escape
    lang = payload.get("language", "en")
    zh = lang == "zh"
    round_str = f"{payload['currentRound']}/{payload['maxRounds']}" if payload.get("maxRounds") else str(payload["currentRound"])

    title = esc(str(payload.get("title", "Campaign")))
    world = esc(str(payload.get("world") or ""))
    mode = esc(str(payload.get("mode", "RPG")))
    status = esc(str(payload.get("status", "PLAYING")))
    directive = esc(str(payload.get("gmContext") or ""))
    has_surprise = bool(payload.get("pendingSurprise"))

    def _char_card(c: dict[str, Any], show_details_by_default: bool = False) -> str:
        hp = int(c.get("hp", 0))
        max_hp = max(1, int(c.get("maxHp", 1)))
        temp_hp = int(c.get("tempHp", 0))
        hp_pct = max(0, min(100, round(hp / max_hp * 100)))
        xp = int(c.get("xp", 0))
        next_xp = max(1, int(c.get("nextLevelXp", 1000)))
        xp_pct = max(0, min(100, round(xp / next_xp * 100)))
        bar_color = _hp_bar_color(hp, max_hp)
        badge = _control_badge(c.get("controlMode", "ai"), lang)
        ctrl_lbl = esc(_control_label(c.get("controlMode", "ai"), lang))
        temp_pill = f'<span class="px-1.5 py-0.5 rounded text-xs font-mono bg-[var(--card)] border border-[var(--border)] text-[var(--primary)]">+{temp_hp} tmp</span>' if temp_hp > 0 else ""
        state_pill = f'<span class="px-1.5 py-0.5 rounded text-xs bg-[var(--card)] border border-[var(--border)] text-[var(--error)]">{esc(c["hpState"])}</span>' if c.get("hpState") else ""

        feats_html = ""
        if c.get("feats"):
            chips = []
            for f in c["feats"]:
                fname = f.get("name", "") if isinstance(f, dict) else str(f)
                fdesc = f.get("description", "") if isinstance(f, dict) else ""
                if fdesc:
                    chips.append(
                        f'<details class="inline-block align-top group">'
                        f'<summary class="list-none cursor-pointer select-none px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] text-xs text-[var(--foreground)] hover:border-[var(--primary)] transition-colors" title="{esc(fdesc)}">{esc(fname)} ▾</summary>'
                        f'<div class="mt-1 mb-1 max-w-xs p-2 rounded bg-[var(--background,#18181b)] border border-[var(--border)] text-xs text-[var(--muted-foreground)] leading-relaxed">{esc(fdesc)}</div>'
                        f'</details>'
                    )
                else:
                    chips.append(f'<span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] text-xs text-[var(--foreground)]">{esc(fname)}</span>')
            feats_html = f'<div class="flex flex-wrap gap-1"><span class="text-xs text-[var(--muted-foreground)] mr-1">{"专长" if zh else "Feats"}:</span>{"".join(chips)}</div>'

        conds_html = ""
        if c.get("conditions"):
            chips = [f'<span class="px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] text-xs text-[var(--warning)]">{esc(str(x))}</span>' for x in c["conditions"]]
            conds_html = f'<div class="flex flex-wrap gap-1"><span class="text-xs text-[var(--muted-foreground)] mr-1">{"状态" if zh else "Cond"}:</span>{"".join(chips)}</div>'

        inv_html = ""
        if c.get("inventory"):
            items = ", ".join(esc(str(x)) for x in c["inventory"])
            inv_html = f'<div class="text-xs text-[var(--muted-foreground)]"><span class="text-[var(--foreground)]">{"物品" if zh else "Items"}:</span> {items}</div>'

        hidden_cls = "" if show_details_by_default else "hidden "
        stats_grid = "".join(
            f'<div class="text-center rounded bg-[var(--card)] border border-[var(--border)] py-0.5"><div class="text-xs text-[var(--muted-foreground)]">{lbl}</div><div class="text-xs font-mono tabular-nums font-medium">{esc(str(c.get(k, 10)))}</div></div>'
            for lbl, k in (("STR", "str"), ("DEX", "dex"), ("CON", "con"), ("INT", "int"), ("WIS", "wis"), ("CHA", "cha"))
        )
        return f"""<div class="rounded-lg bg-[var(--card)] border border-[var(--card-border)] p-2.5 space-y-1.5 min-w-0">
  <div class="flex items-start justify-between gap-2 min-w-0">
    <div class="min-w-0">
      <div class="flex items-center gap-1.5 flex-wrap">
        <span class="font-semibold text-sm text-[var(--foreground)] truncate">{badge} {esc(c["name"])}</span>
        <span class="px-1.5 py-0.5 rounded text-xs border border-[var(--border)] text-[var(--muted-foreground)]">{ctrl_lbl}</span>
      </div>
      <div class="text-xs text-[var(--muted-foreground)]">{esc(c["class"])} · Lv.{c["level"]}</div>
    </div>
    <div class="flex items-center gap-1 shrink-0">
      {temp_pill}
      <span class="px-1.5 py-0.5 rounded text-xs font-mono tabular-nums border border-[var(--border)] text-[var(--foreground)]">AC {c["ac"]}</span>
    </div>
  </div>
  <div class="space-y-1">
    <div class="flex items-center justify-between text-xs gap-2">
      <span class="text-[var(--muted-foreground)]">HP {state_pill}</span>
      <span class="font-mono tabular-nums text-[var(--foreground)]">{hp}/{max_hp}</span>
    </div>
    <div class="w-full h-2 rounded-full bg-[var(--border)] overflow-hidden">
      <div class="h-full rounded-full" style="width:{hp_pct}%;background:{bar_color};"></div>
    </div>
  </div>
  <div class="space-y-0.5">
    <div class="flex items-center justify-between text-xs">
      <span class="text-[var(--muted-foreground)]">XP</span>
      <span class="font-mono tabular-nums text-[var(--muted-foreground)]">{xp}/{next_xp}</span>
    </div>
    <div class="w-full h-1 rounded-full bg-[var(--border)] overflow-hidden">
      <div class="h-full rounded-full" style="width:{xp_pct}%;background:var(--primary);"></div>
    </div>
  </div>
  <div class="{hidden_cls}hud-detail pt-1.5 mt-1 border-t border-[var(--card-border)] space-y-1.5">
    <div class="grid grid-cols-6 gap-1">{stats_grid}</div>
    {feats_html}
    {conds_html}
    {inv_html}
  </div>
</div>"""

    def _entity_strip_item(name: str, sub: str, hp: int, max_hp: int, ac: Any, is_enemy: bool) -> str:
        safe_max = max(1, max_hp)
        pct = max(0, min(100, round(hp / safe_max * 100)))
        color = "var(--error)" if is_enemy else _hp_bar_color(hp, safe_max)
        kind_lbl = ("敌" if zh else "FOE") if is_enemy else ("盟" if zh else "ALLY")
        return f"""<div class="rounded-md bg-[var(--card)] border border-[var(--card-border)] px-2.5 py-1.5 min-w-0">
  <div class="flex items-center justify-between gap-2 text-xs">
    <span class="font-medium text-[var(--foreground)] truncate">{esc(name)} <span class="text-[var(--muted-foreground)]">[{kind_lbl}]</span></span>
    <span class="font-mono tabular-nums text-[var(--muted-foreground)] shrink-0">HP {hp}/{max_hp} · AC {esc(str(ac))}</span>
  </div>
  <div class="w-full h-1.5 rounded-full bg-[var(--border)] overflow-hidden mt-1">
    <div class="h-full rounded-full" style="width:{pct}%;background:{color};"></div>
  </div>
  {f'<div class="text-xs text-[var(--muted-foreground)] mt-0.5 truncate">{esc(sub)}</div>' if sub else ''}
</div>"""

    combat_items: list[str] = []
    for m in payload.get("activeMonsters", []):
        ms = m.get("stats", {})
        atks = ms.get("attacks") or []
        atk_txt = ", ".join(f"{a.get('name', 'Atk')} +{a.get('bonus', 0)} ({a.get('damage', '1d6')})" for a in atks)
        combat_items.append(_entity_strip_item(m["name"], atk_txt, int(ms.get("hp", 0)), int(ms.get("maxHp", 1)), ms.get("ac", 10), True))
    for t in payload.get("activeTeammates", []):
        ts = t.get("stats", {})
        sub_txt = f"{ts.get('class', 'Ally')} Lv.{ts.get('level', 1)}"
        combat_items.append(_entity_strip_item(t["name"], sub_txt, int(ts.get("hp", 0)), int(ts.get("maxHp", 1)), ts.get("ac", 10), False))

    combat_html = ""
    if combat_items:
        combat_html = f"""<div class="space-y-1.5 pt-2 border-t border-[var(--card-border)]">
  <div class="text-xs font-medium text-[var(--muted-foreground)]">{"当前战斗单位" if zh else "Active Combatants"}</div>
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{"".join(combat_items)}</div>
</div>"""

    npcs = payload.get("activeNpcs", [])
    factions = payload.get("factions", [])
    quests = payload.get("quests", [])
    world_ledger = payload.get("worldLedger") or _default_world_ledger()
    active_main = next((q for q in quests if q.get("type") == "main" and q.get("status") == "active"), None)
    main_quest_inline = ""
    if active_main:
        mq_beat = f" — {esc(active_main['currentBeat'])}" if active_main.get("currentBeat") else ""
        main_quest_inline = (
            f'<div class="text-xs px-2.5 py-1 rounded-md bg-[var(--card)] border border-[var(--card-border)] text-[var(--foreground)] truncate">'
            f'⭐ <span class="font-medium">{esc(active_main.get("title", "Main Quest"))}</span>{mq_beat}</div>'
        )

    footer_parts: list[str] = []
    if npcs:
        footer_parts.append(f'<span><span class="font-medium text-[var(--foreground)]">{"在场NPC" if zh else "Active NPCs"}:</span> {esc(", ".join(npcs))}</span>')
    if factions:
        fac_bits = []
        for f in factions:
            clk = f.get("clock")
            clk_txt = f" [{clk.get('progress', 0)}/{clk.get('max', 1)} {clk.get('label', '')}]" if isinstance(clk, dict) and clk.get("max") else ""
            fac_bits.append(f"{f['name']} ({f.get('stance', 'neutral')}){clk_txt}")
        footer_parts.append(f'<span><span class="font-medium text-[var(--foreground)]">{"派系" if zh else "Factions"}:</span> {esc(", ".join(fac_bits))}</span>')
    footer_html = (
        f'<div class="flex flex-wrap gap-x-4 gap-y-1 pt-2 border-t border-[var(--card-border)] text-xs text-[var(--muted-foreground)]">{"".join(footer_parts)}</div>'
        if footer_parts else ""
    )

    directive_html = f'<span class="px-2 py-0.5 rounded-full text-xs border border-[var(--border)] text-[var(--warning)] truncate max-w-full">⚡ {directive}</span>' if directive else ""
    surprise_html = f'<span class="px-2 py-0.5 rounded-full text-xs border border-[var(--border)] text-[var(--primary)]">🎲 {"突发已队列" if zh else "Surprise queued"}</span>' if has_surprise else ""
    world_pill = f'<span class="px-2 py-0.5 rounded-full text-xs border border-[var(--border)] text-[var(--muted-foreground)]">{world}</span>' if world else ""
    toggle_label_show = "显示详情" if zh else "Show Details"
    toggle_label_hide = "隐藏详情" if zh else "Hide Details"

    if not standalone:
        party_cards = "".join(_char_card(c, show_details_by_default=False) for c in payload.get("characters", []))
        return f"""<!DOCTYPE html>
<html lang="{esc(lang)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title} — HUD</title>
  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
</head>
<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">
  <div class="py-2 space-y-2.5 min-w-0">
    <div class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[var(--card-border)]">
      <div class="flex flex-wrap items-center gap-1.5 min-w-0">
        <span class="font-semibold text-sm text-[var(--foreground)]">{title}</span>
        <span class="px-2 py-0.5 rounded-full text-xs font-mono border border-[var(--border)] text-[var(--foreground)]">{"回合" if zh else "R"}{round_str}</span>
        <span class="px-2 py-0.5 rounded-full text-xs border border-[var(--border)] text-[var(--muted-foreground)]">{mode} · {status}</span>
        {world_pill}
        {surprise_html}
        {directive_html}
      </div>
      <button id="toggleDetails" type="button" class="px-2.5 py-1 rounded-md text-xs border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] cursor-pointer shrink-0">{toggle_label_show}</button>
    </div>
    {main_quest_inline}
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{party_cards}</div>
    {combat_html}
    {footer_html}
  </div>
  <script>
    const btn = document.getElementById("toggleDetails");
    let expanded = false;
    btn.addEventListener("click", () => {{
      expanded = !expanded;
      document.querySelectorAll(".hud-detail").forEach((el) => {{
        el.classList.toggle("hidden", !expanded);
      }});
      btn.textContent = expanded ? {_safe_json_for_script(toggle_label_hide)} : {_safe_json_for_script(toggle_label_show)};
    }});
  </script>
</body>
</html>
"""

    # Standalone tabbed dashboard mode
    party_cards_full = "".join(_char_card(c, show_details_by_default=True) for c in payload.get("characters", []))
    saved_html = ""
    if payload.get("savedMonsters"):
        s_items = "".join(
            f'<div class="rounded-md bg-[var(--card)] border border-[var(--border)] px-3 py-2 text-xs flex justify-between"><span>{esc(m["name"])}</span><span class="font-mono text-[var(--muted-foreground)]">HP {int(m.get("stats",{}).get("hp",0))}/{int(m.get("stats",{}).get("maxHp",0))} · AC {esc(str(m.get("stats",{}).get("ac",10)))}</span></div>'
            for m in payload["savedMonsters"]
        )
        saved_html = f'<div class="space-y-1.5 mt-3"><div class="text-xs font-medium text-[var(--muted-foreground)]">{"已保存敌人" if zh else "Saved Enemies"}</div><div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{s_items}</div></div>'

    def _render_faction_card(f: dict[str, Any]) -> str:
        clk = f.get("clock")
        clk_html = ""
        if isinstance(clk, dict) and clk.get("max"):
            cmax = max(1, int(clk["max"]))
            cprog = max(0, min(cmax, int(clk.get("progress", 0))))
            cpct = round(cprog / cmax * 100)
            clk_html = (
                f'<div class="space-y-0.5 mt-1.5">'
                f'<div class="flex justify-between text-xs text-[var(--muted-foreground)]"><span>{esc(clk.get("label", "Clock"))}</span><span class="font-mono">{cprog}/{cmax}</span></div>'
                f'<div class="w-full h-1.5 rounded-full bg-[var(--border)] overflow-hidden"><div class="h-full rounded-full" style="width:{cpct}%;background:var(--warning);"></div></div>'
                f'</div>'
            )
        agenda_html = f'<div class="text-xs text-[var(--muted-foreground)] mt-1">{esc(f["agenda"])}</div>' if f.get("agenda") else ""
        mem_rows = []
        for m in f.get("members") or []:
            role_part = f' ({esc(m["role"])})' if m.get("role") else ""
            detail_part = esc(m.get("lastAction") or m.get("agenda") or "")
            mem_rows.append(
                f'<div class="text-xs pl-2 border-l border-[var(--border)] text-[var(--muted-foreground)]">'
                f'<span class="text-[var(--foreground)] font-medium">{esc(m.get("name", "Member"))}</span>{role_part} · {esc(m.get("attitude", "neutral"))}'
                f'{f": {detail_part}" if detail_part else ""}</div>'
            )
        mem_html = f'<div class="space-y-1 mt-2 pt-2 border-t border-[var(--card-border)]">{"".join(mem_rows)}</div>' if mem_rows else ""
        return (
            f'<div class="rounded-md bg-[var(--card)] border border-[var(--border)] p-3 text-sm">'
            f'<div class="flex items-center justify-between gap-2"><span class="font-medium">{esc(f["name"])}</span>'
            f'<span class="px-2 py-0.5 rounded-full text-xs border border-[var(--border)] text-[var(--muted-foreground)]">{esc(f.get("stance", "neutral"))}</span></div>'
            f'{agenda_html}{clk_html}{mem_html}</div>'
        )

    factions_cards = "".join(_render_faction_card(f) for f in factions) or f'<div class="text-xs text-[var(--muted-foreground)]">{"暂无派系记录" if zh else "No factions recorded."}</div>'

    def _render_quest_card(q: dict[str, Any]) -> str:
        obj_html = f'<div class="text-[var(--foreground)]">{esc(q["objective"])}</div>' if q.get("objective") else ""
        beat_html = f'<div class="text-[var(--muted-foreground)]">{esc(q["currentBeat"])}</div>' if q.get("currentBeat") else ""
        icon = "⭐ " if q.get("type") == "main" else "◦ "
        return (
            f'<div class="rounded-md bg-[var(--card)] border border-[var(--border)] p-3 space-y-1 text-xs">'
            f'<div class="flex items-center justify-between gap-2"><span class="font-medium text-sm text-[var(--foreground)]">{icon}{esc(q.get("title", "Quest"))}</span>'
            f'<span class="px-2 py-0.5 rounded-full border border-[var(--border)] text-[var(--muted-foreground)]">{esc(q.get("status", "active"))}</span></div>'
            f'{obj_html}{beat_html}</div>'
        )

    quest_cards = "".join(_render_quest_card(q) for q in quests) or f'<div class="text-xs text-[var(--muted-foreground)]">{"暂无任务记录" if zh else "No quests recorded yet."}</div>'

    locs_html = "".join(
        f'<div class="text-xs text-[var(--muted-foreground)]"><span class="font-medium text-[var(--foreground)]">{esc(loc.get("name", ""))}</span>: {esc(loc.get("details", ""))}</div>'
        for loc in world_ledger.get("locations", [])
    )
    lore_html = "".join(
        f'<div class="text-xs text-[var(--muted-foreground)]">R{esc(str(item.get("round", "?")))}: {esc(item.get("entry", ""))}</div>'
        for item in world_ledger.get("loreUpdates", [])
    )
    replan_html = "".join(
        f'<div class="text-xs text-[var(--muted-foreground)]">R{esc(str(rp.get("round", "?")))} [{esc(rp.get("trigger", "replan"))}]: {esc(rp.get("summary", ""))}</div>'
        for rp in world_ledger.get("replanLog", [])
    )
    ledger_sections = "".join(
        part for part in (
            f'<div class="space-y-1"><h3 class="text-xs font-medium text-[var(--foreground)]">{"已发现地点" if zh else "Locations"}</h3>{locs_html}</div>' if locs_html else "",
            f'<div class="space-y-1"><h3 class="text-xs font-medium text-[var(--foreground)]">{"世界新情报" if zh else "Lore Updates"}</h3>{lore_html}</div>' if lore_html else "",
            f'<div class="space-y-1"><h3 class="text-xs font-medium text-[var(--foreground)]">{"主线重规划记录" if zh else "Replan Log"}</h3>{replan_html}</div>' if replan_html else "",
        ) if part
    )
    ledger_html = f'<div class="rounded-lg bg-[var(--card)] border border-[var(--border)] p-3 space-y-3">{ledger_sections}</div>' if ledger_sections else ""

    npcs_chips = "".join(
        f'<span class="px-2.5 py-1 rounded-full text-xs bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)]">{esc(n)}</span>'
        for n in npcs
    ) or f'<span class="text-xs text-[var(--muted-foreground)]">{"当前无在场NPC" if zh else "No active NPCs in scene."}</span>'

    storyline_block = esc(storyline.strip()) if storyline.strip() else ("暂无主线剧情。" if zh else "No main storyline set yet.")
    story_block = esc(story_excerpt.strip()) if story_excerpt.strip() else ("暂无小说正文。" if zh else "No compiled story prose yet.")

    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title} — Dashboard</title>
  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
</head>
<body class="bg-[var(--background)] text-[var(--foreground)] antialiased p-4 m-0">
  <div class="max-w-4xl mx-auto space-y-4">
    <header class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[var(--border)]">
      <div>
        <h1 class="text-lg font-semibold text-[var(--foreground)]">{title}</h1>
        <div class="flex flex-wrap gap-1.5 mt-1 text-xs">
          <span class="px-2 py-0.5 rounded-full border border-[var(--border)] font-mono">{"第 " + round_str + " 回合" if zh else "Round " + round_str}</span>
          <span class="px-2 py-0.5 rounded-full border border-[var(--border)] text-[var(--muted-foreground)]">{mode} · {status}</span>
          {world_pill}
          {surprise_html}
          {directive_html}
        </div>
      </div>
    </header>
    <nav class="flex gap-2 overflow-x-auto whitespace-nowrap border-b border-[var(--border)] pb-2 text-xs">
      <button type="button" data-tab="party" class="tab-btn px-3 py-1.5 rounded-md border border-[var(--border)] bg-[var(--primary)] text-[var(--primary-foreground)] cursor-pointer">{"队伍" if zh else "Party"}</button>
      <button type="button" data-tab="combat" class="tab-btn px-3 py-1.5 rounded-md border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] cursor-pointer">{"战斗" if zh else "Combat"}</button>
      <button type="button" data-tab="world" class="tab-btn px-3 py-1.5 rounded-md border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] cursor-pointer">{"世界与派系" if zh else "World & Factions"}</button>
      <button type="button" data-tab="story" class="tab-btn px-3 py-1.5 rounded-md border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] cursor-pointer">{"主线与小说" if zh else "Storyline & Story"}</button>
    </nav>
    <section id="tab-party" class="tab-panel grid grid-cols-1 sm:grid-cols-2 gap-3">{party_cards_full}</section>
    <section id="tab-combat" class="tab-panel hidden space-y-3">
      {combat_html or f'<div class="text-sm text-[var(--muted-foreground)]">{"当前无活跃战斗单位。" if zh else "No active combatants right now."}</div>'}
      {saved_html}
    </section>
    <section id="tab-world" class="tab-panel hidden space-y-4">
      <div class="space-y-2">
        <h2 class="text-sm font-medium text-[var(--muted-foreground)]">{"任务线" if zh else "Quests"}</h2>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{quest_cards}</div>
      </div>
      <div class="space-y-2">
        <h2 class="text-sm font-medium text-[var(--muted-foreground)]">{"派系与成员" if zh else "Factions & Members"}</h2>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{factions_cards}</div>
      </div>
      <div class="space-y-2">
        <h2 class="text-sm font-medium text-[var(--muted-foreground)]">{"在场NPC" if zh else "Active NPCs"}</h2>
        <div class="flex flex-wrap gap-2">{npcs_chips}</div>
      </div>
      {ledger_html}
    </section>
    <section id="tab-story" class="tab-panel hidden space-y-4">
      <div class="rounded-lg bg-[var(--card)] border border-[var(--border)] p-4 space-y-2">
        <h2 class="text-sm font-medium text-[var(--foreground)]">{"主线剧情" if zh else "Main Storyline"}</h2>
        <pre class="text-xs text-[var(--muted-foreground)] whitespace-pre-wrap font-sans leading-relaxed">{storyline_block}</pre>
      </div>
      <div class="rounded-lg bg-[var(--card)] border border-[var(--border)] p-4 space-y-2">
        <h2 class="text-sm font-medium text-[var(--foreground)]">{"小说正文节选" if zh else "Story Prose Excerpt"}</h2>
        <pre class="text-xs text-[var(--muted-foreground)] whitespace-pre-wrap font-sans leading-relaxed">{story_block}</pre>
      </div>
    </section>
  </div>
  <script>
    const buttons = document.querySelectorAll(".tab-btn");
    const panels = document.querySelectorAll(".tab-panel");
    buttons.forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const target = btn.getAttribute("data-tab");
        buttons.forEach((b) => {{
          const active = b === btn;
          b.classList.toggle("bg-[var(--primary)]", active);
          b.classList.toggle("text-[var(--primary-foreground)]", active);
          b.classList.toggle("bg-[var(--card)]", !active);
          b.classList.toggle("text-[var(--foreground)]", !active);
        }});
        panels.forEach((p) => {{
          p.classList.toggle("hidden", p.id !== "tab-" + target);
        }});
      }});
    }});
  </script>
</body>
</html>
"""


def cmd_status(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    payload = build_status_payload(cdir, state)
    if args.format == "hud":
        print(format_status_hud(payload))
    else:
        emit(payload)


def cmd_render_hud_html(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    payload = build_status_payload(cdir, state)
    storyline = ""
    story_excerpt = ""
    if args.standalone:
        sl_path = cdir / "storyline.md"
        if sl_path.exists():
            storyline = read_text(sl_path)
        st_path = cdir / "story.md"
        if st_path.exists():
            st_text = read_text(st_path).strip()
            story_excerpt = st_text[-4000:] if len(st_text) > 4000 else st_text
    doc = render_hud_html(payload, standalone=args.standalone, storyline=storyline, story_excerpt=story_excerpt)
    if args.output:
        write_text(pathlib.Path(args.output), doc)
        emit({"ok": True, "output": str(pathlib.Path(args.output).resolve()), "standalone": bool(args.standalone), "bytes": len(doc.encode("utf-8"))})
    else:
        print(doc, end="")


def cmd_start_round(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")

    if state.get("status") != "PLAYING":
        raise RuntimeError(f"Campaign status is {state.get('status')}, not PLAYING.")

    if state.get("currentRoundState") is not None:
        if args.resume:
            emit({"resumed": True, "currentRoundState": state["currentRoundState"]})
            return
        raise RuntimeError("A round is already IN_PROGRESS. Use --resume to inspect it, complete-round to finish it, or rerun-round to reset it.")

    max_rounds = state.get("maxRounds")
    if max_rounds and state["currentRound"] >= max_rounds:
        raise RuntimeError(f"Campaign has reached maxRounds ({max_rounds}).")

    pre_snapshot = _snapshot_entities(state)
    new_round = int(state["currentRound"]) + 1
    state["currentRound"] = new_round

    # Phase 0: Initiative roll for active PLAYERs + active TEAMMATES
    combatants: list[dict[str, Any]] = []
    for c in state.get("characters", []):
        if not c.get("isActive", True):
            continue
        dex = int(c["stats"].get("dex", 10))
        mod = ability_modifier(dex)
        r = roll_die("d20", rng)
        combatants.append({
            "id": c["id"],
            "name": c["name"],
            "type": "player",
            "controlMode": c.get("controlMode", "ai"),
            "initiativeRoll": r,
            "initiativeMod": mod,
            "initiative": r + mod,
        })
    for t in state.get("teammates", []):
        if t.get("status") != "active" or t.get("isDefeated"):
            continue
        dex = int(t["stats"].get("dex", 10))
        mod = ability_modifier(dex)
        r = roll_die("d20", rng)
        combatants.append({
            "id": t["id"],
            "name": t["name"],
            "type": "teammate",
            "controlMode": "ai",
            "initiativeRoll": r,
            "initiativeMod": mod,
            "initiative": r + mod,
        })
    combatants.sort(key=lambda x: x["initiative"], reverse=True)

    # Scene diversity (last 4 completed rounds)
    recent_types = state.get("recentSceneTypes", [])[-4:]
    type_counts: dict[str, int] = {}
    for stype in recent_types:
        type_counts[stype] = type_counts.get(stype, 0) + 1
    overused = [k for k, v in type_counts.items() if v >= 2]
    allowed = [t for t in ("combat", "social", "exploration", "rest", "puzzle") if t not in overused] if overused else []

    # Per-round creative seed
    seeds = CREATIVE_SEEDS_ZH if lang == "zh" else CREATIVE_SEEDS_EN
    creative_seed = rng.choice(seeds)

    # Surprise logic (manual pendingSurprise takes priority over auto-surprise)
    auto_interval = state.get("intervals", {}).get("autoSurprise", AUTO_SURPRISE_INTERVAL)
    manual_surprise = state.get("pendingSurprise")
    auto_surprise = None
    if not manual_surprise and new_round > 1 and auto_interval and new_round % auto_interval == 0:
        pool = AUTO_SURPRISES_ZH if lang == "zh" else AUTO_SURPRISES_EN
        auto_surprise = rng.choice(pool)
    active_surprise = manual_surprise or auto_surprise
    surprise_source = "manual" if manual_surprise else ("auto" if auto_surprise else None)

    round_state: dict[str, Any] = {
        "roundNumber": new_round,
        "status": "IN_PROGRESS",
        "initiativeOrder": combatants,
        "creativeSeed": creative_seed,
        "sceneDiversity": {
            "recentSceneTypes": recent_types,
            "overused": overused,
            "allowed": allowed,
        },
        "activeSurprise": active_surprise,
        "surpriseSource": surprise_source,
        "gmCorrection": args.correction,
        "gmScene": None,
        "actions": [],
        "teammateActions": [],
        "diceResults": [],
        "wildCardCharacters": [],
        "gmResolution": None,
        "statChanges": None,
        "preRoundSnapshot": pre_snapshot,
        "startedAt": now_iso(),
    }
    state["currentRoundState"] = round_state
    save_state(cdir, state)

    # Build concise briefing packet (with last 2 completed rounds verbatim + 3 older condensed)
    completed = read_jsonl(cdir / "rounds.jsonl")
    last5 = completed[-5:]
    verbatim_cut = max(0, len(last5) - 2)
    history_brief: list[dict[str, Any]] = []
    for idx, rnd in enumerate(last5):
        if idx >= verbatim_cut:
            history_brief.append({
                "roundNumber": rnd["roundNumber"],
                "detail": "full",
                "gmScene": rnd.get("gmScene"),
                "actions": [{"characterName": a["characterName"], "action": a["action"]} for a in rnd.get("actions", []) + rnd.get("teammateActions", [])],
                "gmResolution": rnd.get("gmResolution"),
            })
        else:
            history_brief.append({
                "roundNumber": rnd["roundNumber"],
                "detail": "condensed",
                "actions": [{"characterName": a["characterName"], "action": a["action"]} for a in rnd.get("actions", []) + rnd.get("teammateActions", [])],
            })

    storyline_text = read_text(cdir / "storyline.md").strip() if (cdir / "storyline.md").exists() else ""
    all_quests = state.get("quests", [])
    active_quests = [q for q in all_quests if q.get("status") == "active"]
    needs_initial_main = not any(q.get("type") == "main" and q.get("status") == "active" for q in all_quests)
    ledger = state.get("worldLedger") or _default_world_ledger()
    factions_list = [_normalize_faction(f) for f in (state.get("world") or {}).get("factions", [])]
    emit({
        "roundNumber": new_round,
        "mode": state["mode"],
        "language": lang,
        "initiativeOrder": combatants,
        "sceneDiversity": round_state["sceneDiversity"],
        "creativeSeed": creative_seed,
        "activeSurprise": active_surprise,
        "surpriseSource": surprise_source,
        "gmDirective": state.get("gmContext"),
        "gmCorrection": args.correction,
        "mainStoryline": storyline_text or None,
        "activeQuests": active_quests,
        "needsInitialMainQuest": needs_initial_main,
        "factions": factions_list,
        "worldLedger": {
            "locations": ledger.get("locations", [])[-12:],
            "loreUpdates": ledger.get("loreUpdates", [])[-12:],
            "replanLog": ledger.get("replanLog", [])[-5:],
        },
        "activeMonsters": [m for m in state.get("monsters", []) if m.get("status") == "active"],
        "savedMonsters": [m for m in state.get("monsters", []) if m.get("status") == "saved"],
        "activeTeammates": [t for t in state.get("teammates", []) if t.get("status") == "active"],
        "activeNpcs": state.get("activeNpcs", []),
        "recentHistory": history_brief,
    })


def cmd_check_filter(args: argparse.Namespace) -> None:
    raw = load_text_arg(args)
    cleaned = strip_thinking(raw)
    if args.kind == "gm":
        drift = detect_narrative_drift(cleaned, args.lang)
        emit({"kind": "gm", "lang": args.lang, "driftMatches": drift, "ok": len(drift) == 0, "cleanedText": cleaned})
    elif args.kind == "action":
        is_generic = detect_generic_action(cleaned, args.lang)
        emit({"kind": "action", "lang": args.lang, "generic": is_generic, "ok": not is_generic, "cleanedText": cleaned})
    else:
        leaks = detect_story_stat_leaks(cleaned)
        emit({"kind": "story", "lang": args.lang, "statLeaks": leaks, "ok": len(leaks) == 0, "cleanedText": cleaned})


def cmd_record_scene(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")
    rs = state.get("currentRoundState")
    if not rs:
        raise RuntimeError("No round IN_PROGRESS. Run start-round first.")

    raw_text = load_text_arg(args)
    cleaned = strip_thinking(raw_text)
    drift = detect_narrative_drift(cleaned, lang)

    rs["gmScene"] = cleaned
    rs["sceneType"] = detect_scene_type(cleaned)
    rs["gmCorrection"] = None

    # Clear one-shot pendingSurprise after the scene fires
    cleared_surprise = state.get("pendingSurprise") is not None
    state["pendingSurprise"] = None

    payload = load_json_payload(args)
    added_monsters: list[dict[str, Any]] = []
    added_teammates: list[dict[str, Any]] = []
    activated_npcs: list[str] = []

    if payload.get("newMonsters"):
        existing_names = {m["name"].lower() for m in state.get("monsters", []) if m.get("status") == "active"}
        for md in payload["newMonsters"]:
            name = str(md.get("name", "")).strip()
            if not name or name.lower() in existing_names:
                continue
            m_entry = {
                "id": slugify(name) + "-" + str(rng.randint(100, 999)),
                "name": name,
                "stats": {
                    "hp": int(md.get("hp", md.get("maxHp", 10))),
                    "maxHp": int(md.get("maxHp", md.get("hp", 10))),
                    "ac": int(md.get("ac", 12)),
                    "str": int(md.get("str", 10)),
                    "dex": int(md.get("dex", 10)),
                    "con": int(md.get("con", 10)),
                    "int": int(md.get("int", 10)),
                    "wis": int(md.get("wis", 10)),
                    "cha": int(md.get("cha", 10)),
                    "attacks": md.get("attacks") or [{"name": "Attack", "damage": "1d6", "bonus": 0}],
                    "xpValue": int(md.get("xpValue", 50)),
                },
                "isDefeated": False,
                "status": "active",
                "roundAdded": rs["roundNumber"],
            }
            state.setdefault("monsters", []).append(m_entry)
            existing_names.add(name.lower())
            added_monsters.append(m_entry)

    if payload.get("newTeammates"):
        existing_tm = state.setdefault("teammates", [])
        init_ids = {e["id"] for e in rs["initiativeOrder"]}
        for td in payload["newTeammates"]:
            name = str(td.get("name", "")).strip()
            if not name:
                continue
            if resolve_name_match([t for t in existing_tm if t.get("status") == "active"], name):
                continue
            tstats = dict(td.get("stats") or {})
            tstats.setdefault("hp", int(tstats.get("maxHp", 15)))
            tstats.setdefault("maxHp", int(tstats.get("hp", 15)))
            tstats.setdefault("ac", 12)
            tstats.setdefault("level", 1)
            for k in ("str", "dex", "con", "int", "wis", "cha"):
                tstats.setdefault(k, 10)
            tstats["class"] = td.get("class") or tstats.get("class", "Adventurer")
            tstats["personality"] = td.get("personality", "")
            tstats["voice"] = td.get("voice", "")
            t_entry = {
                "id": "tm-" + slugify(name),
                "name": name,
                "stats": tstats,
                "isDefeated": False,
                "status": "active",
                "roundAdded": rs["roundNumber"],
            }
            existing_tm.append(t_entry)
            added_teammates.append(t_entry)
            # Match OC phase2: add newly extracted teammate to initiativeOrder immediately
            if t_entry["id"] not in init_ids:
                mod = ability_modifier(int(tstats.get("dex", 10)))
                r = roll_die("d20", rng)
                rs["initiativeOrder"].append({
                    "id": t_entry["id"],
                    "name": t_entry["name"],
                    "type": "teammate",
                    "controlMode": "ai",
                    "initiativeRoll": r,
                    "initiativeMod": mod,
                    "initiative": r + mod,
                })
                init_ids.add(t_entry["id"])

    if payload.get("activatedNpcs"):
        active_npcs = state.setdefault("activeNpcs", [])
        existing_npc_l = {n.lower() for n in active_npcs}
        for npc_name in payload["activatedNpcs"]:
            nm = str(npc_name).strip()
            if nm and nm.lower() not in existing_npc_l:
                active_npcs.append(nm)
                existing_npc_l.add(nm.lower())
                activated_npcs.append(nm)

    save_state(cdir, state)
    emit({
        "ok": True,
        "roundNumber": rs["roundNumber"],
        "sceneType": rs["sceneType"],
        "clearedPendingSurprise": cleared_surprise,
        "driftWarning": len(drift) > 0,
        "driftMatches": drift,
        "addedMonsters": added_monsters,
        "addedTeammates": added_teammates,
        "activatedNpcs": activated_npcs,
        "initiativeOrder": rs["initiativeOrder"],
    })


def cmd_record_action(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")
    rs = state.get("currentRoundState")
    if not rs:
        raise RuntimeError("No round IN_PROGRESS. Run start-round first.")

    text = strip_thinking(load_text_arg(args))
    actor_type = args.type
    target_list = state.get("teammates", []) if actor_type == "teammate" else state.get("characters", [])
    actor = resolve_name_match(target_list, args.character)
    if not actor:
        raise ValueError(f"{actor_type.title()} not found: {args.character}")

    is_human = actor_type == "player" and actor.get("controlMode") == "human"
    if args.human:
        is_human = True

    generic_warn = False if is_human else detect_generic_action(text, lang)

    actions_key = "teammateActions" if actor_type == "teammate" else "actions"
    existing = rs.setdefault(actions_key, [])
    # Replace if same character re-records in the same round
    existing[:] = [a for a in existing if a.get("actorId") != actor["id"]]
    order_idx = next((i + 1 for i, e in enumerate(rs["initiativeOrder"]) if e["id"] == actor["id"]), len(existing) + 1)

    entry = {
        "actorId": actor["id"],
        "characterName": actor["name"],
        "type": actor_type,
        "isHumanPlayer": is_human,
        "action": text,
        "order": order_idx,
        "diceRolls": [],
    }
    existing.append(entry)
    existing.sort(key=lambda a: a["order"])
    save_state(cdir, state)

    emit({
        "ok": True,
        "roundNumber": rs["roundNumber"],
        "recorded": entry,
        "genericWarning": generic_warn,
    })


def cmd_resolve_dice(args: argparse.Namespace) -> None:
    rng = _make_rng(args.seed)
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")
    rs = state.get("currentRoundState")
    if not rs:
        raise RuntimeError("No round IN_PROGRESS. Run start-round first.")

    payload = load_json_payload(args)
    roll_specs = payload.get("rolls", []) if isinstance(payload, dict) else []

    all_actors = [c for c in state.get("characters", []) if c.get("isActive", True)] + [
        t for t in state.get("teammates", []) if t.get("status") == "active" and not t.get("isDefeated")
    ]

    results: list[dict[str, Any]] = []
    for spec in roll_specs:
        char_name = str(spec.get("characterName", "")).strip()
        rtype = str(spec.get("type", "ability_check")).strip()
        ability = str(spec.get("ability", "str")).strip().lower()
        dc = int(spec.get("dc") or 0)
        target_ac = spec.get("targetAC")
        target_ac_val = int(target_ac) if target_ac is not None else None
        is_monster = bool(spec.get("isMonsterAttack", False))

        if is_monster:
            modifier = int(spec.get("attackBonus") or 0)
            feat_bonus = 0
        else:
            actor = resolve_name_match(all_actors, char_name)
            if not actor:
                continue
            char_name = actor["name"]
            score = int(actor["stats"].get(ability, 10))
            modifier = ability_modifier(score)
            feat_bonus = int(spec.get("featBonus") or 0)

        reroll = spec.get("reroll")
        first_roll = roll_die("d20", rng)
        final_roll = first_roll
        roll2 = None
        if reroll in ("best_of_two", "worst_of_two"):
            roll2 = roll_die("d20", rng)
            final_roll = max(first_roll, roll2) if reroll == "best_of_two" else min(first_roll, roll2)

        eff_mod = 0 if rtype == "reactive" else modifier
        eff_feat = 0 if rtype == "reactive" else feat_bonus
        total = final_roll + eff_mod + eff_feat

        if rtype == "attack":
            ac_cmp = target_ac_val if target_ac_val is not None else 10
            success = final_roll == 20 or total >= ac_cmp
        elif rtype == "reactive":
            success = True
        else:
            success = final_roll == 20 or total >= dc

        if final_roll == 1 and rtype != "reactive":
            success = False
        if final_roll == 20 and rtype != "reactive":
            success = True

        thresh = spec.get("thresholdNat20")
        thresh_val = int(thresh) if thresh is not None else None
        if thresh_val and final_roll != 1 and total >= thresh_val:
            success = True

        critical = (final_roll in (1, 20)) and rtype != "reactive"

        res: dict[str, Any] = {
            "characterName": char_name,
            "type": rtype,
            "ability": ability,
            "dc": dc,
            "targetAC": target_ac_val,
            "reason": str(spec.get("reason", "")),
            "roll": final_roll,
            "modifier": eff_mod,
            "featBonus": eff_feat,
            "total": total,
            "success": success,
        }
        if roll2 is not None:
            res["roll2"] = roll2
            res["reroll"] = reroll
        if spec.get("featBonusReason"):
            res["featBonusReason"] = str(spec["featBonusReason"])
        if spec.get("triggerCondition"):
            res["triggerCondition"] = str(spec["triggerCondition"])
        if thresh_val is not None:
            res["thresholdNat20"] = thresh_val
        if critical:
            res["critical"] = True
        if is_monster:
            res["isMonsterAttack"] = True
        results.append(res)

    # Wild Card detection: 15% per active player character (d20 <= 3)
    wild_cards: list[str] = []
    wild_rolls: list[dict[str, Any]] = []
    for c in state.get("characters", []):
        if not c.get("isActive", True):
            continue
        wr = roll_die("d20", rng)
        triggered = wr <= 3
        wild_rolls.append({"characterName": c["name"], "roll": wr, "triggered": triggered})
        if triggered:
            wild_cards.append(c["name"])

    rs["diceResults"] = results
    rs["wildCardCharacters"] = wild_cards
    rs["wildCardRolls"] = wild_rolls

    # Attach player/teammate rolls to their action records
    for a in rs.get("actions", []) + rs.get("teammateActions", []):
        a["diceRolls"] = [r for r in results if not r.get("isMonsterAttack") and r["characterName"] == a["characterName"]]

    save_state(cdir, state)
    emit({
        "ok": True,
        "roundNumber": rs["roundNumber"],
        "diceResults": results,
        "wildCardCharacters": wild_cards,
        "wildCardRolls": wild_rolls,
        "formattedSummary": _format_dice_summary_for_gm(results, lang),
    })


def cmd_record_resolution(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    rs = state.get("currentRoundState")
    if not rs:
        raise RuntimeError("No round IN_PROGRESS. Run start-round first.")

    text = strip_thinking(load_text_arg(args))
    wild = rs.get("wildCardCharacters", [])
    rs["gmResolution"] = text
    rs["wildCardBanner"] = f"Wild card — {', '.join(wild)}" if wild else None
    save_state(cdir, state)
    emit({"ok": True, "roundNumber": rs["roundNumber"], "length": len(text), "wildCardCharacters": wild})


def _apply_hp_with_temp(stats: dict[str, Any], hp_change: int, temp_hp_change: int = 0) -> tuple[int, int, int, int]:
    current_hp = int(stats.get("hp", 10))
    max_hp = int(stats.get("maxHp", 10))
    temp_hp = int(stats.get("tempHp", 0))

    if temp_hp_change and temp_hp_change > 0:
        temp_hp = max(temp_hp, int(temp_hp_change))

    actual = int(hp_change or 0)
    if actual < 0:
        damage = -actual
        if temp_hp > 0:
            if temp_hp >= damage:
                temp_hp -= damage
                actual = 0
            else:
                actual = -(damage - temp_hp)
                temp_hp = 0

    new_hp = max(0, min(max_hp, current_hp + actual))
    stats["hp"] = new_hp
    if temp_hp > 0:
        stats["tempHp"] = temp_hp
    else:
        stats.pop("tempHp", None)
    return current_hp, new_hp, max_hp, temp_hp


def _append_gm_memory_line(cdir: pathlib.Path, round_label: str, line: str) -> None:
    mem_path = cdir / "memory" / "gm.md"
    existing = read_text(mem_path) if mem_path.exists() else "# GM Memory\n\n"
    write_text(mem_path, existing.rstrip() + f"\n\n### {round_label}\n- {line}\n")


def cmd_apply_stats(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")
    round_num = (state.get("currentRoundState") or {}).get("roundNumber") or state.get("currentRound", 0)

    # Shortcut: --add-feat mode for saving a newly generated level-up feat
    if args.add_feat:
        payload = load_json_payload(args)
        cname = payload.get("characterName") or args.character
        fname = payload.get("name")
        fdesc = payload.get("description")
        if not cname or not fname or not fdesc:
            raise ValueError("--add-feat requires characterName, name, and description.")
        char = resolve_name_match(state.get("characters", []), cname)
        if not char:
            raise ValueError(f"Character not found: {cname}")
        feats = char["stats"].setdefault("feats", [])
        feat_obj = {"name": str(fname).strip(), "description": str(fdesc).strip()}
        feats.append(feat_obj)
        save_state(cdir, state)
        msg = (
            f"✨ [专长获得 - 第{round_num}回合] {char['name']} 学会了新专长「{feat_obj['name']}」：{feat_obj['description']}"
            if lang == "zh"
            else f"✨ [FEAT GAINED - Round {round_num}] {char['name']} learned a new feat \"{feat_obj['name']}\": {feat_obj['description']}"
        )
        _append_gm_memory_line(cdir, f"Round {round_num}", msg)
        emit({"ok": True, "characterName": char["name"], "feat": feat_obj})
        return

    payload = load_json_payload(args)
    changes = payload.get("changes", [])

    chars = state.get("characters", [])
    monsters = state.get("monsters", [])
    teammates = state.get("teammates", [])

    player_updates: list[dict[str, Any]] = []
    monster_updates: list[dict[str, Any]] = []
    teammate_updates: list[dict[str, Any]] = []
    level_ups: list[dict[str, Any]] = []
    feat_grants: list[dict[str, Any]] = []
    misc_updates: list[dict[str, Any]] = []

    valid_attrs = {"str", "dex", "con", "int", "wis", "cha", "ac"}

    for ch in changes:
        name = str(ch.get("characterName", "")).strip()
        if not name:
            continue
        reason = str(ch.get("reason", ""))
        hp_chg = int(ch.get("hpChange") or 0)
        temp_hp_chg = int(ch.get("tempHpChange") or 0)
        xp_chg = int(ch.get("xpChange") or 0)

        target_char = resolve_name_match(chars, name)
        if target_char:
            s = target_char["stats"]
            if hp_chg != 0 or temp_hp_chg > 0:
                _, new_hp, max_hp, new_temp = _apply_hp_with_temp(s, hp_chg, temp_hp_chg)
                player_updates.append({
                    "characterName": target_char["name"],
                    "hpChange": hp_chg,
                    "tempHp": new_temp,
                    "newHp": new_hp,
                    "maxHp": max_hp,
                    "reason": reason,
                })

            attrs = ch.get("attributes")
            if isinstance(attrs, dict) and attrs:
                changed_attrs = {}
                for k, v in attrs.items():
                    kl = str(k).lower()
                    if kl in valid_attrs and isinstance(v, (int, float)):
                        s[kl] = int(s.get(kl, 10)) + int(v)
                        changed_attrs[kl] = s[kl]
                if changed_attrs:
                    misc_updates.append({"characterName": target_char["name"], "attributes": changed_attrs})

            fg = ch.get("featGrant")
            if isinstance(fg, dict) and fg.get("name") and fg.get("description"):
                feat_obj = {"name": str(fg["name"]).strip(), "description": str(fg["description"]).strip()}
                s.setdefault("feats", []).append(feat_obj)
                feat_grants.append({"characterName": target_char["name"], "feat": feat_obj})
                msg = (
                    f"✨ [专长获得 - 第{round_num}回合] {target_char['name']} 学会了新专长「{feat_obj['name']}」：{feat_obj['description']}"
                    if lang == "zh"
                    else f"✨ [FEAT GAINED - Round {round_num}] {target_char['name']} learned a new feat \"{feat_obj['name']}\": {feat_obj['description']}"
                )
                _append_gm_memory_line(cdir, f"Round {round_num}", msg)

            # Inventory & conditions extensions
            for item in ch.get("inventoryAdd") or []:
                inv = target_char.setdefault("inventory", [])
                if item not in inv:
                    inv.append(item)
            for item in ch.get("inventoryRemove") or []:
                inv = target_char.setdefault("inventory", [])
                if item in inv:
                    inv.remove(item)
            for cond in ch.get("conditionsAdd") or []:
                conds = target_char.setdefault("conditions", [])
                if cond not in conds:
                    conds.append(cond)
            for cond in ch.get("conditionsRemove") or []:
                conds = target_char.setdefault("conditions", [])
                if cond in conds:
                    conds.remove(cond)

            # XP & Multi-level-up (matches OC: threshold = level * (level + 1) * 500)
            if xp_chg != 0:
                cur_xp = int(s.get("xp", 0))
                cur_lvl = int(s.get("level", 1))
                new_xp = max(0, cur_xp + xp_chg)
                new_lvl = cur_lvl
                leveled = False
                threshold = new_lvl * (new_lvl + 1) * 500
                while new_xp >= threshold and new_lvl < 100:
                    new_lvl += 1
                    leveled = True
                    threshold = new_lvl * (new_lvl + 1) * 500
                    s["maxHp"] = int(s.get("maxHp", 10)) + 12
                    s["hp"] = int(s.get("hp", 10)) + 12
                    pstat = determine_primary_stat(str(s.get("class", "")))
                    s[pstat] = int(s.get(pstat, 10)) + 1
                    s["ac"] = calculate_ac(int(s.get("dex", 10)), new_lvl, apply_level_bonus=True)
                s["xp"] = new_xp
                s["level"] = new_lvl
                if leveled:
                    lu = {
                        "characterName": target_char["name"],
                        "oldLevel": cur_lvl,
                        "newLevel": new_lvl,
                        "newMaxHp": s["maxHp"],
                        "newAc": s["ac"],
                        "needsFeatGeneration": True,
                        "levelsGained": new_lvl - cur_lvl,
                    }
                    level_ups.append(lu)
                    msg = (
                        f"⭐ [升级事件 - 第{round_num}回合] {target_char['name']} 从 {cur_lvl} 级升至 {new_lvl} 级。GM可在叙事中体现这一成长，但无需强制提及。"
                        if lang == "zh"
                        else f"⭐ [LEVEL UP - Round {round_num}] {target_char['name']} advanced from Level {cur_lvl} to Level {new_lvl}. The GM may acknowledge this growth in the narrative."
                    )
                    _append_gm_memory_line(cdir, f"Round {round_num}", msg)
            continue

        # Check monsters
        active_monsters = [m for m in monsters if m.get("status") == "active"]
        target_m = resolve_name_match(active_monsters, name) or resolve_name_match(monsters, name)
        if target_m and (hp_chg != 0 or temp_hp_chg > 0):
            _, new_hp, max_hp, _ = _apply_hp_with_temp(target_m["stats"], hp_chg, temp_hp_chg)
            defeated = new_hp <= 0
            target_m["isDefeated"] = defeated
            target_m["status"] = "defeated" if defeated else "active"
            monster_updates.append({
                "monsterName": target_m["name"],
                "hpChange": hp_chg,
                "newHp": new_hp,
                "maxHp": max_hp,
                "isDefeated": defeated,
                "reason": reason,
            })
            continue

        # Check teammates
        active_tm = [t for t in teammates if t.get("status") == "active"]
        target_t = resolve_name_match(active_tm, name)
        if target_t and hp_chg != 0:
            _, new_hp, max_hp, _ = _apply_hp_with_temp(target_t["stats"], hp_chg, 0)
            defeated = new_hp <= 0
            target_t["isDefeated"] = defeated
            target_t["status"] = "defeated" if defeated else "active"
            teammate_updates.append({
                "teammateName": target_t["name"],
                "hpChange": hp_chg,
                "newHp": new_hp,
                "maxHp": max_hp,
                "isDefeated": defeated,
                "reason": reason,
            })

    # Optional cleanup arrays
    removals: dict[str, list[dict[str, str]]] = {
        "monstersRemoved": [],
        "monstersSaved": [],
        "teammatesRemoved": [],
        "npcsRemoved": [],
    }
    for entry in payload.get("removeMonsters") or []:
        nm = entry.get("name", "") if isinstance(entry, dict) else str(entry)
        rsn = entry.get("reason", "left scene") if isinstance(entry, dict) else "left scene"
        m = resolve_name_match([x for x in monsters if x.get("status") == "active"], nm)
        if m:
            m["status"] = "escaped"
            removals["monstersRemoved"].append({"name": m["name"], "reason": rsn})
    for entry in payload.get("saveMonsters") or []:
        nm = entry.get("name", "") if isinstance(entry, dict) else str(entry)
        rsn = entry.get("reason", "saved for reuse") if isinstance(entry, dict) else "saved for reuse"
        m = resolve_name_match([x for x in monsters if x.get("status") in ("active", "escaped")], nm)
        if m:
            m["status"] = "saved"
            removals["monstersSaved"].append({"name": m["name"], "reason": rsn})
    for entry in payload.get("removeTeammates") or []:
        nm = entry.get("name", "") if isinstance(entry, dict) else str(entry)
        rsn = entry.get("reason", "departed") if isinstance(entry, dict) else "departed"
        t = resolve_name_match([x for x in teammates if x.get("status") == "active" and not x.get("isDefeated")], nm)
        if t:
            t["status"] = "fled"
            removals["teammatesRemoved"].append({"name": t["name"], "reason": rsn})
    active_npcs = state.setdefault("activeNpcs", [])
    for entry in payload.get("removeNpcs") or []:
        nm = entry.get("name", "") if isinstance(entry, dict) else str(entry)
        rsn = entry.get("reason", "departed") if isinstance(entry, dict) else "departed"
        found = next((n for n in active_npcs if n.lower() == nm.strip().lower()), None)
        if found:
            active_npcs.remove(found)
            removals["npcsRemoved"].append({"name": found, "reason": rsn})

    result_summary = {
        "playerUpdates": player_updates,
        "monsterUpdates": monster_updates,
        "teammateUpdates": teammate_updates,
        "levelUps": level_ups,
        "featGrants": feat_grants,
        "miscUpdates": misc_updates,
        "removals": removals,
    }
    if state.get("currentRoundState") is not None:
        state["currentRoundState"]["statChanges"] = result_summary

    save_state(cdir, state)
    emit({"ok": True, "roundNumber": round_num, **result_summary})


def cmd_complete_round(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    rs = state.get("currentRoundState")
    if not rs:
        raise RuntimeError("No round IN_PROGRESS to complete.")

    rnum = int(rs["roundNumber"])
    scene_type = rs.get("sceneType") or detect_scene_type(rs.get("gmScene") or "")

    # Strip preRoundSnapshot before archiving to keep rounds.jsonl readable & lean
    archived = {k: v for k, v in rs.items() if k != "preRoundSnapshot"}
    archived["status"] = "COMPLETED"
    archived["sceneType"] = scene_type
    archived["completedAt"] = now_iso()
    append_jsonl(cdir / "rounds.jsonl", archived)

    state.setdefault("recentSceneTypes", []).append(scene_type)
    state["currentRoundState"] = None

    max_rounds = state.get("maxRounds")
    game_ended = False
    if max_rounds and rnum >= max_rounds:
        state["status"] = "FINISHED"
        game_ended = True

    save_state(cdir, state)

    mem_iv = int(state.get("intervals", {}).get("memory", MEMORY_CYCLE_INTERVAL))
    rev_iv = int(state.get("intervals", {}).get("storylineReview", STORYLINE_REVIEW_INTERVAL))

    memory_due = (rnum % mem_iv == 0)
    memory_range = f"{rnum - mem_iv + 1}-{rnum}" if memory_due else None

    # Storyteller is delayed by 1 round so it can look ahead at roundEnd + 1
    storyteller_due = ((rnum - 1) % mem_iv == 0 and rnum > 1)
    storyteller_end = rnum - 1
    storyteller_range = f"{storyteller_end - mem_iv + 1}-{storyteller_end}" if storyteller_due else None

    review_due = (rnum % rev_iv == 0)

    emit({
        "ok": True,
        "completedRound": rnum,
        "sceneType": scene_type,
        "gameEnded": game_ended,
        "status": state["status"],
        "memoryDue": memory_due,
        "memoryRange": memory_range,
        "storytellerDue": storyteller_due,
        "storytellerRange": storyteller_range,
        "storytellerLookaheadRound": rnum if storyteller_due else None,
        "storylineReviewDue": review_due,
    })


def cmd_append_memory(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    content = strip_thinking(load_text_arg(args)).strip()
    target = args.target.strip()
    if target.lower() == "gm":
        mem_path = cdir / "memory" / "gm.md"
    else:
        char = resolve_name_match(state.get("characters", []), target)
        slug = char["slug"] if char else slugify(target)
        mem_path = cdir / "memory" / f"{slug}.md"

    existing = read_text(mem_path) if mem_path.exists() else f"# Memory — {target}\n\n"
    write_text(mem_path, existing.rstrip() + f"\n\n### Rounds {args.round_range}\n{content}\n")
    emit({"ok": True, "file": str(mem_path), "roundRange": args.round_range})


def cmd_append_story(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    content = strip_thinking(load_text_arg(args)).strip()
    leaks = detect_story_stat_leaks(content) if args.check_stats else []
    story_path = cdir / "story.md"
    existing = read_text(story_path) if story_path.exists() else ""
    sep = "\n\n" if existing.strip() else ""
    write_text(story_path, existing.rstrip() + sep + f"<!-- rounds:{args.round_range} -->\n\n{content}\n")
    emit({
        "ok": True,
        "file": str(story_path),
        "roundRange": args.round_range,
        "statLeakWarning": len(leaks) > 0,
        "statLeaks": leaks,
    })


def extract_protected_sections(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    idx = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal idx
        key = f"[[PROTECTED_{idx}]]"
        mapping[key] = match.group(0)
        idx += 1
        return key

    out = re.sub(r"##do not change##([\s\S]*?)##do not change end##", _repl, text, flags=re.I)
    return out, mapping


def restore_protected_sections(text: str, mapping: dict[str, str]) -> str:
    result = text
    for key, original in mapping.items():
        if key in result:
            result = result.replace(key, original)
        else:
            result = result.rstrip() + "\n" + original
    return result


def cmd_storyline_protect(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    sl_path = cdir / "storyline.md"
    original = read_text(sl_path) if sl_path.exists() else ""
    sanitized, mapping = extract_protected_sections(original)
    write_json(cdir / ".storyline_protected.json", mapping)
    emit({
        "ok": True,
        "protectedCount": len(mapping),
        "protectedKeys": list(mapping.keys()),
        "storylineForAI": sanitized,
        "originalLength": len(original),
    })


def cmd_update_world(args: argparse.Namespace) -> None:
    """Phase 5.5: update quests, replan triggers, factions/clocks/members, locations, lore, and emergent world NPCs."""
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    lang = state.get("language", "en")
    round_num = int((state.get("currentRoundState") or {}).get("roundNumber") or state.get("currentRound", 0))
    payload = load_json_payload(args)

    quests = state.setdefault("quests", [])
    ledger = _ensure_world_ledger(state)

    updated_quests: list[dict[str, Any]] = []
    replan_events: list[dict[str, Any]] = []
    updated_factions: list[dict[str, Any]] = []
    triggered_clocks: list[dict[str, Any]] = []
    added_locations: list[dict[str, Any]] = []
    added_lore: list[dict[str, Any]] = []
    added_world_npcs: list[str] = []

    # --- Quests upsert & automatic main-quest replan tracking ---
    old_forfeited_main: list[str] = []
    new_active_main: list[str] = []
    for qin in payload.get("quests") or []:
        if not isinstance(qin, dict):
            continue
        qid = str(qin.get("id") or "").strip()
        qtitle = str(qin.get("title") or "").strip()
        if not qid and not qtitle:
            continue
        target = None
        if qid:
            target = next((q for q in quests if str(q.get("id", "")).lower() == qid.lower()), None)
        if not target and qtitle:
            target = next((q for q in quests if str(q.get("title", "")).strip().lower() == qtitle.lower()), None)

        prev_status = target.get("status") if target else None
        if target is None:
            new_q: dict[str, Any] = {
                "id": qid or slugify(qtitle),
                "title": qtitle or qid,
                "type": str(qin.get("type") or "side").lower(),
                "status": str(qin.get("status") or "active").lower(),
                "objective": str(qin.get("objective") or ""),
                "stakes": str(qin.get("stakes") or ""),
                "currentBeat": str(qin.get("currentBeat") or ""),
                "milestones": list(qin.get("milestones") or []),
                "consequencesIfIgnored": str(qin.get("consequencesIfIgnored") or ""),
                "replanReason": str(qin.get("replanReason") or ""),
                "createdRound": round_num,
                "updatedRound": round_num,
            }
            for ms in qin.get("milestonesAdd") or []:
                if ms not in new_q["milestones"]:
                    new_q["milestones"].append(ms)
            quests.append(new_q)
            target = new_q
            if target["type"] == "main" and target["status"] == "active":
                new_active_main.append(target["title"])
        else:
            for field in ("title", "type", "status", "objective", "stakes", "currentBeat", "consequencesIfIgnored", "replanReason"):
                if field in qin and qin[field] is not None:
                    val = str(qin[field])
                    target[field] = val.lower() if field in ("type", "status") else val
            if isinstance(qin.get("milestones"), list):
                target["milestones"] = list(qin["milestones"])
            for ms in qin.get("milestonesAdd") or []:
                m_list = target.setdefault("milestones", [])
                if ms not in m_list:
                    m_list.append(ms)
            target["updatedRound"] = round_num

        if target.get("type") == "main" and target.get("status") in ("forfeited", "diverged", "failed") and prev_status != target.get("status"):
            old_forfeited_main.append(target["title"])
            reason = str(qin.get("replanReason") or target.get("replanReason") or f"status changed to {target['status']}")
            rp = {
                "round": round_num,
                "trigger": target["status"],
                "oldQuest": target["title"],
                "newQuest": "",
                "summary": reason,
            }
            ledger["replanLog"].append(rp)
            replan_events.append(rp)
            mem_line = (
                f"🧭 [主线重规划 - 第{round_num}回合] 主线「{target['title']}」状态变为 {target['status']}：{reason}"
                if lang == "zh"
                else f"🧭 [MAIN QUEST REPLAN - Round {round_num}] Main quest \"{target['title']}\" marked {target['status']}: {reason}"
            )
            _append_gm_memory_line(cdir, f"Round {round_num}", mem_line)

        updated_quests.append(copy.deepcopy(target))

    # Pair any newly added active main quest with forfeited/replaced main quests
    if new_active_main:
        for rp in replan_events:
            if not rp["newQuest"]:
                rp["newQuest"] = new_active_main[0]
        if not replan_events:
            prior_main = [q for q in quests if q.get("type") == "main" and q.get("title") not in new_active_main and q.get("status") in ("forfeited", "diverged", "failed")]
            if prior_main:
                old_title = prior_main[-1]["title"]
                rp = {
                    "round": round_num,
                    "trigger": "replaced",
                    "oldQuest": old_title,
                    "newQuest": new_active_main[0],
                    "summary": f"Replaced \"{old_title}\" with \"{new_active_main[0]}\".",
                }
                ledger["replanLog"].append(rp)
                replan_events.append(rp)
                mem_line = (
                    f"🧭 [新主线 - 第{round_num}回合] 以「{new_active_main[0]}」接替「{old_title}」。"
                    if lang == "zh"
                    else f"🧭 [NEW MAIN QUEST - Round {round_num}] Replaced \"{old_title}\" with \"{new_active_main[0]}\"."
                )
                _append_gm_memory_line(cdir, f"Round {round_num}", mem_line)

    # --- Factions, clocks & individual members ---
    faction_inputs = payload.get("factions") or []
    if faction_inputs:
        if not isinstance(state.get("world"), dict):
            state["world"] = {
                "name": state.get("title", "World"),
                "sourceFile": "",
                "description": state.get("startingScenario", ""),
                "lore": "",
                "toneAndAtmosphere": "",
                "factions": [],
                "gmNotes": "",
                "worldNpcs": [],
            }
        w_factions = state["world"].setdefault("factions", [])
        for fin in faction_inputs:
            if not isinstance(fin, dict) or not fin.get("name"):
                continue
            fname = str(fin["name"]).strip()
            existing_f = resolve_name_match(w_factions, fname)
            if existing_f is None:
                existing_f = _normalize_faction({"name": fname})
                w_factions.append(existing_f)
            else:
                # Ensure legacy factions have enriched keys
                existing_f.setdefault("agenda", "")
                existing_f.setdefault("clock", None)
                if not isinstance(existing_f.get("members"), list):
                    existing_f["members"] = []
                existing_f.setdefault("notes", "")

            for fld in ("stance", "agenda", "notes"):
                if fld in fin and fin[fld] is not None:
                    existing_f[fld] = str(fin[fld])

            if isinstance(fin.get("clock"), dict):
                cin = fin["clock"]
                cmax = max(1, int(cin.get("max", 6)))
                cprog = max(0, min(cmax, int(cin.get("progress", 0))))
                existing_f["clock"] = {
                    "label": str(cin.get("label") or (existing_f["clock"] or {}).get("label") or "Clock"),
                    "progress": cprog,
                    "max": cmax,
                }
            if fin.get("clockDelta") is not None and isinstance(existing_f.get("clock"), dict):
                clk = existing_f["clock"]
                cmax = max(1, int(clk.get("max", 6)))
                clk["progress"] = max(0, min(cmax, int(clk.get("progress", 0)) + int(fin["clockDelta"])))

            if isinstance(existing_f.get("clock"), dict) and existing_f["clock"]["progress"] >= existing_f["clock"]["max"]:
                clk = existing_f["clock"]
                trig = {
                    "faction": existing_f["name"],
                    "label": clk.get("label", "Clock"),
                    "progress": clk["progress"],
                    "max": clk["max"],
                }
                triggered_clocks.append(trig)
                mem_line = (
                    f"⏰ [派系时钟触发 - 第{round_num}回合] {existing_f['name']}「{clk.get('label', 'Clock')}」已满 ({clk['progress']}/{clk['max']})！"
                    if lang == "zh"
                    else f"⏰ [FACTION CLOCK FULL - Round {round_num}] {existing_f['name']} \"{clk.get('label', 'Clock')}\" filled ({clk['progress']}/{clk['max']})!"
                )
                _append_gm_memory_line(cdir, f"Round {round_num}", mem_line)

            for minp in fin.get("members") or []:
                if not isinstance(minp, dict) or not minp.get("name"):
                    continue
                mname = str(minp["name"]).strip()
                m_list = existing_f.setdefault("members", [])
                ex_m = resolve_name_match(m_list, mname)
                if ex_m is None:
                    ex_m = {
                        "name": mname,
                        "role": str(minp.get("role") or ""),
                        "attitude": str(minp.get("attitude") or "neutral"),
                        "agenda": str(minp.get("agenda") or ""),
                        "status": str(minp.get("status") or "active"),
                        "lastAction": str(minp.get("lastAction") or ""),
                        "updatedRound": round_num,
                    }
                    m_list.append(ex_m)
                else:
                    for mf in ("role", "attitude", "agenda", "status", "lastAction"):
                        if mf in minp and minp[mf] is not None:
                            ex_m[mf] = str(minp[mf])
                    ex_m["updatedRound"] = round_num

            updated_factions.append(copy.deepcopy(existing_f))

    # --- Discovered locations ---
    for loc in payload.get("locations") or []:
        if isinstance(loc, str):
            loc_obj = {"name": loc.strip(), "details": ""}
        elif isinstance(loc, dict) and loc.get("name"):
            loc_obj = {"name": str(loc["name"]).strip(), "details": str(loc.get("details") or "")}
        else:
            continue
        if not loc_obj["name"]:
            continue
        ex_loc = resolve_name_match(ledger["locations"], loc_obj["name"])
        if ex_loc is None:
            loc_obj["addedRound"] = round_num
            ledger["locations"].append(loc_obj)
            added_locations.append(loc_obj)
        else:
            if loc_obj["details"]:
                ex_loc["details"] = loc_obj["details"]
            ex_loc["updatedRound"] = round_num
            added_locations.append(copy.deepcopy(ex_loc))

    # --- Lore updates ---
    for litem in payload.get("loreUpdates") or []:
        entry_txt = litem.get("entry", "") if isinstance(litem, dict) else str(litem)
        entry_txt = entry_txt.strip()
        if not entry_txt:
            continue
        rec = {"round": round_num, "entry": entry_txt}
        ledger["loreUpdates"].append(rec)
        added_lore.append(rec)

    # --- Emergent world NPCs ---
    npc_inputs = payload.get("worldNpcs") or []
    if npc_inputs:
        if not isinstance(state.get("world"), dict):
            state["world"] = {
                "name": state.get("title", "World"),
                "sourceFile": "",
                "description": state.get("startingScenario", ""),
                "lore": "",
                "toneAndAtmosphere": "",
                "factions": [],
                "gmNotes": "",
                "worldNpcs": [],
            }
        w_npcs = state["world"].setdefault("worldNpcs", [])
        for nin in npc_inputs:
            if not isinstance(nin, dict) or not nin.get("name"):
                continue
            nname = str(nin["name"]).strip()
            ex_npc = resolve_name_match(w_npcs, nname)
            if ex_npc is None:
                ex_npc = {
                    "name": nname,
                    "summary": str(nin.get("summary") or nin.get("role") or ""),
                    "gender": str(nin.get("gender") or ""),
                    "personality": str(nin.get("personality") or ""),
                    "appearance": str(nin.get("appearance") or ""),
                    "backstory": str(nin.get("backstory") or ""),
                    "abilities": str(nin.get("abilities") or ""),
                    "voiceAndBehavior": str(nin.get("voiceAndBehavior") or ""),
                }
                w_npcs.append(ex_npc)
            else:
                for nf in ("summary", "gender", "personality", "appearance", "backstory", "abilities", "voiceAndBehavior"):
                    if nf in nin and nin[nf] is not None:
                        ex_npc[nf] = str(nin[nf])
            added_world_npcs.append(ex_npc["name"])

    save_state(cdir, state)
    emit({
        "ok": True,
        "roundNumber": round_num,
        "updatedQuests": updated_quests,
        "replanEvents": replan_events,
        "updatedFactions": updated_factions,
        "triggeredClocks": triggered_clocks,
        "addedLocations": added_locations,
        "addedLore": added_lore,
        "addedWorldNpcs": added_world_npcs,
    })


def cmd_storyline_update(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    sl_path = cdir / "storyline.md"
    original = read_text(sl_path) if sl_path.exists() else ""
    prot_path = cdir / ".storyline_protected.json"
    mapping: dict[str, str] = read_json(prot_path) if prot_path.exists() else {}

    payload = load_json_payload(args)
    new_content = payload.get("updatedStoryline", "")
    changelog = payload.get("changelog", "Updated storyline.")
    if not new_content.strip():
        raise ValueError("updatedStoryline is empty.")

    restored = restore_protected_sections(new_content, mapping)

    # OC 80% length safety guard (bypassed for intentional --replan or --force)
    if original.strip() and not args.force and not args.replan and len(restored) < len(original) * 0.8:
        emit({
            "ok": False,
            "rejected": True,
            "reason": f"Updated storyline ({len(restored)} chars) is <80% of original ({len(original)} chars). Use --replan for player-driven divergence or --force to override.",
        })
        sys.exit(2)

    rev_entry: dict[str, Any] = {
        "roundNumber": args.round or state.get("currentRound", 0),
        "changelog": changelog,
        "previousContent": original,
        "newContent": restored,
        "updatedAt": now_iso(),
    }
    if args.replan:
        rev_entry["replan"] = True
    append_jsonl(cdir / "storyline_revisions.jsonl", rev_entry)
    write_text(sl_path, restored.rstrip() + "\n")
    if prot_path.exists():
        prot_path.unlink()
    emit({
        "ok": True,
        "roundNumber": args.round or state.get("currentRound", 0),
        "changelog": changelog,
        "replan": bool(args.replan),
        "newLength": len(restored),
    })


def cmd_rerun_round(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    rs = state.get("currentRoundState")

    if rs is not None:
        # Roll back to pre-round entity snapshot if present
        snap = rs.get("preRoundSnapshot")
        if snap:
            for k in ("characters", "monsters", "teammates", "activeNpcs", "quests", "worldLedger", "world"):
                if k in snap:
                    state[k] = copy.deepcopy(snap[k])
        rs["gmScene"] = None
        rs["gmResolution"] = None
        rs["actions"] = []
        rs["teammateActions"] = []
        rs["diceResults"] = []
        rs["wildCardCharacters"] = []
        rs["wildCardRolls"] = []
        rs["statChanges"] = None
        rs["gmCorrection"] = args.correction
        rs["status"] = "IN_PROGRESS"
        save_state(cdir, state)
        emit({"ok": True, "roundNumber": rs["roundNumber"], "restoredFrom": "in_progress", "gmCorrection": args.correction})
        return

    # Otherwise pop the last completed round
    rounds = read_jsonl(cdir / "rounds.jsonl")
    if not rounds:
        raise RuntimeError("No round to rerun.")
    last = rounds.pop()
    write_jsonl(cdir / "rounds.jsonl", rounds)
    if state.get("recentSceneTypes"):
        state["recentSceneTypes"].pop()

    # Best-effort reverse of numeric stat changes from statChanges?
    # Since rounds.jsonl strips preRoundSnapshot, note clearly if already completed.
    new_rs = {
        **last,
        "status": "IN_PROGRESS",
        "gmScene": None,
        "gmResolution": None,
        "actions": [],
        "teammateActions": [],
        "diceResults": [],
        "wildCardCharacters": [],
        "wildCardRolls": [],
        "statChanges": None,
        "gmCorrection": args.correction,
        "preRoundSnapshot": _snapshot_entities(state),
    }
    state["currentRoundState"] = new_rs
    state["currentRound"] = last["roundNumber"]
    if state.get("status") == "FINISHED":
        state["status"] = "PLAYING"
    save_state(cdir, state)
    emit({
        "ok": True,
        "roundNumber": last["roundNumber"],
        "restoredFrom": "last_completed",
        "note": "Cleared scene/actions/dice/resolution. Note: if stats changed in that completed round, verify HP/XP via status.",
        "gmCorrection": args.correction,
    })


def cmd_set_directive(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    if args.clear:
        state["gmContext"] = None
    else:
        state["gmContext"] = args.text
    save_state(cdir, state)
    emit({"ok": True, "gmContext": state["gmContext"]})


def cmd_queue_surprise(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    if args.clear:
        state["pendingSurprise"] = None
    else:
        state["pendingSurprise"] = args.text
    save_state(cdir, state)
    emit({"ok": True, "pendingSurprise": state["pendingSurprise"]})


def cmd_set_status(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    state["status"] = args.status.upper()
    save_state(cdir, state)
    emit({"ok": True, "status": state["status"]})


def cmd_restart_campaign(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    snap = state.get("initialSnapshot")
    if not snap:
        raise RuntimeError("No initialSnapshot found in campaign state.")
    for k in ("characters", "monsters", "teammates", "activeNpcs", "quests", "worldLedger", "world", "recentSceneTypes", "pendingSurprise"):
        if k in snap:
            state[k] = copy.deepcopy(snap[k])
    state["currentRound"] = 0
    state["currentRoundState"] = None
    state["gmContext"] = None
    state["status"] = "PLAYING"
    save_state(cdir, state)

    write_text(cdir / "rounds.jsonl", "")
    write_text(cdir / "storyline_revisions.jsonl", "")
    write_text(cdir / "story.md", f"# {state['title']}\n\n")
    mem_dir = cdir / "memory"
    if mem_dir.exists():
        shutil.rmtree(mem_dir)
    mem_dir.mkdir(parents=True, exist_ok=True)
    write_text(mem_dir / "gm.md", f"# GM Memory — {state['title']}\n\n")
    for c in state.get("characters", []):
        write_text(mem_dir / f"{c['slug']}.md", f"# Memory — {c['name']}\n\n")
    emit({"ok": True, "campaignDir": str(cdir), "status": "PLAYING", "currentRound": 0})


def cmd_clone_campaign(args: argparse.Namespace) -> None:
    src = resolve_campaign_dir(args.campaign)
    new_slug = slugify(args.new_slug)
    dst = src.parent / new_slug
    if dst.exists():
        raise FileExistsError(f"Destination already exists: {dst}")
    shutil.copytree(src, dst)
    state = load_state(dst)
    state["slug"] = new_slug
    state["id"] = str(uuid.uuid4())[:8]
    if args.title:
        state["title"] = args.title
    save_state(dst, state)
    if args.reset:
        ns = argparse.Namespace(campaign=str(dst))
        cmd_restart_campaign(ns)
        return
    emit({"ok": True, "clonedTo": str(dst), "slug": new_slug, "title": state["title"]})


def cmd_sync_to_library(args: argparse.Namespace) -> None:
    cdir = resolve_campaign_dir(args.campaign)
    state = load_state(cdir)
    synced: list[str] = []

    if args.characters:
        for c in state.get("characters", []):
            src_file = c.get("sourceFile")
            if not src_file:
                continue
            target = pathlib.Path(src_file)
            if not target.exists():
                continue
            text = read_text(target)
            if args.backup:
                write_text(target.with_suffix(".md.bak"), text)
            stats_copy = copy.deepcopy(c["stats"])
            if c.get("inventory"):
                stats_copy["inventory"] = c["inventory"]
            if c.get("conditions"):
                stats_copy["conditions"] = c["conditions"]
            new_block = "```json\n" + json.dumps(stats_copy, indent=2, ensure_ascii=False) + "\n```"
            pattern = re.compile(r"(##\s+(?:Default Game Stats|Game Stats|Stats|属性|游戏数据)[^\n]*\n[\s\S]*?)```(?:json)?\s*[\s\S]*?```", re.I)
            if pattern.search(text):
                updated = pattern.sub(lambda m: m.group(1) + new_block, text, count=1)
                write_text(target, updated)
                synced.append(str(target))

    if (args.world_notes or args.world_ledger) and state.get("world") and state["world"].get("sourceFile"):
        target = pathlib.Path(state["world"]["sourceFile"])
        if target.exists():
            text = read_text(target)
            if args.backup:
                write_text(target.with_suffix(".md.bak"), text)
            blocks: list[str] = []
            if args.world_notes:
                blocks.append(args.world_notes.strip())
            if args.world_ledger:
                ledger = state.get("worldLedger") or _default_world_ledger()
                if ledger.get("locations"):
                    loc_lines = [f"- **{l['name']}**: {l.get('details', '')}" for l in ledger["locations"]]
                    blocks.append("#### Discovered Locations\n" + "\n".join(loc_lines))
                if ledger.get("loreUpdates"):
                    lore_lines = [f"- (R{x.get('round', '?')}) {x.get('entry', '')}" for x in ledger["loreUpdates"]]
                    blocks.append("#### Lore Updates\n" + "\n".join(lore_lines))
                w_factions = state["world"].get("factions") or []
                if w_factions:
                    f_lines = []
                    for f in w_factions:
                        clk = f.get("clock")
                        clk_txt = f" | Clock: {clk.get('label', 'Clock')} ({clk.get('progress', 0)}/{clk.get('max', 6)})" if isinstance(clk, dict) else ""
                        f_lines.append(f"- **{f['name']}** (Stance: {f.get('stance', 'neutral')}{clk_txt})")
                        for m in f.get("members") or []:
                            f_lines.append(f"  - **{m['name']}** ({m.get('role', '')}) — {m.get('attitude', 'neutral')}: {m.get('lastAction') or m.get('agenda', '')}")
                    blocks.append("#### Faction & Member State\n" + "\n".join(f_lines))
            if blocks:
                note = f"\n\n### Campaign Update — {state['title']} (Round {state['currentRound']})\n" + "\n\n".join(blocks) + "\n"
                write_text(target, text.rstrip() + note)
                synced.append(str(target))

    emit({"ok": True, "syncedFiles": synced})


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Deterministic AI Tabletop RPG & Story Engine CLI")
    p.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible rolls")
    sub = p.add_subparsers(dest="command", required=True)

    # roll
    pr = sub.add_parser("roll", help="Roll dice expressions, ability checks, or attacks")
    pr.add_argument("expression", nargs="?", default="d20", help="Dice expression e.g. d20, 2d6+3")
    pr.add_argument("--modifier", type=int, default=0)
    pr.add_argument("--dc", type=int, default=None)
    pr.add_argument("--ac", type=int, default=None)
    pr.add_argument("--advantage", action="store_true")
    pr.add_argument("--disadvantage", action="store_true")
    pr.add_argument("--label", default=None)
    pr.set_defaults(func=cmd_roll)

    # roll-stats
    prs = sub.add_parser("roll-stats", help="Roll D&D 3.5 stats (4d6 drop lowest)")
    prs.add_argument("--class", dest="char_class", default="fighter")
    prs.add_argument("--level", type=int, default=1)
    prs.set_defaults(func=cmd_roll_stats)

    # init-campaign
    pi = sub.add_parser("init-campaign", help="Initialize a new campaign from library Markdown files")
    pi.add_argument("--title", required=True)
    pi.add_argument("--slug", default=None)
    pi.add_argument("--world", default=None)
    pi.add_argument("--characters", nargs="*", default=[])
    pi.add_argument("--human", nargs="*", default=[])
    pi.add_argument("--chaos", nargs="*", default=[])
    pi.add_argument("--mode", choices=["RPG", "STORY", "rpg", "story"], default="RPG")
    pi.add_argument("--lang", choices=["en", "zh"], default="en")
    pi.add_argument("--scenario", default="")
    pi.add_argument("--storyline", default="")
    pi.add_argument("--storyline-file", default=None)
    pi.add_argument("--max-rounds", type=int, default=None)
    pi.add_argument("--hide-story-arc", action="store_true")
    pi.add_argument("--campaigns-dir", default=None)
    pi.add_argument("--overwrite", action="store_true")
    pi.set_defaults(func=cmd_init_campaign)

    # status
    pst = sub.add_parser("status", help="Show campaign HUD and entity stats")
    pst.add_argument("--campaign", required=True)
    pst.add_argument("--format", choices=["json", "hud"], default="json")
    pst.set_defaults(func=cmd_status)

    # render-hud-html
    prh = sub.add_parser("render-hud-html", help="Render self-contained HTML HUD for Antigravity Generative UI")
    prh.add_argument("--campaign", required=True)
    prh.add_argument("--standalone", action="store_true")
    prh.add_argument("--output", default=None)
    prh.set_defaults(func=cmd_render_hud_html)

    # start-round
    psr = sub.add_parser("start-round", help="Phase 0: initiative, scene diversity, creative seed, surprise")
    psr.add_argument("--campaign", required=True)
    psr.add_argument("--resume", action="store_true")
    psr.add_argument("--correction", default=None)
    psr.set_defaults(func=cmd_start_round)

    # check-filter
    pcf = sub.add_parser("check-filter", help="Run anti-drift, anti-generic, or story-stat-leak filters")
    pcf.add_argument("--kind", choices=["gm", "action", "story"], required=True)
    pcf.add_argument("--lang", choices=["en", "zh"], default="en")
    pcf.add_argument("--text", default=None)
    pcf.add_argument("--file", default=None)
    pcf.add_argument("--stdin", action="store_true")
    pcf.set_defaults(func=cmd_check_filter)

    # record-scene
    prs1 = sub.add_parser("record-scene", help="Phase 1/1.5: save GM scene and optional extracted entities")
    prs1.add_argument("--campaign", required=True)
    prs1.add_argument("--text", default=None)
    prs1.add_argument("--file", default=None)
    prs1.add_argument("--stdin", action="store_true")
    prs1.add_argument("--json", default=None)
    prs1.add_argument("--json-file", default=None)
    prs1.set_defaults(func=cmd_record_scene)

    # record-action
    pra = sub.add_parser("record-action", help="Phase 2: record a player or teammate action")
    pra.add_argument("--campaign", required=True)
    pra.add_argument("--character", required=True)
    pra.add_argument("--type", choices=["player", "teammate"], default="player")
    pra.add_argument("--human", action="store_true")
    pra.add_argument("--text", default=None)
    pra.add_argument("--file", default=None)
    pra.add_argument("--stdin", action="store_true")
    pra.set_defaults(func=cmd_record_action)

    # resolve-dice
    prd = sub.add_parser("resolve-dice", help="Phase 3: execute mechanical roll specs and wild cards")
    prd.add_argument("--campaign", required=True)
    prd.add_argument("--json", default=None)
    prd.add_argument("--json-file", default=None)
    prd.add_argument("--stdin", action="store_true")
    prd.set_defaults(func=cmd_resolve_dice)

    # record-resolution
    prr = sub.add_parser("record-resolution", help="Phase 4: save GM resolution narrative")
    prr.add_argument("--campaign", required=True)
    prr.add_argument("--text", default=None)
    prr.add_argument("--file", default=None)
    prr.add_argument("--stdin", action="store_true")
    prr.set_defaults(func=cmd_record_resolution)

    # apply-stats
    pas = sub.add_parser("apply-stats", help="Phase 5: apply HP/tempHP/XP/level-up/feats/cleanup updates")
    pas.add_argument("--campaign", required=True)
    pas.add_argument("--add-feat", action="store_true")
    pas.add_argument("--character", default=None)
    pas.add_argument("--json", default=None)
    pas.add_argument("--json-file", default=None)
    pas.add_argument("--stdin", action="store_true")
    pas.set_defaults(func=cmd_apply_stats)

    # complete-round
    pcr = sub.add_parser("complete-round", help="Finalize current round and report cadence triggers")
    pcr.add_argument("--campaign", required=True)
    pcr.set_defaults(func=cmd_complete_round)

    # append-memory
    pam = sub.add_parser("append-memory", help="Phase 6: append consolidated memory block")
    pam.add_argument("--campaign", required=True)
    pam.add_argument("--target", default="gm", help="'gm' or character name/slug")
    pam.add_argument("--round-range", required=True)
    pam.add_argument("--text", default=None)
    pam.add_argument("--file", default=None)
    pam.add_argument("--stdin", action="store_true")
    pam.set_defaults(func=cmd_append_memory)

    # append-story
    pas2 = sub.add_parser("append-story", help="Phase 7: append novelist prose segment to story.md")
    pas2.add_argument("--campaign", required=True)
    pas2.add_argument("--round-range", required=True)
    pas2.add_argument("--check-stats", action="store_true")
    pas2.add_argument("--text", default=None)
    pas2.add_argument("--file", default=None)
    pas2.add_argument("--stdin", action="store_true")
    pas2.set_defaults(func=cmd_append_story)

    # storyline-protect
    pslp = sub.add_parser("storyline-protect", help="Extract ##do not change## protected sections before review")
    pslp.add_argument("--campaign", required=True)
    pslp.set_defaults(func=cmd_storyline_protect)

    # update-world
    puw = sub.add_parser("update-world", help="Phase 5.5: update quests, factions/clocks/members, locations, lore, and emergent NPCs")
    puw.add_argument("--campaign", required=True)
    puw.add_argument("--json", default=None)
    puw.add_argument("--json-file", default=None)
    puw.add_argument("--stdin", action="store_true")
    puw.set_defaults(func=cmd_update_world)

    # storyline-update
    pslu = sub.add_parser("storyline-update", help="Restore protected sections, check 80%% guard, save revision")
    pslu.add_argument("--campaign", required=True)
    pslu.add_argument("--round", type=int, default=None)
    pslu.add_argument("--replan", action="store_true", help="Allow major arc restructure after main-quest divergence/forfeit")
    pslu.add_argument("--force", action="store_true")
    pslu.add_argument("--json", default=None)
    pslu.add_argument("--json-file", default=None)
    pslu.add_argument("--stdin", action="store_true")
    pslu.set_defaults(func=cmd_storyline_update)

    # rerun-round
    prerun = sub.add_parser("rerun-round", help="Reset current/last round with optional GM correction")
    prerun.add_argument("--campaign", required=True)
    prerun.add_argument("--correction", default=None)
    prerun.set_defaults(func=cmd_rerun_round)

    # set-directive
    pdir = sub.add_parser("set-directive", help="Set or clear player directive (gmContext)")
    pdir.add_argument("--campaign", required=True)
    pdir.add_argument("--text", default=None)
    pdir.add_argument("--clear", action="store_true")
    pdir.set_defaults(func=cmd_set_directive)

    # queue-surprise
    psurp = sub.add_parser("queue-surprise", help="Queue or clear one-shot pendingSurprise")
    psurp.add_argument("--campaign", required=True)
    psurp.add_argument("--text", default=None)
    psurp.add_argument("--clear", action="store_true")
    psurp.set_defaults(func=cmd_queue_surprise)

    # set-status
    pstat = sub.add_parser("set-status", help="Set campaign status (PLAYING, PAUSED, FINISHED)")
    pstat.add_argument("--campaign", required=True)
    pstat.add_argument("--status", choices=["PLAYING", "PAUSED", "FINISHED"], required=True)
    pstat.set_defaults(func=cmd_set_status)

    # restart-campaign
    prestart = sub.add_parser("restart-campaign", help="Reset campaign back to Round 0 from initialSnapshot")
    prestart.add_argument("--campaign", required=True)
    prestart.set_defaults(func=cmd_restart_campaign)

    # clone-campaign
    pclone = sub.add_parser("clone-campaign", help="Clone campaign into a new slug")
    pclone.add_argument("--campaign", required=True)
    pclone.add_argument("--new-slug", required=True)
    pclone.add_argument("--title", default=None)
    pclone.add_argument("--reset", action="store_true")
    pclone.set_defaults(func=cmd_clone_campaign)

    # sync-to-library
    psync = sub.add_parser("sync-to-library", help="Export evolved character stats/world notes back to library/")
    psync.add_argument("--campaign", required=True)
    psync.add_argument("--characters", action="store_true")
    psync.add_argument("--world-notes", default=None)
    psync.add_argument("--world-ledger", action="store_true", help="Append discovered locations, lore updates, and faction state")
    psync.add_argument("--backup", action="store_true")
    psync.set_defaults(func=cmd_sync_to_library)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
