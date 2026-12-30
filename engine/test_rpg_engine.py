#!/usr/bin/env python3
"""Unit and integration tests for engine/rpg_engine.py."""

from __future__ import annotations

import io
import json
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rpg_engine as eng

ENGINE_PATH = pathlib.Path(__file__).resolve().parent / "rpg_engine.py"


def run_cli(*args: str, stdin_text: str | None = None) -> tuple[int, dict | str]:
    proc = subprocess.run(
        [sys.executable, str(ENGINE_PATH), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out = proc.stdout.strip()
    if proc.returncode == 0 and out:
        return proc.returncode, json.loads(out)
    return proc.returncode, (out or proc.stderr.strip())


class TestMathAndFormulas(unittest.TestCase):
    def test_ability_modifier(self) -> None:
        self.assertEqual(eng.ability_modifier(10), 0)
        self.assertEqual(eng.ability_modifier(11), 0)
        self.assertEqual(eng.ability_modifier(12), 1)
        self.assertEqual(eng.ability_modifier(15), 2)
        self.assertEqual(eng.ability_modifier(9), -1)
        self.assertEqual(eng.ability_modifier(8), -1)
        self.assertEqual(eng.ability_modifier(7), -2)

    def test_calculate_hp(self) -> None:
        # Level 1 fighter (d10), CON 14 (+2) => 12
        self.assertEqual(eng.calculate_hp(10, 1, 14), 12)
        # Level 1 wizard (d4), CON 6 (-2) => max(1, 2) = 2
        self.assertEqual(eng.calculate_hp(4, 1, 6), 2)
        # Level 1 wizard (d4), CON 1 (-5) => clamped to 1
        self.assertEqual(eng.calculate_hp(4, 1, 1), 1)
        # Level 3 fighter (d10), CON 14 (+2): avgRoll=ceil(11/2)=6 => 10 + 2*6 + 3*2 = 28
        self.assertEqual(eng.calculate_hp(10, 3, 14), 28)

    def test_calculate_ac(self) -> None:
        self.assertEqual(eng.calculate_ac(14), 12)
        self.assertEqual(eng.calculate_ac(14, level=4, apply_level_bonus=True), 13)
        self.assertEqual(eng.calculate_ac(8, level=8, apply_level_bonus=True), 11)

    def test_roll_stats_seeded(self) -> None:
        s1 = eng.generate_default_stats("wizard", 2, rng=random.Random(42))
        s2 = eng.generate_default_stats("wizard", 2, rng=random.Random(42))
        self.assertEqual(s1, s2)
        self.assertEqual(s1["class"], "Wizard")
        self.assertEqual(s1["level"], 2)
        for k in ("str", "dex", "con", "int", "wis", "cha"):
            self.assertGreaterEqual(s1[k], 3)
            self.assertLessEqual(s1[k], 18)

    def test_parse_dice_expression(self) -> None:
        self.assertEqual(eng.parse_dice_expression("d20"), (1, "d20", 0))
        self.assertEqual(eng.parse_dice_expression("2d6+3"), (2, "d6", 3))
        self.assertEqual(eng.parse_dice_expression("1d8 - 1"), (1, "d8", -1))
        with self.assertRaises(ValueError):
            eng.parse_dice_expression("3d7")


class TestFiltersAndSceneDetection(unittest.TestCase):
    def test_strip_thinking(self) -> None:
        raw = "<think>\ninternal thoughts\n</think>\nActual scene text."
        self.assertEqual(eng.strip_thinking(raw), "Actual scene text.")
        raw_md = "## 分析\n推理内容\n---\n真正的场景内容。"
        self.assertEqual(eng.strip_thinking(raw_md), "真正的场景内容。")

    def test_narrative_drift_en_and_zh(self) -> None:
        self.assertIn("marks", eng.detect_narrative_drift("A mark glows on your hand.", "en"))
        self.assertIn("chosen one", eng.detect_narrative_drift("You are chosen to save us.", "en"))
        self.assertEqual(eng.detect_narrative_drift("Rain falls on the harbor dock.", "en"), [])
        self.assertIn("印记", eng.detect_narrative_drift("手背上的印记突然浮现。", "zh"))
        self.assertIn("天选之人", eng.detect_narrative_drift("你就是天选之人。", "zh"))
        self.assertEqual(eng.detect_narrative_drift("海雾笼罩着码头。", "zh"), [])

    def test_generic_action_en_and_zh(self) -> None:
        bad_en = "I bravely step forward. I vow to protect everyone no matter what."
        self.assertTrue(eng.detect_generic_action(bad_en, "en"))
        good_en = "I wedge a salt-iron spike under the dock gate and whistle twice."
        self.assertFalse(eng.detect_generic_action(good_en, "en"))
        bad_zh = "我勇敢地向前一步，我发誓要保护所有人，不惜一切！"
        self.assertTrue(eng.detect_generic_action(bad_zh, "zh"))
        good_zh = "我把旧油灯踢向水洼，压低声音问他货单藏在哪。"
        self.assertFalse(eng.detect_generic_action(good_zh, "zh"))

    def test_scene_type_detection(self) -> None:
        self.assertEqual(eng.detect_scene_type("The goblin strikes with his sword and battle begins!"), "combat")
        self.assertEqual(eng.detect_scene_type("The merchant speaks softly in the tavern and negotiates."), "social")
        self.assertEqual(eng.detect_scene_type("You discover a hidden corridor and clues in the ruin."), "exploration")
        self.assertEqual(eng.detect_scene_type("They camp quietly and sleep until dawn."), "rest")
        self.assertEqual(eng.detect_scene_type("敌人拔出武器发起袭击，战斗开始了，鲜血溅出！"), "combat")
        self.assertEqual(eng.detect_scene_type("酒馆里的商人低声谈判，揭示了秘密。"), "social")

    def test_story_stat_leak_detection(self) -> None:
        self.assertTrue(len(eng.detect_story_stat_leaks("He rolled d20 and dealt 5 HP damage.")) >= 2)
        self.assertTrue(len(eng.detect_story_stat_leaks("她掷出攻击骰，造成受到5点伤害。")) >= 1)
        self.assertEqual(eng.detect_story_stat_leaks("The blade tore through his coat, spilling warmth onto the stones."), [])

    def test_protected_sections(self) -> None:
        src = "Act 1: Arrival.\n##do not change##\nThe harbor master dies in Act 2.\n##do not change end##\nAct 3: Aftermath."
        sanitized, mapping = eng.extract_protected_sections(src)
        self.assertNotIn("The harbor master dies", sanitized)
        self.assertEqual(len(mapping), 1)
        restored = eng.restore_protected_sections("Act 1 revised.\n[[PROTECTED_0]]\nAct 3 revised.", mapping)
        self.assertIn("The harbor master dies in Act 2.", restored)
        # Even if AI drops placeholder, restore appends it
        restored_dropped = eng.restore_protected_sections("Act 1 revised.\nAct 3 revised.", mapping)
        self.assertIn("The harbor master dies in Act 2.", restored_dropped)


class TestFullCLILifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="rpg_test_"))
        self.world_file = self.tmp / "world.md"
        self.char_file = self.tmp / "hero.md"
        self.char2_file = self.tmp / "mage.md"
        self.campaigns_dir = self.tmp / "campaigns"
        self.campaigns_dir.mkdir()

        self.world_file.write_text(
            """---
name: Salt Lock
---
# Salt Lock

## Description
A fog-bound canal town taxed by competing barge guilds.

## Lore
Built over sunken brass sluices.

## Tone & Atmosphere
Tense, damp, noir-maritime.

## Factions
### Iron Bargemen
- Stance: wary
Control the night docks.

## GM Notes
The sluice key is forged in silver.

## World NPCs
### Harbor Master Lin
- Role: Dock overseer
- Personality: Sharp and tired
""",
            encoding="utf-8",
        )
        self.char_file.write_text(
            """---
name: Kaelen
species: Human
gender: Male
tags: [salvager, blunt]
---
# Kaelen

## Short Description
A tired dock diver with iron knees.

## Personality
Cautious, dry-humored.

## Backstory
Lost his brother to a broken sluice.

## Appearance
Salt-stained oilskin coat.

## Abilities
Crowbar fighting, diving.

## Voice & Behavior
Clipped sentences, rarely smiles.

## Default Game Stats
```json
{
  "class": "Fighter",
  "level": 1,
  "xp": 0,
  "str": 16,
  "dex": 12,
  "con": 14,
  "int": 10,
  "wis": 11,
  "cha": 9,
  "hp": 12,
  "maxHp": 12,
  "ac": 11,
  "feats": [
    {"name": "Iron Guard", "description": "Years of dodging swinging hooks sharpened your reflex. Gain +2 to STR checks."}
  ]
}
```
""",
            encoding="utf-8",
        )
        self.char2_file.write_text(
            """---
name: Mira
species: Elf
gender: Female
---
# Mira

## Short Description
A sharp-tongued cartographer.

## Default Game Stats
```json
{
  "class": "Wizard",
  "level": 1,
  "xp": 0,
  "str": 8,
  "dex": 14,
  "con": 10,
  "int": 16,
  "wis": 12,
  "cha": 11,
  "hp": 4,
  "maxHp": 4,
  "ac": 12,
  "feats": []
}
```
""",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_end_to_end_round_and_controls(self) -> None:
        # 1. init-campaign
        rc, res = run_cli(
            "--seed", "7",
            "init-campaign",
            "--title", "Dockside Reckoning",
            "--slug", "dockside",
            "--world", str(self.world_file),
            "--characters", str(self.char_file), str(self.char2_file),
            "--human", "Kaelen",
            "--mode", "RPG",
            "--lang", "en",
            "--campaigns-dir", str(self.campaigns_dir),
            "--storyline", "Act 1: Arrival.\n##do not change##\nKeep the sluice secret.\n##do not change end##\nAct 2: Reckoning.",
        )
        self.assertEqual(rc, 0, res)
        cdir = res["campaignDir"]

        # 2. start-round
        rc, start = run_cli("--seed", "10", "start-round", "--campaign", cdir)
        self.assertEqual(rc, 0, start)
        self.assertEqual(start["roundNumber"], 1)
        self.assertEqual(len(start["initiativeOrder"]), 2)
        self.assertTrue(start["creativeSeed"])

        # 3. record-scene with monster + teammate + NPC
        scene_meta = {
            "newMonsters": [
                {"name": "Dock Thug 1", "hp": 8, "maxHp": 8, "ac": 12, "str": 12, "dex": 10, "con": 10, "int": 8, "wis": 8, "cha": 8, "attacks": [{"name": "Club", "damage": "1d6", "bonus": 2}], "xpValue": 50}
            ],
            "newTeammates": [
                {"name": "Sera", "class": "Rogue", "personality": "Quick", "voice": "Fast talker", "stats": {"hp": 8, "maxHp": 8, "ac": 13, "dex": 14, "str": 10, "con": 10, "int": 12, "wis": 10, "cha": 12, "level": 1}}
            ],
            "activatedNpcs": ["Harbor Master Lin"],
        }
        rc, rec1 = run_cli(
            "--seed", "11",
            "record-scene",
            "--campaign", cdir,
            "--text", "<think>plan</think>\nA Dock Thug lunges with a club as Harbor Master Lin shouts from the pier.",
            "--json", json.dumps(scene_meta),
        )
        self.assertEqual(rc, 0, rec1)
        self.assertEqual(len(rec1["addedMonsters"]), 1)
        self.assertEqual(len(rec1["addedTeammates"]), 1)
        self.assertEqual(len(rec1["initiativeOrder"]), 3)  # teammate appended

        # 4. record-action
        rc, act = run_cli("record-action", "--campaign", cdir, "--character", "Kaelen", "--text", "I swing my crowbar at Dock Thug 1.")
        self.assertEqual(rc, 0, act)
        self.assertTrue(act["recorded"]["isHumanPlayer"])

        # 5. resolve-dice (player attack + monster attack + reactive + threshold)
        roll_payload = {
            "rolls": [
                {"characterName": "Kaelen", "type": "attack", "ability": "str", "dc": 0, "targetAC": 12, "reason": "Crowbar swing", "featBonus": 1, "featBonusReason": "Heavy Crowbar", "reroll": "best_of_two"},
                {"characterName": "Mira", "type": "reactive", "ability": "con", "dc": 0, "targetAC": None, "reason": "Ward: if roll>=10 halve damage", "thresholdNat20": 18},
                {"characterName": "Dock Thug 1", "type": "attack", "ability": "str", "dc": 0, "targetAC": 11, "reason": "Club -> Kaelen (AC 11)", "isMonsterAttack": True, "attackBonus": 2},
            ]
        }
        rc, dice = run_cli("--seed", "42", "resolve-dice", "--campaign", cdir, "--json", json.dumps(roll_payload))
        self.assertEqual(rc, 0, dice)
        self.assertEqual(len(dice["diceResults"]), 3)
        self.assertIn("formattedSummary", dice)

        # 6. record-resolution
        rc, res_txt = run_cli("record-resolution", "--campaign", cdir, "--text", "Kaelen slams Dock Thug 1 down and recovers his footing.")
        self.assertEqual(rc, 0, res_txt)

        # 7. apply-stats (temp HP absorption + XP multi-level-up + monster defeat + inventory + conditions)
        stat_payload = {
            "changes": [
                {
                    "characterName": "Kaelen",
                    "tempHpChange": 5,
                    "hpChange": -7,  # absorbs 5 temp, loses 2 real HP (12 -> 10)
                    "xpChange": 3200,  # threshold lvl1->2 is 1000, lvl2->3 is 3000 => reaches level 3!
                    "inventoryAdd": ["Sluice Key"],
                    "conditionsAdd": ["damp"],
                    "reason": "Tough fight + major discovery",
                },
                {"characterName": "Dock Thug 1", "hpChange": -10, "reason": "Defeated"},
            ],
            "removeNpcs": [{"name": "Harbor Master Lin", "reason": "Ran for guards"}],
        }
        rc, applied = run_cli("apply-stats", "--campaign", cdir, "--json", json.dumps(stat_payload))
        # Note: duplicate --campaign harmlessly overwritten; test clean call below
        self.assertEqual(rc, 0, applied)
        self.assertEqual(applied["playerUpdates"][0]["newHp"], 10)
        self.assertEqual(applied["playerUpdates"][0]["tempHp"], 0)
        self.assertEqual(len(applied["levelUps"]), 1)
        self.assertEqual(applied["levelUps"][0]["newLevel"], 3)
        self.assertTrue(applied["monsterUpdates"][0]["isDefeated"])
        self.assertEqual(applied["removals"]["npcsRemoved"][0]["name"], "Harbor Master Lin")

        # Save level-up feat
        rc, feat_res = run_cli(
            "apply-stats", "--campaign", cdir, "--add-feat",
            "--json", json.dumps({"characterName": "Kaelen", "name": "Sluice Breaker", "description": "Heavy blows pry iron loose. Deal +1d6 damage against armored foes."}),
        )
        self.assertEqual(rc, 0, feat_res)

        # 8. complete-round
        rc, comp = run_cli("complete-round", "--campaign", cdir)
        self.assertEqual(rc, 0, comp)
        self.assertEqual(comp["completedRound"], 1)
        self.assertFalse(comp["memoryDue"])

        # 9. storyline protect & update (preserves protected block + 80% guard)
        rc, prot = run_cli("storyline-protect", "--campaign", cdir)
        self.assertEqual(rc, 0, prot)
        self.assertEqual(prot["protectedCount"], 1)

        rc_bad, _ = run_cli("storyline-update", "--campaign", cdir, "--json", json.dumps({"updatedStoryline": "short", "changelog": "too short"}))
        self.assertEqual(rc_bad, 2)

        rc, upd = run_cli(
            "storyline-update", "--campaign", cdir,
            "--json", json.dumps({"updatedStoryline": "Act 1: Arrival at Salt Lock docks.\n[[PROTECTED_0]]\nAct 2: Reckoning with the Iron Bargemen.", "changelog": "Clarified faction."}),
        )
        self.assertEqual(rc, 0, upd)
        self.assertIn("Keep the sluice secret.", (pathlib.Path(cdir) / "storyline.md").read_text(encoding="utf-8"))

        # 10. append-story with stat leak warning
        rc, st_res = run_cli("append-story", "--campaign", cdir, "--round-range", "1-1", "--check-stats", "--text", "He took 5 HP damage.")
        self.assertEqual(rc, 0, st_res)
        self.assertTrue(st_res["statLeakWarning"])

        # 11. sync-to-library updates source file with backup
        rc, sy = run_cli("sync-to-library", "--campaign", cdir, "--characters", "--backup")
        self.assertEqual(rc, 0, sy)
        self.assertTrue(self.char_file.with_suffix(".md.bak").exists())
        self.assertIn("Sluice Breaker", self.char_file.read_text(encoding="utf-8"))

        # 12. clone + restart
        rc, cl = run_cli("clone-campaign", "--campaign", cdir, "--new-slug", "dockside-copy", "--reset")
        self.assertEqual(rc, 0, cl)
        self.assertEqual(cl["currentRound"], 0)

        # 13. rerun-round rollback from IN_PROGRESS
        rc, _ = run_cli("start-round", "--campaign", cdir)
        self.assertEqual(rc, 0)
        rc, _ = run_cli("apply-stats", "--campaign", cdir, "--json", json.dumps({"changes": [{"characterName": "Kaelen", "hpChange": -5, "reason": "test"}]}))
        self.assertEqual(rc, 0)
        rc, rr = run_cli("rerun-round", "--campaign", cdir, "--correction", "Keep it grounded.")
        self.assertEqual(rc, 0, rr)
        rc, status_after = run_cli("status", "--campaign", cdir)
        self.assertEqual(rc, 0)
        kaelen_after = next(c for c in status_after["characters"] if c["name"] == "Kaelen")
        # 12 initial - 2 net = 10; level 2 (+12 max/hp) & level 3 (+12 max/hp) => 10 + 24 = 34
        self.assertEqual(kaelen_after["hp"], 34)


class TestHudRenderers(unittest.TestCase):
    def _sample_payload(self, lang: str = "en", title: str = "Test <script>alert(1)</script>") -> dict:
        return {
            "title": title,
            "slug": "test-hud",
            "campaignDir": "/tmp/test-hud",
            "status": "PLAYING",
            "mode": "RPG",
            "language": lang,
            "currentRound": 3,
            "maxRounds": 10,
            "roundInProgress": False,
            "gmContext": "Keep combat snappy",
            "pendingSurprise": "A ship horn blows",
            "world": "Salt Lock",
            "factions": [{"name": "Iron Bargemen", "stance": "wary"}],
            "characters": [
                {
                    "name": "Kaelen",
                    "controlMode": "human",
                    "isActive": True,
                    "class": "Fighter",
                    "level": 2,
                    "xp": 1200,
                    "nextLevelXp": 3000,
                    "hp": 18,
                    "maxHp": 24,
                    "tempHp": 4,
                    "ac": 13,
                    "hpState": "",
                    "str": 16,
                    "dex": 12,
                    "con": 14,
                    "int": 10,
                    "wis": 11,
                    "cha": 9,
                    "feats": [{"name": "Iron Guard", "description": "+2 STR checks"}],
                    "inventory": ["Pry-bar"],
                    "conditions": ["damp"],
                }
            ],
            "activeMonsters": [
                {
                    "name": "Dock Thug 1",
                    "stats": {
                        "hp": 5,
                        "maxHp": 10,
                        "ac": 12,
                        "attacks": [{"name": "Club", "damage": "1d6", "bonus": 2}],
                    },
                }
            ],
            "savedMonsters": [{"name": "Captain Voss", "stats": {"hp": 12, "maxHp": 20, "ac": 14}}],
            "activeTeammates": [{"name": "Sera", "stats": {"class": "Rogue", "level": 2, "hp": 10, "maxHp": 14, "ac": 13}}],
            "activeNpcs": ["Harbor Master Lin"],
        }

    def test_progress_bar(self) -> None:
        self.assertEqual(eng.render_progress_bar(5, 10, 10), "█████░░░░░")
        self.assertEqual(eng.render_progress_bar(0, 10, 8), "░░░░░░░░")
        self.assertEqual(eng.render_progress_bar(12, 10, 5), "█████")

    def test_format_status_hud_en_and_zh(self) -> None:
        hud_en = eng.format_status_hud(self._sample_payload("en", "Salt Campaign"))
        self.assertIn("### Party", hud_en)
        self.assertIn("(+4)", hud_en)
        self.assertIn("Iron Guard", hud_en)
        self.assertIn("Pry-bar", hud_en)
        self.assertIn("Dock Thug 1", hud_en)
        self.assertIn("Sera", hud_en)
        self.assertIn("Harbor Master Lin", hud_en)
        self.assertIn("**Iron Bargemen** (wary)", hud_en)

        hud_zh = eng.format_status_hud(self._sample_payload("zh", "盐锁港战役"))
        self.assertIn("### 队伍", hud_zh)
        self.assertIn("### 敌人", hud_zh)
        self.assertIn("### 同伴", hud_zh)
        self.assertIn("在场 NPC", hud_zh)
        self.assertIn("派系", hud_zh)

    def test_render_hud_html_inline_and_standalone(self) -> None:
        payload = self._sample_payload("en")
        inline_html = eng.render_hud_html(payload, standalone=False)
        self.assertIn("https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js", inline_html)
        self.assertIn("bg-transparent", inline_html)
        self.assertIn("var(--card)", inline_html)
        self.assertIn("var(--foreground)", inline_html)
        self.assertNotIn(":root", inline_html)
        self.assertNotIn("100vh", inline_html)
        self.assertNotIn("h-screen", inline_html)
        self.assertNotIn("<script>alert(1)</script>", inline_html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", inline_html)
        self.assertIn("Dock Thug 1", inline_html)
        self.assertIn("Iron Bargemen", inline_html)

        standalone_html = eng.render_hud_html(payload, standalone=True, storyline="Act 1: Mist", story_excerpt="Rain fell.")
        self.assertIn("bg-[var(--background)]", standalone_html)
        self.assertIn("Act 1: Mist", standalone_html)
        self.assertIn("Rain fell.", standalone_html)
        self.assertNotIn(":root", standalone_html)

    def test_cli_status_hud_and_render_html(self) -> None:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="rpg_hud_cli_"))
        try:
            wf = tmp / "w.md"
            cf = tmp / "c.md"
            croot = tmp / "campaigns"
            croot.mkdir()
            wf.write_text("---\nname: Fog Port\n---\n# Fog Port\n\n## Description\nPort.\n", encoding="utf-8")
            cf.write_text("---\nname: Wren\n---\n# Wren\n\n## Default Game Stats\n```json\n{\"class\":\"Rogue\",\"level\":1,\"hp\":8,\"maxHp\":8,\"ac\":13,\"str\":10,\"dex\":16,\"con\":10,\"int\":12,\"wis\":11,\"cha\":10}\n```\n", encoding="utf-8")
            rc, init = run_cli("init-campaign", "--title", "HUD Test", "--slug", "hud-test", "--world", str(wf), "--characters", str(cf), "--human", "Wren", "--campaigns-dir", str(croot))
            self.assertEqual(rc, 0, init)
            cdir = init["campaignDir"]

            proc = subprocess.run([sys.executable, str(ENGINE_PATH), "status", "--campaign", cdir, "--format", "hud"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("### Party", proc.stdout)
            self.assertIn("Wren", proc.stdout)

            out_html = tmp / "hud.html"
            rc, hres = run_cli("render-hud-html", "--campaign", cdir, "--standalone", "--output", str(out_html))
            self.assertEqual(rc, 0, hres)
            self.assertTrue(out_html.exists())
            self.assertIn("HUD Test", out_html.read_text(encoding="utf-8"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestQuestsFactionsAndReplan(unittest.TestCase):
    def test_parse_factions_enriched_and_legacy(self) -> None:
        enriched = """### Salt-Boiler Guild
- Stance: guarded
- Agenda: Lock down salvage rights.
- Clock: Tariff Crackdown (2/6)
- Members:
  - **Tamlin Oakhart** (Factor) — anxious / hide missing coal
  - **Foreman Garrick** (Enforcer) — cold; intimidate small crews
Controls the coal kilns.

### Legacy Guild
- Stance: neutral
Just old notes without agenda or members.
"""
        factions = eng._parse_factions(enriched)
        self.assertEqual(len(factions), 2)
        f0 = factions[0]
        self.assertEqual(f0["name"], "Salt-Boiler Guild")
        self.assertEqual(f0["stance"], "guarded")
        self.assertEqual(f0["agenda"], "Lock down salvage rights.")
        self.assertEqual(f0["clock"], {"label": "Tariff Crackdown", "progress": 2, "max": 6})
        self.assertEqual(len(f0["members"]), 2)
        self.assertEqual(f0["members"][0]["name"], "Tamlin Oakhart")
        self.assertEqual(f0["members"][0]["role"], "Factor")
        self.assertEqual(f0["members"][0]["attitude"], "anxious")
        self.assertEqual(f0["members"][0]["agenda"], "hide missing coal")
        # Legacy compatibility
        f1 = factions[1]
        self.assertEqual(f1["agenda"], "")
        self.assertIsNone(f1["clock"])
        self.assertEqual(f1["members"], [])

    def test_update_world_replan_rollback_and_hud(self) -> None:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="rpg_world_test_"))
        try:
            wf = tmp / "world.md"
            cf = tmp / "char.md"
            croot = tmp / "campaigns"
            croot.mkdir()
            wf.write_text(
                """---
name: Ashen Test
---
# Ashen Test

## Description
A fog port.

## Factions
### Salt Guild
- Stance: guarded
- Agenda: Control coal
- Clock: Audit (3/4)
- Members:
  - **Tamlin** (Factor) — nervous / bury the ledger
""",
                encoding="utf-8",
            )
            cf.write_text(
                """---
name: Kaelen
---
# Kaelen

## Default Game Stats
```json
{"class":"Fighter","level":1,"hp":12,"maxHp":12,"ac":11,"str":16,"dex":12,"con":14,"int":10,"wis":11,"cha":9}
```
""",
                encoding="utf-8",
            )
            rc, init = run_cli(
                "init-campaign", "--title", "Replan Test", "--slug", "replan-test",
                "--world", str(wf), "--characters", str(cf), "--human", "Kaelen",
                "--campaigns-dir", str(croot),
                "--storyline", "Act 1: Investigate the missing coal shipments in the east basin.\n##do not change##\nKeep the brass key secret.\n##do not change end##\nAct 2: Confront the Guild Factor.",
            )
            self.assertEqual(rc, 0, init)
            cdir = init["campaignDir"]

            # Round 1: needsInitialMainQuest is True
            rc, sr1 = run_cli("--seed", "5", "start-round", "--campaign", cdir)
            self.assertEqual(rc, 0, sr1)
            self.assertTrue(sr1["needsInitialMainQuest"])
            self.assertEqual(len(sr1["factions"]), 1)

            # Seed Main Quest, advance clock to 4/4 (triggers!), update member, add location/lore/NPC
            uw_payload = {
                "quests": [{
                    "id": "main-coal",
                    "title": "Expose the Coal Skimming",
                    "type": "main",
                    "status": "active",
                    "objective": "Find the missing ledger before audit day.",
                    "stakes": "Two salvage crews lose their licenses.",
                    "currentBeat": "Tamlin is burning ledgers tonight.",
                    "consequencesIfIgnored": "The Guild confiscates the east pier boats.",
                }],
                "factions": [{
                    "name": "Salt Guild",
                    "stance": "hostile",
                    "clockDelta": 1,
                    "members": [{
                        "name": "Tamlin",
                        "attitude": "panicked",
                        "lastAction": "Sent a runner to bribe Clerk Nessa.",
                    }],
                }],
                "locations": [{"name": "East Culvert", "details": "Flooded brick drain smelling of coal oil."}],
                "loreUpdates": ["Clerk Nessa owes 40 silver to a dice house."],
                "worldNpcs": [{"name": "Old Bren", "summary": "Night ferryman who saw Tamlin's skiff."}],
            }
            rc, uw = run_cli("update-world", "--campaign", cdir, "--json", json.dumps(uw_payload))
            self.assertEqual(rc, 0, uw)
            self.assertEqual(len(uw["triggeredClocks"]), 1)
            self.assertEqual(uw["triggeredClocks"][0]["progress"], 4)
            self.assertEqual(uw["addedWorldNpcs"], ["Old Bren"])

            # Verify HUD layers show quest, clock, and member reaction
            proc = subprocess.run([sys.executable, str(ENGINE_PATH), "status", "--campaign", cdir, "--format", "hud"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("### Quests", proc.stdout)
            self.assertIn("Expose the Coal Skimming", proc.stdout)
            self.assertIn("4/4 Audit", proc.stdout)
            self.assertIn("Sent a runner to bribe Clerk Nessa.", proc.stdout)

            html_inline = run_cli("status", "--campaign", cdir)[1]
            self.assertEqual(len(html_inline["quests"]), 1)
            out_standalone = tmp / "dash.html"
            rc, _ = run_cli("render-hud-html", "--campaign", cdir, "--standalone", "--output", str(out_standalone))
            self.assertEqual(rc, 0)
            dash_text = out_standalone.read_text(encoding="utf-8")
            self.assertIn("Expose the Coal Skimming", dash_text)
            self.assertIn("East Culvert", dash_text)
            self.assertIn("Tamlin", dash_text)

            # Test rerun-round rollback of IN_PROGRESS world mutations
            rc, rr = run_cli("rerun-round", "--campaign", cdir, "--correction", "Try another angle")
            self.assertEqual(rc, 0, rr)
            rc, st_rb = run_cli("status", "--campaign", cdir)
            self.assertEqual(rc, 0)
            self.assertEqual(st_rb["quests"], [])
            self.assertEqual(st_rb["factions"][0]["stance"], "guarded")
            self.assertEqual(st_rb["factions"][0]["clock"]["progress"], 3)
            self.assertEqual(st_rb["worldLedger"]["locations"], [])

            # Re-apply main quest, complete Round 1, then forfeit & replan in Round 2
            rc, _ = run_cli("update-world", "--campaign", cdir, "--json", json.dumps({"quests": uw_payload["quests"]}))
            self.assertEqual(rc, 0)
            rc, _ = run_cli("complete-round", "--campaign", cdir)
            self.assertEqual(rc, 0)
            rc, _ = run_cli("start-round", "--campaign", cdir)
            self.assertEqual(rc, 0)

            replan_payload = {
                "quests": [
                    {"id": "main-coal", "status": "forfeited", "replanReason": "Party burned the ledger and left town."},
                    {"id": "main-escape", "title": "Break the Harbor Blockade", "type": "main", "status": "active", "objective": "Steal a tide-key and slip past the Watch."},
                ]
            }
            rc, uw2 = run_cli("update-world", "--campaign", cdir, "--json", json.dumps(replan_payload))
            self.assertEqual(rc, 0, uw2)
            self.assertEqual(len(uw2["replanEvents"]), 1)
            self.assertEqual(uw2["replanEvents"][0]["oldQuest"], "Expose the Coal Skimming")
            self.assertEqual(uw2["replanEvents"][0]["newQuest"], "Break the Harbor Blockade")

            # Storyline replan bypasses 80% guard while restoring ##do not change##
            rc, _ = run_cli("storyline-protect", "--campaign", cdir)
            self.assertEqual(rc, 0)
            rc, upd = run_cli(
                "storyline-update", "--campaign", cdir, "--replan",
                "--json", json.dumps({"updatedStoryline": "New short arc.\n[[PROTECTED_0]]", "changelog": "Replan after forfeit."}),
            )
            self.assertEqual(rc, 0, upd)
            self.assertTrue(upd["replan"])
            sl_text = (pathlib.Path(cdir) / "storyline.md").read_text(encoding="utf-8")
            self.assertIn("Keep the brass key secret.", sl_text)
            self.assertIn("New short arc.", sl_text)

            # Verify GM memory recorded replan
            gm_mem = (pathlib.Path(cdir) / "memory" / "gm.md").read_text(encoding="utf-8")
            self.assertIn("MAIN QUEST REPLAN", gm_mem)

            # Verify sync-to-library --world-ledger works
            rc, sy = run_cli("sync-to-library", "--campaign", cdir, "--world-ledger", "--backup")
            self.assertEqual(rc, 0, sy)
            self.assertTrue(wf.with_suffix(".md.bak").exists())
            self.assertIn("Faction & Member State", wf.read_text(encoding="utf-8"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
