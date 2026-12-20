# Character & World Generator Prompts (EN + ZH)

> Ported from `D:\repos\OC` (`characterGeneratorPrompt`, `worldGeneratorPrompt`).

---

## 1. Character Generator

### From Brief Description (creative expansion)
Expand the user's brief idea into a full character profile matching `library/templates/character.template.md`:
- `name`, optional `nickname`, `age`, `species`, `gender`, `tags` (3–6 lowercase descriptive tags)
- `shortDescription` (≤100 chars)
- `personality` (2–4 paragraphs: traits, quirks, mannerisms)
- `backstory` (2–4 paragraphs: origin and history)
- `appearance` (2–3 paragraphs)
- `abilities` (skills, powers, equipment style)
- `voiceAndBehavior` (speech rhythm, vocabulary, habits — e.g. `"Speaks in clipped sentences. Avoids eye contact. Dry wit."` / `"说话简洁直接，回避眼神接触，带有干燥的幽默感。"`)
- Roll balanced stats using `python engine/rpg_engine.py roll-stats --class <class> --level <level>` and embed them in the `## Default Game Stats` JSON block (optionally adding 1 starting flavor+mechanical feat).

### From Existing File / Text (faithful extraction)
- Extract **faithfully** — do NOT invent information absent from the source document.
- Leave absent fields blank (except write a ≤100-char `shortDescription` and 3–6 `tags` based on the text).
- Generate stats via `rpg_engine.py roll-stats` only if the user didn't provide them (and note clearly that they were rolled).

---

## 2. World Generator

### From Brief Description (creative expansion)
Expand the user's brief idea into a full world profile matching `library/templates/world.template.md`:
- `name`
- `description` (1–2 paragraphs: geography, civilizations, defining features)
- `lore` (3–5 paragraphs: history, mythology, cultures, magic/tech systems, notable events)
- `toneAndAtmosphere` (2–3 sentences matching the user's requested tone — **do NOT default to dark/gritty** unless requested!)
- `factions` (2–5 concrete factions with `Stance`, goals, tensions, resources — grounded so the World State Simulator can drive dynamic faction play!)
- `gmNotes` (2–4 sentences of grounded plot hooks, secrets, locations, and relationships matching the world's tone)
- `worldNpcs` (2–5 named NPCs with Role, Gender, Personality, Voice & Behavior, and hidden agendas)

### From Existing File / Text (faithful extraction)
- Extract **faithfully** — do NOT invent unstated lore or secrets. Leave absent fields empty.
