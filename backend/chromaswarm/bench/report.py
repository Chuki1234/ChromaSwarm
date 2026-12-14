"""Benchmark results, ranked by the OUTPUT asked for: a 100% clone of the reference's interface.

Per model: how many runs SUCCEED (every DESIGN.md item incl. effects + Master QA), how many are at least CLOSE
(QA + ≥90%), the DESIGN.md match of the best round, rounds and cost to get there; then how the rounds move the
match, per-site detail, and — for reference only — the earlier composite score, screenshot likeness, fidelity.
"""

from __future__ import annotations

import statistics
from collections import defaultdict

LABEL = {"success": "ĐẠT", "close": "GẦN ĐẠT", "failed": "CHƯA ĐẠT"}

# Earlier composite (fixed 2026-11-30 before any result), kept as a reference column only since the OUTPUT
# requirement became "100% of the interface" (docs/08_MODEL_BENCHMARK.md).
WEIGHTS = {"conformance": 0.5, "pixel": 0.3, "ran": 0.1, "qa": 0.1}


def total(row: dict) -> float:
    """One run on 0-100: 50% DESIGN.md items matched, 30% screenshot likeness, 10% the page runs, 10% Master QA."""
    return round(WEIGHTS["conformance"] * float(row.get("conformance") or 0.0)
                 + WEIGHTS["pixel"] * float(row.get("pixel") or 0.0)
                 + WEIGHTS["ran"] * (100.0 if row.get("compiled") else 0.0)
                 + WEIGHTS["qa"] * (100.0 if row.get("qa_passed") else 0.0), 1)


def _mean_sd(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    return statistics.fmean(values), (statistics.stdev(values) if len(values) > 1 else 0.0)


def _verdict(r: dict) -> str:
    return r.get("verdict") if r.get("compiled") and r.get("verdict") in LABEL else "failed"


def summarize(rows: list[dict]) -> dict[str, dict]:
    """Per model. A page that never ran scores 0 and fails (it delivered nothing)."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["model"]].append({**r, "total": total(r)})
    out = {}
    for model, rs in by.items():
        n = len(rs)
        verdicts = [_verdict(r) for r in rs]
        wins = [r for r, v in zip(rs, verdicts) if v == "success"]
        s: dict = {"model_id": rs[0].get("model_id"), "runs": n,
                   "success": len(wins), "close": sum(v in ("success", "close") for v in verdicts),
                   "success_rate": len(wins) / n, "close_rate": sum(v in ("success", "close") for v in verdicts) / n,
                   "ran": sum(r.get("compiled", False) for r in rs) / n,
                   "repaired": sum(r.get("repaired", False) for r in rs),
                   "qa_passed": sum(bool(r.get("qa_passed")) for r in rs) / n,
                   "sections_complete": sum(r.get("sections_present", 0) == r.get("sections_total", -1)
                                            and r.get("sections_in_order", False) for r in rs) / n,
                   "rounds_to_success": statistics.fmean(r.get("best_round", 0) for r in wins) if wins else None,
                   "cost": statistics.fmean(r.get("cost", 0.0) for r in rs),
                   "cost_total": sum(r.get("cost", 0.0) for r in rs),
                   "seconds": statistics.fmean(r.get("seconds", 0.0) for r in rs),
                   "tokens_in": statistics.fmean(r.get("tokens_in", 0) for r in rs),
                   "tokens_out": statistics.fmean(r.get("tokens_out", 0) for r in rs)}
        s["cost_per_success"] = s["cost_total"] / len(wins) if wins and s["cost_total"] > 0 else None
        for key in ("total", "conformance", "pixel", "fidelity"):
            s[key], s[f"{key}_sd"] = _mean_sd([float(r.get(key) or 0.0) for r in rs])
        s["conformance_per_dollar"] = s["conformance"] / s["cost"] if s["cost"] > 0 else None
        s["total_per_dollar"] = s["total"] / s["cost"] if s["cost"] > 0 else None
        out[model] = s
    return out


def ranking(summary: dict[str, dict]) -> list[str]:
    """Best first: most SUCCESS, then most SUCCESS + CLOSE, then the highest DESIGN.md match."""
    return sorted(summary, key=lambda m: (summary[m]["success_rate"], summary[m]["close_rate"], summary[m]["conformance"]),
                  reverse=True)


# (row key, label, digits, True when higher is better)
INDEPENDENT = [("ssim_content_mean", "SSIM vùng có nội dung (TB 3 khổ)", 3, True), ("ssim_mean", "SSIM so với ảnh gốc (TB 3 khổ)", 3, True), ("ssim_1440", "SSIM 1440px", 3, True),
               ("ssim_768", "SSIM 768px", 3, True), ("ssim_375", "SSIM 375px", 3, True),
               ("ssim_blank_mean", "SSIM của trang trắng (mức sàn)", 3, None), ("axe_nodes", "axe-core: phần tử vi phạm", 1, False),
               ("axe_serious", "axe-core: trong đó nghiêm trọng", 1, False), ("lh_performance", "Lighthouse hiệu năng", 1, True),
               ("lh_accessibility", "Lighthouse trợ năng", 1, True), ("lh_best_practices", "Lighthouse best practices", 1, True)]


def independent_table(rows: list[dict], models: list[str]) -> list[str]:
    """Mean ± sd (n) of the measures that owe nothing to Chroma, over the runs that could be measured. A page
    that never ran has SSIM 0 (it shows nothing); axe / Lighthouse of no page are left out, not counted as 0."""
    by = {m: [r for r in rows if r["model"] == m] for m in models}

    def values(model: str, key: str) -> list[float]:
        out = []
        for r in by[model]:
            if r.get(key) is not None:
                out.append(float(r[key]))
            elif not r.get("compiled") and key.startswith("ssim") and key != "ssim_blank_mean":
                out.append(0.0)
        return out

    if not any(r.get("ssim_mean") is not None or r.get("axe_nodes") is not None for r in rows):
        return []
    lines = ["", "## Thước đo độc lập (không dùng bộ đọc, DESIGN.md hay luật QA của Chroma)", "",
             "Đo một lần trên trang cuối của mỗi lượt, bản build production; không gửi lại cho model. "
             "Trung bình ± độ lệch chuẩn (số lượt đo được).", "",
             "| Chỉ số | " + " | ".join(f"`{m}`" for m in models) + " |", "|---|" + "---:|" * len(models)]
    for key, label, digits, higher in INDEPENDENT:
        cells = []
        for m in models:
            v = values(m, key)
            if not v:
                cells.append("—")
                continue
            mean, sd = _mean_sd(v)
            cells.append(f"{mean:.{digits}f} ± {sd:.{digits}f} ({len(v)})")
        arrow = {True: " ↑", False: " ↓", None: ""}[higher]
        lines.append(f"| {label}{arrow} | " + " | ".join(cells) + " |")
    return lines


def by_round(rows: list[dict], rounds: int) -> dict[str, list[float]]:
    """Per model: mean DESIGN.md match after round 0..N — the best so far of each run (a run that stopped early,
    at SUCCESS or on a broken fix, keeps its best)."""
    out: dict[str, list[list[float]]] = defaultdict(lambda: [[] for _ in range(rounds + 1)])
    for r in rows:
        if not r.get("rounds"):
            continue
        best = 0.0
        for k in range(rounds + 1):
            here = next((x for x in r["rounds"] if x.get("round") == k), None)
            if here:
                best = max(best, float(here.get("conformance") or 0.0))
            out[r["model"]][k].append(best)
    return {m: [statistics.fmean(v) if v else 0.0 for v in ks] for m, ks in out.items()}


def per_site(rows: list[dict]) -> dict[str, dict[str, dict]]:
    table: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        table[r["site"]][r["model"]].append(r)
    return {site: {m: {"conformance": statistics.fmean(float(x.get("conformance") or 0.0) for x in rs),
                       "verdicts": [_verdict(x) for x in rs]}
                   for m, rs in models.items()} for site, models in table.items()}


def render(rows: list[dict], meta: dict) -> str:
    summary = summarize(rows)
    models = ranking(summary)
    rounds = int(meta.get("rounds") or 0)
    pct = lambda x: f"{x * 100:.0f}%"  # noqa: E731
    lines = ["# So sánh model: clone trang đề bài tới 100% giao diện", "",
             "**Yêu cầu OUTPUT:** bản clone phải giống 100% giao diện của trang đề bài. **ĐẠT** = khớp mọi mục DESIGN.md "
             "của trang đề bài (section, chiều cao, đệm, từng component: vị trí, kích thước, kiểu chữ, màu, nền, bo góc; "
             "hiệu ứng được đo thật trên trang) **và** qua Master QA (bản Clone). **GẦN ĐẠT** = qua QA và khớp ≥90%. "
             "Chữ và ảnh của trang người khác không tính (không được chép).", "",
             f"- Đợt chạy: `{meta.get('run')}` · trang: {', '.join(meta.get('sites', []))} · {meta.get('runs')} lượt / trang / model · "
             f"tối đa {rounds} vòng sửa (dừng sớm khi ĐẠT) · chi phí thật: **${meta.get('spent', 0):.2f}**"
             + (" · **dừng sớm vì chạm trần chi phí**" if meta.get("stopped") else ""),
             "- Vòng 0: ảnh chụp + DESIGN.md → model viết trang (một lần sửa nếu không chạy). Vòng 1+: model nhận các mục "
             "còn lệch và lỗi QA, sửa code, trang được chấm lại. Mỗi lượt tính theo vòng tốt nhất.",
             f"- Cùng đề và thiết lập cho mọi model (temperature {meta.get('temperature')}, reasoning tắt nếu được, "
             f"tối đa {meta.get('max_output')} token ra). Chấm bằng code của dự án, không model nào chấm."
             + (" `chroma-clone` = pipeline Clone hiện tại (luật, không model) dựng từ cùng bản đọc." if meta.get("baseline") else ""),
             f"- Tập trang: **{'test (chưa dùng để phát triển)' if meta.get('set') == 'test' else 'phát triển — không dùng làm kết quả báo cáo'}** · "
             f"commit `{meta.get('commit') or '—'}`" + (" · **có thay đổi chưa commit**" if meta.get("dirty") else ""),
             "", "## Xếp hạng", ""]
    lines += [f"{i}. `{m}` — ĐẠT {summary[m]['success']}/{summary[m]['runs']}, ĐẠT + GẦN ĐẠT {summary[m]['close']}/{summary[m]['runs']}, "
              f"khớp {summary[m]['conformance']:.1f}%" for i, m in enumerate(models, 1)]
    lines += ["", "## Tổng hợp", "", "| Chỉ số | " + " | ".join(f"`{m}`" for m in models) + " |", "|---|" + "---:|" * len(models)]
    row = lambda label, fn: lines.append(f"| {label} | " + " | ".join(fn(summary[m]) for m in models) + " |")  # noqa: E731
    row("**ĐẠT (100%)**", lambda s: f"**{s['success']}/{s['runs']}** ({pct(s['success_rate'])})")
    row("ĐẠT + GẦN ĐẠT (≥90%)", lambda s: f"{s['close']}/{s['runs']} ({pct(s['close_rate'])})")
    row("Khớp DESIGN.md, vòng tốt nhất", lambda s: f"{s['conformance']:.1f}% ± {s['conformance_sd']:.1f}")
    row("Qua Master QA", lambda s: pct(s["qa_passed"]))
    row("Trang chạy được", lambda s: pct(s["ran"]))
    row("Vòng sửa tới khi ĐẠT (TB)", lambda s: f"{s['rounds_to_success']:.1f}" if s["rounds_to_success"] is not None else "—")
    row("Chi phí / lượt", lambda s: f"${s['cost']:.3f}")
    row("Chi phí / lượt ĐẠT", lambda s: f"${s['cost_per_success']:.2f}" if s["cost_per_success"] else "—")
    row("Thời gian / lượt", lambda s: f"{s['seconds']:.0f}s")
    row("Token vào / ra (TB)", lambda s: f"{s['tokens_in'] / 1000:.0f}k / {s['tokens_out'] / 1000:.1f}k")
    lines += independent_table(rows, models)
    progress = by_round(rows, rounds)
    if rounds and progress:
        lines += ["", "## Khớp DESIGN.md theo vòng (tốt nhất tới vòng đó, trung bình các lượt)", "",
                  "| Model | " + " | ".join(f"Vòng {k}" for k in range(rounds + 1)) + " |", "|---|" + "---:|" * (rounds + 1)]
        lines += [f"| `{m}` | " + " | ".join(f"{v:.1f}%" for v in progress[m]) + " |" for m in models if m in progress]
    lines += ["", "## Theo từng trang", "", "| Trang | Model | Kết quả các lượt | Khớp DESIGN.md (TB) |", "|---|---|---|---:|"]
    for site, ms in per_site(rows).items():
        for m in models:
            if m in ms:
                lines.append(f"| {site} | `{m}` | {', '.join(LABEL[v] for v in ms[m]['verdicts'])} | {ms[m]['conformance']:.1f}% |")
    lines += ["", "## Tham khảo (không dùng để xếp hạng)", "", "| Chỉ số | " + " | ".join(f"`{m}`" for m in models) + " |",
              "|---|" + "---:|" * len(models)]
    row("Điểm tổng cũ (50/30/10/10)", lambda s: f"{s['total']:.1f} ± {s['total_sd']:.1f}")
    row("Giống ảnh chụp", lambda s: f"{s['pixel']:.1f}%")
    row("Độ giống toàn trang (fidelity)", lambda s: f"{s['fidelity']:.1f}")
    fails = [r for r in rows if not r.get("compiled")]
    if fails:
        lines += ["", "## Lượt không chạy được", ""]
        lines += [f"- {r['site']} · `{r['model']}` #{r['run']}: {(r.get('error') or '—').splitlines()[0][:200]}" for r in fails]
    if meta.get("unread"):
        lines += ["", "## Trang không đọc được (không tính cho hệ nào)", ""]
        lines += [f"- {u['site']}: {u['why']}" for u in meta["unread"]]
    missed = [(r, e) for r in rows for e in r.get("independent_errors", [])]
    if missed:
        lines += ["", "## Không đo được", ""]
        lines += [f"- {r['site']} · `{r['model']}` #{r['run']}: {e.splitlines()[0][:200]}" for r, e in missed]
    lines += ["", "## Giới hạn", "",
              "- SSIM so từng điểm ảnh: chữ và ảnh bị thay (không được chép) kéo điểm mọi hệ xuống; đọc cùng mức sàn trang trắng.",
              "- Đề có DESIGN.md với số đo cụ thể: bài đo xem model biến đề thiết kế thành code đúng tới đâu.",
              "- Bộ chấm là code của chính dự án, chưa được kiểm chứng độc lập; ảnh so sánh nằm trong thư mục từng vòng.",
              "- Trang đề bài là trang thật: đề được đọc một lần và cache để mọi model thấy cùng một bản.",
              "- Chữ và ảnh của trang mẫu không được chép (chữ mẫu cùng độ dài, ảnh giữ chỗ), nên không chấm nội dung."]
    return "\n".join(lines) + "\n"
