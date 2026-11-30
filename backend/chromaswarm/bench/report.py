"""Benchmark results: per model, mean ± spread of every score, how often the page ran, cost and time."""

from __future__ import annotations

import statistics
from collections import defaultdict

METRICS = (("total", "Điểm tổng", "/100"), ("conformance", "Khớp DESIGN.md", "%"), ("pixel", "Giống ảnh chụp", "%"),
           ("fidelity", "Độ giống toàn trang (tham khảo)", "/100"))

# Composite score, fixed on 2026-11-30 before any model result was seen (docs/08_MODEL_BENCHMARK.md).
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


def summarize(rows: list[dict]) -> dict[str, dict]:
    """Per model. A page that never ran scores 0 on every likeness metric (it delivered nothing)."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["model"]].append({**r, "total": total(r)})
    out = {}
    for model, rs in by.items():
        n = len(rs)
        s: dict = {"model_id": rs[0].get("model_id"), "runs": n,
                   "ran": sum(r.get("compiled", False) for r in rs) / n,
                   "repaired": sum(r.get("repaired", False) for r in rs),
                   "qa_passed": sum(bool(r.get("qa_passed")) for r in rs) / n,
                   "sections_complete": sum(r.get("sections_present", 0) == r.get("sections_total", -1)
                                            and r.get("sections_in_order", False) for r in rs) / n,
                   "cost": statistics.fmean(r.get("cost", 0.0) for r in rs),
                   "cost_total": sum(r.get("cost", 0.0) for r in rs),
                   "seconds": statistics.fmean(r.get("seconds", 0.0) for r in rs),
                   "tokens_in": statistics.fmean(r.get("tokens_in", 0) for r in rs),
                   "tokens_out": statistics.fmean(r.get("tokens_out", 0) for r in rs)}
        for key, _, _ in METRICS:
            s[key], s[f"{key}_sd"] = _mean_sd([float(r.get(key) or 0.0) for r in rs])
        s["conformance_per_dollar"] = s["conformance"] / s["cost"] if s["cost"] > 0 else None
        s["total_per_dollar"] = s["total"] / s["cost"] if s["cost"] > 0 else None
        out[model] = s
    return out


def per_site(rows: list[dict]) -> dict[str, dict[str, dict]]:
    table: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        table[r["site"]][r["model"]].append({**r, "total": total(r)})
    return {site: {m: {k: statistics.fmean(float(x.get(k) or 0.0) for x in rs) for k, _, _ in METRICS}
                   for m, rs in models.items()} for site, models in table.items()}


def render(rows: list[dict], meta: dict) -> str:
    summary = summarize(rows)
    models = list(summary)
    lines = ["# So sánh model: tự viết code clone trang mẫu", "",
             f"- Đợt chạy: `{meta.get('run')}` · trang: {', '.join(meta.get('sites', []))} · "
             f"{meta.get('runs')} lượt / trang / model · tổng chi phí thật: **${meta.get('spent', 0):.2f}**"
             + (" · **dừng sớm vì chạm trần chi phí**" if meta.get("stopped") else ""),
             "- Cùng đề cho mọi model: ảnh chụp trang mẫu (1440px, cắt ô) + DESIGN.md đo ngược từ trang mẫu. "
             f"temperature {meta.get('temperature')}, reasoning tắt nếu model cho phép, tối đa {meta.get('max_output')} token ra, "
             "một lần sửa khi trang không chạy.",
             "- Chấm bằng code có sẵn của dự án (không model nào chấm). Trang không chạy được tính 0 điểm ở các chỉ số giống.",
             "- **Điểm tổng** (trọng số chốt trước khi có kết quả): 50% Khớp DESIGN.md + 30% Giống ảnh chụp "
             "+ 10% Chạy được + 10% Qua Master QA. Độ giống toàn trang chỉ để tham khảo (khối xám đúng chiều cao đã đạt điểm cao).",
             "", "## Tổng hợp", "",
             "| Chỉ số | " + " | ".join(f"`{m}`" for m in models) + " |",
             "|---|" + "---:|" * len(models)]
    for key, label, unit in METRICS:
        lines.append(f"| {label} ({unit}) | " + " | ".join(
            f"**{summary[m][key]:.1f}** ± {summary[m][key + '_sd']:.1f}" for m in models) + " |")
    lines += [
        "| Trang chạy được | " + " | ".join(f"{summary[m]['ran'] * 100:.0f}%" for m in models) + " |",
        "| Cần một lần sửa | " + " | ".join(f"{summary[m]['repaired']}/{summary[m]['runs']}" for m in models) + " |",
        "| Đủ section, đúng thứ tự | " + " | ".join(f"{summary[m]['sections_complete'] * 100:.0f}%" for m in models) + " |",
        "| Qua Master QA (Clone) | " + " | ".join(f"{summary[m]['qa_passed'] * 100:.0f}%" for m in models) + " |",
        "| Chi phí / lượt | " + " | ".join(f"${summary[m]['cost']:.3f}" for m in models) + " |",
        "| Thời gian / lượt | " + " | ".join(f"{summary[m]['seconds']:.0f}s" for m in models) + " |",
        "| Token vào / ra | " + " | ".join(f"{summary[m]['tokens_in'] / 1000:.0f}k / {summary[m]['tokens_out'] / 1000:.1f}k"
                                          for m in models) + " |",
        "| Điểm tổng trên mỗi $ | " + " | ".join(
            f"{summary[m]['total_per_dollar']:.0f}" if summary[m]["total_per_dollar"] else "—" for m in models) + " |",
        "", "## Theo từng trang (trung bình các lượt)", "",
        "| Trang | Model | Điểm tổng | Khớp DESIGN.md | Giống ảnh | Độ giống (tham khảo) |", "|---|---|---:|---:|---:|---:|"]
    for site, ms in per_site(rows).items():
        for m, v in ms.items():
            lines.append(f"| {site} | `{m}` | **{v['total']:.1f}** | {v['conformance']:.1f}% | {v['pixel']:.1f}% | {v['fidelity']:.1f} |")
    fails = [r for r in rows if not r.get("compiled")]
    if fails:
        lines += ["", "## Lượt không chạy được", ""]
        lines += [f"- {r['site']} · `{r['model']}` #{r['run']}: {(r.get('error') or '').splitlines()[0][:200] if r.get('error') else '—'}"
                  for r in fails]
    lines += ["", "## Giới hạn", "",
              "- Đề có DESIGN.md với số đo cụ thể: bài đo xem model biến đề thiết kế thành code đúng tới đâu, "
              "không chỉ nhìn ảnh rồi đoán.",
              "- Bộ chấm là code của chính dự án, chưa được kiểm chứng độc lập; ảnh so sánh cạnh nhau nằm trong từng thư mục lượt chạy.",
              "- Ít trang × ít lượt chỉ là đợt thử; muốn kết luận cần chạy đủ bộ (10 trang × 3 lượt).",
              "- Chữ và ảnh của trang mẫu không được chép (chữ mẫu cùng độ dài, ảnh giữ chỗ), nên không chấm nội dung."]
    return "\n".join(lines) + "\n"
