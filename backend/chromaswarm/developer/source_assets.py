"""Serve captured browser assets whose original runtime builds URLs with query parameters.

No upstream requests: this is a lookup in the captured asset manifest, not the source website's API.
"""

ASSET_ROUTE = r'''import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { resolve, sep } from "node:path";

export const dynamic = "force-dynamic";
const publicRoot = resolve(process.cwd(), "public");
const decode = s => { try { return decodeURIComponent(s); } catch { return s; } };
const originId = url => createHash("sha256").update(url.origin).digest("hex").slice(0, 12);
const sourceImage = value => {
  if (!value) return "";
  // The source Image component can inherit the relocated bundle prefix during hydration.
  const path = value.replace(/^\/reference\/assets\/[a-f0-9]{12}(?=\/)/, "");
  return path.startsWith("/") ? path : value;
};
const queryKey = params => [...params].filter(([k]) => k !== "dpl").sort().map(p => JSON.stringify(p)).join(";");

export async function GET(request) {
  const incoming = new URL(request.url);
  const path = decode(incoming.pathname);
  if (path.includes("\\") || path.split("/").some(p => p === "." || p === ".."))
    return new Response("Invalid asset path", { status: 400 });
  // Re-read after a Clone repair: this dev process can outlive several captured manifests.
  const resources = JSON.parse(await readFile(resolve(publicRoot, "reference/SOURCE_MANIFEST.json"), "utf8")).resources;
  let best = null, score = Infinity;
  for (const resource of resources) {
    const original = new URL(resource.url);
    const saved = resource.file.startsWith("root/") ? "/" + resource.file.slice(5) : "/reference/" + resource.file;
    const runtimePath = `/reference/assets/${originId(original)}${decode(original.pathname)}`;
    if (path === decode(saved)) { best = resource; break; }
    if (path !== runtimePath) continue;
    if (queryKey(incoming.searchParams) === queryKey(original.searchParams)) { best = resource; break; }
    // A captured Next Image response is already optimized. Resolve a newly constructed URL to
    // the same source picture; deployment IDs and responsive widths need not match the capture.
    if (original.pathname === "/_next/image" && sourceImage(incoming.searchParams.get("url"))
        && sourceImage(incoming.searchParams.get("url")) === sourceImage(original.searchParams.get("url"))) {
      const requested = Number(incoming.searchParams.get("w")) || 0;
      const captured = Number(original.searchParams.get("w")) || 0;
      const distance = Math.abs(captured - requested) + (captured < requested ? 100000 : 0);
      if (distance < score) { best = resource; score = distance; }
    }
  }
  if (!best) return new Response("Asset not captured", { status: 404 });
  const file = resolve(publicRoot, best.file.startsWith("root/") ? best.file.slice(5) : "reference/" + best.file);
  if (!file.startsWith(publicRoot + sep)) return new Response("Invalid asset path", { status: 400 });
  try {
    const data = await readFile(file);
    return new Response(data, { headers: {
      "Content-Type": best.mime || "application/octet-stream",
      "Cache-Control": "public, max-age=3600",
      "X-Content-Type-Options": "nosniff",
    } });
  } catch { return new Response("Captured asset missing", { status: 404 }); }
}
'''
