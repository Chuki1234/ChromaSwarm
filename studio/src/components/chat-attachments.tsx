"use client";

import { useRef } from "react";
import { FileText, ImagePlus, LoaderCircle, Paperclip, Plus, Video, X } from "lucide-react";
import { ATTACHMENT_ACCEPT, type Attachment, type AttachmentTools } from "@/components/attachments";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

const FILE_TYPES = [
  { label: "Thêm ảnh hoặc logo", icon: ImagePlus, accept: ".png,.jpg,.jpeg,.webp,.gif,.avif,.svg", hint: "PNG, JPG, SVG…" },
  { label: "Thêm video", icon: Video, accept: ".mp4,.webm,.mov", hint: "MP4, WebM, MOV" },
  { label: "Thêm tài liệu", icon: Paperclip, accept: ".pdf,.txt,.md,.csv,.json", hint: "PDF, văn bản, dữ liệu" },
];
const bytes = (n: number) => n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;

export function AttachmentMenu({ tools }: { tools: AttachmentTools }) {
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
          <Button variant="ghost" size="icon" type="button" disabled={locked} aria-label="Đính kèm file"
            title="Thêm ảnh, logo, video hoặc tài liệu" data-swarm-id="attach-file" data-swarm-role="button"
            className="rounded-full text-fg-2 hover:bg-surface data-[state=open]:bg-surface [&_svg]:size-6">
            {tools.busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : <Plus className="size-6" strokeWidth={1.8} aria-hidden />}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" side="top" sideOffset={10} collisionPadding={16}
          className="w-72 max-w-[calc(100vw-2rem)] rounded-2xl border-line p-2 shadow-float">
          <DropdownMenuLabel className="px-3 pb-2 pt-1 text-xs font-normal text-fg-3">Thêm vào cuộc trò chuyện</DropdownMenuLabel>
          <DropdownMenuGroup>
            {FILE_TYPES.map(({ label, icon: Icon, accept, hint }) => (
              <DropdownMenuItem key={label} onSelect={() => choose(accept)}
                className="min-h-12 cursor-pointer gap-3 rounded-xl px-3 py-2">
                <Icon className="size-5 text-fg-2" strokeWidth={1.8} aria-hidden />
                <span className="flex flex-col gap-0.5"><span>{label}</span><span className="text-xs text-fg-3">{hint}</span></span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
          <DropdownMenuSeparator className="my-2 bg-line" />
          <p className="px-3 pb-1 text-xs leading-relaxed text-fg-3">Tối đa 25 MB/file. File được lưu nháp đến khi bạn gửi.</p>
        </DropdownMenuContent>
      </DropdownMenu>
    </>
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
