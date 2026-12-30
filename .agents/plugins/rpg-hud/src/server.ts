import fs from "node:fs";
import path from "node:path";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const APP_URI = "ui://rpg-hud/app.html";

const PANE_META = {
  ui: { resourceUri: APP_URI },
  "com.google.antigravity/ui": {
    entrypoints: [
      { type: "aux_pane", title: "RPG HUD" },
      { type: "global", title: "RPG HUD" },
    ],
  },
};

const APP_ONLY_META = {
  ui: { visibility: ["app"] },
};

function parseCliArgs(argv: string[]): { campaignsDir: string; libraryDir: string } {
  const defaultRoot = path.resolve(__dirname, "..", "..", "..", "..");
  let campaignsDir = path.join(defaultRoot, "campaigns");
  let libraryDir = path.join(defaultRoot, "library");
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--campaigns-dir" && argv[i + 1]) {
      campaignsDir = path.resolve(argv[++i]);
    } else if (argv[i] === "--library-dir" && argv[i + 1]) {
      libraryDir = path.resolve(argv[++i]);
    }
  }
  return { campaignsDir, libraryDir };
}

const { campaignsDir, libraryDir } = parseCliArgs(process.argv.slice(2));

function readTextSafe(filePath: string): string {
  try {
    return fs.existsSync(filePath) ? fs.readFileSync(filePath, "utf-8") : "";
  } catch {
    return "";
  }
}

function readJsonSafe<T = any>(filePath: string): T | null {
  try {
    if (!fs.existsSync(filePath)) return null;
    return JSON.parse(fs.readFileSync(filePath, "utf-8")) as T;
  } catch {
    return null;
  }
}

function readJsonlTail(filePath: string, maxItems = 10): any[] {
  const raw = readTextSafe(filePath);
  if (!raw.trim()) return [];
  const lines = raw.split(/\r?\n/).filter((l) => l.trim().length > 0);
  const slice = lines.slice(-maxItems);
  const out: any[] = [];
  for (const line of slice) {
    try {
      out.push(JSON.parse(line));
    } catch {
      // skip malformed line
    }
  }
  return out;
}

interface CampaignSummary {
  slug: string;
  title: string;
  mode: string;
  language: string;
  status: string;
  currentRound: number;
  maxRounds: number | null;
  world: string | null;
  updatedAt: string;
}

function listCampaigns(): CampaignSummary[] {
  if (!fs.existsSync(campaignsDir)) return [];
  const entries = fs.readdirSync(campaignsDir, { withFileTypes: true });
  const list: CampaignSummary[] = [];
  for (const ent of entries) {
    if (!ent.isDirectory()) continue;
    const state = readJsonSafe<any>(path.join(campaignsDir, ent.name, "state.json"));
    if (!state) continue;
    list.push({
      slug: String(state.slug || ent.name),
      title: String(state.title || ent.name),
      mode: String(state.mode || "RPG"),
      language: String(state.language || "en"),
      status: String(state.status || "PLAYING"),
      currentRound: Number(state.currentRound || 0),
      maxRounds: state.maxRounds ?? null,
      world: state.world?.name ?? null,
      updatedAt: String(state.updatedAt || state.createdAt || ""),
    });
  }
  list.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  return list;
}

function listLibraryFiles(sub: string): string[] {
  const dir = path.join(libraryDir, sub);
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith(".md"))
    .sort();
}

function buildCampaignPayload(requestedSlug?: string) {
  const campaigns = listCampaigns();
  const library = {
    worlds: listLibraryFiles("worlds"),
    characters: listLibraryFiles("characters"),
  };

  if (campaigns.length === 0) {
    return {
      empty: true,
      campaigns,
      library,
      selectedSlug: null,
      campaign: null,
    };
  }

  let selected = campaigns[0];
  if (requestedSlug) {
    const found = campaigns.find(
      (c) => c.slug.toLowerCase() === requestedSlug.toLowerCase() || c.title.toLowerCase() === requestedSlug.toLowerCase()
    );
    if (found) selected = found;
  }

  const cdir = path.join(campaignsDir, selected.slug);
  const state = readJsonSafe<any>(path.join(cdir, "state.json"));
  if (!state) {
    return { empty: true, campaigns, library, selectedSlug: null, campaign: null };
  }

  const recentRounds = readJsonlTail(path.join(cdir, "rounds.jsonl"), 10).map((r) => ({
    roundNumber: r.roundNumber,
    sceneType: r.sceneType || "other",
    gmScene: String(r.gmScene || "").slice(0, 1200),
    actions: [...(r.actions || []), ...(r.teammateActions || [])].map((a: any) => ({
      characterName: a.characterName,
      isHumanPlayer: Boolean(a.isHumanPlayer),
      action: String(a.action || "").slice(0, 400),
    })),
    diceResults: (r.diceResults || []).map((d: any) => ({
      characterName: d.characterName,
      type: d.type,
      reason: d.reason,
      roll: d.roll,
      modifier: d.modifier,
      total: d.total,
      dc: d.dc,
      targetAC: d.targetAC,
      success: Boolean(d.success),
      critical: Boolean(d.critical),
      isMonsterAttack: Boolean(d.isMonsterAttack),
    })),
    wildCardCharacters: r.wildCardCharacters || [],
    gmResolution: String(r.gmResolution || "").slice(0, 1200),
  }));

  const characters = (state.characters || []).map((c: any) => {
    const s = c.stats || {};
    const level = Number(s.level || 1);
    return {
      name: c.name,
      controlMode: c.controlMode || "ai",
      isActive: c.isActive !== false,
      class: s.class || "Unknown",
      level,
      xp: Number(s.xp || 0),
      nextLevelXp: level * (level + 1) * 500,
      hp: Number(s.hp ?? 0),
      maxHp: Number(s.maxHp ?? 10),
      tempHp: Number(s.tempHp ?? 0),
      ac: Number(s.ac ?? 10),
      str: Number(s.str ?? 10),
      dex: Number(s.dex ?? 10),
      con: Number(s.con ?? 10),
      int: Number(s.int ?? 10),
      wis: Number(s.wis ?? 10),
      cha: Number(s.cha ?? 10),
      feats: Array.isArray(s.feats) ? s.feats : [],
      inventory: Array.isArray(c.inventory) ? c.inventory : [],
      conditions: Array.isArray(c.conditions) ? c.conditions : [],
    };
  });

  const storyline = readTextSafe(path.join(cdir, "storyline.md")).slice(0, 16000);
  const gmMemory = readTextSafe(path.join(cdir, "memory", "gm.md")).slice(-12000);

  return {
    empty: false,
    campaigns,
    library,
    selectedSlug: selected.slug,
    campaign: {
      title: state.title,
      slug: state.slug,
      mode: state.mode,
      language: state.language || "en",
      status: state.status,
      currentRound: Number(state.currentRound || 0),
      maxRounds: state.maxRounds ?? null,
      roundInProgress: Boolean(state.currentRoundState),
      gmContext: state.gmContext || null,
      pendingSurprise: state.pendingSurprise || null,
      world: state.world
        ? {
            name: state.world.name,
            description: String(state.world.description || "").slice(0, 1500),
            toneAndAtmosphere: String(state.world.toneAndAtmosphere || "").slice(0, 600),
            factions: (state.world.factions || []).map((f: any) => ({
              name: f.name,
              stance: f.stance || "neutral",
              agenda: String(f.agenda || ""),
              clock: f.clock && typeof f.clock === "object"
                ? {
                    label: String(f.clock.label || "Clock"),
                    progress: Number(f.clock.progress || 0),
                    max: Math.max(1, Number(f.clock.max || 6)),
                  }
                : null,
              members: Array.isArray(f.members)
                ? f.members.map((m: any) => ({
                    name: String(m.name || "Member"),
                    role: String(m.role || ""),
                    attitude: String(m.attitude || "neutral"),
                    agenda: String(m.agenda || ""),
                    status: String(m.status || "active"),
                    lastAction: String(m.lastAction || ""),
                    updatedRound: Number(m.updatedRound || 0),
                  }))
                : [],
              notes: String(f.notes || "").slice(0, 400),
            })),
          }
        : null,
      quests: Array.isArray(state.quests) ? state.quests : [],
      worldLedger: state.worldLedger && typeof state.worldLedger === "object"
        ? {
            locations: Array.isArray(state.worldLedger.locations) ? state.worldLedger.locations : [],
            loreUpdates: Array.isArray(state.worldLedger.loreUpdates) ? state.worldLedger.loreUpdates : [],
            replanLog: Array.isArray(state.worldLedger.replanLog) ? state.worldLedger.replanLog : [],
          }
        : { locations: [], loreUpdates: [], replanLog: [] },
      characters,
      activeMonsters: (state.monsters || []).filter((m: any) => m.status === "active"),
      savedMonsters: (state.monsters || []).filter((m: any) => m.status === "saved"),
      activeTeammates: (state.teammates || []).filter((t: any) => t.status === "active"),
      activeNpcs: state.activeNpcs || [],
      recentRounds,
      storyline,
      gmMemory,
      updatedAt: state.updatedAt || "",
    },
  };
}

function loadAppHtml(): string {
  const overridePath = process.env.RPG_HUD_HTML;
  const htmlPath = overridePath ? path.resolve(overridePath) : path.join(__dirname, "app.html");
  return fs.readFileSync(htmlPath, "utf-8");
}

function formatSummaryText(data: ReturnType<typeof buildCampaignPayload>): string {
  if (data.empty || !data.campaign) {
    return "Opened RPG HUD (no active campaigns found yet — starter worlds & characters are listed in the pane).";
  }
  const c = data.campaign;
  const party = c.characters
    .map((p: any) => `${p.name} (HP ${p.hp}/${p.maxHp}, AC ${p.ac}, Lv.${p.level})`)
    .join(", ");
  return `Opened RPG HUD for "${c.title}" (${c.mode}, Round ${c.currentRound}, ${c.status}). Party: ${party}.`;
}

const server = new McpServer(
  { name: "rpg-hud", version: "1.0.0" },
  { capabilities: { resources: {}, tools: {} } }
);

server.registerResource(
  "rpg-hud-app",
  APP_URI,
  {
    title: "RPG Campaign HUD",
    description: "Interactive side-pane HUD for tabletop RPG and Story campaigns.",
    mimeType: "text/html;profile=mcp-app",
    _meta: { ui: { prefersBorder: false } },
  },
  async () => ({
    contents: [
      {
        uri: APP_URI,
        mimeType: "text/html;profile=mcp-app",
        text: loadAppHtml(),
        _meta: { ui: { prefersBorder: false } },
      },
    ],
  })
);

server.registerTool(
  "open_rpg_hud",
  {
    title: "RPG HUD",
    description: "Open or refresh the interactive RPG Campaign HUD side pane for an active campaign.",
    inputSchema: {
      campaign: z.string().optional().describe("Campaign slug or title. Omit to show the most recently updated campaign."),
    },
    _meta: PANE_META,
  },
  async ({ campaign }) => {
    const data = buildCampaignPayload(campaign);
    return {
      content: [{ type: "text", text: formatSummaryText(data) }],
      structuredContent: data,
    };
  }
);

server.registerTool(
  "hud_get_campaign",
  {
    title: "Fetch campaign state for HUD",
    description: "App-only refresh tool that reads the latest campaign state from disk.",
    inputSchema: {
      campaign: z.string().optional(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ campaign }) => {
    const data = buildCampaignPayload(campaign);
    return {
      content: [{ type: "text", text: formatSummaryText(data) }],
      structuredContent: data,
    };
  }
);

server.registerTool(
  "hud_get_story",
  {
    title: "Fetch story prose for HUD",
    description: "App-only tool that reads story.md and storyline.md for a campaign.",
    inputSchema: {
      campaign: z.string(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ campaign }) => {
    const cdir = path.join(campaignsDir, path.basename(campaign));
    const story = readTextSafe(path.join(cdir, "story.md"));
    const storyline = readTextSafe(path.join(cdir, "storyline.md"));
    return {
      content: [{ type: "text", text: `Loaded story for ${campaign}` }],
      structuredContent: { campaign, story, storyline },
    };
  }
);

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  console.error("rpg-hud server error:", err);
  process.exit(1);
});
