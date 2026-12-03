"use client";

import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Label } from "@/components/ui/label";

type SectionPreview = { id: string; name?: string; source: string; sketch: string; width: number; height: number; top: number };
export type SketchResult = {
  coverage?: number; coverage_before?: number; gaps?: number; remeasured?: number; score?: number;
  sections?: Record<string, number>; pairs?: string[]; error?: string;
  section_previews?: SectionPreview[];
  pixel_score?: number; shot_pairs?: string[];
  described?: { x: number; y: number; w: number; h: number; added: number; seen: { kind: string; count: number; note: string } | null }[];
};

const BACKEND_HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");

function Preview({ src, title, width, height }: { src: string; title: string; width: number; height: number }) {
  const [failed, setFailed] = useState(false);
  return (
    <figure className="min-w-0 space-y-2">
      <figcaption className="text-xs font-medium text-fg-2">{title}</figcaption>
      {failed ? <p role="status" className="rounded-lg border border-line p-4 text-sm text-fg-2">Chưa tải được ảnh. Hãy tải lại trang.</p> : (
        <a href={src} target="_blank" rel="noreferrer" aria-label={`Mở ${title} ở kích thước gốc`}
          className="block overflow-hidden rounded-lg border border-line bg-white transition-colors hover:border-line-strong focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
          {/* eslint-disable-next-line @next/next/no-img-element -- backend artifact at its measured aspect ratio */}
          <img src={src} alt={title} width={width} height={height} loading="lazy" onError={() => setFailed(true)} className="block h-auto w-full" />
        </a>
      )}
    </figure>
  );
}

/** Independent section assets keep source/sketch legible, uncropped and individually openable. */
export function SketchCard({ stage, result, session }: { stage: "read" | "built"; result: SketchResult; session: string }) {
  const [refreshed, setRefreshed] = useState<SketchResult | null>(null);
  const [chosen, setIndex] = useState<number | null>(null);
  const base = `${BACKEND_HTTP}/sessions/${encodeURIComponent(session)}/sketch/`;
  useEffect(() => {
    if (stage !== "read" || result.section_previews?.length) return;
    const controller = new AbortController();
    // Old saved chats can use regenerated section assets without changing their pipeline checkpoint.
    fetch(`${base}manifest.json`, { signal: controller.signal, cache: "no-store" })
      .then(r => r.ok ? r.json() : null)
      .then(r => { if (r?.section_previews?.length) setRefreshed(r); })
      .catch(() => {});
    return () => controller.abort();
  }, [stage, result, base]);
  const data = refreshed ?? result;
  const previews = data.section_previews ?? [];
  const index = Math.min(chosen ?? Math.max(0, previews.findIndex(p => p.id === "hero")), Math.max(0, previews.length - 1));
  const active = previews[index];
  const pairs = [...(data.shot_pairs ?? []), ...(data.pairs ?? [])];
  const low = Object.entries(data.sections ?? {}).sort((a, b) => a[1] - b[1]).slice(0, 3);
  const selectId = `sketch-section-${session}-${stage}`;
  return (
    <Card className="min-w-0 gap-4 border-line bg-transparent p-4 shadow-none" data-swarm-section={`sketch-${stage}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium">{stage === "read" ? "Ảnh trang gốc & sketch theo section" : "Sketch bản dựng so với trang mẫu"}</h3>
        <span className="font-mono text-xs text-accent">
          {stage === "read" ? `đọc được ${data.coverage ?? "—"}%` : `sketch ${data.score ?? "—"}%` + (data.pixel_score != null ? ` · ảnh ${data.pixel_score}%` : "")}
        </span>
      </div>
      <p className="text-xs leading-relaxed text-fg-2">
        {stage === "read"
          ? "Mỗi section có ảnh chụp và sketch riêng, giữ nguyên tỷ lệ, lề, khung card và vị trí từng dòng chữ. Bấm vào ảnh để xem kích thước gốc."
          : `Wireframe trước khi tô màu: đối chiếu ảnh chụp và sketch.${low.length ? " Thấp nhất: " + low.map(([k, v]) => `${k} ${v}%`).join(", ") + "." : ""}`}
      </p>
      {active ? (
        <>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-0 flex-1 space-y-2">
              <Label htmlFor={selectId} className="text-xs text-fg-2">Chọn section · {previews.length} phần</Label>
              <NativeSelect id={selectId} value={String(index)} onChange={e => setIndex(Number(e.target.value))} className="w-full">
                {previews.map((p, i) => <NativeSelectOption key={p.id} value={String(i)}>{i + 1}. {p.name ?? p.id}</NativeSelectOption>)}
              </NativeSelect>
            </div>
            <Button type="button" variant="outline" size="sm" disabled={index <= 0} onClick={() => setIndex(index - 1)} aria-label="Section trước">←</Button>
            <Button type="button" variant="outline" size="sm" disabled={index >= previews.length - 1} onClick={() => setIndex(index + 1)} aria-label="Section sau">→</Button>
          </div>
          <p className="text-xs text-fg-3" aria-live="polite">{active.name ?? active.id} · {active.width} × {active.height}px · y = {active.top}px</p>
          <div className="grid min-w-0 gap-4 md:grid-cols-2" key={active.id}>
            <Preview src={`${base}${active.source}`} title={`Ảnh trang gốc — ${active.name ?? active.id}`} width={active.width} height={active.height} />
            <Preview src={`${base}${active.sketch}`} title={`Sketch — ${active.name ?? active.id}`} width={active.width} height={active.height} />
          </div>
        </>
      ) : pairs.length ? (
        <ul className="grid gap-3 sm:grid-cols-2" aria-label="Ảnh đối chiếu đã lưu">
          {pairs.map((name, k) => <li key={name}>
            <Preview src={`${base}${name}`} title={`Đối chiếu ${k + 1}`} width={2904} height={900} />
          </li>)}
        </ul>
      ) : <p role="status" className="text-sm text-fg-2">Chưa có ảnh sketch cho lần đọc này.</p>}
      {stage === "read" && !active && pairs.length > 0 && <p className="text-xs text-fg-3">Bản lưu cũ ghép ảnh theo màn hình. Đọc lại trang mẫu để tạo sketch riêng theo section.</p>}
      {!!data.gaps && <details className="text-xs text-fg-2">
        <summary className="cursor-pointer py-2 focus-visible:outline-accent">Chi tiết kiểm tra phần đọc thiếu</summary>
        <p className="py-2">Lần đầu phủ {data.coverage_before}% trang; đo lại {data.gaps} vùng, thêm {data.remeasured} phần. Khung đỏ trong sketch đánh dấu vùng cần kiểm tra.</p>
        {(data.described ?? []).filter(d => d.seen).map((d, i) => <p key={i}>({d.x}, {d.y}) · {d.w} × {d.h}px: {d.seen!.count} × {d.seen!.kind} — {d.seen!.note}</p>)}
      </details>}
      {active && <a className="inline-flex w-fit items-center gap-1 text-xs text-fg-2 underline underline-offset-4" href={`${base}${active.sketch}`} target="_blank" rel="noreferrer">Mở sketch gốc<ExternalLink className="size-3" /></a>}
    </Card>
  );
}
