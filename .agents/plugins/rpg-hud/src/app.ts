import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type TabId = "party" | "world" | "rounds" | "story";

interface HudPayload {
  empty: boolean;
  campaigns: Array<{ slug: string; title: string; mode: string; language: string; status: string; currentRound: number }>;
  library: { worlds: string[]; characters: string[] };
  selectedSlug: string | null;
  campaign: any | null;
}

const app = new App({ name: "RPG Campaign HUD", version: "1.0.0" }, {});
const root = document.getElementById("root")!;

let currentData: HudPayload | null = null;
let activeTab: TabId = "party";
let storyCache: Record<string, { story: string; storyline: string }> = {};
let statusNote = "";

function esc(val: unknown): string {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function hpColorClass(hp: number, maxHp: number): string {
  const pct = maxHp > 0 ? (hp / maxHp) * 100 : 0;
  if (pct <= 25) return "bar-danger";
  if (pct <= 50) return "bar-warn";
  return "bar-ok";
}

function canMessage(): boolean {
  return Boolean(app.getHostCapabilities()?.message);
}

function controlBadge(mode: string): string {
  if (mode === "human") return "⚑";
  if (mode === "chaos") return "🌀";
  return "🤖";
}

function renderStorylineHtml(raw: string, zh: boolean): string {
  if (!raw.trim()) {
    return `<div class="muted">${zh ? "暂无主线剧情。" : "No main storyline set yet."}</div>`;
  }
  const parts: string[] = [];
  const regex = /##do not change##([\s\S]*?)##do not change end##/gi;
  let lastIdx = 0;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(raw)) !== null) {
    if (match.index > lastIdx) {
      parts.push(esc(raw.slice(lastIdx, match.index)));
    }
    parts.push(`<span class="locked-block"><strong>🔒 ${zh ? "锁定剧情" : "Protected"}</strong>\n${esc(match[1].trim())}</span>`);
    lastIdx = regex.lastIndex;
  }
  if (lastIdx < raw.length) {
    parts.push(esc(raw.slice(lastIdx)));
  }
  return `<div class="prose-box">${parts.join("")}</div>`;
}

function renderEmpty(data: HudPayload): string {
  const msgBtn = canMessage()
    ? `<div class="quick-actions"><button class="btn btn-primary" data-send="Start a new RPG campaign in English using Ashen Harbor, Kaelen Ward (human), and Lyra Chen (AI). Begin Round 1.">Start Ashen Harbor Campaign</button></div>`
    : `<div class="muted">Open a campaign chat to begin playing.</div>`;
  const worlds = data.library.worlds.map((w) => `<span class="badge">${esc(w)}</span>`).join("");
  const chars = data.library.characters.map((c) => `<span class="badge">${esc(c)}</span>`).join("");
  return `<div class="hud-shell">
    <div class="empty-state">
      <div class="card-name">No Active Campaigns Yet</div>
      <div class="muted">Start a campaign from your library templates to see live HP/XP bars, combat units, factions, rounds, and story prose here.</div>
      ${msgBtn}
      <div class="section-title">Starter Worlds</div>
      <div class="chip-row">${worlds || '<span class="muted">None</span>'}</div>
      <div class="section-title">Starter Characters</div>
      <div class="chip-row">${chars || '<span class="muted">None</span>'}</div>
    </div>
  </div>`;
}

function renderPartyTab(c: any, zh: boolean): string {
  const charsHtml = (c.characters || [])
    .map((p: any) => {
      const hpPct = p.maxHp > 0 ? Math.max(0, Math.min(100, Math.round((p.hp / p.maxHp) * 100))) : 0;
      const xpPct = p.nextLevelXp > 0 ? Math.max(0, Math.min(100, Math.round((p.xp / p.nextLevelXp) * 100))) : 0;
      const tempBadge = p.tempHp > 0 ? `<span class="badge badge-info mono">+${p.tempHp} tmp</span>` : "";
      const feats = (p.feats || [])
        .map((f: any) => `<span class="badge" title="${esc(f.description || "")}">${esc(typeof f === "string" ? f : f.name)}</span>`)
        .join("");
      const conds = (p.conditions || []).map((x: any) => `<span class="badge badge-warn">${esc(x)}</span>`).join("");
      const inv = (p.inventory || []).map((x: any) => esc(x)).join(", ");
      return `<div class="card">
        <div class="card-head">
          <div>
            <div class="card-name">${controlBadge(p.controlMode)} ${esc(p.name)}</div>
            <div class="card-sub">${esc(p.class)} · Lv.${p.level}</div>
          </div>
          <div class="badges">${tempBadge}<span class="badge mono">AC ${p.ac}</span></div>
        </div>
        <div>
          <div class="bar-row"><span>HP</span><span class="mono">${p.hp}/${p.maxHp}</span></div>
          <div class="bar-track"><div class="bar-fill ${hpColorClass(p.hp, p.maxHp)}" style="width:${hpPct}%"></div></div>
        </div>
        <div>
          <div class="bar-row"><span>XP</span><span class="mono">${p.xp}/${p.nextLevelXp}</span></div>
          <div class="bar-track thin"><div class="bar-fill bar-xp" style="width:${xpPct}%"></div></div>
        </div>
        <div class="stats-6">
          <div class="stat-cell"><div class="stat-lbl">STR</div><div class="stat-val mono">${p.str}</div></div>
          <div class="stat-cell"><div class="stat-lbl">DEX</div><div class="stat-val mono">${p.dex}</div></div>
          <div class="stat-cell"><div class="stat-lbl">CON</div><div class="stat-val mono">${p.con}</div></div>
          <div class="stat-cell"><div class="stat-lbl">INT</div><div class="stat-val mono">${p.int}</div></div>
          <div class="stat-cell"><div class="stat-lbl">WIS</div><div class="stat-val mono">${p.wis}</div></div>
          <div class="stat-cell"><div class="stat-lbl">CHA</div><div class="stat-val mono">${p.cha}</div></div>
        </div>
        ${feats || conds || inv ? `<details>
          <summary>${zh ? "专长、状态与物品" : "Feats, Conditions & Items"}</summary>
          ${feats ? `<div class="chip-row">${feats}</div>` : ""}
          ${conds ? `<div class="chip-row">${conds}</div>` : ""}
          ${inv ? `<div class="muted" style="margin-top:4px;"><strong>${zh ? "物品" : "Items"}:</strong> ${inv}</div>` : ""}
        </details>` : ""}
      </div>`;
    })
    .join("");

  const monsters = (c.activeMonsters || [])
    .map((m: any) => {
      const s = m.stats || {};
      const maxHp = Math.max(1, Number(s.maxHp || 1));
      const hp = Number(s.hp || 0);
      const pct = Math.max(0, Math.min(100, Math.round((hp / maxHp) * 100)));
      const atks = (s.attacks || []).map((a: any) => `${esc(a.name)} +${a.bonus ?? 0} (${esc(a.damage || "1d6")})`).join(", ");
      return `<div class="card">
        <div class="card-head">
          <div class="card-name">⚔ ${esc(m.name)}</div>
          <span class="badge badge-danger mono">AC ${s.ac ?? 10}</span>
        </div>
        <div class="bar-row"><span>HP</span><span class="mono">${hp}/${maxHp}</span></div>
        <div class="bar-track"><div class="bar-fill bar-danger" style="width:${pct}%"></div></div>
        ${atks ? `<div class="card-sub">${atks}</div>` : ""}
      </div>`;
    })
    .join("");

  const teammates = (c.activeTeammates || [])
    .map((t: any) => {
      const s = t.stats || {};
      const maxHp = Math.max(1, Number(s.maxHp || 1));
      const hp = Number(s.hp || 0);
      const pct = Math.max(0, Math.min(100, Math.round((hp / maxHp) * 100)));
      return `<div class="card">
        <div class="card-head">
          <div><div class="card-name">🛡 ${esc(t.name)}</div><div class="card-sub">${esc(s.class || "Ally")} · Lv.${s.level ?? 1}</div></div>
          <span class="badge mono">AC ${s.ac ?? 10}</span>
        </div>
        <div class="bar-row"><span>HP</span><span class="mono">${hp}/${maxHp}</span></div>
        <div class="bar-track"><div class="bar-fill ${hpColorClass(hp, maxHp)}" style="width:${pct}%"></div></div>
      </div>`;
    })
    .join("");

  const saved = (c.savedMonsters || [])
    .map((m: any) => `<span class="badge">${esc(m.name)} (${m.stats?.hp ?? 0}/${m.stats?.maxHp ?? 0})</span>`)
    .join("");

  const npcs = (c.activeNpcs || []).map((n: string) => `<span class="badge badge-info">${esc(n)}</span>`).join("");
  const activeMain = (c.quests || []).find((q: any) => q.type === "main" && q.status === "active");
  const mainQuestBanner = activeMain
    ? `<div class="quest-banner"><strong>⭐ ${esc(activeMain.title)}</strong>${activeMain.currentBeat ? `<div class="card-sub">${esc(activeMain.currentBeat)}</div>` : ""}</div>`
    : "";

  return `
    ${mainQuestBanner}
    <div class="section-title">${zh ? "队伍成员" : "Party"}</div>
    <div class="grid">${charsHtml}</div>
    ${monsters ? `<div class="section-title">${zh ? "活跃敌人" : "Active Enemies"}</div><div class="grid">${monsters}</div>` : ""}
    ${teammates ? `<div class="section-title">${zh ? "同行同伴" : "Active Companions"}</div><div class="grid">${teammates}</div>` : ""}
    ${saved ? `<div class="section-title">${zh ? "已保存敌人" : "Saved Enemies"}</div><div class="chip-row">${saved}</div>` : ""}
    ${npcs ? `<div class="section-title">${zh ? "在场 NPC" : "Active NPCs"}</div><div class="chip-row">${npcs}</div>` : ""}
  `;
}

function renderWorldTab(c: any, zh: boolean): string {
  const w = c.world;
  const quests = Array.isArray(c.quests) ? c.quests : [];
  const questsHtml = quests.length
    ? quests
        .map((q: any) => {
          const stClass = q.status === "active" ? "badge-success" : q.status === "forfeited" || q.status === "diverged" || q.status === "failed" ? "badge-warn" : "badge-info";
          return `<div class="card">
            <div class="card-head">
              <div class="card-name">${q.type === "main" ? "⭐ " : "◦ "}${esc(q.title)}</div>
              <span class="badge ${stClass}">${esc(q.status)}</span>
            </div>
            ${q.objective ? `<div class="card-sub"><strong>${zh ? "目标" : "Goal"}:</strong> ${esc(q.objective)}</div>` : ""}
            ${q.currentBeat ? `<div class="card-sub">${esc(q.currentBeat)}</div>` : ""}
            ${q.stakes || q.consequencesIfIgnored ? `<details>
              <summary>${zh ? "赌注与忽略后果" : "Stakes & Fallout"}</summary>
              ${q.stakes ? `<div class="card-sub"><strong>${zh ? "赌注" : "Stakes"}:</strong> ${esc(q.stakes)}</div>` : ""}
              ${q.consequencesIfIgnored ? `<div class="card-sub"><strong>${zh ? "忽略后果" : "If ignored"}:</strong> ${esc(q.consequencesIfIgnored)}</div>` : ""}
              ${q.replanReason ? `<div class="card-sub"><strong>${zh ? "重规划原因" : "Replan"}:</strong> ${esc(q.replanReason)}</div>` : ""}
            </details>` : ""}
          </div>`;
        })
        .join("")
    : `<div class="muted">${zh ? "暂无任务记录。" : "No quests recorded yet."}</div>`;

  const factions = (w?.factions || [])
    .map((f: any) => {
      const clk = f.clock && typeof f.clock === "object" && f.clock.max
        ? (() => {
            const cmax = Math.max(1, Number(f.clock.max || 6));
            const cprog = Math.max(0, Math.min(cmax, Number(f.clock.progress || 0)));
            const cpct = Math.round((cprog / cmax) * 100);
            const fillCls = cprog >= cmax ? "bar-danger" : "bar-warn";
            return `<div>
              <div class="bar-row"><span>${esc(f.clock.label || "Clock")}</span><span class="mono">${cprog}/${cmax}</span></div>
              <div class="bar-track thin"><div class="bar-fill ${fillCls}" style="width:${cpct}%"></div></div>
            </div>`;
          })()
        : "";
      const members = Array.isArray(f.members) ? f.members : [];
      const memHtml = members.length
        ? `<details>
            <summary>${zh ? `派系成员 (${members.length})` : `Members (${members.length})`}</summary>
            <div class="member-list">
              ${members
                .map(
                  (m: any) => `<div class="member-item">
                    <div><strong>${esc(m.name)}</strong>${m.role ? ` <span class="card-sub">(${esc(m.role)})</span>` : ""} · <span class="badge">${esc(m.attitude || "neutral")}</span></div>
                    ${m.agenda ? `<div class="card-sub">${esc(m.agenda)}</div>` : ""}
                    ${m.lastAction ? `<div class="card-sub"><em>${zh ? "最新动态" : "Latest"}:</em> ${esc(m.lastAction)}</div>` : ""}
                  </div>`
                )
                .join("")}
            </div>
          </details>`
        : "";
      return `<div class="card">
        <div class="card-head">
          <div class="card-name">${esc(f.name)}</div>
          <span class="badge">${esc(f.stance)}</span>
        </div>
        ${f.agenda ? `<div class="card-sub"><strong>${zh ? "议程" : "Agenda"}:</strong> ${esc(f.agenda)}</div>` : ""}
        ${clk}
        ${f.notes ? `<div class="card-sub">${esc(f.notes)}</div>` : ""}
        ${memHtml}
      </div>`;
    })
    .join("");

  const ledger = c.worldLedger || { locations: [], loreUpdates: [], replanLog: [] };
  const locsHtml = (ledger.locations || [])
    .map((l: any) => `<div class="dice-line"><strong>${esc(l.name)}</strong>${l.details ? `: ${esc(l.details)}` : ""}</div>`)
    .join("");
  const loreHtml = (ledger.loreUpdates || [])
    .map((x: any) => `<div class="dice-line"><span class="mono">R${esc(x.round ?? "?")}</span> ${esc(x.entry)}</div>`)
    .join("");
  const replanHtml = (ledger.replanLog || [])
    .map((rp: any) => `<div class="dice-line"><span class="mono">R${esc(rp.round ?? "?")}</span> [${esc(rp.trigger)}] ${esc(rp.oldQuest || "")}${rp.newQuest ? ` → ${esc(rp.newQuest)}` : ""}: ${esc(rp.summary || "")}</div>`)
    .join("");

  return `
    <div class="section-title">${zh ? "任务线（主线 / 支线）" : "Quests"}</div>
    <div class="grid">${questsHtml}</div>
    ${w ? `<div class="section-title">${esc(w.name)}</div>
      <div class="prose-box">${esc(w.description || "")}${w.toneAndAtmosphere ? `\n\n<em>${esc(w.toneAndAtmosphere)}</em>` : ""}</div>` : ""}
    ${factions ? `<div class="section-title">${zh ? "派系与成员" : "Factions & Members"}</div><div class="grid">${factions}</div>` : ""}
    ${locsHtml ? `<div class="section-title">${zh ? "已发现地点" : "Discovered Locations"}</div><div style="display:flex;flex-direction:column;gap:4px;">${locsHtml}</div>` : ""}
    ${loreHtml ? `<div class="section-title">${zh ? "世界新情报" : "Lore Updates"}</div><div style="display:flex;flex-direction:column;gap:4px;">${loreHtml}</div>` : ""}
    ${replanHtml ? `<div class="section-title">${zh ? "主线重规划记录" : "Replan Log"}</div><div style="display:flex;flex-direction:column;gap:4px;">${replanHtml}</div>` : ""}
    <div class="section-title">${zh ? "主线剧情" : "Main Storyline"}</div>
    ${renderStorylineHtml(c.storyline || "", zh)}
    <div class="section-title">${zh ? "GM 记忆摘要" : "GM Memory"}</div>
    <div class="prose-box">${esc((c.gmMemory || "").trim() || (zh ? "暂无记忆记录。" : "No memory summaries yet."))}</div>
  `;
}

function renderRoundsTab(c: any, zh: boolean): string {
  const rounds = [...(c.recentRounds || [])].reverse();
  if (rounds.length === 0) {
    return `<div class="muted">${zh ? "暂无已完成回合。" : "No completed rounds yet."}</div>`;
  }
  return rounds
    .map((r: any) => {
      const actions = (r.actions || [])
        .map((a: any) => `<div><strong>${a.isHumanPlayer ? "⚑ " : ""}${esc(a.characterName)}:</strong> ${esc(a.action)}</div>`)
        .join("");
      const dice = (r.diceResults || [])
        .map((d: any) => {
          const outcome = d.type === "reactive" ? "REACT" : d.success ? (d.critical ? "NAT 20!" : "HIT/OK") : d.critical ? "NAT 1!" : "MISS/FAIL";
          const target = d.type === "attack" ? `AC ${d.targetAC}` : d.dc ? `DC ${d.dc}` : "";
          return `<div class="dice-line mono">${d.isMonsterAttack ? "⚔ " : ""}${esc(d.characterName)} · ${esc(d.reason)} — d20(${d.roll})+${d.modifier}=${d.total}${target ? " vs " + target : ""} → <strong>${outcome}</strong></div>`;
        })
        .join("");
      return `<details class="card" open>
        <summary><strong>${zh ? `第 ${r.roundNumber} 回合` : `Round ${r.roundNumber}`}</strong> · <span class="badge">${esc(r.sceneType)}</span>${(r.wildCardCharacters || []).length ? ` <span class="badge badge-warn">🃏 ${esc(r.wildCardCharacters.join(", "))}</span>` : ""}</summary>
        ${r.gmScene ? `<div class="prose-box">${esc(r.gmScene)}</div>` : ""}
        ${actions ? `<div class="section-title">${zh ? "行动" : "Actions"}</div><div class="card-sub">${actions}</div>` : ""}
        ${dice ? `<div class="section-title">${zh ? "检定结果" : "Dice Results"}</div><div style="display:flex;flex-direction:column;gap:4px;">${dice}</div>` : ""}
        ${r.gmResolution ? `<div class="section-title">${zh ? "裁定" : "Resolution"}</div><div class="prose-box">${esc(r.gmResolution)}</div>` : ""}
      </details>`;
    })
    .join("");
}

function renderStoryTab(c: any, zh: boolean): string {
  const cached = storyCache[c.slug];
  if (!cached) {
    return `<div class="muted">${zh ? "正在加载小说正文..." : "Loading story prose..."}</div>`;
  }
  const clean = (cached.story || "").replace(/<!--\s*rounds:[^>]*-->/gi, "").trim();
  if (!clean) {
    return `<div class="muted">${zh ? "暂无小说正文。" : "No compiled story prose yet."}</div>`;
  }
  return `<div class="prose-box">${esc(clean)}</div>`;
}

function render() {
  if (!currentData) {
    root.innerHTML = `<div class="hud-shell"><div class="muted">Connecting to RPG Campaign HUD...</div></div>`;
    return;
  }
  if (currentData.empty || !currentData.campaign) {
    root.innerHTML = renderEmpty(currentData);
    wireEvents();
    return;
  }
  const c = currentData.campaign;
  const zh = c.language === "zh";
  const roundStr = c.maxRounds ? `${c.currentRound}/${c.maxRounds}` : `${c.currentRound}`;
  const options = currentData.campaigns
    .map((item) => `<option value="${esc(item.slug)}" ${item.slug === currentData!.selectedSlug ? "selected" : ""}>${esc(item.title)} (R${item.currentRound})</option>`)
    .join("");

  const quickBtns = canMessage()
    ? `<div class="quick-actions">
        <button class="btn btn-primary" data-send="Continue to the next round for ${esc(c.slug)}">${zh ? "下一回合" : "Next Round"}</button>
        <button class="btn" data-send="suggest">${zh ? "行动建议" : "Suggest"}</button>
        <button class="btn" data-send="rerun">${zh ? "重跑本回合" : "Rerun"}</button>
      </div>`
    : "";

  const tabBody =
    activeTab === "party"
      ? renderPartyTab(c, zh)
      : activeTab === "world"
      ? renderWorldTab(c, zh)
      : activeTab === "rounds"
      ? renderRoundsTab(c, zh)
      : renderStoryTab(c, zh);

  root.innerHTML = `<div class="hud-shell">
    <div class="hud-header">
      <div class="hud-top-row">
        <select id="campaignSelect" class="hud-select">${options}</select>
        <button id="refreshBtn" class="btn" title="${zh ? "刷新状态" : "Refresh"}">↻</button>
      </div>
      <div class="badges">
        <span class="badge badge-info mono">${zh ? `第 ${roundStr} 回合` : `Round ${roundStr}`}</span>
        <span class="badge">${esc(c.mode)}</span>
        <span class="badge ${c.status === "PLAYING" ? "badge-success" : "badge-warn"}">${esc(c.status)}</span>
        ${c.world?.name ? `<span class="badge">${esc(c.world.name)}</span>` : ""}
        ${c.roundInProgress ? `<span class="badge badge-warn">⏳ ${zh ? "进行中" : "In Progress"}</span>` : ""}
        ${c.pendingSurprise ? `<span class="badge badge-warn">🎲 ${zh ? "突发已队列" : "Surprise"}</span>` : ""}
        ${c.gmContext ? `<span class="badge badge-warn">⚡ ${esc(c.gmContext)}</span>` : ""}
      </div>
      ${quickBtns}
      ${statusNote ? `<div class="status-msg">${esc(statusNote)}</div>` : ""}
    </div>
    <div class="tabs">
      <button class="tab ${activeTab === "party" ? "active" : ""}" data-tab="party">${zh ? "队伍与战斗" : "Party & Combat"}</button>
      <button class="tab ${activeTab === "world" ? "active" : ""}" data-tab="world">${zh ? "世界与主线" : "World & Arc"}</button>
      <button class="tab ${activeTab === "rounds" ? "active" : ""}" data-tab="rounds">${zh ? "回合记录" : "Rounds"}</button>
      <button class="tab ${activeTab === "story" ? "active" : ""}" data-tab="story">${zh ? "小说" : "Story"}</button>
    </div>
    <div>${tabBody}</div>
  </div>`;

  wireEvents();
}

async function refreshCampaign(slug?: string) {
  statusNote = "Refreshing...";
  render();
  try {
    const res: any = await app.callServerTool({
      name: "hud_get_campaign",
      arguments: slug ? { campaign: slug } : {},
    });
    if (res?.structuredContent) {
      currentData = res.structuredContent as HudPayload;
      if (slug && slug !== currentData.selectedSlug) delete storyCache[slug];
    }
    statusNote = "";
  } catch (err: any) {
    statusNote = `Refresh failed: ${err?.message || err}`;
  }
  render();
  if (activeTab === "story" && currentData?.selectedSlug) {
    await ensureStoryLoaded(currentData.selectedSlug, true);
  }
}

async function ensureStoryLoaded(slug: string, force = false) {
  if (!force && storyCache[slug]) return;
  try {
    const res: any = await app.callServerTool({
      name: "hud_get_story",
      arguments: { campaign: slug },
    });
    if (res?.structuredContent) {
      storyCache[slug] = {
        story: String(res.structuredContent.story || ""),
        storyline: String(res.structuredContent.storyline || ""),
      };
      render();
    }
  } catch (err: any) {
    statusNote = `Story load failed: ${err?.message || err}`;
    render();
  }
}

function wireEvents() {
  const sel = document.getElementById("campaignSelect") as HTMLSelectElement | null;
  if (sel) {
    sel.addEventListener("change", () => {
      void refreshCampaign(sel.value);
    });
  }
  const refBtn = document.getElementById("refreshBtn");
  if (refBtn) {
    refBtn.addEventListener("click", () => {
      void refreshCampaign(currentData?.selectedSlug || undefined);
    });
  }
  document.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.getAttribute("data-tab") as TabId;
      activeTab = next;
      render();
      if (next === "story" && currentData?.selectedSlug) {
        void ensureStoryLoaded(currentData.selectedSlug);
      }
    });
  });
  document.querySelectorAll<HTMLButtonElement>("[data-send]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.getAttribute("data-send");
      if (!text || !canMessage()) return;
      try {
        await app.sendMessage({
          role: "user",
          content: [{ type: "text", text }],
        });
      } catch (err: any) {
        statusNote = `Could not send message: ${err?.message || err}`;
        render();
      }
    });
  });
}

// Register handlers BEFORE connect() so no notification is missed
app.ontoolinput = () => {
  if (!currentData) render();
};

app.ontoolresult = (result: any) => {
  if (result?.structuredContent) {
    currentData = result.structuredContent as HudPayload;
    if (currentData.selectedSlug) delete storyCache[currentData.selectedSlug];
    statusNote = "";
    render();
    if (activeTab === "story" && currentData.selectedSlug) {
      void ensureStoryLoaded(currentData.selectedSlug, true);
    }
  }
};

app.onhostcontextchanged = (ctx: any) => {
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

render();

(async () => {
  try {
    await app.connect();
    const ctx = app.getHostContext();
    if (ctx?.theme) applyDocumentTheme(ctx.theme);
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    // If launched via entrypoint before tool result arrives, fetch proactively
    if (!currentData) {
      await refreshCampaign();
    }
  } catch (err: any) {
    statusNote = `Connect error: ${err?.message || err}`;
    render();
  }
})();
