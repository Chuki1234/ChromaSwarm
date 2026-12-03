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
  disabled: boolean; busy: boolean; placeholder: string;
  attachments?: AttachmentTools; label?: string; submitLabel?: string;
  allowAttachmentOnly?: boolean; inputMode?: "text" | "url";
  /** Web search mode (Creative chat only): a toggle in the “+” menu and a pill in the toolbar. */
  search?: WebSearchMode;
};

const ONE_LINE = 48; // a one-line field is 44px (24px line + 2×10px padding); taller = the text wrapped
const MAX_HEIGHT = 200;

/** Shared Creative/Clone composer, after the user's ChatGPT references: one row — “+”, the field, send —
 *  that opens into two (field on top, tools below) once the text needs a second line, and closes again
 *  when the field is emptied. Attached files sit above, inside the same frame. */
export function ChatComposer({ value, onChange, onSubmit, disabled, busy, placeholder,
  attachments, label = "Nhắn cho Chroma", submitLabel = "Gửi", allowAttachmentOnly = true, inputMode = "text", search }: Props) {
  const searching = !!search?.on;
  const id = useId();
  const ref = useRef<HTMLTextAreaElement>(null);
  const [dragging, setDragging] = useState(false);
  const [grew, setGrew] = useState(false);
  // Stays open while there is text (no flicker at the wrap point); a new line always opens it.
  const expanded = !!value && (grew || value.includes("\n"));
  // While the attachments are not ready nothing can be sent, so the field and the send button lock together.
  const locked = disabled || busy || !!attachments?.disabled;
  // A web search needs words; files alone go through the normal chat.
  const ready = !locked && (!!value.trim() || (allowAttachmentOnly && !searching && !!attachments?.pending));
  const canAttach = attachments && !attachments.disabled && !attachments.busy;
  useLayoutEffect(() => {
    const field = ref.current;
    if (!field) return;
    field.style.height = "";
    if (!value) return; // empty: one row, the placeholder never stretches it
    field.style.height = "auto";
    field.style.height = `${Math.min(field.scrollHeight, MAX_HEIGHT)}px`;
  }, [value, expanded]);
  const row = expanded ? "row-start-3" : "row-start-2";
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <form aria-label={inputMode === "url" ? "Gửi trang mẫu" : "Soạn tin nhắn"} data-swarm-section="chat-bar"
        data-expanded={expanded || undefined}
        className="relative grid min-w-0 grid-cols-[auto_auto_minmax(0,1fr)_auto] items-end gap-x-1 rounded-[32px] border border-line-strong/70 bg-elevated p-2 shadow-card transition-[border-color,box-shadow] focus-within:border-accent/50 focus-within:shadow-float"
        onSubmit={(e) => { e.preventDefault(); if (ready) onSubmit(); }}
        onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); if (canAttach) setDragging(true); } }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false); }}
        onDrop={(e) => { e.preventDefault(); setDragging(false); if (canAttach) void attachments.add(e.dataTransfer.files); }}
        onPaste={(e) => { if (e.clipboardData.files.length && canAttach) { e.preventDefault(); void attachments.add(Array.from(e.clipboardData.files)); } }}>
        {attachments && <div className="col-span-full row-start-1 min-w-0 empty:hidden"><AttachmentList tools={attachments} /></div>}
        {attachments && <div className={cn("col-start-1 flex", row)}><ComposerMenu tools={attachments} search={search} /></div>}
        {search?.on && <div className={cn("col-start-2 flex", row)}><WebSearchPill search={search} disabled={disabled || busy} /></div>}
        <Label htmlFor={id} className="sr-only">{label}</Label>
        <Textarea id={id} ref={ref} rows={1} value={value} disabled={locked}
          inputMode={inputMode} autoCapitalize={inputMode === "url" ? "none" : "sentences"} autoCorrect={inputMode === "url" ? "off" : undefined}
          placeholder={searching ? "Tìm kiếm trên mạng…" : placeholder}
          onChange={(e) => {
            const field = e.target;
            field.style.height = "auto";
            setGrew(!!field.value && (expanded || field.scrollHeight > ONE_LINE));
            onChange(field.value);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault(); if (ready) onSubmit();
            }
          }}
          data-swarm-id={inputMode === "url" ? "clone-url" : "chat-input"} data-swarm-role="input"
          className={cn("row-start-2 min-h-11 max-h-[200px] w-full resize-none overflow-y-auto rounded-none border-0 bg-transparent py-2.5 text-base leading-6 shadow-none placeholder:truncate focus-visible:ring-0 md:text-base",
            expanded ? "col-span-full px-3" : "col-start-3 px-2")} />
        <Button size="icon" type="submit" disabled={!ready} aria-label={submitLabel} title={submitLabel}
          data-swarm-id={inputMode === "url" ? "clone-submit" : "chat-send"} data-swarm-role="button"
          className={cn("col-start-4 shrink-0 rounded-full hover:bg-accent-hover active:scale-95 disabled:bg-surface disabled:text-fg-3 [&_svg]:size-5", row)}>
          {busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : <ArrowUp className="size-5" strokeWidth={2} aria-hidden />}
        </Button>
        {dragging && <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center gap-2 rounded-[32px] border-2 border-dashed border-accent bg-accent-soft/95 text-sm font-medium text-accent">
          <Paperclip className="size-5" aria-hidden />Thả file để đính kèm
        </div>}
      </form>
      {attachments && <AttachmentFeedback tools={attachments} />}
    </div>
  );
}
