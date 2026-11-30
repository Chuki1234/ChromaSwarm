"use client";

import { useId, useLayoutEffect, useRef, useState } from "react";
import { ArrowUp, LoaderCircle, Paperclip } from "lucide-react";
import type { AttachmentTools } from "@/components/attachments";
import { AttachmentFeedback, AttachmentList, ComposerMenu, WebSearchPill, type WebSearchMode } from "@/components/chat-attachments";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type Props = {
  value: string; onChange: (value: string) => void; onSubmit: () => void;
  disabled: boolean; busy: boolean; placeholder: string; big?: boolean;
  attachments?: AttachmentTools; label?: string; submitLabel?: string;
  allowAttachmentOnly?: boolean; inputMode?: "text" | "url";
  /** Web search mode (Creative chat only): a toggle in the “+” menu and a pill in the toolbar. */
  search?: WebSearchMode;
};

/** Shared Creative/Clone composer, based on the user's ChatGPT interaction reference. */
export function ChatComposer({ value, onChange, onSubmit, disabled, busy, placeholder, big = false,
  attachments, label = "Nhắn cho Chroma", submitLabel = "Gửi", allowAttachmentOnly = true, inputMode = "text", search }: Props) {
  const searching = !!search?.on;
  const id = useId();
  const ref = useRef<HTMLTextAreaElement>(null);
  const [dragging, setDragging] = useState(false);
  // A web search needs words; files alone go through the normal chat.
  const ready = !disabled && !busy && (!!value.trim() || (allowAttachmentOnly && !searching && !!attachments?.pending));
  const canAttach = attachments && !attachments.disabled && !attachments.busy;
  useLayoutEffect(() => {
    const field = ref.current;
    if (!field) return;
    field.style.height = "auto";
    field.style.height = `${Math.min(field.scrollHeight, 200)}px`;
  }, [value]);
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <form aria-label={inputMode === "url" ? "Gửi trang mẫu" : "Soạn tin nhắn"} data-swarm-section="chat-bar"
        className={cn("relative flex min-w-0 flex-col rounded-[28px] border border-line-strong/70 bg-elevated p-2 shadow-card transition-[border-color,box-shadow] focus-within:border-accent/50 focus-within:shadow-float", big && "p-3")}
        onSubmit={(e) => { e.preventDefault(); if (ready) onSubmit(); }}
        onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); if (canAttach) setDragging(true); } }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false); }}
        onDrop={(e) => { e.preventDefault(); setDragging(false); if (canAttach) void attachments.add(e.dataTransfer.files); }}
        onPaste={(e) => { if (e.clipboardData.files.length && canAttach) { e.preventDefault(); void attachments.add(Array.from(e.clipboardData.files)); } }}>
        {attachments && <AttachmentList tools={attachments} />}
        <Label htmlFor={id} className="sr-only">{label}</Label>
        <Textarea id={id} ref={ref} rows={1} value={value} disabled={disabled || busy || attachments?.disabled}
          inputMode={inputMode} autoCapitalize={inputMode === "url" ? "none" : "sentences"} autoCorrect={inputMode === "url" ? "off" : undefined}
          placeholder={searching ? "Tìm kiếm trên mạng…" : placeholder} onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault(); if (ready) onSubmit();
            }
          }}
          data-swarm-id={inputMode === "url" ? "clone-url" : "chat-input"} data-swarm-role="input"
          className={cn("max-h-[200px] min-h-12 w-full resize-none rounded-none border-0 bg-transparent px-4 py-3 text-base leading-relaxed shadow-none focus-visible:ring-0 md:text-base", big && "min-h-20")} />
        <div className="flex items-center justify-between gap-3 px-1 pt-1">
          <div className="flex min-w-0 items-center gap-1">
            {attachments && <ComposerMenu tools={attachments} search={search} />}
            <WebSearchPill search={search} disabled={disabled || busy} />
          </div>
          <Button size="icon" type="submit" disabled={!ready} aria-label={submitLabel} title={submitLabel}
            data-swarm-id={inputMode === "url" ? "clone-submit" : "chat-send"} data-swarm-role="button"
            className="shrink-0 rounded-full hover:bg-accent-hover active:scale-95 disabled:bg-surface disabled:text-fg-3 [&_svg]:size-5">
            {busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : <ArrowUp className="size-5" strokeWidth={2} aria-hidden />}
          </Button>
        </div>
        {dragging && <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center gap-2 rounded-[28px] border-2 border-dashed border-accent bg-accent-soft/95 text-sm font-medium text-accent">
          <Paperclip className="size-5" aria-hidden />Thả file để đính kèm
        </div>}
      </form>
      {attachments && <AttachmentFeedback tools={attachments} />}
    </div>
  );
}
