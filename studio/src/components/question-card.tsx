"use client";

import { useEffect, useRef, useState } from "react";
import type { PipelineState } from "@/components/pipeline-console";
import { loadDraft, saveDraft } from "@/components/clone-history";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card } from "@/components/ui/card";
import { ChatComposer } from "@/components/chat-composer";

export type Option = { value: string; label: string; hint: string };
export type Question = {
  step: string;
  kind: "text" | "choice" | "pillars" | "mode" | "clone_source" | "assets" | "recommend_url" | "clone_content" | "approval" | "info" | "handover";
  key: string;
  text: string;
  options: Option[];
  recommended: string | null;
  allow_free_text: boolean;
  note: string | null;
  groups?: PillarGroup[]; // kind "pillars": every pillar still missing, asked at once
};
export type PillarGroup = { key: string; label: string; text: string; options: Option[]; free_text: boolean; placeholder: string; optional?: boolean };
export type Answer = { value: unknown; label: string };

import { type AttachmentTools } from "@/components/attachments";

type Props = {
  question: Question;
  notice: string | null;
  state: PipelineState;
  busy: boolean;
  onAnswer: (a: Answer) => void;
  attachments?: AttachmentTools;
  cloudFiles?: boolean; // the chat bar stores files (images, logo, video): the B4 form does not ask for them again
  chatMode?: boolean; // Creative mode: free text goes through the chat bar instead of per-card inputs
};

const PLACEHOLDERS: Record<string, string> = {
  raw_prompt: "Ví dụ: Mình muốn làm web bán đồ nội thất tối giản",
  scope: "Ví dụ: Người 30–45 tuổi, xem trên điện thoại; muốn họ bấm “Đặt lịch xem showroom”",
};

export function QuestionCard({ question: q, notice, state, busy, onAnswer, chatMode = false, attachments, cloudFiles = false }: Props) {
  return (
    <div className="flex flex-col gap-6" data-swarm-section="question">
      {(notice || q.note) && (
        <p className="rounded-lg border border-line bg-surface px-4 py-3 text-sm text-fg-2">{notice || q.note}</p>
      )}
      <p className="max-w-[72ch] whitespace-pre-line text-lg leading-relaxed">{q.text}</p>
      {(q.kind === "choice" || q.kind === "mode") && <Choice q={q} busy={busy} onAnswer={onAnswer} hideFreeText={chatMode} />}
      {q.kind === "pillars" && <Pillars q={q} busy={busy} onAnswer={onAnswer} />}
      {q.kind === "text" && !chatMode && <FreeText busy={busy} onAnswer={onAnswer} placeholder={PLACEHOLDERS[q.key]} />}
      {q.kind === "clone_source" && <CloneSource busy={busy} onAnswer={onAnswer} attachments={attachments} />}
      {q.kind === "recommend_url" && <RecommendUrl busy={busy} onAnswer={onAnswer} />}
      {q.kind === "assets" && <Assets q={q} state={state} cloudFiles={cloudFiles} busy={busy} onAnswer={onAnswer} />}
      {q.kind === "clone_content" && <CloneContent q={q} busy={busy} onAnswer={onAnswer} attachments={attachments} />}
      {q.kind === "approval" && <Approval state={state} busy={busy} onAnswer={onAnswer} />}
      {q.kind === "handover" && <Handover q={q} state={state} busy={busy} onAnswer={onAnswer} />}
    </div>
  );
}

function Choice({ q, busy, onAnswer, hideFreeText = false }: { q: Question; busy: boolean; onAnswer: Props["onAnswer"]; hideFreeText?: boolean }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2">
        {q.options.map((o) => (
          <Button variant="choice"
            key={o.value}
            type="button"
            disabled={busy}
            data-swarm-id={`option-${o.value}`}
            data-swarm-role="button"
            onClick={() => onAnswer({ value: o.value, label: o.label })}
            className="group flex-col items-start gap-1 p-4 hover:-translate-y-0.5 active:scale-[0.98]"
          >
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-medium">
              {o.label}
              {q.recommended === o.value && (
                <span className="whitespace-nowrap rounded-full bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent">
                  Nên làm trước
                </span>
              )}
            </span>
            {o.hint && <span className="text-xs text-fg-3">{o.hint}</span>}
          </Button>
        ))}
      </div>
      {q.allow_free_text && !hideFreeText && <FreeText busy={busy} onAnswer={onAnswer} placeholder="Hoặc mô tả bằng lời của bạn…" />}
    </div>
  );
}

/** The pillars a prompt left unsaid, in one card: pick per group (or type), send once. Unanswered ones are asked again. */
function Pillars({ q, busy, onAnswer }: { q: Question; busy: boolean; onAnswer: Props["onAnswer"] }) {
  const groups = q.groups ?? [];
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [typed, setTyped] = useState<Record<string, string>>({});
  const value = (g: PillarGroup) => {
    const p = picked[g.key] ?? "", t = (typed[g.key] ?? "").trim();
    return g.key === "color" ? [p, t].filter(Boolean).join(" ") : t || p;
  };
  const required = groups.filter((g) => !g.optional);
  const done = required.filter((g) => value(g)).length;
  const send = () => {
    const pillars = Object.fromEntries(groups.map((g) => [g.key, value(g)]).filter(([, v]) => v));
    const label = groups.filter((g) => value(g)).map((g) => {
      const o = g.options.find((x) => x.value === picked[g.key]);
      return `${g.label}: ${[o?.label, (typed[g.key] ?? "").trim()].filter(Boolean).join(", ")}`;
    }).join(" · ");
    onAnswer({ value: { pillars }, label });
  };
  return (
    <div className="flex flex-col gap-6" data-swarm-section="pillars">
      {groups.map((g, gi) => (
        <fieldset key={g.key} className="flex flex-col gap-3 border-0 p-0">
          <legend className="mb-1 text-sm font-medium">
            <span className="mr-2 inline-grid size-6 place-items-center rounded-full bg-surface text-xs tabular-nums text-fg-2" aria-hidden>{gi + 1}</span>
            {g.label}{value(g) && <span className="ml-2 text-xs font-normal text-accent">Đã chọn</span>}
          </legend>
          <p className="max-w-[72ch] text-sm text-fg-2">{g.text}</p>
          {g.options.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {g.options.map((o) => {
                const on = picked[g.key] === o.value;
                return (
                  <Button variant="choice" key={o.value} type="button" disabled={busy} aria-pressed={on}
                    data-swarm-id={`pillar-${g.key}-${o.value}`} data-swarm-role="button"
                    onClick={() => setPicked((s) => ({ ...s, [g.key]: on ? "" : o.value }))}
                    className={`flex-col items-start gap-1 p-3 text-left ${on ? "border-accent bg-accent-soft" : ""}`}>
                    <span className="text-sm font-medium">{o.label}</span>
                    {o.hint && <span className="text-xs text-fg-3">{o.hint}</span>}
                  </Button>
                );
              })}
            </div>
          )}
          {g.free_text && (
            <>
              <Label htmlFor={`pillar-${g.key}`} className="sr-only">{g.label}</Label>
              <Input id={`pillar-${g.key}`} value={typed[g.key] ?? ""} disabled={busy} placeholder={g.placeholder}
                onChange={(e) => setTyped((s) => ({ ...s, [g.key]: e.target.value }))}
                data-swarm-id={`pillar-${g.key}-text`} data-swarm-role="input" className="h-12" />
            </>
          )}
        </fieldset>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" size="lg" disabled={busy || !done} onClick={send} data-swarm-id="pillars-send" data-swarm-role="button">
          {done === required.length || !done ? "Gửi" : `Gửi ${done}/${required.length} mục`}
        </Button>
        <span className="text-sm text-fg-2" aria-live="polite">
          {done === required.length ? "Đủ rồi." : done ? "Mục chưa chọn mình hỏi lại sau." : "Chọn ở từng mục, hoặc trả lời chung trong ô chat."}
        </span>
      </div>
    </div>
  );
}

function FreeText({ busy, onAnswer, placeholder }: { busy: boolean; onAnswer: Props["onAnswer"]; placeholder?: string }) {
  const [text, setText] = useState("");
  return (
    <form
      className="flex flex-col gap-3 sm:flex-row"
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) onAnswer({ value: text.trim(), label: text.trim() });
      }}
    >
      <Label htmlFor="free-text" className="sr-only">
        Câu trả lời
      </Label>
      <Input
        id="free-text"
        autoFocus
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder ?? "Ví dụ: Mình muốn làm web bán đồ nội thất tối giản"}
        data-swarm-id="free-text-input"
        data-swarm-role="input"
        className="h-12 flex-1"
      />
      <Button type="submit" disabled={busy || !text.trim()} data-swarm-id="send-answer" data-swarm-role="button" size="lg">
        Gửi
      </Button>
    </form>
  );
}

function RecommendUrl({ busy, onAnswer }: { busy: boolean; onAnswer: Props["onAnswer"] }) {
  const [url, setUrl] = useState("");
  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      <Label htmlFor="ref-url" className="sr-only">
        Link trang tham khảo
      </Label>
      <Input id="ref-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" className="h-12 flex-1" />
      <Button type="button" disabled={busy || !url.trim()} onClick={() => onAnswer({ value: url.trim(), label: url.trim() })} size="lg">
        Gửi link
      </Button>
      <Button type="button" disabled={busy} onClick={() => onAnswer({ value: "", label: "Không có link" })} variant="outline" size="lg">
        Không có link
      </Button>
    </div>
  );
}

type Uploaded = { name: string; kind: string; path: string; url: string; width: number | null; height: number | null };
type Slot = { kind: "logo" | "product-image" | "reference"; label: string; hint: string; multiple: boolean };
const SLOTS: Slot[] = [
  { kind: "logo", label: "Logo", hint: "PNG nền trong suốt, cao ít nhất 64px", multiple: false },
  { kind: "product-image", label: "Ảnh sản phẩm / ảnh thật", hint: "JPG, PNG hoặc WebP, cạnh dài từ 1200px; ảnh đầu tiên dùng cho phần đầu trang", multiple: true },
  { kind: "reference", label: "Ảnh chụp trang bạn thích", hint: "Chroma đọc màu, bố cục và độ thoáng từ ảnh này", multiple: false },
];

/** B4: the user's real files are uploaded (checked by the backend) and used on the page before any stock photo. */
function Assets({ q, state, cloudFiles, busy, onAnswer }: { q: Question; state: PipelineState; cloudFiles: boolean; busy: boolean; onAnswer: Props["onAnswer"] }) {
  const [items, setItems] = useState("");
  const [content, setContent] = useState<Record<string, string>>({});
  const [url, setUrl] = useState("");
  const [files, setFiles] = useState<Uploaded[]>([]);
  const [uploading, setUploading] = useState(0);
  const [error, setError] = useState("");
  // Photo per line of the real list ("Bàn gỗ sồi | 6.900.000₫" → its own photo), by line number
  const [itemPhotos, setItemPhotos] = useState<Record<number, Uploaded>>({});

  const send = async (kind: Slot["kind"], file: File): Promise<Uploaded | null> => {
    const body = new FormData();
    body.append("kind", kind);
    body.append("file", file);
    setUploading((n) => n + 1);
    try {
      const r = await fetch(`${BACKEND_HTTP}/sessions/${encodeURIComponent(state.session_id)}/uploads`, { method: "POST", body });
      const data = await r.json();
      if (!r.ok) { setError(`${file.name}: ${data.detail ?? "không tải lên được."}`); return null; }
      return data as Uploaded;
    } catch {
      setError("Không kết nối được tới backend để tải ảnh lên.");
      return null;
    } finally {
      setUploading((n) => n - 1);
    }
  };

  const upload = async (kind: Slot["kind"], list: FileList | null) => {
    if (!list?.length) return;
    setError("");
    for (const file of Array.from(list)) {
      const data = await send(kind, file);
      if (data) setFiles((prev) => [...prev.filter((f) => f.name !== data.name && (kind === "product-image" || f.kind !== kind)), data]);
    }
  };

  const uploadItem = async (line: number, list: FileList | null) => {
    const file = list?.[0];
    if (!file) return;
    setError("");
    const data = await send("product-image", file);
    if (data) setItemPhotos((prev) => ({ ...prev, [line]: data }));
  };

  // Same lines the backend reads (developer/real_content.py): non-empty, list marks trimmed, at most 8
  const itemLines = (content.items ?? "").split("\n").map((l) => l.replace(/^[\s\-•*]+|[\s\-•*]+$/g, "")).filter(Boolean).slice(0, 8);

  const submit = () => {
    const text = items.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => ({ kind: "other", path_or_text: l }));
    const own = files.filter((f) => f.kind !== "reference").map((f) => ({ kind: f.kind, path_or_text: f.path }));
    const shot = files.find((f) => f.kind === "reference");
    const references = shot || url.trim() ? [{ screenshot_path: shot?.path ?? null, url: url.trim() || null }] : [];
    const item_photos = itemLines.map((_, i) => itemPhotos[i]?.path ?? "");
    const photos = files.filter((f) => f.kind === "product-image").length + item_photos.filter(Boolean).length;
    const filled = Object.values(content).filter((v) => v.trim()).length;
    const parts = [
      filled ? `${filled} mục nội dung thật` : "",
      photos ? `${photos} ảnh` : "",
      files.some((f) => f.kind === "logo") ? "logo" : "",
      text.length ? `${text.length} ghi chú` : "",
      references.length ? "1 trang tham khảo" : "",
    ].filter(Boolean);
    onAnswer({ value: { assets: [...own, ...text], references, content: { ...content, item_photos }, done: true }, label: parts.length ? parts.join(", ") : "Chưa có tài nguyên" });
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 md:grid-cols-3">
        {SLOTS.filter((s) => !cloudFiles || s.kind === "reference").map((slot) => {
          const mine = files.filter((f) => f.kind === slot.kind);
          return (
            <div key={slot.kind} className="flex flex-col gap-3 rounded-xl border border-line p-4" data-swarm-section={`upload-${slot.kind}`}>
              <div className="flex flex-col gap-1">
                <span className="text-sm font-medium text-fg">{slot.label}</span>
                <span className="text-xs leading-relaxed text-fg-3">{slot.hint}</span>
              </div>
              {mine.length > 0 && (
                <ul className="grid grid-cols-3 gap-2">
                  {mine.map((f) => (
                    <li key={f.name} className="group relative aspect-square overflow-hidden rounded-lg border border-line bg-surface">
                      {/* eslint-disable-next-line @next/next/no-img-element -- the user's own upload served by the backend */}
                      <img src={`${BACKEND_HTTP}${f.url}`} alt={`${slot.label} đã tải lên`} className="size-full object-contain" />
                      <button type="button" onClick={() => setFiles((prev) => prev.filter((x) => x.name !== f.name))}
                        aria-label={`Bỏ ${slot.label.toLowerCase()} này`}
                        className="absolute right-1 top-1 grid size-7 place-items-center rounded-md bg-bg/90 text-xs text-fg-2 opacity-0 transition-opacity duration-200 hover:text-fg focus-visible:opacity-100 group-hover:opacity-100">
                        ✕
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <label className={buttonVariants({ variant: "outline", className: "cursor-pointer focus-within:border-accent" })}>
                <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple={slot.multiple} className="sr-only"
                  disabled={busy} onChange={(e) => { void upload(slot.kind, e.target.files); e.target.value = ""; }}
                  data-swarm-id={`upload-${slot.kind}`} data-swarm-role="input" />
                {mine.length && !slot.multiple ? "Đổi ảnh" : "Chọn ảnh"}
              </label>
            </div>
          );
        })}
      </div>
      <p className="min-h-5 text-sm" role="status" aria-live="polite">
        {uploading > 0 ? <span className="text-fg-2">Đang tải {uploading} ảnh lên…</span> : error ? <span className="text-danger">{error}</span> : null}
      </p>
      {q.options.length > 0 && (
        <fieldset className="flex flex-col gap-4" data-swarm-section="real-content">
          <legend className="mb-1 flex flex-col gap-1">
            <span className="text-sm font-medium text-fg">Nội dung thật của bạn</span>
            <span className="text-xs leading-relaxed text-fg-3">
              Điền mục nào có — trang dùng đúng lời của bạn thay cho chữ mẫu. Mỗi dòng một mục, ngăn các phần bằng dấu |
            </span>
          </legend>
          <div className="grid gap-4 md:grid-cols-2">
            {q.options.map((f) => {
              const oneLine = f.value === "offer" || f.value === "contact";
              const rows = Math.min(4, f.hint.split("\n").length + 1);
              return (
                <div key={f.value} className={`flex flex-col gap-2 text-sm ${f.value === "offer" || f.value === "items" ? "md:col-span-2" : ""}`}>
                  <label className="flex flex-col gap-2">
                    <span className="text-fg-2">{f.label}</span>
                    <Textarea value={content[f.value] ?? ""} rows={oneLine ? 2 : rows}
                      placeholder={`Ví dụ: ${f.hint}`} disabled={busy}
                      onChange={(e) => setContent((c) => ({ ...c, [f.value]: e.target.value }))}
                      data-swarm-id={`real-${f.value}`} data-swarm-role="input" />
                  </label>
                  {f.value === "items" && itemLines.length > 0 && (
                    <ItemPhotos lines={itemLines} photos={itemPhotos} busy={busy} onPick={uploadItem}
                      onRemove={(i) => setItemPhotos((prev) => { const next = { ...prev }; delete next[i]; return next; })} />
                  )}
                </div>
              );
            })}
          </div>
        </fieldset>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <label className="flex flex-col gap-2 text-sm">
          <span className="text-fg-2">Slogan hoặc ghi chú khác (mỗi dòng một mục)</span>
          <Textarea value={items} onChange={(e) => setItems(e.target.value)} rows={3} placeholder={"Slogan: câu bạn hay nói với khách"} />
        </label>
        <label className="flex flex-col gap-2 text-sm">
          <span className="text-fg-2">Link trang mẫu (nếu có)</span>
          <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" />
        </label>
      </div>
      <Button type="button" disabled={busy || uploading > 0} onClick={submit} data-swarm-id="assets-done" data-swarm-role="button" size="lg" className="self-start">
        Đã gửi đủ
      </Button>
    </div>
  );
}

const PRICE_TAIL = /[\s\-–:,]*(\d[\d.,]*\s*(₫|đ|vnđ|vnd|k|nghìn|ngàn|triệu|tr)(\s*\/\s*\S+)?|miễn phí|liên hệ|\$\s?\d[\d.,]*)\s*$/i;

/** One row per line of the real list: its name and its own photo (shown on that item's card on the page). */
function ItemPhotos({ lines, photos, busy, onPick, onRemove }: {
  lines: string[]; photos: Record<number, Uploaded>; busy: boolean;
  onPick: (line: number, list: FileList | null) => void; onRemove: (line: number) => void;
}) {
  return (
    <div className="flex flex-col gap-2" data-swarm-section="item-photos">
      <span className="text-xs leading-relaxed text-fg-3">Ảnh cho từng mục (không bắt buộc) — hiện đúng ở thẻ của mục đó trên trang</span>
      <ul className="grid gap-2 sm:grid-cols-2">
        {lines.map((line, i) => {
          // Same reading as the backend: "Croissant bơ 35k" → name without the price
          const first = line.split(/\s*\|\s*|\t+/)[0] || line;
          const name = /\||\t/.test(line) ? first : first.replace(PRICE_TAIL, "").trim() || first;
          const photo = photos[i];
          return (
            <li key={`${i}-${name}`} className="flex min-w-0 items-center gap-3 rounded-lg border border-line p-2">
              <span className="grid size-12 shrink-0 place-items-center overflow-hidden rounded-md border border-line bg-surface text-xs text-fg-3">
                {/* eslint-disable-next-line @next/next/no-img-element -- the user's own upload served by the backend */}
                {photo ? <img src={`${BACKEND_HTTP}${photo.url}`} alt={`Ảnh ${name}`} className="size-full object-cover" /> : "Ảnh"}
              </span>
              <span className="min-w-0 flex-1 truncate text-sm text-fg" title={name}>{name}</span>
              {photo && (
                <button type="button" onClick={() => onRemove(i)} aria-label={`Bỏ ảnh của ${name}`} disabled={busy}
                  className="grid size-10 shrink-0 place-items-center rounded-md text-xs text-fg-2 hover:text-fg">✕</button>
              )}
              <span className="relative inline-flex h-10 shrink-0 cursor-pointer items-center rounded-lg border border-line px-3 text-xs font-medium text-fg-2 transition-colors duration-200 hover:border-fg-3 hover:text-fg focus-within:border-accent">
                <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="absolute inset-0 cursor-pointer opacity-0"
                  disabled={busy} aria-label={`${photo ? "Đổi" : "Thêm"} ảnh cho ${name}`}
                  onChange={(e) => { onPick(i, e.target.files); e.target.value = ""; }}
                  data-swarm-id={`item-photo-${i + 1}`} data-swarm-role="input" />
                {photo ? "Đổi ảnh" : "Thêm ảnh"}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const TEXT_FIELDS: { key: string; label: string; rows?: number; placeholder: string }[] = [
  { key: "name", label: "Tên của bạn / thương hiệu", placeholder: "Ví dụ: Minh Anh Studio" },
  { key: "headline", label: "Câu tiêu đề lớn ở đầu trang", placeholder: "Ví dụ: Thiết kế phần mềm phức tạp, giao diện gọn gàng" },
  { key: "intro", label: "Một hai câu giới thiệu", rows: 2, placeholder: "Ví dụ: 6 năm thiết kế sản phẩm B2B…" },
  { key: "projects", label: "Tên các dự án / sản phẩm (mỗi dòng một tên)", rows: 3, placeholder: "Cổng đặt tour B2B\nQuản lý đội tàu" },
  { key: "email", label: "Email liên hệ", placeholder: "ban@email.com" },
];

/** Clone, B4 (picture/text-led reference): the warning, then the user's own similar photos by slot and words. */
function CloneContent({ q, busy, onAnswer, attachments }: { q: Question; busy: boolean; onAnswer: Props["onAnswer"]; attachments?: AttachmentTools }) {
  const [texts, setTexts] = useState<Record<string, string>>({});
  const count = attachments?.files.filter(f => f.kind === "image").length ?? 0;
  const filled = Object.values(texts).filter((v) => v.trim()).length;
  const submit = () => {
    onAnswer({ value: { images: [], texts }, label: `${count} ảnh, ${filled} mục nội dung của tôi` });
  };
  return (
    <div className="flex flex-col gap-6" data-swarm-section="clone-content">
      <div className="flex flex-col gap-3">
        <h3 className="text-sm font-medium">Ảnh của bạn</h3>
        <p className="text-sm text-fg-2">Chọn ảnh bằng nút Đính kèm file ở cuối hội thoại. Ảnh được giữ trong bản nháp; khi bấm Dùng ảnh và nội dung này mới gửi lên.</p>
        <ul className="text-sm text-fg-3">{q.options.map(o => <li key={o.value}>{o.label}: {o.hint}</li>)}</ul>
      </div>
      <div className="flex flex-col gap-3">
        <h3 className="text-sm font-medium">Nội dung của bạn</h3>
        {TEXT_FIELDS.map((f) => (
          <Label key={f.key} className="flex flex-col gap-2 text-sm">
            <span className="text-fg-2">{f.label}</span>
            {f.rows ? (
              <Textarea rows={f.rows} value={texts[f.key] ?? ""} placeholder={f.placeholder}
                onChange={(e) => setTexts((t) => ({ ...t, [f.key]: e.target.value }))} data-swarm-id={`clone-text-${f.key}`} data-swarm-role="input" />
            ) : (
              <Input value={texts[f.key] ?? ""} placeholder={f.placeholder} className="h-12"
                onChange={(e) => setTexts((t) => ({ ...t, [f.key]: e.target.value }))} data-swarm-id={`clone-text-${f.key}`} data-swarm-role="input" />
            )}
          </Label>
        ))}
      </div>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Button type="button" disabled={busy || (count === 0 && filled === 0)} onClick={submit}
          data-swarm-id="clone-content-submit" data-swarm-role="button" size="lg">
          Dùng ảnh và nội dung này
        </Button>
        <Button type="button" disabled={busy} data-swarm-id="clone-content-skip" data-swarm-role="button" variant="outline" size="lg"
          onClick={() => onAnswer({ value: { images: [], texts: {} }, label: "Bỏ qua, dùng ảnh và chữ mẫu" })}>
          Bỏ qua, dùng ảnh và chữ mẫu
        </Button>
      </div>
    </div>
  );
}

const DOCS = [
  { key: "design_md", label: "DESIGN.md" },
  { key: "product_md", label: "PRODUCT.md" },
  { key: "plan_md", label: "PLAN.md" },
] as const;

function Approval({ state, busy, onAnswer }: { state: PipelineState; busy: boolean; onAnswer: Props["onAnswer"] }) {
  const [feedback, setFeedback] = useState("");
  return (
    <div className="flex flex-col gap-4">
      <Tabs defaultValue="design_md" className="min-w-0 gap-4">
        <TabsList variant="line" aria-label="Tài liệu duyệt kế hoạch" className="w-full border-b border-line">
          {DOCS.map((d) => (
            <TabsTrigger key={d.key} value={d.key} data-swarm-id={`doc-tab-${d.key}`} data-swarm-role="tab"
              className="min-w-0 px-2 font-mono text-xs after:bg-primary">
              {d.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {DOCS.map((d) => <TabsContent key={d.key} value={d.key}>
          <pre className="max-h-[480px] overflow-auto whitespace-pre-wrap rounded-xl border border-line bg-surface p-6 font-mono text-xs leading-relaxed text-fg-2">
            {state[d.key]}
          </pre>
        </TabsContent>)}
      </Tabs>
      <Label className="flex flex-col gap-2 text-sm">
        <span className="text-fg-2">Muốn đổi gì? (để trống nếu duyệt luôn)</span>
        <Textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={2} placeholder="Ví dụ: đổi màu chủ đạo sang xanh rêu, bớt chữ ở hero" />
      </Label>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Button
          type="button"
          disabled={busy}
          data-swarm-id="approve-plan"
          data-swarm-role="button"
          onClick={() => onAnswer({ value: { approve: true }, label: "Duyệt kế hoạch" })}
          size="lg"
        >
          Duyệt & bắt đầu dựng
        </Button>
        <Button
          type="button"
          disabled={busy || !feedback.trim()}
          data-swarm-id="request-changes"
          data-swarm-role="button"
          onClick={() => onAnswer({ value: { approve: false, feedback: feedback.trim() }, label: `Yêu cầu sửa: ${feedback.trim()}` })}
          variant="outline" size="lg"
        >
          Yêu cầu chỉnh sửa
        </Button>
      </div>
    </div>
  );
}

/** B12: the page is the user's now. Build the next sitemap page, refine this one, or finish. */
function Handover({ q, state, busy, onAnswer }: { q: Question; state: PipelineState; busy: boolean; onAnswer: Props["onAnswer"] }) {
  const [feedback, setFeedback] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  // The build ends here: bring the handover into view (it sits under the build report otherwise).
  useEffect(() => { ref.current?.scrollIntoView({ behavior: "smooth", block: "start" }); }, []);
  return (
    <Card ref={ref} className="gap-6 border-accent p-4" data-swarm-section="handover">
      <div className="flex flex-col gap-1">
        <h3 className="text-base font-medium">Đã bàn giao trang</h3>
        <p className="text-sm text-fg-2">
          Dựng trang tiếp theo trong sitemap (giữ nguyên DESIGN.md, có kế hoạch mới để bạn duyệt), hoặc ghi góp ý để
          tinh chỉnh trang này (Chroma cập nhật kế hoạch, bạn duyệt lại rồi Chroma dựng lại).
        </p>
      </div>
      {state.preview_url && (
        <Button asChild size="lg" className="self-start">
          <a href={state.preview_url} target="_blank" rel="noreferrer" data-swarm-id="open-handover" data-swarm-role="link">
            Mở trang để dùng thử ↗
          </a>
        </Button>
      )}
      {q.options.length > 0 && (
        <div className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">Dựng trang tiếp theo (giữ nguyên DESIGN.md)</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {q.options.map((o) => (
              <Button variant="choice" key={o.value} type="button" disabled={busy} data-swarm-id={`next-page-${o.value}`} data-swarm-role="button"
                onClick={() => onAnswer({ value: { action: "next", page: o.value }, label: `Dựng trang: ${o.label}` })}
                className="flex-col items-start gap-1 p-4 active:scale-[0.98]">
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-medium">
                  {o.label}
                  {q.recommended === o.value && (
                    <span className="whitespace-nowrap rounded-sm bg-accent px-1.5 py-0.5 font-mono text-[11px] uppercase tracking-wider text-accent-fg">Nên làm tiếp</span>
                  )}
                </span>
                {o.hint && <span className="text-xs text-fg-3">{o.hint}</span>}
              </Button>
            ))}
          </div>
        </div>
      )}
      <Label className="flex flex-col gap-2 text-sm">
        <span className="font-medium">Hoặc tinh chỉnh trang này</span>
        <Textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={2}
          placeholder="Ví dụ: đổi sang tông tối, khoảng cách gọn hơn" data-swarm-id="refine-feedback" data-swarm-role="input" />
      </Label>
      <div className="flex flex-col gap-3 sm:flex-row">
        <Button type="button" disabled={busy || !feedback.trim()} data-swarm-id="refine-page" data-swarm-role="button"
          onClick={() => onAnswer({ value: { action: "refine", feedback: feedback.trim() }, label: `Tinh chỉnh: ${feedback.trim()}` })}
          variant="outline" size="lg">
          Tinh chỉnh (duyệt lại kế hoạch)
        </Button>
        <Button type="button" disabled={busy} data-swarm-id="finish-session" data-swarm-role="button"
          onClick={() => onAnswer({ value: { action: "finish" }, label: "Kết thúc" })} variant="outline" size="lg">
          Kết thúc
        </Button>
      </div>
    </Card>
  );
}

const BACKEND_HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");

type Preview = { url: string; title: string; image: string };

const validLink = (v: string) => {
  try {
    const u = new URL(v.trim());
    return (u.protocol === "http:" || u.protocol === "https:") && u.hostname.includes(".") ? u.toString() : null;
  } catch {
    return null;
  }
};

/** Clone, B1: a first-screen screenshot of the link as soon as it is valid, so the user can check it is the
 *  right page before Chroma reads it. Debounced; a page that blocks screenshots simply shows no preview. */
function LinkPreview({ url }: { url: string }) {
  const link = validLink(url);
  const [state, setState] = useState<{ link: string; preview?: Preview; error?: string } | null>(null);
  useEffect(() => {
    if (!link) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      setState({ link });
      fetch(`${BACKEND_HTTP}/clone/preview?url=${encodeURIComponent(link)}`, { signal: ctrl.signal })
        .then(async (r) => (r.ok ? setState({ link, preview: await r.json() }) : setState({ link, error: (await r.json()).detail })))
        .catch((e) => { if (e.name !== "AbortError") setState({ link, error: "Không kết nối được tới backend." }); });
    }, 600);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [link]);
  if (!link || !state || state.link !== link) return null;
  return (
    <figure className="flex flex-col gap-2" data-swarm-section="link-preview" aria-live="polite">
      <div className="relative aspect-[16/10] overflow-hidden rounded-xl border border-line bg-surface">
        {state.preview ? (
          // eslint-disable-next-line @next/next/no-img-element -- a data URL screenshot, not an asset to optimise
          <img src={state.preview.image} alt={`Bản xem trước của ${state.preview.title}`} className="size-full object-cover object-top" />
        ) : (
          <div className="grid size-full place-items-center p-4 text-center text-sm text-fg-3">
            {state.error ? `Không xem trước được trang này (${state.error}). Bạn vẫn có thể đọc trang.` : "Đang tải bản xem trước…"}
          </div>
        )}
      </div>
      {state.preview && (
        <figcaption className="flex min-w-0 items-baseline justify-between gap-4 text-xs">
          <span className="truncate font-medium text-fg">{state.preview.title}</span>
          <span className="shrink-0 font-mono text-fg-3">{new URL(state.preview.url).hostname}</span>
        </figcaption>
      )}
    </figure>
  );
}

/** Clone mode: URL-only input; source content and assets are included by default. */
export function CloneSource({ busy, onAnswer, attachments }: { busy: boolean; onAnswer: Props["onAnswer"]; attachments?: AttachmentTools }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const draft = loadDraft();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restore browser-only draft after mount
    if (draft.url) setUrl(draft.url);
  }, []);
  useEffect(() => { saveDraft(url, false); }, [url]);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <ChatComposer value={url} onChange={setUrl} busy={busy} disabled={busy}
        label="Link trang muốn clone" submitLabel="Đọc trang mẫu" allowAttachmentOnly={false} inputMode="url"
        placeholder="Dán URL trang muốn clone đầy đủ…" attachments={attachments}
        onSubmit={() => { if (url.trim()) onAnswer({ value: { url: url.trim() }, label: url.trim() }); }} />
      <LinkPreview url={url} />
      <p className="text-sm text-fg-2">Chroma đọc DOM đã render, CSS, nội dung, hình ảnh, logo, font và các tài nguyên trình duyệt tải được để tái tạo trang gốc.</p>
    </div>
  );
}
