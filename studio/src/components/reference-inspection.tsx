"use client";

import { useEffect, useState } from "react";
import { ScanSearch } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

export type InspectionSummary = {
  status: string; total: number; visited: number; error?: string; vision_identified?: number;
  sections: { id: string; total: number; visited: number }[];
  viewport?: { width: number; height: number }; limitations?: string[]; hidden_controls?: number;
  clipped_components?: { kind: string; name: string }[];
};
type Component = {
  id: string; section: string; parent: string | null; kind: string; name: string; selector: string; visited: boolean;
  box: { x: number; y: number; width: number; height: number }; section_position: { x: number; y: number };
  style: Record<string, string>; visit_error?: string;
  hover_note?: string; visit_mode?: string;
  media?: { crop?: string; natural_width: number | null; natural_height: number | null; object_fit: string;
    object_position: string; rendering: string | null; source: string;
    semantic: { subject: string; status: string; confidence: number | null; source: string; description?: string; note?: string; colors?: string[] };
    reconstruction: { note: string; threejs_candidate: boolean } } | null;
};
export type InspectionReport = Omit<InspectionSummary, "sections"> & { sections: (InspectionSummary["sections"][number] & { components: Component[] })[] };
const HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");
const KIND: Record<string, string> = { heading: "Tiêu đề", text: "Chữ", button: "Nút", link: "Link", input: "Ô nhập",
  card: "Card", container: "Khối", image: "Ảnh", "background-image": "Ảnh nền", canvas: "Canvas / 3D", icon: "Icon", video: "Video", iframe: "Iframe" };
const px = (n: number) => `${Math.round(n * 100) / 100}px`;

export function ReferenceInspection({ summary, session, initialReport }: { summary: InspectionSummary; session: string; initialReport?: InspectionReport }) {
  const [report, setReport] = useState<InspectionReport | null>(initialReport ?? null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [section, setSection] = useState("");
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState("");
  const base = `${HTTP}/sessions/${encodeURIComponent(session)}/inspection/`;
  useEffect(() => {
    if (summary.status === "error" || initialReport) return;
    const abort = new AbortController();
    fetch(`${base}inspection.json`, { cache: "no-store", signal: abort.signal }).then(async r => {
      if (!r.ok) throw new Error("Chưa tải được dữ liệu dò trang.");
      const data = await r.json();
      if (!Array.isArray(data.sections)) throw new Error("Dữ liệu dò trang chưa hợp lệ.");
      setReport(data); setError("");
    }).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => abort.abort();
  }, [base, retry, summary.status, initialReport]);
  const current = report?.sections.find(s => s.id === section) ?? report?.sections[0];
  const list = (current?.components ?? []).filter(c => `${c.name} ${c.kind} ${c.media?.semantic.subject ?? ""}`.toLowerCase().includes(query.toLowerCase()));
  const active = list.find(c => c.id === chosen) ?? list[0];
  return (
    <Card className="min-w-0 gap-4 border-line bg-transparent p-4 shadow-none" data-swarm-section="reference-inspection">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-medium"><ScanSearch className="size-4" aria-hidden />Master dò trang gốc</h2>
        <span className="font-mono text-xs text-fg-2">Đã chạm {summary.visited}/{summary.total}</span>
      </div>
      <p className="text-xs leading-relaxed text-fg-2">Duyệt từng section để xem component và số đo CSS thực tế. Nhận diện hình do vision cung cấp được ghi riêng cùng mức tin cậy.</p>
      {summary.status === "in_progress" && <p role="status" className="text-xs text-fg-2">Lượt dò đang chạy; mở lại báo cáo khi các section còn lại hoàn tất.</p>}
      {summary.status === "partial" && <p role="status" className="text-xs text-danger">Lượt dò chưa chạm đủ mọi component. Xem các mục đánh dấu “chưa chạm”.</p>}
      {summary.status === "error" ? <p role="alert" className="text-sm text-danger">{summary.error}</p> : error ? (
        <div role="alert" className="space-y-2 text-sm"><p>{error}</p><Button variant="outline" size="sm" onClick={() => setRetry(n => n + 1)}>Thử tải lại</Button></div>
      ) : !report ? <p role="status" className="text-sm text-fg-2">Đang tải kết quả dò…</p> : (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-2"><Label htmlFor={`inspection-section-${session}`}>Section</Label>
              <NativeSelect id={`inspection-section-${session}`} value={current?.id ?? ""} onChange={e => { setSection(e.target.value); setChosen(""); }}>
                {report.sections.map(s => <NativeSelectOption key={s.id} value={s.id}>{s.id} · {s.visited}/{s.total}</NativeSelectOption>)}
              </NativeSelect></div>
            <div className="space-y-2"><Label htmlFor={`inspection-search-${session}`}>Tìm component hoặc vật thể</Label>
              <Input id={`inspection-search-${session}`} value={query} onChange={e => setQuery(e.target.value)} placeholder="Nút, CV, món ăn…" /></div>
          </div>
          <div className="grid min-w-0 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
            <div className="max-h-72 space-y-1 overflow-y-auto rounded-lg border border-line p-1" aria-label="Danh sách component">
              {list.map(c => <Button key={c.id} type="button" variant="ghost" aria-pressed={active?.id === c.id}
                className="h-auto min-h-11 w-full justify-start whitespace-normal px-3 py-2 text-left font-normal aria-pressed:bg-surface"
                onClick={() => setChosen(c.id)}>
                <span className="min-w-0"><span className="block text-xs text-fg-3">{KIND[c.kind] ?? c.kind} · {c.id}{!c.visited ? " · chưa chạm" : ""}</span>
                  <span className="block break-words text-sm">{c.name}</span></span>
              </Button>)}
              {!list.length && <p role="status" className="p-3 text-sm text-fg-2">Không có component khớp bộ lọc.</p>}
            </div>
            {active && <ComponentFacts key={active.id} item={active} base={base} />}
          </div>
          <details className="border-t border-line pt-3 text-xs text-fg-2">
            <summary className="cursor-pointer py-2">Phạm vi và giới hạn lượt dò</summary>
            <p className="py-2">Viewport: {report.viewport?.width} × {report.viewport?.height}px. Có {report.hidden_controls ?? 0} control đang ẩn, chưa tính là đã chạm.</p>
            <p className="pb-2">{report.clipped_components?.length ?? 0} phần tử nằm ngoài khung cắt/cuộn ở trạng thái đo, không tính vào danh sách đang hiển thị.</p>
            <ul className="list-disc space-y-1 pl-4">{report.limitations?.map(s => <li key={s}>{s}</li>)}</ul>
          </details>
          <a href={`${base}inspection.json`} target="_blank" rel="noreferrer" className="self-start text-xs text-accent underline underline-offset-4">Mở báo cáo đầy đủ ↗</a>
          {!initialReport && <a href={`/inspect/${encodeURIComponent(session)}`} target="_blank" rel="noreferrer" className="self-start text-xs text-accent underline underline-offset-4">Mở trình xem component ↗</a>}
        </>
      )}
    </Card>
  );
}

function ComponentFacts({ item: c, base }: { item: Component; base: string }) {
  const [failed, setFailed] = useState(false);
  const v = c.media?.semantic;
  const facts = [
    ["Vị trí trên trang", `x ${px(c.box.x)} · y ${px(c.box.y)}`],
    ["Vị trí trong section", `x ${px(c.section_position.x)} · y ${px(c.section_position.y)}`],
    ["Kích thước khung", `${px(c.box.width)} × ${px(c.box.height)}`],
    ["Màu chữ / nền", `${c.style.color} / ${c.style.background}`],
    ["Font", c.style.font_family], ["Cỡ / giãn dòng / đậm", `${c.style.font_size} / ${c.style.line_height} / ${c.style.font_weight}`],
    ["Căn chữ / giãn ký tự", `${c.style.text_align} / ${c.style.letter_spacing}`],
    ["Padding / gap", `${c.style.padding} / ${c.style.gap}`], ["Viền / bo góc", `${c.style.border} / ${c.style.border_radius}`],
    ["Component cha", c.parent ?? "—"],
  ];
  return <div className="min-w-0 space-y-3" aria-live="polite">
    <h3 className="break-words text-sm font-medium">{KIND[c.kind] ?? c.kind} · {c.name}</h3>
    {c.visit_error && <p role="status" className="text-xs text-danger">Chưa chạm: {c.visit_error}</p>}
    {c.hover_note && !c.visit_error && <p className="text-xs text-fg-2">{c.hover_note}</p>}
    {c.media?.crop && !failed && <a href={`${base}${encodeURIComponent(c.media.crop)}`} target="_blank" rel="noreferrer" aria-label={`Mở ảnh component ${c.name}`}>
      {/* eslint-disable-next-line @next/next/no-img-element -- exact component crop served by the backend */}
      <img src={`${base}${encodeURIComponent(c.media.crop)}`} alt={`Ảnh chụp component: ${c.name}`} onError={() => setFailed(true)} className="max-h-52 w-full rounded-lg border border-line object-contain" />
    </a>}
    {failed && <p role="status" className="text-xs text-fg-2">Không tải được ảnh chụp component.</p>}
    {v && <div className="space-y-1 rounded-lg border border-line p-3 text-xs leading-relaxed">
      <p className="font-medium">{v.subject}</p>
      <p>{v.source === "vision" ? `Vision · ${v.status === "identified" ? "đã nhận diện" : "chưa chắc chắn"} · tin cậy ${Math.round((v.confidence ?? 0) * 100)}%` : "Metadata · chưa xác nhận bằng thị giác"}</p>
      <p>{v.description ?? v.note}</p>
      {!!v.colors?.length && <p>Màu vật thể do vision ước lượng: {v.colors.join(", ")}</p>}
      <p>{c.media?.reconstruction.note}</p>
      <p>File gốc: {c.media?.natural_width ?? "?"} × {c.media?.natural_height ?? "?"}px · fit {c.media?.object_fit} · vị trí {c.media?.object_position}</p>
      {c.media?.rendering && <p>Runtime đo được: {c.media.rendering}</p>}
    </div>}
    <dl className="space-y-2 text-xs">{facts.map(([label,value]) => <div key={label} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] gap-3 border-b border-line pb-2">
      <dt className="text-fg-3">{label}</dt><dd className="min-w-0 break-words font-mono">{value}</dd>
    </div>)}</dl>
    <p className="break-all font-mono text-xs text-fg-3">{c.selector}</p>
  </div>;
}
