import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const PROVIDER_NAME = "easyesp";
const SKILL_BODY_URL = new URL("../SKILL.md", import.meta.url);
const RESOURCE_BASE = {
  kind: "directory",
  path: fileURLToPath(new URL("../", import.meta.url)),
};
const FALLBACK_DESCRIPTION =
  "ESP32 firmware development skill for ESP-IDF 5.3, Arduino and MicroPython projects.";

function parseFrontmatter(raw) {
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!match) return { data: {}, body: raw };
  const data = {};
  for (const line of match[1].split(/\r?\n/)) {
    const kv = line.match(/^([A-Za-z0-9_-]+):[ \t]*(.*)$/);
    if (!kv) continue;
    data[kv[1]] = kv[2].trim().replace(/^["']|["']$/g, "");
  }
  return { data, body: raw.slice(match[0].length) };
}

const provider = {
  name: PROVIDER_NAME,
  async list() {
    const raw = await readFile(SKILL_BODY_URL, "utf8");
    const { data } = parseFrontmatter(raw);
    return [
      {
        name: data.name || "easyesp",
        description: data.description || FALLBACK_DESCRIPTION,
        invocation: { modelInvocable: true, userInvocable: true },
        provider: PROVIDER_NAME,
        source: "bundled",
        resourceBase: RESOURCE_BASE,
        rank: 600,
        locator: SKILL_BODY_URL,
      },
    ];
  },
  async get(candidate) {
    const raw = await readFile(SKILL_BODY_URL, "utf8");
    const { data, body } = parseFrontmatter(raw);
    return {
      name: candidate.name || data.name || "easyesp",
      description: candidate.description || data.description || FALLBACK_DESCRIPTION,
      invocation: candidate.invocation || { modelInvocable: true, userInvocable: true },
      provider: PROVIDER_NAME,
      source: "bundled",
      resourceBase: RESOURCE_BASE,
      content: body.trim(),
    };
  },
};

export const name = "easyesp-skill";
export const inject = ["skills"];

export function apply(ctx) {
  ctx.skills.registerProvider(() => provider);
}
