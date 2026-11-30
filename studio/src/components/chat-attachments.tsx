"use client";

import { useRef } from "react";
import { FileText, Globe, ImagePlus, LoaderCircle, Paperclip, Plus, Video, X } from "lucide-react";
import { ATTACHMENT_ACCEPT, type Attachment, type AttachmentTools } from "@/components/attachments";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

/** Composer web search mode (backend agents/web_search.py): the next messages are answered from the web. */
export type WebSearchMode = { on: boolean; available: boolean; unavailableReason?: string; setOn: (on: boolean) => void };

const FILE_TYPES = [
  { label: "Thêm ảnh hoặc logo", icon: ImagePlus, accept: ".png,.jpg,.jpeg,.webp,.gif,.avif,.svg" },
  { label: "Thêm video", icon: Video, accept: ".mp4,.webm,.mov" },
  { label: "Thêm tài liệu", icon: Paperclip, accept: ".pdf,.txt,.md,.csv,.json" },
];
const ITEM = "min-h-11 cursor-pointer gap-3 rounded-xl px-3 text-sm text-fg";
const bytes = (n: number) => n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;

/** The composer's “+”, like ChatGPT's: add files, then switch tools (web search) for the next messages. */
export function ComposerMenu({ tools, search }: { tools: AttachmentTools; search?: WebSearchMode }) {
  const picker = useRef<HTMLInputElement>(null);
  const locked = tools.disabled || tools.busy;
  const choose = (accept: string) => {
    if (!picker.current || locked) return;
    picker.current.accept = accept;
    picker.current.click();
  };
  return (
    <>
      <input ref={picker} type="file" multiple accept={ATTACHMENT_ACCEPT} className="sr-only" tabIndex={-1}
        disabled={locked} aria-label="Chọn file đính kèm"
        onChange={(e) => { if (e.target.files?.length) void tools.add(Array.from(e.target.files)); e.target.value = ""; }} />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" type="button" disabled={locked && !search?.available}
            aria-label="Thêm file và công cụ" title="Thêm file và công cụ" data-swarm-id="attach-file" data-swarm-role="button"
            className="rounded-full text-fg-2 hover:bg-surface hover:text-fg data-[state=open]:bg-surface data-[state=open]:text-fg [&_svg]:size-6">
            {tools.busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : <Plus className="size-6" strokeWidth={1.8} aria-hidden />}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" side="top" sideOffset={8} collisionPadding={16}
          className="w-64 max-w-[calc(100vw-2rem)] rounded-2xl border-line p-1.5 shadow-float">
          <DropdownMenuGroup>
            {FILE_TYPES.map(({ label, icon: Icon, accept }) => (
              <DropdownMenuItem key={label} disabled={locked} onSelect={() => choose(accept)} className={ITEM}>
                <Icon className="size-5 text-fg-2" strokeWidth={1.8} aria-hidden />{label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
          {search && <>
            <DropdownMenuSeparator className="mx-2 my-1.5 bg-line" />
            <DropdownMenuCheckboxItem indicator="end" checked={search.on} disabled={!search.available}
              onCheckedChange={(on) => search.setOn(on === true)} data-swarm-id="web-search-toggle" data-swarm-role="button"
              className={`${ITEM} data-[indicator=end]:pl-3 data-[indicator=end]:pr-9 [&>span:first-child_svg]:text-accent`}>
              <Globe className="size-5 text-fg-2" strokeWidth={1.8} aria-hidden />
              <span className="flex min-w-0 flex-col">
                <span>Tìm kiếm trên mạng</span>
                {!search.available && search.unavailableReason && <span className="text-xs text-fg-3">{search.unavailableReason}</span>}
              </span>
            </DropdownMenuCheckboxItem>
          </>}
          <p className="px-3 pb-1.5 pt-2 text-xs leading-relaxed text-fg-3">Tối đa 25 MB mỗi file, lưu nháp đến khi bạn gửi.</p>
        </DropdownMenuContent>
      </DropdownMenu>
    </>
  );
}

/** The toolbar pill of an active mode, as ChatGPT shows “Search”: one click turns it off. */
export function WebSearchPill({ search, disabled }: { search?: WebSearchMode; disabled: boolean }) {
  if (!search?.on) return null;
  return (
    <Button variant="ghost" type="button" disabled={disabled} onClick={() => search.setOn(false)}
      aria-label="Tắt tìm kiếm trên mạng" title="Tắt tìm kiếm trên mạng" data-swarm-id="web-search-off" data-swarm-role="button"
      className="group min-h-11 shrink-0 gap-1.5 rounded-full px-3 text-accent hover:bg-accent-soft hover:text-accent">
      <Globe className="size-4" strokeWidth={1.8} aria-hidden />
      <span>Tìm kiếm</span>
      <X className="size-3.5 opacity-60 group-hover:opacity-100" strokeWidth={2} aria-hidden />
    </Button>
  );
}

function AttachmentTile({ file, tools }: { file: Attachment; tools: AttachmentTools }) {
  const reason = tools.removalBlockedReason(file);
  const image = file.mime.startsWith("image/");
  const Icon = file.kind === "video" ? Video : FileText;
  return (
    <li className="attachment-card relative flex w-72 max-w-full shrink-0 items-center gap-3 rounded-2xl border border-line bg-elevated p-3 pr-12">
      <Button variant="ghost" size="icon" type="button" aria-label={`Xóa file ${file.name}`} disabled={!!reason}
        aria-busy={tools.removing === file.id} title={reason ?? `Xóa ${file.name}`}
        onClick={() => void tools.remove(file.id)}
        className="attachment-remove absolute right-1 top-1 z-10 rounded-full bg-elevated text-fg-2 shadow-sm ring-1 ring-line hover:text-danger disabled:cursor-not-allowed [&_svg]:size-4">
        {tools.removing === file.id ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <X className="size-4" strokeWidth={1.8} aria-hidden />}
      </Button>
      {image && tools.url(file.id) ? (
        // eslint-disable-next-line @next/next/no-img-element -- local Blob or private session attachment preview
        <img src={tools.url(file.id)} alt={`Xem trước ${file.name}`}
          className={`size-14 shrink-0 rounded-xl bg-surface ${file.kind === "logo" ? "object-contain p-1" : "object-cover"}`} />
      ) : <span className="grid size-14 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent"><Icon className="size-6" strokeWidth={1.6} aria-hidden /></span>}
      <div className="min-w-0 flex-1">
        <a href={tools.url(file.id) || undefined} download={file.draft ? file.name : undefined} target="_blank" rel="noreferrer"
          className="block truncate text-xs font-medium hover:underline" title={file.name}>{file.name}</a>
        <p className="mt-0.5 truncate text-[11px] text-fg-3">{bytes(file.size)} · {file.draft ? "bản nháp trên máy" : "đã gửi"}</p>
        {image && <div className="mt-1.5">
          <NativeSelect size="sm" aria-label={`Vai trò của ${file.name}`} value={file.kind} disabled={tools.disabled || tools.busy}
            onChange={(e) => void tools.role(file.id, e.target.value)} className="text-[11px]">
            <NativeSelectOption value="image">Ảnh trên trang</NativeSelectOption>
            <NativeSelectOption value="logo">Logo thương hiệu</NativeSelectOption>
          </NativeSelect>
        </div>}
        {file.kind === "document" && <p className="mt-1 text-[11px] text-fg-3">{file.mime === "application/pdf" ? "PDF · chưa tự đọc nội dung" : "Tài liệu tham khảo"}</p>}
        {file.kind === "video" && <p className="mt-1 text-[11px] text-fg-3">Video trên trang</p>}
        {!file.draft && !tools.busy && reason && <p className="mt-1 text-[11px] text-fg-3">{reason}</p>}
      </div>
    </li>
  );
}

export function AttachmentList({ tools }: { tools: AttachmentTools }) {
  if (!tools.files.length) return null;
  return (
    <ul className="flex min-w-0 gap-2 overflow-x-auto overscroll-x-contain px-1 pb-2 pt-1" aria-label="Các file đã đính kèm">
      {tools.files.map(file => <AttachmentTile key={file.id} file={file} tools={tools} />)}
    </ul>
  );
}

export function AttachmentFeedback({ tools }: { tools: AttachmentTools }) {
  return <>
    {tools.error && <p role="alert" className="px-4 text-sm leading-relaxed text-danger">{tools.error}</p>}
    {tools.notice && <p role="status" className="px-4 text-xs text-fg-3">{tools.notice}</p>}
  </>;
}
