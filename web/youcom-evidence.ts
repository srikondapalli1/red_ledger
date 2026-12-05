import type { Plugin } from "vite";

const query = "site:ietf.org IETF official contact";
const mcpUrl = "https://api.you.com/mcp/free";
const searchUrl = "https://ydc-index.io/v1/search";

class SearchRateLimited extends Error {}

type Hit = { title: string; url: string };
type SearchResult = { results?: { web?: unknown[] } };
type RpcResult = {
  protocolVersion?: string;
  isError?: boolean;
  content?: { type: string; text?: string }[];
};

function officialSources(data: SearchResult): Hit[] {
  if (!Array.isArray(data.results?.web)) return [];
  return data.results.web.flatMap((hit) => {
    if (typeof hit !== "object" || hit === null || !("url" in hit) || !("title" in hit)
        || typeof hit.url !== "string" || typeof hit.title !== "string") return [];
    try {
      const url = new URL(hit.url);
      if (url.protocol !== "https:" || !["ietf.org", "www.ietf.org"].includes(url.hostname)
          || url.username || url.password) return [];
      return [{ title: hit.title.slice(0, 140), url: url.href }];
    } catch {
      return [];
    }
  }).slice(0, 3);
}

async function mcpSearch(signal: AbortSignal): Promise<SearchResult> {
  const headers = new Headers({ Accept: "application/json, text/event-stream", "Content-Type": "application/json" });

  async function rpc(method: string, params?: object, id?: number) {
    const response = await fetch(mcpUrl, {
      method: "POST", headers, signal,
      body: JSON.stringify({ jsonrpc: "2.0", method, params, id }),
    });
    if (response.status === 429) throw new SearchRateLimited();
    if (!response.ok) throw new Error("You.com MCP request failed.");
    if (id === undefined) return { result: undefined, response };
    const body = await response.text();
    const messages = response.headers.get("content-type")?.includes("text/event-stream")
      ? body.split("\n").filter((line) => line.startsWith("data: ")).map((line) => JSON.parse(line.slice(6)))
      : [JSON.parse(body)];
    const message = messages.find((entry) => entry.id === id);
    if (!message?.result || message.error) throw new Error("You.com MCP returned no result.");
    return { result: message.result as RpcResult, response };
  }

  const initialized = await rpc("initialize", {
    protocolVersion: "2025-03-26", capabilities: {},
    clientInfo: { name: "redledger-evidence", version: "1" },
  }, 1);
  if (initialized.result?.protocolVersion) headers.set("MCP-Protocol-Version", initialized.result.protocolVersion);
  const session = initialized.response.headers.get("Mcp-Session-Id");
  if (session) headers.set("Mcp-Session-Id", session);
  await rpc("notifications/initialized");
  const { result } = await rpc("tools/call", {
    name: "you-search",
    arguments: { query, count: 3, extraction: "none", knowledge: { mode: "off" } },
  }, 2);
  const output = result?.content?.find((part) => part.type === "text")?.text;
  if (result?.isError && /rate.limit/i.test(output ?? "")) throw new SearchRateLimited();
  if (result?.isError || !output) throw new Error("You.com search returned no evidence.");
  return JSON.parse(output);
}

async function lookup() {
  const signal = AbortSignal.timeout(9000);
  const key = process.env.YOU_API_KEY?.trim();
  let data: SearchResult;
  if (key) {
    const response = await fetch(searchUrl, {
      method: "POST", signal,
      headers: { "Content-Type": "application/json", "X-API-Key": key },
      body: JSON.stringify({ query, count: 3 }),
    });
    if (response.status === 429) throw new SearchRateLimited();
    if (!response.ok) throw new Error("You.com Search API returned an error.");
    data = await response.json();
  } else {
    data = await mcpSearch(signal);
  }
  return { transport: key ? "Web Search API" : "keyless MCP", sources: officialSources(data), retrievedAt: new Date().toISOString() };
}

export function youcomEvidence(): Plugin {
  let recent: { until: number; value: Awaited<ReturnType<typeof lookup>> } | undefined;
  let pending: ReturnType<typeof lookup> | undefined;

  return {
    name: "redledger-youcom-evidence",
    configureServer(server) {
      server.middlewares.use("/demo/youcom-evidence", async (request, response) => {
        response.setHeader("Content-Type", "application/json");
        response.setHeader("Cache-Control", "no-store");
        if (request.method !== "POST") {
          response.statusCode = 405;
          return response.end(JSON.stringify({ error: "Use POST to fetch evidence." }));
        }
        try {
          const cached = recent && recent.until > Date.now() ? recent.value : undefined;
          pending ??= cached ? undefined : lookup().finally(() => { pending = undefined; });
          const result = cached ?? await pending;
          if (!result) throw new Error("Evidence unavailable.");
          if (!cached) recent = { until: Date.now() + 60_000, value: result };
          return response.end(JSON.stringify({ ...result, cached: Boolean(cached) }));
        } catch (error) {
          const limited = error instanceof SearchRateLimited;
          response.statusCode = limited ? 429 : 502;
          return response.end(JSON.stringify({ error: limited ? "You.com search is rate-limited." : "You.com evidence is temporarily unavailable." }));
        }
      });
    },
  };
}
