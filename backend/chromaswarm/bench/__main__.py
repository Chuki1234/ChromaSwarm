"""`uv run python -m chromaswarm.bench --sites linear,kyoto-demo,paulgraham --runs 2 --rounds 3`

The OUTPUT asked for is a 100% clone of the reference's interface: every DESIGN.md item (effects measured) and
Master QA. Each run: round 0 = the model writes the page from the brief (one repair if it does not run); rounds
1..N = it gets the items that still differ and the QA failures, fixes its code, the page is scored again; it stops
at SUCCESS. A run counts with its best round.

Models: sonnet, qwen-max, qwen-flash (OpenRouter, key from backend/.env) and `fake` (grey blocks at each section's
measured height: a free dry run and the floor). `--baseline` also builds each reference with Chroma's own Clone
pipeline (rules, no model) from the very same reading and scores it the same way (`chroma-clone`). Output in
workspaces/_bench/runs/<time>/: report.md, results.json, and per site / model / run each round's answer, files,
screenshots and compare.jpg.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from chromaswarm.agents.llm import Completion, LLMError, openrouter_catalogue
from chromaswarm.bench import codegen, harness, independent, refs, report, testset

ROOT = Path(__file__).resolve().parents[3]
RANK = {"success": 2, "close": 1, "failed": 0}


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


def better(a: dict | None, b: dict) -> bool:
    """b beats a: a better verdict, else more DESIGN.md items matched."""
    if a is None:
        return True
    return (RANK[b["verdict"]], b.get("conformance", 0)) > (RANK[a["verdict"]], a.get("conformance", 0))


async def score_page(page, ref: refs.Ref, out: Path, browser) -> dict:
    """Everything one rendered page scores: DESIGN.md items (effects measured), screenshot, fidelity, QA, verdict."""
    scores = await harness.measure(page, ref, out, browser=browser)
    await harness.side_by_side(ref, out)
    scores.update(await harness.qa(page))
    scores["verdict"] = harness.verdict({"pct": scores["conformance"], "passed": scores["conformance_items"][0],
                                         "total": scores["conformance_items"][1]}, scores["qa_passed"])
    return scores


async def run_files(files: dict, dev: harness.NextDev, browser) -> tuple[Any, str]:
    """Write the model's two files, open the page: (page, "") when it runs, (None, why) when it does not."""
    harness.write_page(dev.app, files)
    since = dev.offset()
    page = await browser.new_page(viewport={"width": refs.WIDTH, "height": 900})
    ok, error = await harness.load(page, dev, since)
    if ok:
        return page, ""
    await page.close()
    return None, error


async def one_run(key: str, chat, max_tokens: int, pricing: dict, ref: refs.Ref, n: int, dev: harness.NextDev,
                  browser, out: Path, budget_left: float, rounds: int, final=None) -> dict:
    """One model on one page. `final(files, out)` measures the page the run delivers (its best round) with the
    measures that owe nothing to Chroma; its answer is never shown to the model."""
    out.mkdir(parents=True, exist_ok=True)
    row = {"site": ref.name, "model": key, "model_id": getattr(chat, "model", key), "run": n,
           "compiled": False, "repaired": False, "cost": 0.0, "seconds": 0.0, "tokens_in": 0, "tokens_out": 0,
           "rounds": [], "verdict": "failed"}

    def account(g: codegen.Generation) -> None:
        row["cost"] += codegen.cost(g.usage, pricing)
        row["seconds"] += g.seconds
        row["tokens_in"] += g.usage.get("prompt_tokens", 0)
        row["tokens_out"] += g.usage.get("completion_tokens", 0)

    def save(folder: Path, gen: codegen.Generation, files: dict) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "answer.md").write_text(gen.raw, encoding="utf-8")
        for path, content in files.items():
            (folder / Path(path).name).write_text(content, encoding="utf-8")

    # Round 0: the page written from the brief, one repair if it does not run.
    folder = out / "round-0"
    try:
        gen = await asyncio.to_thread(codegen.generate, chat, ref, max_tokens)
    except LLMError as e:
        row["error"] = f"model call failed: {e}"
        return row
    account(gen)
    save(folder, gen, gen.files)
    if not gen.files:
        row["error"] = gen.error
        return row
    files, error, page = gen.files, gen.error, None
    if not error:
        page, error = await run_files(files, dev, browser)
    if page is None and row["cost"] < budget_left:
        row["repaired"] = True
        try:
            fixed = await asyncio.to_thread(codegen.repair, chat, files, error, max_tokens)
            account(fixed)
            (folder / "answer-repair.md").write_text(fixed.raw, encoding="utf-8")
            if fixed.files and not fixed.error:
                files = fixed.files
                save(folder, fixed, files)
                page, error = await run_files(files, dev, browser)
            else:
                error = fixed.error or error
        except LLMError as e:
            error = f"repair call failed: {e}"
    if page is None:
        row["error"] = error
        return row
    row["compiled"] = True
    best: dict | None = None
    delivered = files
    for r in range(rounds + 1):
        folder = out / f"round-{r}"
        try:
            scores = await score_page(page, ref, folder, browser)
        except Exception as e:  # noqa: BLE001 — a measuring failure ends the run with what it has
            row["error"] = f"measuring failed in round {r}: {type(e).__name__}: {e}"
            break
        finally:
            await page.close()
        scores["round"] = r
        row["rounds"].append({k: scores.get(k) for k in ("round", "verdict", "conformance", "conformance_items", "pixel",
                                                         "fidelity", "qa_passed", "qa_failures", "effects_missing")})
        if better(best, scores):
            best, delivered = scores, files
        print(f"    round {r}: {scores['verdict']} · khớp {scores['conformance']:.1f}% "
              f"({scores['conformance_items'][0]}/{scores['conformance_items'][1]}) · QA {'qua' if scores['qa_passed'] else 'chưa'}",
              flush=True)
        if scores["verdict"] == "success" or r == rounds or row["cost"] >= budget_left:
            break
        try:
            gen = await asyncio.to_thread(codegen.improve, chat, ref, files, harness.failed_items(scores),
                                          scores.get("qa_details", []), r + 1, max_tokens)
        except LLMError as e:
            row["error"] = f"round {r + 1} call failed: {e}"
            break
        account(gen)
        save(out / f"round-{r + 1}", gen, gen.files)
        if not gen.files or gen.error:
            row["error"] = f"round {r + 1}: {gen.error}"
            break
        page, error = await run_files(gen.files, dev, browser)
        if page is None:  # the fix broke the page: keep the best round so far
            row["error"] = f"round {r + 1} does not run: {error.splitlines()[0][:160] if error else ''}"
            break
        files = gen.files
    if best:
        row.update({k: v for k, v in best.items() if k not in ("conformance_sections",)})
        row["best_round"] = best["round"]
        if final is not None:
            row.update(await final(delivered, out / "final"))
    return row


def baseline_row(ref: refs.Ref, folder: Path) -> dict | None:
    data = refs.load_baseline(ref.name)
    if not data:
        return None
    return {"site": ref.name, "model": "chroma-clone", "model_id": "Chroma Clone (rules, no model)", "run": 1,
            "compiled": data.get("built", False), "repaired": False, "cost": 0.0, "seconds": data.get("seconds", 0.0),
            "tokens_in": 0, "tokens_out": 0, "rounds": [], **{k: v for k, v in data.items() if k != "conformance_sections"}}


async def run(args) -> int:
    from playwright.async_api import async_playwright

    from chromaswarm.clone.suite import load as suite_sites
    from chromaswarm.developer.workspace import free_port

    source = testset.load() if args.testset else suite_sites()
    wanted = args.sites.split(",") if args.sites else ([s["name"] for s in source] if args.testset
                                                       else ["linear", "kyoto-demo", "paulgraham"])
    if args.difficulty:
        wanted = [s["name"] for s in source if s["name"] in wanted and s.get("difficulty") == args.difficulty]
    sites = [s for s in source if s["name"] in wanted]
    missing = set(wanted) - {s["name"] for s in sites}
    if missing or not sites:
        print(f"unknown sites: {', '.join(sorted(missing)) or '(none left)'} "
              f"(see {'bench/testset.json' if args.testset else 'clone/suite.json'})")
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
    print(f"reading references: {', '.join(wanted)}" + (" (+ Chroma Clone baseline)" if args.baseline else ""), flush=True)
    lh_runs = 0 if args.no_lighthouse else args.lighthouse_runs
    briefs, unread = {}, []
    for s in sites:
        stale = args.baseline and "ssim_content_mean" not in (refs.load_baseline(s["name"]) or {})
        try:
            briefs[s["name"]] = await refs.prepare(s, refresh=args.refresh_refs or stale, baseline=args.baseline,
                                                   lighthouse_runs=lh_runs)
        except Exception as e:  # noqa: BLE001 — one page that cannot be read does not end a run over many
            unread.append({"site": s["name"], "why": f"{type(e).__name__}: {e}"[:300]})
            print(f"{s['name']:12} không đọc được: {unread[-1]['why']}", flush=True)
            continue
        if args.baseline and (b := refs.load_baseline(s["name"])):
            print(f"{s['name']:12} chroma-clone  " + (f"{b.get('verdict')} · khớp {b.get('conformance', 0):.1f}% · SSIM nội dung {b.get('ssim_content_mean', '—')}"
                  if b.get("built") else f"KHÔNG DỰNG ĐƯỢC: {(b.get('error') or '')[:120]}"), flush=True)
    sites = [s for s in sites if s["name"] in briefs]
    app = harness.bench_app()
    print("preparing the shared Next.js app", flush=True)
    await harness.ensure_app(app)
    dev = harness.NextDev(app, free_port(3101))
    await dev.start()
    rows: list[dict] = []
    if args.baseline:
        rows += [r for s in sites if (r := baseline_row(briefs[s["name"]], out_root))]
    spent, stopped = 0.0, False
    meta = {"run": stamp, "sites": wanted, "runs": args.runs, "rounds": args.rounds,
            "models": {k: getattr(p[0], "model", k) for k, p in players.items()},
            "temperature": codegen.TEMPERATURE, "max_output": codegen.MAX_OUTPUT, "max_cost": args.max_cost,
            "baseline": args.baseline, "set": "test" if args.testset else "development", "unread": unread,
            "lighthouse_runs": lh_runs, **code_version()}

    def write() -> None:
        (out_root / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()

            async def final(files: dict, out: Path) -> dict:
                harness.write_page(app, files)
                return await independent.measure_app(browser, app, "/", refs.ref_dir(ref.name), out, refs.BENCH,
                                                     pw.chromium.executable_path, lh_runs)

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
                            print(f"{ref.name:12} {key:10} #{n}", flush=True)
                            row = await one_run(key, chat, max_tokens, pricing, ref, n, dev, browser,
                                                out_root / ref.name / f"{key}-{n}", args.max_cost - spent,
                                                0 if key == "fake" else args.rounds, final=final)
                            spent += row["cost"]
                            rows.append(row)
                            write()
                            result = (f"{row['verdict'].upper()} · khớp {row.get('conformance', 0):.1f}% (vòng {row.get('best_round', 0)})"
                                      if row["compiled"] else f"KHÔNG CHẠY: {(row.get('error') or '')[:120]}")
                            print(f"{ref.name:12} {key:10} #{n} {result} · ${row['cost']:.3f} · {time.monotonic() - t0:.0f}s", flush=True)
                            if row["compiled"]:
                                print(f"{'':12} độc lập: SSIM {row.get('ssim_mean', '—')} (vùng nội dung {row.get('ssim_content_mean', '—')}) · axe {row.get('axe_nodes', '—')} phần tử lỗi · "
                                      f"Lighthouse hiệu năng {row.get('lh_performance', '—')}", flush=True)
                            for why in row.get("independent_errors", []):
                                print(f"{'':12} không đo được: {why.splitlines()[0][:160]}", flush=True)
            finally:
                await browser.close()
    finally:
        await dev.stop()
        harness.write_page(app, {"app/page.tsx": harness.EMPTY_PAGE, "app/bench.css": ""})
    meta.update(spent=spent, stopped=stopped)
    write()
    (out_root / "report.md").write_text(report.render(rows, meta), encoding="utf-8")
    print(f"spent ${spent:.2f}{' (stopped at the cost cap)' if stopped else ''}\nreport: {out_root / 'report.md'}")
    return 0


def code_version() -> dict:
    """The commit a run measured, and whether uncommitted changes were in it (a test-set run should have none)."""
    def git(*cmd: str) -> str:
        with contextlib.suppress(OSError):
            return subprocess.run(["git", *cmd], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
        return ""
    return {"commit": git("rev-parse", "--short", "HEAD"), "dirty": bool(git("status", "--porcelain", "--", "backend"))}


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
    ap = argparse.ArgumentParser(description="Which model clones the reference's interface to 100% (same brief, same scoring)")
    ap.add_argument("--sites", default="", help="names from the chosen set (default: linear,kyoto-demo,paulgraham; with --testset: all)")
    ap.add_argument("--testset", action="store_true", help="the held-out pages (bench/testset.json), for results to report")
    ap.add_argument("--difficulty", choices=("simple", "medium", "complex"), help="with --testset: only these pages")
    ap.add_argument("--no-lighthouse", action="store_true", help="skip Lighthouse (SSIM and axe-core are still measured)")
    ap.add_argument("--lighthouse-runs", type=int, default=3, help="audits per page; the median counts")
    ap.add_argument("--models", default="sonnet,qwen-max,qwen-flash", help=f"{', '.join(codegen.MODELS)}, fake")
    ap.add_argument("--runs", type=int, default=2, help="runs per site and model")
    ap.add_argument("--rounds", type=int, default=3, help="repair rounds after the first page (stops early at SUCCESS)")
    ap.add_argument("--max-cost", type=float, default=8.0, help="stop starting new runs / rounds once this many USD are spent")
    ap.add_argument("--refresh-refs", action="store_true", help="read the reference pages again")
    ap.add_argument("--baseline", action="store_true", help="also build each reference with Chroma Clone (rules) and score it")
    sys.exit(asyncio.run(run(ap.parse_args())))


if __name__ == "__main__":
    main()
