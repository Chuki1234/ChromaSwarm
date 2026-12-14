"""Model benchmark (chromaswarm.bench): parsing answers, the code rules, cost, the report and the measuring."""

import asyncio

import pytest

from chromaswarm.bench import codegen, report
from chromaswarm.bench.__main__ import FakeChat
from chromaswarm.bench.refs import Ref, SectionBrief

PAGE = 'import "./bench.css";\nexport default function Page() { return <main data-swarm-section="hero" />; }\n'


def ref(tmp_path=None, tiles=()):
    design = {"sections": [{"id": "hero", "name": "Hero", "structure": "hero-text",
                            "box": {"top": None, "height": 400, "width": 1440}, "padding": {}, "components": [], "effects": []},
                           {"id": "footer", "name": "Footer", "structure": "footer-columns",
                            "box": {"top": 400, "height": 200, "width": 1440}, "padding": {}, "components": [], "effects": []}]}
    return Ref(name="demo", url="https://example.com", design=design, design_md="# DESIGN.md\n(mẫu)",
               sections=[SectionBrief(id="hero", name="Hero", structure="hero-text", top=0, height=400),
                         SectionBrief(id="footer", name="Footer", structure="footer-columns", top=400, height=200)],
               snapshot={}, cells=[], page_height=600, tiles=list(tiles))


def test_answer_files_by_info_string_previous_line_or_language():
    text = (f"Here you go.\n```tsx app/page.tsx\n{PAGE}```\nand\n```css app/bench.css\nmain{{color:red}}\n```")
    files = codegen.parse(text)
    assert files["app/page.tsx"].startswith('import "./bench.css"') and "color:red" in files["app/bench.css"]
    text = f"**app/page.tsx**\n```tsx\n{PAGE}```\n`app/bench.css`:\n```css\nmain{{}}\n```"
    assert set(codegen.parse(text)) == {"app/page.tsx", "app/bench.css"}
    files = codegen.parse(f"```tsx\n{PAGE}```")  # no stylesheet: an empty one, the page still runs
    assert files["app/bench.css"].startswith("/*")
    with pytest.raises(codegen.ParseError):
        codegen.parse("```css app/bench.css\nmain{}\n```")


def test_generated_code_may_only_use_react_next_and_its_css():
    ok = {"app/page.tsx": '"use client";\nimport { useState } from "react";\nimport Link from "next/link";\n'
                          'import { Inter } from "next/font/google";\nimport "./bench.css";\n', "app/bench.css":
          "@import url('https://fonts.googleapis.com/css2?family=Inter');\n"}
    assert codegen.check_code(ok) is None
    assert "framer-motion" in codegen.check_code({**ok, "app/page.tsx": 'import { motion } from "framer-motion";\n'})
    assert "fetch" in codegen.check_code({**ok, "app/page.tsx": ok["app/page.tsx"] + "fetch('https://x.dev');\n"})
    assert "process." in codegen.check_code({**ok, "app/page.tsx": ok["app/page.tsx"] + "const k = process.env.KEY;\n"})
    assert "url()" in codegen.check_code({**ok, "app/bench.css": "main{background:url(https://cdn.example.com/a.png)}"})


def test_brief_lists_every_section_id_in_order_and_the_design():
    text = codegen.brief(ref())
    assert text.index("id `hero`") < text.index("id `footer`") and "# DESIGN.md" in text
    assert "data-swarm-section" in codegen.SYSTEM and "Do not" in codegen.SYSTEM  # no copied words or pictures


def test_reference_boxes_never_hold_none():
    assert ref().boxes["hero"]["top"] == 0 and ref().boxes["footer"]["top"] == 400


def test_cost_prefers_openrouters_figure_then_catalogue_prices():
    assert codegen.cost({"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0123}, {}) == 0.0123
    assert codegen.cost({"prompt_tokens": 1_000_000, "completion_tokens": 500_000}, {"prompt": "0.000002", "completion": "0.00001"}) \
        == pytest.approx(2 + 5)


def test_fake_model_answers_one_block_per_section(tmp_path):
    folder = tmp_path / "refs" / "demo"
    folder.mkdir(parents=True)
    (folder / "tile-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    gen = codegen.generate(FakeChat(), ref(tiles=["tile-01.jpg"]), 1000, root=tmp_path)
    assert gen.error is None
    page = gen.files["app/page.tsx"]
    assert 'data-swarm-section="hero"' in page and "height: 400" in page and 'data-swarm-section="footer"' in page


def test_report_counts_a_page_that_never_ran_as_zero():
    rows = [{"site": "a", "model": "m", "model_id": "x/m", "run": 1, "compiled": True, "conformance": 80.0, "fidelity": 90.0,
             "pixel": 70.0, "cost": 0.5, "seconds": 30, "tokens_in": 1000, "tokens_out": 500, "qa_passed": True,
             "sections_present": 2, "sections_total": 2, "sections_in_order": True},
            {"site": "a", "model": "m", "model_id": "x/m", "run": 2, "compiled": False, "cost": 0.5, "seconds": 40,
             "error": "no app/page.tsx code block in the answer"}]
    s = report.summarize(rows)["m"]
    assert s["conformance"] == 40.0 and s["ran"] == 0.5 and s["qa_passed"] == 0.5 and s["sections_complete"] == 0.5
    assert s["conformance_sd"] == pytest.approx(56.57, abs=0.01) and s["conformance_per_dollar"] == 80.0
    # Composite fixed before results: 50% DESIGN.md + 30% screenshot + 10% runs + 10% QA; a dead page scores 0.
    assert report.total(rows[0]) == 0.5 * 80 + 0.3 * 70 + 10 + 10 == 81.0 and report.total(rows[1]) == 0.0
    assert s["total"] == 40.5 and s["total_per_dollar"] == 81.0
    md = report.render(rows, {"run": "t", "sites": ["a"], "runs": 2, "spent": 1.0, "temperature": 0.2, "max_output": 32000})
    assert "| Khớp DESIGN.md, vòng tốt nhất | 40.0% ± 56.6 |" in md and "| Điểm tổng cũ (50/30/10/10) | 40.5 ±" in md
    assert "**ĐẠT (100%)** | **0/2**" in md and "no app/page.tsx" in md
    # Ranking by the OUTPUT asked for: a SUCCESS beats a higher average that never reaches 100%.
    win = {**rows[0], "model": "w", "conformance": 60.0, "verdict": "success"}
    s = report.summarize(rows + [win])
    assert report.ranking(s) == ["w", "m"] and s["w"]["success"] == 1 and s["m"]["success"] == 0


def test_a_page_measured_against_itself_scores_full_likeness(tmp_path):
    """Real Chromium: the reference read by refs.capture and the same page measured by harness.measure."""
    from playwright.async_api import async_playwright

    from chromaswarm.bench import harness, refs

    html = tmp_path / "page.html"
    html.write_text("<html><head><style>section{box-sizing:border-box}</style></head><body style='margin:0;font:16px sans-serif'>"
                    "<section data-swarm-section='hero' style='height:400px;background:#111;color:#fff;padding:64px'>"
                    "<h1 style='font-size:48px;margin:0'>Một tiêu đề mẫu</h1><p>Đoạn chữ mẫu cho phần đầu trang.</p>"
                    "<a href='#f' style='display:inline-block;padding:12px 24px;background:#22c55e;color:#000'>Bắt đầu</a></section>"
                    "<section data-swarm-section='footer' style='height:200px;background:#f5f5f5;padding:32px'>"
                    "<p>Chân trang mẫu</p></section></body></html>", encoding="utf-8")
    url = html.as_uri()

    async def go():
        snap, cells, height, tiles = await refs.capture(url, tmp_path)
        r = ref().model_copy(update={"snapshot": snap, "cells": cells, "page_height": height, "tiles": tiles})
        r.design["sections"][0]["box"] = {"top": 0, "height": 400, "width": 1440}
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            await page.goto(url)
            scores = await harness.measure(page, r, tmp_path)
            await browser.close()
        return scores, tiles

    scores, tiles = asyncio.run(go())
    assert tiles == ["tile-01.jpg"] and (tmp_path / "original.png").exists() and (tmp_path / "clone.png").exists()
    assert scores["sections_present"] == 2 and scores["sections_in_order"]
    assert scores["fidelity"] >= 95 and scores["pixel"] >= 95
    assert scores["conformance_items"][0] == scores["conformance_items"][1]  # every DESIGN.md item matches


def test_ssim_is_one_for_the_same_page_and_charges_for_missing_length(tmp_path):
    from PIL import Image, ImageDraw

    from chromaswarm.bench import independent

    page = Image.new("RGB", (400, 600), "white")
    draw = ImageDraw.Draw(page)
    for top in range(20, 580, 40):
        draw.rectangle([40, top, 360, top + 16], fill="black")
    page.save(tmp_path / "ref.png")
    page.crop((0, 0, 400, 300)).save(tmp_path / "half.png")
    assert independent.ssim(tmp_path / "ref.png", tmp_path / "ref.png")["ssim"] == 1.0
    half = independent.ssim(tmp_path / "ref.png", tmp_path / "half.png")
    assert half["overlap"] == 1.0 and half["ssim"] == 0.5 and half["height_ratio"] == 0.5 and half["content"] == 0.5
    blank = independent.ssim(tmp_path / "ref.png", Image.new("L", (400, 600), 255))
    assert independent.blank_floor(tmp_path / "ref.png") == blank["ssim"] > 0.3  # flat ground alone earns plain SSIM
    assert blank["content"] < 0.1  # ...but nothing where the page has something


def test_lighthouse_report_becomes_scores_out_of_100():
    from chromaswarm.bench.independent import lighthouse_scores

    report_json = {"categories": {"performance": {"score": 0.87}, "accessibility": {"score": 1},
                                  "best-practices": {"score": None}}}
    assert lighthouse_scores(report_json) == {"lh_performance": 87.0, "lh_accessibility": 100.0}


def test_report_shows_independent_measures_and_counts_no_page_as_ssim_zero():
    base = {"site": "a", "model_id": "x/m", "cost": 0.0, "seconds": 1, "tokens_in": 0, "tokens_out": 0}
    rows = [{**base, "model": "m", "run": 1, "compiled": True, "ssim_mean": 0.8, "axe_nodes": 4},
            {**base, "model": "m", "run": 2, "compiled": False, "error": "no page"}]
    text = "\n".join(report.independent_table(rows, ["m"]))
    assert "0.400 ± 0.566 (2)" in text  # SSIM: the page that never ran counts as 0
    assert "4.0 ± 0.0 (1)" in text      # axe: no page, no violations to count — left out
    assert report.independent_table([{**base, "model": "m", "run": 1, "compiled": True}], ["m"]) == []


def test_test_set_holds_no_page_used_in_development():
    from chromaswarm.bench import testset
    from chromaswarm.state_machine.pipeline_state import Domain

    sites = testset.load()
    assert len(sites) >= 50
    assert len({s["name"] for s in sites}) == len(sites) == len({testset.host(s["url"]) for s in sites})
    assert not {testset.host(s["url"]) for s in sites} & testset.development_hosts()
    assert all(s["domain"] in set(Domain) and s["difficulty"] in ("simple", "medium", "complex") for s in sites)


def test_test_set_check_drops_bot_walls_and_grades_difficulty():
    from chromaswarm.bench import testset

    facts = {"title": "Acme", "text": 900, "height": 3000, "elements": 200, "canvas": 0}
    assert testset.problem(200, facts) is None and testset.difficulty(facts) == "simple"
    assert testset.problem(403, facts) == "HTTP 403"
    assert "bot wall" in testset.problem(200, {**facts, "title": "Just a moment..."})
    assert testset.difficulty({**facts, "canvas": 1}) == "complex"
    assert testset.difficulty({**facts, "elements": 900}) == "medium"
