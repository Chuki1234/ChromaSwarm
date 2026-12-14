"use client";

import { useState } from "react";
import { Check, ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";

/** A photo found on the web for the user's request (backend developer/photo_search.py). */
export type FoundPhoto = { url: string; thumb?: string | null; creator?: string | null; license?: string | null; source?: string | null };

/** Photos found from the chat: pick the ones to use on the page, then send the picks once. */
export function PhotoChoices({ photos, picked, onUse }: { photos: FoundPhoto[]; picked: string[]; onUse: (urls: string[]) => void }) {
  const saved = photos.filter((p) => picked.includes(p.url)).map((p) => p.url);
  const [draft, setDraft] = useState<string[] | null>(null);  // null: what is saved (it may arrive after this mounts)
  const chosen = draft ?? saved;
  const changed = chosen.length !== saved.length || chosen.some((u) => !saved.includes(u));
  const flip = (url: string) => setDraft(chosen.includes(url) ? chosen.filter((u) => u !== url) : [...chosen, url]);
  return (
    <div className="flex flex-col gap-3" data-swarm-section="photo-choices">
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Ảnh tìm được">
        {photos.map((p, i) => {
          const on = chosen.includes(p.url);
          return (
            <li key={p.url} className="flex min-w-0 flex-col gap-1">
              <button type="button" aria-pressed={on} onClick={() => flip(p.url)} data-swarm-id={`photo-pick-${i + 1}`} data-swarm-role="button"
                className={`relative aspect-[4/3] overflow-hidden rounded-xl border-2 bg-surface transition-[border-color,box-shadow] duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${on ? "border-accent shadow-sm" : "border-transparent hover:border-line-strong"}`}>
                {/* eslint-disable-next-line @next/next/no-img-element -- remote free-licence thumbnails, any host */}
                <img src={p.thumb || p.url} alt={`Ảnh ${i + 1}${p.creator ? ` của ${p.creator}` : ""}`} loading="lazy" className="size-full object-cover" />
                <span aria-hidden className={`absolute right-2 top-2 grid size-7 place-items-center rounded-full border transition-colors duration-200 ${on ? "border-accent bg-accent text-white" : "border-white/80 bg-black/30 text-transparent"}`}>
                  <Check className="size-4" strokeWidth={2.2} />
                </span>
                <span className="sr-only">{on ? "Đã chọn" : "Chọn ảnh này"}</span>
              </button>
              <span className="flex min-h-6 items-center gap-1 truncate text-xs text-fg-3">
                {p.source ? (
                  <a href={p.source} target="_blank" rel="noreferrer" className="inline-flex min-w-0 items-center gap-1 hover:text-fg" data-swarm-role="link">
                    <span className="truncate">{p.creator || "Nguồn"} · {p.license || "giấy phép mở"}</span><ExternalLink className="size-3 shrink-0" aria-hidden />
                  </a>
                ) : <span className="truncate">{p.creator || ""} {p.license || ""}</span>}
              </span>
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" disabled={!changed} onClick={() => { onUse(chosen); setDraft(null); }} data-swarm-id="photo-use" data-swarm-role="button">
          {chosen.length ? `Dùng ${chosen.length} ảnh cho trang` : saved.length ? "Bỏ dùng các ảnh này" : "Chọn ảnh để dùng cho trang"}
        </Button>
        <span className="text-xs text-fg-2" aria-live="polite">{changed ? "Chưa lưu lựa chọn." : saved.length ? `Đang dùng ${saved.length} ảnh của lượt này.` : ""}</span>
      </div>
    </div>
  );
}
