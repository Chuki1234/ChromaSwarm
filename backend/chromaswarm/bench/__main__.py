"""`uv run python -m chromaswarm.bench --sites linear,kyoto-demo,paulgraham --runs 2`

Models: sonnet, qwen-max, qwen-flash (OpenRouter, key from backend/.env) and `fake` (no model: grey boxes at
each section's measured height, a free dry run and a floor to compare against). Output in
workspaces/_bench/runs/<time>/: report.md, results.json, and per site / model / run the answer, the two
files, both screenshots and compare.jpg.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from chromaswarm.agents.llm import Completion, LLMError, openrouter_catalogue
from chromaswarm.bench import codegen, harness, refs, report

ROOT = Path(__file__).resolve().parents[3]


class FakeChat:
    """No model: one grey block per section at its measured height (the brief lists them)."""

    model = "fake"

    def complete(self, system, user, *, images=None, extra_body=None, max_tokens=900, temperature=0.2) -> Completion:
        rows = re.findall(r"id `([^`]+)` · .*? · height (\d+)px", user)
        blocks = "\n".join(f'      <section data-swarm-section="{sid}" className="s" style={{{{ height: {max(int(h), 1)} }}}} />'
                           for sid, h in rows)
        page = f'import "./bench.css";\n\nexport default function Page() {{\n  return (\n    <main>\n{blocks}\n    </main>\n  );\n}}\n'
        css = ".s { background: #f5f5f5; border-bottom: 1px solid #e5e5e5; }\n"
        return Completion(text=f"```tsx app/page.tsx\n{page}```\n\n```css app/bench.css\n{css}```\n",
                          usage={"prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0}, finish_reason="stop")


def contestant(key: str, catalogue: dict):
    if key == "fake":
        return FakeChat(), codegen.MAX_OUTPUT, {}
    return codegen.chat_for(key, catalogue)


async def one_run(key: str, chat, max_tokens: int, pricing: dict, ref: refs.Ref, n: int, dev: harness.NextDev,
                  browser, out: Path, budget_left: float) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    row = {"site": ref.name, "model": key, "model_id": getattr(chat, "model", key), "run": n,
           "compiled": False, "repaired": False, "cost": 0.0, "seconds": 0.0, "tokens_in": 0, "tokens_out": 0}

    def account(g: codegen.Generation) -> None:
        row["cost"] += codegen.cost(g.usage, pricing)
        row["seconds"] += g.seconds
        row["tokens_in"] += g.usage.get("prompt_tokens", 0)
        row["tokens_out"] += g.usage.get("completion_tokens", 0)

    try:
        gen = await asyncio.to_thread(codegen.generate, chat, ref, max_tokens)
    except LLMError as e:
        row["error"] = f"model call failed: {e}"
        return row
    account(gen)
    (out / "answer.md").write_text(gen.raw, encoding="utf-8")
    if not gen.files:
        row["error"] = gen.error
        return row
    files, error, page = gen.files, gen.error, None
    for attempt in (1, 2):
        if not error:
            harness.write_page(dev.app, files)
            since = dev.offset()
            page = await browser.new_page(viewport={"width": refs.WIDTH, "height": 900})
            ok, error = await harness.load(page, dev, since)
            if ok:
                break
            await page.close()
            page = None
        if attempt == 2 or row["cost"] >= budget_left:
            break
        row["repaired"] = True
        try:
            fixed = await asyncio.to_thread(codegen.repair, chat, files, error, max_tokens)
        except LLMError as e:
            error = f"repair call failed: {e}"
            break
        account(fixed)
        (out / "answer-repair.md").write_text(fixed.raw, encoding="utf-8")
        if not fixed.files:
            error = fixed.error
            break
        files, error = fixed.files, fixed.error
    for path, content in files.items():
        (out / Path(path).name).write_text(content, encoding="utf-8")
    if page is None:
        row["error"] = error
        return row
    row["compiled"] = True
    try:
        row.update(await harness.measure(page, ref, out))
        await harness.side_by_side(ref, out)
        row.update(await harness.qa(page))
    except Exception as e:  # noqa: BLE001 — a measuring failure is recorded, the run goes on
        row["error"] = f"measuring failed: {type(e).__name__}: {e}"
    finally:
        await page.close()
    return row


async def run(args) -> int:
    from playwright.async_api import async_playwright

    from chromaswarm.clone.suite import load as suite_sites
    from chromaswarm.developer.workspace import free_port

    wanted = args.sites.split(",")
    sites = [s for s in suite_sites() if s["name"] in wanted]
    missing = set(wanted) - {s["name"] for s in sites}
    if missing:
        print(f"unknown sites: {', '.join(sorted(missing))} (see clone/suite.json)")
        return 2
    keys = args.models.split(",")
    unknown = [k for k in keys if k != "fake" and k not in codegen.MODELS]
    if unknown:
        print(f"unknown models: {', '.join(unknown)} (choose from {', '.join(codegen.MODELS)}, fake)")
        return 2
    catalogue = {} if keys == ["fake"] else openrouter_catalogue("https://openrouter.ai/api/v1")
    players = {k: contestant(k, catalogue) for k in keys}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_root = refs.BENCH / "runs" / stamp
    out_root.mkdir(parents=True, exist_ok=True)
    print(f"reading references: {', '.join(wanted)}", flush=True)
    briefs = {s["name"]: await refs.prepare(s, refresh=args.refresh_refs) for s in sites}
    app = harness.bench_app()
    print("preparing the shared Next.js app", flush=True)
    await harness.ensure_app(app)
    dev = harness.NextDev(app, free_port(3101))
    await dev.start()
    rows: list[dict] = []
    spent, stopped = 0.0, False
    meta = {"run": stamp, "sites": wanted, "runs": args.runs, "models": {k: getattr(p[0], "model", k) for k, p in players.items()},
            "temperature": codegen.TEMPERATURE, "max_output": codegen.MAX_OUTPUT, "max_cost": args.max_cost}
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                for site in sites:
                    ref = briefs[site["name"]]
                    for n in range(1, args.runs + 1):
                        for key in keys:  # interleaved: a slow or drifting moment hits every model alike
                            if spent >= args.max_cost:
                                stopped = True
                                break
                            chat, max_tokens, pricing = players[key]
                            t0 = time.monotonic()
                            row = await one_run(key, chat, max_tokens, pricing, ref, n, dev, browser,
                                                out_root / ref.name / f"{key}-{n}", args.max_cost - spent)
                            spent += row["cost"]
                            rows.append(row)
                            (out_root / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=1),
                                                                    encoding="utf-8")
                            scores = (f"khớp {row.get('conformance', 0):.1f}% · giống {row.get('fidelity', 0):.0f} · ảnh {row.get('pixel', 0):.0f}%"
                                      if row["compiled"] else f"KHÔNG CHẠY: {(row.get('error') or '')[:120]}")
                            print(f"{ref.name:12} {key:10} #{n} {scores} · ${row['cost']:.3f} · {time.monotonic() - t0:.0f}s", flush=True)
            finally:
                await browser.close()
    finally:
        await dev.stop()
        harness.write_page(app, {"app/page.tsx": harness.EMPTY_PAGE, "app/bench.css": ""})
    meta.update(spent=spent, stopped=stopped)
    (out_root / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_root / "report.md").write_text(report.render(rows, meta), encoding="utf-8")
    print(f"spent ${spent:.2f}{' (stopped at the cost cap)' if stopped else ''}\nreport: {out_root / 'report.md'}")
    return 0


def rerender(folder: Path) -> int:
    """report.md again from a run's results.json (no model is called, nothing is measured again)."""
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    (folder / "report.md").write_text(report.render(data["rows"], data["meta"]), encoding="utf-8")
    print(f"report: {folder / 'report.md'}")
    return 0


def main() -> None:
    load_dotenv(ROOT / "backend" / ".env")
    if len(sys.argv) == 3 and sys.argv[1] == "--rerender":
        sys.exit(rerender(Path(sys.argv[2])))
    ap = argparse.ArgumentParser(description="Which model writes the most faithful clone (same brief, same scoring)")
    ap.add_argument("--sites", default="linear,kyoto-demo,paulgraham", help="names from clone/suite.json")
    ap.add_argument("--models", default="sonnet,qwen-max,qwen-flash", help=f"{', '.join(codegen.MODELS)}, fake")
    ap.add_argument("--runs", type=int, default=2, help="runs per site and model")
    ap.add_argument("--max-cost", type=float, default=8.0, help="stop starting new runs once this many USD are spent")
    ap.add_argument("--refresh-refs", action="store_true", help="read the reference pages again")
    sys.exit(asyncio.run(run(ap.parse_args())))


if __name__ == "__main__":
    main()
