"""Creative regression suite: a fixed set of page concepts built B1 -> B12 and measured.

    uv run python -m chromaswarm.qa.creative_suite                    # build every concept, compare with baseline
    uv run python -m chromaswarm.qa.creative_suite --only saas-kho,shop-banh
    uv run python -m chromaswarm.qa.creative_suite --update           # accept the current results as the baseline
    uv run python -m chromaswarm.qa.creative_suite --live             # with the models from backend/.env (not comparable)

Concepts and their baselines live in `creative_suite.json` next to this file: each is one kind of site, page and
industry with fixed answers to every question, so a run differs only where the code changed. Builds are rule-based
and headless by default (no LLM copy, no critic). After the handover the finished page is measured again in a
hidden browser at six widths (320 → 1920, `creative_suite.js`) and turned into pass / fail checks:

- built and Master QA passed (B11, the pipeline's own verdict);
- does what the user asked: their brand in the header, their main action as a control (and above the fold at
  375 and 1440), the sections the concept must have;
- responsive: no sideways scroll and every section filling the window at each width, no control under 44px on a
  320px phone, body text ≥16px on a phone;
- readable and consistent: one h1, no skipped heading level, lines ≤ 85 characters, ≤ 9 type sizes, ≤ 4 radii;
- pictures: none broken, every one with alt, no photo or product screen repeated.

A run fails (exit 1) when a concept stops building or a check that passed in its baseline fails now. Output, one
folder per concept: desktop.jpg (1440, full page), phone.jpg (375, full page), checks.json, plus report.md.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SUITE = Path(__file__).with_name("creative_suite.json")
PROBE = Path(__file__).with_name("creative_suite.js")
ROOT = Path(__file__).resolve().parents[3]
WIDTHS = (320, 375, 768, 1024, 1440, 1920)
HEIGHTS = {320: 640, 375: 812, 768: 1024, 1024: 768, 1440: 900, 1920: 1080}
MAX_LINE, MAX_SIZES, MAX_RADII = 85, 9, 4


def load() -> list[dict]:
    return json.loads(SUITE.read_text(encoding="utf-8"))


def reply(question: dict, answers: dict, prompt: str):
    """The answer to whatever the pipeline asks next, from the concept's fixed answers."""
    key, kind = question.get("key"), question.get("kind")
    if key == "mode":
        return "creative"
    if key == "raw_prompt":
        return prompt
    if key == "assets":  # comparable runs: no uploads, sample content
        return {"assets": [], "references": [], "done": True}
    if key == "pillars":  # grouped B3 question (needs the prompt reader): every missing pillar at once
        return {"pillars": {g["key"]: answers.get(g["key"]) or ((g.get("options") or [{}])[0].get("value"))
                            for g in question.get("groups", [])}}
    if key in answers:
        return answers[key]
    options = question.get("options") or []
    if question.get("recommended"):
        return question["recommended"]
    if options and kind != "assets":
        return options[0]["value"]
    raise ValueError(f"no answer for question {key!r} ({kind})")


class Built(SimpleNamespace):
    """One built page: slug, url, first (the site's first page), qa_passed, escalated_to_user, qa_failures,
    design_score, error."""


async def build(concept: dict, out: Path, live: bool = False, runtime=None):
    """Full Creative pipeline for one concept: its first page, then every page in `pages` built on through B12's
    "next page" (same site, same DESIGN.md, as a user would). Returns ([Built], runtime); the caller measures the
    pages while the dev server still runs, then closes the runtime. A page that fails ends the site there."""
    from chromaswarm.agents.consultant import RuleBasedConsultant
    from chromaswarm.build.runtime import LocalBuildRuntime
    from chromaswarm.state_machine.graph import Deps, PipelineRunner

    ws = out / "ws"
    shutil.rmtree(ws, ignore_errors=True)
    runtime = runtime or LocalBuildRuntime(ws, headed=False)  # tests pass a fake
    deps = Deps(artifacts_root=ws, build=runtime, consultant=RuleBasedConsultant())
    if live:  # the app's own model wiring (as in main.py): prompt reader, copywriter, director, eyes, critic
        from chromaswarm.agents.brief import build_brief_reader
        from chromaswarm.agents.creative_director import build_director
        from chromaswarm.agents.llm import LLMConfig, OpenAICompatChat
        from chromaswarm.agents.llm_consultant import LLMConsultant
        from chromaswarm.developer.copywriter import build_copywriter
        from chromaswarm.developer.photo_bot import build_photo_bot
        from chromaswarm.developer.stylist import build_stylist
        from chromaswarm.qa.section_eye import build_section_eye
        cfg = LLMConfig.from_env()
        deps = Deps(artifacts_root=ws, build=runtime,
                    consultant=LLMConsultant(OpenAICompatChat(cfg)) if cfg else RuleBasedConsultant(), copywriter=build_copywriter(),
                    photo_bot=build_photo_bot(), brief_reader=build_brief_reader(), creative_director=build_director(),
                    stylist=build_stylist(), section_eye=build_section_eye())
    runner = PipelineRunner(deps)
    sid = concept["name"]
    built: list[Built] = []

    async def until_handover(snap: dict) -> dict:
        for _ in range(40):
            q = snap.get("question")
            if not q or q.get("key") == "handover":
                break
            if q.get("key") == "approval":
                snap = await runner.answer(sid, {"approve": True})
            else:
                snap = await runner.answer(sid, reply(q, concept.get("answers", {}), concept["prompt"]))
        return snap

    def record(snap: dict, first: bool) -> Built:
        p = snap["pipeline"]
        error = p.build_error or (None if (snap.get("question") or {}).get("key") == "handover"
                                  else f"stopped at {p.step.value}: {snap.get('notice') or ''}".strip())
        slug = p.selected_page or ""
        origin = (p.preview_url or "").split("/", 3)
        url = "/".join(origin[:3]) + p.page_routes.get(slug, "/") if len(origin) >= 3 else p.preview_url
        return Built(slug=slug, url=url, first=first, qa_passed=bool(p.qa_passed), escalated_to_user=p.escalated_to_user,
                     qa_failures=list(p.qa_failures), design_score=p.design_score, error=error)

    built.append(record(await until_handover(await runner.start(sid)), True))
    for slug in concept.get("pages", []):
        if built[-1].error:
            break
        snap = await runner.answer(sid, {"action": "next", "page": slug})
        page = record(await until_handover(snap), False)
        page.slug = slug  # named by what was asked, also when it stopped early
        built.append(page)
    return built, runtime


async def measure(url: str, expect: dict, out: Path) -> dict[int, dict]:
    """The finished page at every width, in a clean headless browser; full-page shots at 1440 and 375."""
    from playwright.async_api import async_playwright
    probe = PROBE.read_text(encoding="utf-8")
    found: dict[int, dict] = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            for width in WIDTHS:
                page = await browser.new_page(viewport={"width": width, "height": HEIGHTS[width]}, reduced_motion="reduce")
                await page.goto(url, wait_until="load", timeout=60000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:  # noqa: BLE001 — a page that keeps polling is still measured
                    pass
                await page.evaluate("async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) "
                                    "{ scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); } scrollTo(0, 0); }")
                await page.wait_for_timeout(300)
                found[width] = await page.evaluate(probe, expect)
                if width in (1440, 375):
                    name = "desktop.jpg" if width == 1440 else "phone.jpg"
                    await page.screenshot(path=str(out / name), full_page=True, type="jpeg", quality=60)
                await page.close()
        finally:
            await browser.close()
    return found


def wrong_photos(card_photos: list[dict]) -> list[str]:
    """Cards whose curated stock photo shows something else than the card's name says ("Gia đình" on headphones).
    Only photos labelled with what they show (photos.SUBJECTS, no "*" = not a scene of the trade) are judged."""
    from chromaswarm.agents.consultant import fold
    from chromaswarm.developer.photos import SUBJECTS, _find
    out = []
    for ph in card_photos:
        words = SUBJECTS.get(ph["src"])
        if not words or "*" in words:
            continue
        if not any(_find(w, ph["alt"].lower(), fold(ph["alt"])) for w in words):
            out.append(f"{ph['alt']} ← {words[0]}")
    return out


def checks(p, error: str | None, m: dict[int, dict], expect: dict, first: bool = True) -> dict[str, bool]:
    """Pass / fail per named check. Names are stable: the baseline compares them one by one. The user's main
    action and the sections the concept must have are the first page's; every page gets the rest."""
    c: dict[str, bool] = {"built": error is None}
    if error or not m:
        return c
    c["qa-passed"] = bool(p.qa_passed) and not p.escalated_to_user
    desk, phone, small = m[1440], m[375], m[320]
    c["brand-in-header"] = desk["brand"]
    if first:
        c["cta-present"] = desk["ctaFound"] > 0
        c["cta-above-fold-1440"] = desk["ctaAbove"]
        c["cta-above-fold-375"] = phone["ctaAbove"]
        for sid in expect.get("sections", []):
            c[f"has-{sid}"] = sid in desk["sections"]
    c["has-content"] = len([s for s in desk["sections"] if s not in ("site-header", "site-footer")]) > 0
    for w in WIDTHS:
        c[f"no-overflow-{w}"] = m[w]["overflow"] <= 1
        c[f"fills-window-{w}"] = not m[w]["narrow"]
    c["taps-320"] = small["smallTaps"] == 0
    c["body-16-375"] = phone["smallBody"] == 0
    c["one-h1"] = desk["h1"] == 1
    c["heading-order"] = desk["headingSkips"] == 0
    c["line-length"] = desk["longestLine"] <= MAX_LINE
    c["type-sizes"] = len(desk["typeSizes"]) <= MAX_SIZES
    c["radius-steps"] = len(desk["radii"]) <= MAX_RADII
    c["images-load"] = desk["broken"] == 0
    c["images-alt"] = desk["noAlt"] == 0
    c["no-repeated-photo"] = desk["dupImages"] == 0
    c["photo-matches-card"] = not wrong_photos(desk.get("cardPhotos", []))
    if desk["screens"] > 1:
        c["no-repeated-screen"] = desk["dupScreens"] == 0
    return c


def compare(now: dict[str, bool], before: dict[str, bool] | None) -> tuple[list[str], list[str]]:
    """(regressions, improvements) against the baseline: a check that passed and fails now, and the other way."""
    if not before:
        return [], []
    worse = [k for k, ok in before.items() if ok and now.get(k) is False]
    better = [k for k, ok in now.items() if ok and before.get(k) is False]
    return worse, better


def page_dir(out_root: Path, name: str, page) -> Path:
    """The concept's first page in <concept>/, each further page in <concept>--<page>/."""
    return out_root / (name if page.first else f"{name}--{page.slug}")


def baseline_of(concept: dict, slug: str, first: bool) -> dict[str, bool] | None:
    """The page's baseline checks (concept["baseline"][slug])."""
    base = concept.get("baseline") or {}
    return base.get(slug)


def facts(m: dict[int, dict]) -> dict:
    """The measured numbers kept with each result (for reading the report, not for pass / fail)."""
    if not m:
        return {}
    d, ph = m[1440], m[375]
    return {"sections": d["sections"], "height_1440": d["height"], "height_375": ph["height"],
            "type_sizes": d["typeSizes"], "weights": d["weights"], "radii": d["radii"], "longest_line": d["longestLine"], "longest_text": d["longestText"],
            "small_taps_320": m[320]["smallTaps"], "small_where_320": m[320].get("smallWhere", []), "repeated_photos": d["dupWhere"], "wrong_photos": wrong_photos(d.get("cardPhotos", [])), "repeated_screens": d["dupScreenText"], "sample_notes": d["sampleNotes"],
            "narrow": {w: m[w]["narrow"] for w in WIDTHS if m[w]["narrow"]}}


async def run(args) -> int:
    concepts = load()
    if args.only:
        wanted = set(args.only.split(","))
        concepts = [c for c in concepts if c["name"] in wanted]
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    rows, failed = [], False
    for concept in concepts:
        root = out_root / concept["name"]
        root.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        pages, runtime, measured, error = [], None, {}, None
        try:
            pages, runtime = await build(concept, root, live=args.live)
            for page in pages:
                if not page.error:
                    out = page_dir(out_root, concept["name"], page)
                    out.mkdir(parents=True, exist_ok=True)
                    measured[page.slug] = await measure(page.url, concept.get("expect", {}), out)
        except Exception as e:  # noqa: BLE001 — one broken concept must not stop the run
            error = f"{type(e).__name__}: {e}"
        finally:
            if runtime:
                await runtime.close_all()
            for junk in ("node_modules", ".next"):  # ~400MB per build: keep the sources only
                shutil.rmtree(root / "ws" / concept["name"] / "app" / junk, ignore_errors=True)
        if not pages:  # the run broke before the first page was recorded
            pages = [Built(slug=concept["answers"].get("selected_page", ""), url=None, first=True, qa_passed=False,
                           escalated_to_user=False, qa_failures=[], design_score=None, error=error)]
        for slug in concept.get("pages", [])[len(pages) - 1:]:  # pages never reached after a failure
            pages.append(Built(slug=slug, url=None, first=False, qa_passed=False, escalated_to_user=False,
                               qa_failures=[], design_score=None, error="not built: an earlier page stopped the site"))
        elapsed = time.monotonic() - t0
        for page in pages:
            perr = page.error or (error if page.slug not in measured else None)
            m = measured.get(page.slug, {})
            now = checks(page, perr, m, concept.get("expect", {}), page.first)
            before = None if args.live else baseline_of(concept, page.slug, page.first)
            worse, better = compare(now, before)
            score = round(100 * sum(now.values()) / len(now))
            status = "ERROR" if perr else ("WORSE" if worse else "PASS")
            failed |= status != "PASS"
            result = {"concept": concept["name"], "page": page.slug, "first": page.first, "checks": now, "score": score,
                      "facts": facts(m), "error": perr, "qa_failures": page.qa_failures, "design_score": page.design_score}
            out = page_dir(out_root, concept["name"], page)
            out.mkdir(parents=True, exist_ok=True)
            (out / "checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            missed = [k for k, ok in now.items() if not ok]
            critic = f" · critic {page.design_score:.1f}/10" if page.design_score is not None else ""
            name = f"{concept['name']}/{page.slug}"
            print(f"{status:5} {name:<30} {score:>3}% ({sum(now.values())}/{len(now)}){critic}"
                  + (f" · {elapsed:.0f}s" if page is pages[-1] else ""), flush=True)
            if perr:
                print(f"      {perr}")
            if worse:
                print(f"      worse than baseline: {', '.join(worse)}")
            if better:
                print(f"      better than baseline: {', '.join(better)}")
            if missed and not perr:
                print(f"      failing: {', '.join(missed)}")
            rows.append((status, concept, page, now, score, worse, better, result))
            if args.update and not perr:
                concept.setdefault("baseline", {})[page.slug] = now
    write_report(out_root / "report.md", rows)
    write_html(out_root)
    if args.update:
        everything = {c["name"]: c for c in load()}
        everything.update({c["name"]: c for c in concepts})
        SUITE.write_text(json.dumps(list(everything.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"baseline updated in {SUITE}")
    print(f"report: {out_root / 'report.md'}")
    return 1 if failed and not args.update else 0


LABELS = {
    "built": "Dựng xong tới B12", "has-content": "Có nội dung giữa header và footer", "qa-passed": "Master QA đạt", "brand-in-header": "Tên thương hiệu trên header",
    "cta-present": "Có nút chính đúng chữ người dùng", "cta-above-fold-1440": "Nút chính thấy ngay (1440)",
    "cta-above-fold-375": "Nút chính thấy ngay (375)", "taps-320": "Vùng bấm ≥44px ở 320", "body-16-375": "Chữ đoạn ≥16px ở 375",
    "one-h1": "Đúng một h1", "heading-order": "Không nhảy cấp tiêu đề", "line-length": f"Dòng ≤{MAX_LINE} ký tự",
    "type-sizes": f"≤{MAX_SIZES} cỡ chữ", "radius-steps": f"≤{MAX_RADII} mức bo góc", "images-load": "Ảnh tải được",
    "images-alt": "Ảnh có alt", "no-repeated-photo": "Không lặp ảnh", "photo-matches-card": "Ảnh đúng với tên thẻ", "no-repeated-screen": "Không lặp màn hình sản phẩm",
}


def label(key: str) -> str:
    if key.startswith("no-overflow-"):
        return f"Không tràn ngang ({key.rsplit('-', 1)[1]})"
    if key.startswith("fills-window-"):
        return f"Lấp đầy cửa sổ ({key.rsplit('-', 1)[1]})"
    if key.startswith("has-"):
        return f"Có section {key[4:]}"
    return LABELS.get(key, key)


def write_report(path: Path, rows) -> None:
    lines = ["# Creative suite", "", "| Concept / trang | Kết quả | Điểm | Check trượt | So với baseline |", "| :--- | :--- | ---: | :--- | :--- |"]
    for status, concept, page, now, score, worse, better, result in rows:
        missed = ", ".join(label(k) for k, ok in now.items() if not ok) or "—"
        delta = "; ".join(x for x in (f"tệ hơn: {', '.join(map(label, worse))}" if worse else "",
                                      f"tốt hơn: {', '.join(map(label, better))}" if better else "") if x) or "—"
        lines.append(f"| {concept['name']}/{page.slug} · {concept.get('concept', '')} | {status} | {score}% | "
                     f"{result['error'] or missed} | {delta} |")
    scores = [r[4] for r in rows]
    if scores:
        lines += ["", f"Trung bình: **{sum(scores) / len(scores):.0f}%** check đạt trên {len(scores)} trang."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_html(out_root: Path) -> Path:
    """report.html: every concept's checks.json with its desktop and phone shots, to look at in a browser."""
    from html import escape
    names = {c["name"]: c for c in load()}
    cards = []
    for d in sorted(x for x in out_root.iterdir() if (x / "checks.json").exists()):
        r = json.loads((d / "checks.json").read_text(encoding="utf-8"))
        c = names.get(r.get("concept", d.name), {})
        slug = r.get("page") or c.get("answers", {}).get("selected_page", "")
        now, before = r["checks"], baseline_of(c, slug, r.get("first", True))
        worse, better = compare(now, before)
        status = "ERROR" if r["error"] else ("WORSE" if worse else "PASS")
        rows = "".join(
            f"<li class='{'ok' if ok else 'no'}{' worse' if k in worse else ''}'>{'✓' if ok else '✗'} {escape(label(k))}"
            + (" — tệ hơn baseline" if k in worse else "") + "</li>" for k, ok in sorted(now.items(), key=lambda kv: kv[1]))
        f = r.get("facts") or {}
        info = (f"<p class='facts'>{len(f.get('sections', []))} section · cao {f.get('height_1440', '?')}px (1440) / "
                f"{f.get('height_375', '?')}px (375) · cỡ chữ {f.get('type_sizes')} · bo góc {f.get('radii')} · "
                f"dòng dài nhất {f.get('longest_line')} ký tự</p>" if f else "")
        if r.get("design_score") is not None:
            info += f"<p class='facts'>Critic (vision model, chỉ để tham khảo): <b>{r['design_score']:.1f}/10</b></p>"
        if f.get("longest_text"):
            info += f"<p class='facts'>Dòng dài nhất: “{escape(f['longest_text'])}…”</p>"
        shots = "".join(f"<figure><figcaption>{cap}</figcaption><a href='{d.name}/{n}' target='_blank'>"
                        f"<img loading='lazy' src='{d.name}/{n}' alt='{escape(d.name)} {cap}'></a></figure>"
                        for n, cap in (("desktop.jpg", "1440"), ("phone.jpg", "375")) if (d / n).exists())
        cards.append(f"<article id='{d.name}'><header><h2>{escape(r.get('concept', d.name))} <small>/ {escape(slug)}</small></h2><span class='tag {status.lower()}'>{status}</span>"
                     f"<span class='score'>{r['score']}%</span></header><p class='concept'>{escape(c.get('concept', ''))} — "
                     f"“{escape(c.get('prompt', ''))}”</p>{info}"
                     + (f"<p class='err'>{escape(r['error'])}</p>" if r["error"] else "")
                     + f"<div class='body'><ul>{rows}</ul><div class='shots'>{shots}</div></div></article>")
    scores = [json.loads((d / "checks.json").read_text(encoding="utf-8"))["score"]
              for d in out_root.iterdir() if (d / "checks.json").exists()]
    avg = f"{sum(scores) / len(scores):.0f}%" if scores else "—"
    html = ("<!doctype html><html lang='vi'><meta charset='utf-8'><title>Creative suite</title><style>"
            "body{margin:0;padding:32px;font:15px/1.5 system-ui;background:#f6f6f4;color:#1b1b1b}"
            "h1{margin:0 0 4px}article{background:#fff;border:1px solid #ddd;border-radius:12px;padding:24px;margin:24px 0}"
            "article header{display:flex;gap:12px;align-items:center}h2{margin:0;font-size:20px}"
            ".tag{padding:2px 10px;border-radius:99px;font-size:13px;font-weight:600}.pass{background:#dff3e4;color:#145c2c}"
            ".worse,.error{background:#fde2e1;color:#8a1c17}.score{margin-left:auto;font-size:22px;font-weight:700}"
            ".concept,.facts{margin:4px 0;color:#555}.err{color:#8a1c17}.body{display:grid;grid-template-columns:280px 1fr;gap:24px;margin-top:16px}"
            "ul{list-style:none;margin:0;padding:0;font-size:14px}li.no{color:#8a1c17;font-weight:600}li.ok{color:#2b6b3d}"
            "li.worse{background:#fde2e1}.shots{display:flex;gap:16px;align-items:flex-start}"
            "figure{margin:0}figcaption{font-size:13px;color:#555}"
            ".shots img{display:block;border:1px solid #ddd;max-height:900px;object-fit:cover;object-position:top}"
            "figure:first-child img{width:420px}figure:last-child img{width:150px}</style>"
            f"<h1>Creative suite</h1><p>Trung bình {avg} check đạt trên {len(scores)} trang. Bấm ảnh để xem cả trang.</p>"
            + "".join(cards) + "</html>")
    path = out_root / "report.html"
    path.write_text(html, encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Creative regression suite")
    ap.add_argument("--only", help="comma-separated concept names")
    ap.add_argument("--update", action="store_true", help="accept the current results as the new baseline")
    ap.add_argument("--live", action="store_true", help="use the models in backend/.env (results not compared)")
    ap.add_argument("--out", default=str(ROOT / "workspaces" / "_creative_suite"))
    ap.add_argument("--report", action="store_true", help="only rewrite report.html from the last run's results")
    args = ap.parse_args()
    if args.report:
        print(write_html(Path(args.out)))
        return
    os.environ["CHROMASWARM_HEADED"] = "0"
    if args.live:  # the models and keys the app itself uses (OpenRouter, backend/.env)
        from dotenv import load_dotenv
        load_dotenv(ROOT / "backend" / ".env")
    else:  # comparable runs: rule-based, no LLM copy, no vision critic
        for key in ("CHROMASWARM_LLM_MODEL", "CHROMASWARM_LLM_MODEL_CODE", "CHROMASWARM_LLM_MODEL_VISION"):
            os.environ[key] = ""
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
