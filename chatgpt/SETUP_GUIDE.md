# Setting Up the RPG Engine in ChatGPT

This guide sets up the exact same bilingual (EN/ZH) 8-phase RPG & Story engine from `D:\repos\roleplay` inside **ChatGPT Projects**, **Custom GPTs**, or plain ChatGPT.

---

## Step 1: Build the Upload Bundle

From the repo root (`d:\repos\roleplay`):

```powershell
python chatgpt/build_bundle.py
```

Or to include an existing active campaign so you can continue it in ChatGPT:

```powershell
python chatgpt/build_bundle.py --campaign <slug>
```

This creates:
- `chatgpt/dist/roleplay-chatgpt-bundle.zip`
- `chatgpt/dist/files/` (flat set of files ready for drag-and-drop upload — ChatGPT Knowledge / Project files accept flat files best!)

---

## Step 2: Choose Your ChatGPT Mode

### Option A — ChatGPT Project (Recommended)
1. In ChatGPT, create a new **Project** (e.g., `OC Roleplay Engine`).
2. Open **Project Instructions** and paste the entire contents of `chatgpt/CUSTOM_INSTRUCTIONS.md`.
3. Upload the files from `chatgpt/dist/files/` (`rpg_engine.py`, all 7 prompt `.md` files, and your chosen world/character `.md` files — plus any active campaign files if resuming).
4. Make sure **Code Interpreter / Python** is enabled so ChatGPT executes `rpg_engine.py` for real dice rolls, initiative, wild cards, HP/XP math, and file updates.

### Option B — Custom GPT
1. Go to **Explore GPTs → Create → Configure**.
2. Paste `chatgpt/CUSTOM_INSTRUCTIONS.md` into **Instructions** (it is kept strictly under ChatGPT's **8,000-character** limit).
3. Under **Knowledge**, upload the files from `chatgpt/dist/files/`.
4. Under **Capabilities**, enable **Code Interpreter & Data Analysis**. (Web search and image generation are optional — image gen is fun for scene art!)

### Option C — Plain ChatGPT (No Project / No Code Interpreter)
1. Start a new chat and upload `chatgpt/CUSTOM_INSTRUCTIONS.md`, `rpg_engine.py`, and the `prompts/*.md` files (or at least `gm-rpg.md`, `dice-and-resolution.md`, and `extractors-and-stats.md`).
2. If Code Interpreter is available, ChatGPT runs `rpg_engine.py` directly. If not, it runs in **pure-chat fallback mode** (maintaining a compact state summary and letting you roll real dice or request simulated rolls).

---

## Step 3: Playing, Saving, and Syncing Back

- **Start**: `"Start a new RPG campaign in English using Ashen Harbor, Kaelen Ward (human), and Lyra Chen (AI)."`
  Or Chinese: `"用中文开始一场故事模式战役，使用我上传的世界和角色档案。"`
- **Controls**: `status`, `rerun <feedback>`, `directive <text>`, `surprise <text>`, `suggest`, `story`, `review storyline`, `pause`, `restart`.
- **Save / Resume across chats**: ChatGPT's Code Interpreter workspace is temporary per conversation! At the end of a session, say **`save`**. ChatGPT will zip `./campaigns/<slug>/` and give you a download link. Extract it into `d:\repos\roleplay\campaigns\<slug>\` (to continue in Antigravity or keep in git) or re-upload the files into your next ChatGPT chat to resume seamlessly.
