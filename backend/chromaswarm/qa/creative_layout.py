"""Creative-only Master QA rules: how parts sit beside each other (creative_layout.js measures, this judges).

Kept out of qa/master.py and qa_probe.js, which Clone shares: a Clone rebuilds its reference's layout as it is,
so it is never failed for the reference's own uneven rows. Master QA calls `failures()` only for Creative builds.

- figures-uneven: a row of figures where a value wraps or the labels start at different heights;
- row-misaligned: equal cells in a row whose first parts or buttons are not level;
- empty-band: more than half a screen of page with no words, picture or control.
"""

from __future__ import annotations

from pathlib import Path

from playwright.async_api import Page

from chromaswarm.qa.master import QaFailure

PROBE_JS = Path(__file__).with_name("creative_layout.js").read_text(encoding="utf-8")


def judge(r: dict) -> list[QaFailure]:
    fails = []
    for u in r.get("uneven", []):
        fails.append(QaFailure(test=4, rule="figures-uneven", selector=u["selector"],
                               detail=f"hàng con số không thẳng: số dòng của từng giá trị {u['lines']}, nhãn lệch nhau {u['spread']}px "
                                      "(giá trị phải nằm trên một dòng, nhãn bắt đầu cùng một độ cao)"))
    for m in r.get("misaligned", []):
        what = ", ".join(x for x in (f"phần đầu lệch {m['start']}px" if m["start"] > 4 else "",
                                     f"nút lệch {m['actions']}px" if m["actions"] > 4 else "") if x)
        fails.append(QaFailure(test=4, rule="row-misaligned", selector=m["selector"],
                               detail=f"các ô cùng hàng không thẳng: {what} (ô ngang hàng phải bắt đầu và đặt nút cùng một độ cao)"))
    for v in r.get("voids", []):
        fails.append(QaFailure(test=4, rule="empty-band", selector="body",
                               detail=f"khoảng trống {v['gap']}px không có chữ, ảnh hay nút (y {v['from']}–{v['to']}); "
                                      "tối đa nửa màn hình giữa hai phần nội dung"))
    return fails


async def failures(page: Page) -> list[QaFailure]:
    return judge(await page.evaluate(PROBE_JS))
