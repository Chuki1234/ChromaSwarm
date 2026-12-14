"""The held-out test pages of the benchmark (testset.json): sites never used to develop the reader, the engines
or the scoring. Do not tune Chroma against them — a page that was looked at while changing the code belongs in
the development set (clone/suite.json) from then on, and is taken out of this file.

`uv run python -m chromaswarm.bench.testset [candidates.json]` opens every page and records what it finds
(status, height, element count, difficulty); pages that do not load, or answer with a bot wall, are dropped.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

TESTSET = Path(__file__).with_name("testset.json")
BOT_WALL = ("just a moment", "access denied", "attention required", "are you a robot", "verify you are human",
            "security checkpoint", "403 forbidden")
MIN_TEXT = 200

FACTS_JS = """() => ({
  title: document.title,
  text: (document.body?.innerText || '').trim().length,
  height: document.scrollingElement.scrollHeight,
  elements: document.body.getElementsByTagName('*').length,
  canvas: [...document.querySelectorAll('canvas, video')].filter(e => e.getBoundingClientRect().width >= 150).length,
  lang: document.documentElement.lang || '',
})"""


def load(path: Path = TESTSET) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["sites"] if path.exists() else []


def host(url: str) -> str:
    return urlsplit(url).netloc.removeprefix("www.")


def development_hosts() -> set[str]:
    from chromaswarm.clone.suite import load as suite_sites
    return {host(s["url"]) for s in suite_sites()} | DEVELOPMENT_HOSTS


# Seen while developing outside suite.json: Clone history, past workspaces, tests, design references.
DEVELOPMENT_HOSTS = {
    "formcv.app", "odama.io", "resend.com", "unicorn.studio", "startbootstrap.github.io", "getbootstrap.com",
    "threejs.org", "gom-moc.vn", "cay-canh-mini.vercel.app", "ui.shadcn.com", "supabase.com", "gsap.com",
    "nextjs.org", "python.org", "developer.mozilla.org", "aesop.com", "apple.com", "bluebottlecoffee.com",
}


def difficulty(facts: dict) -> str:
    """Fixed before any system was run on the set: how much there is to rebuild."""
    if facts["canvas"] or facts["elements"] > 1500 or facts["height"] > 12000:
        return "complex"
    if facts["elements"] < 400 and facts["height"] < 5000:
        return "simple"
    return "medium"


def problem(status: int, facts: dict) -> str | None:
    if status >= 400:
        return f"HTTP {status}"
    if any(mark in facts["title"].lower() for mark in BOT_WALL):
        return f"bot wall: {facts['title'][:60]}"
    if facts["text"] < MIN_TEXT:
        return f"only {facts['text']} characters of text"
    return None


async def check(sites: list[dict], parallel: int = 4) -> tuple[list[dict], list[tuple[str, str]]]:
    from playwright.async_api import async_playwright

    from chromaswarm.playwright_engine.style_dna_scraper import open_settled

    gate = asyncio.Semaphore(parallel)
    dropped: list[tuple[str, str]] = []

    async def one(browser, site: dict) -> dict | None:
        async with gate:
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            try:
                statuses: list[int] = []
                page.on("response", lambda r: statuses.append(r.status)
                        if r.request.is_navigation_request() and r.frame == page.main_frame and r.status // 100 != 3 else None)
                await asyncio.wait_for(open_settled(page, site["url"]), timeout=90)
                facts = await page.evaluate(FACTS_JS)
                why = problem(statuses[-1] if statuses else 0, facts)
                if why:
                    dropped.append((site["name"], why))
                    return None
                return {**{k: site[k] for k in ("name", "url", "category", "domain")}, "prompt": "",
                        "difficulty": difficulty(facts), "height": facts["height"], "elements": facts["elements"],
                        "lang": facts["lang"][:2]}
            except Exception as e:  # noqa: BLE001
                dropped.append((site["name"], f"{type(e).__name__}: {str(e).splitlines()[0][:100]}"))
                return None
            finally:
                await page.close()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            kept = await asyncio.gather(*(one(browser, s) for s in sites))
        finally:
            await browser.close()
    return [s for s in kept if s], dropped


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else TESTSET
    data = json.loads(source.read_text(encoding="utf-8"))
    sites = data["sites"] if isinstance(data, dict) else data
    used = development_hosts()
    overlap = [s["name"] for s in sites if host(s["url"]) in used]
    if overlap:
        sys.exit(f"these pages were used in development and cannot be in the test set: {', '.join(overlap)}")
    kept, dropped = asyncio.run(check(sites))
    TESTSET.write_text(json.dumps({"checked": date.today().isoformat(), "sites": kept}, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    for name, why in dropped:
        print(f"dropped {name}: {why}")
    print(f"{len(kept)} pages kept")
    print("by category:", dict(Counter(s["category"] for s in kept)))
    print("by difficulty:", dict(Counter(s["difficulty"] for s in kept)))


if __name__ == "__main__":
    main()
