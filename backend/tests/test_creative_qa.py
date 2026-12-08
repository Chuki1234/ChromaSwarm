"""Creative-only Master QA rules (qa/creative_layout.py): rows that do not line up, figures that wrap, empty bands."""

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from chromaswarm.qa import creative_layout

FIXTURES = Path(__file__).parents[1] / "chromaswarm/qa/fixtures"


async def rules_on(name: str, width: int = 1440) -> set[str]:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={"width": width, "height": 900})
        await page.goto((FIXTURES / name).resolve().as_uri())
        fails = await creative_layout.failures(page)
        await browser.close()
        return {f.rule for f in fails}


def test_each_layout_defect_is_caught():
    assert asyncio.run(rules_on("creative_layout_defects.html")) == {"figures-uneven", "row-misaligned", "empty-band"}


def test_a_level_page_passes_at_every_width():
    for width in (1440, 1024, 375):
        assert asyncio.run(rules_on("creative_layout_clean.html", width)) == set(), width
