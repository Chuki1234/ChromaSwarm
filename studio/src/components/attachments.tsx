"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { editDraft, readDraft, newId, type ChatDraft, type DraftFile } from "@/lib/chat-drafts";

const HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");
const ACCEPT = ".png,.jpg,.jpeg,.webp,.gif,.avif,.svg,.mp4,.webm,.mov,.pdf,.txt,.md,.csv,.json";
const MAX_BYTES = 25 * 1024 * 1024;
export type Attachment = {
  id: string; name: string; kind: "image" | "logo" | "video" | "document";
  mime: string; size: number; text_truncated?: boolean; draft?: boolean;
};
export type AttachmentTools = {
  files: Attachment[]; busy: boolean; disabled: boolean; error: string | null;
  text: string; setText: (text: string) => void; pending: number;
  outbox: string | null; acknowledge: (id: string) => Promise<void>;
  commit: (payload: Record<string, unknown>, consumeText?: boolean) => Promise<string | null>;
  add: (files: FileList | File[]) => Promise<void>;
  remove: (id: string) => Promise<void>;
  role: (id: string, kind: string) => Promise<void>;
  url: (id: string) => string;
};
async function response(r: Response) {
  const body = await r.json();
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Không gửi được file. Bản nháp vẫn còn để gửi lại.");
  return body;
}
const EMPTY: ChatDraft = {session: "", text: "", files: []};
export function useAttachments(session: string | undefined, disabled: boolean): AttachmentTools {
  const [draft, setDraft] = useState<ChatDraft>(EMPTY);
  const [saved, setSaved] = useState<Attachment[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previews, setPreviews] = useState<Record<string, string>>({});
  const working = useRef(false);
  const base = `${HTTP}/sessions/${encodeURIComponent(session ?? "")}`;
  useEffect(() => {
    if (!session) return;
    let active = true;
    readDraft(session).then(d => { if (active) { setDraft(d); setLoaded(true); } })
      .catch(() => { if (active) setError("Không mở được IndexedDB. Hãy cho phép trình duyệt lưu dữ liệu để giữ bản nháp."); });
    fetch(`${base}/attachments`).then(response).then(b => { if (active) setSaved(b.attachments); })
      .catch(() => { /* Offline drafts remain usable; sending will report the connection error. */ });
    return () => { active = false; };
  }, [session, base]);
  useEffect(() => {
    const urls = Object.fromEntries(draft.files.map(f => [f.id, URL.createObjectURL(f.blob)]));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- synchronize disposable browser Blob URLs, created only after mount
    setPreviews(urls);
    return () => Object.values(urls).forEach(URL.revokeObjectURL);
  }, [draft.files]);
  const persist = async (change: (d: ChatDraft) => ChatDraft) => {
    const d = await editDraft(session!, change); setDraft(d); return d;
  };
  const operation = async <T,>(work: () => Promise<T>): Promise<T | null> => {
    if (!session || disabled || !loaded || working.current) return null;
    working.current = true; setBusy(true); setError(null);
    try { return await work(); }
    catch (e) { setError(`${e instanceof Error ? e.message : "Không lưu được bản nháp."} Bản nháp chưa gửi vẫn được giữ.`); return null; }
    finally { working.current = false; setBusy(false); }
  };
  const acknowledge = useCallback(async (id: string) => {
    if (session) {
      await editDraft(session, d => d.outbox?.id === id ? {...d, outbox: undefined} : d);
      setDraft(d => d.outbox?.id === id ? {...d, outbox: undefined} : d);
    }
  }, [session]);
  return {
    files: [...saved.filter(s => !draft.files.some(f => f.id === s.id)), ...draft.files.map(f => ({...f, draft: true}))],
    busy, error, disabled: disabled || !session || !loaded,
    text: draft.text, pending: draft.files.length, outbox: draft.outbox?.committed ? draft.outbox.id : null, acknowledge,
    setText: (text) => {
      setDraft(d => ({...d, text}));
      if (session && loaded) void editDraft(session, d => ({...d, text})).catch(() => setError("Không lưu được nội dung nháp. Trình duyệt có thể đã hết dung lượng."));
    },
    url: (id) => draft.files.some(f => f.id === id) ? (previews[id] ?? "") : `${base}/attachments/${id}`,
    add: (selected) => operation(async () => {
      const files: DraftFile[] = [];
      for (const f of Array.from(selected)) {
        const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
        if (!ACCEPT.split(",").includes(ext) || !f.size || f.size > MAX_BYTES || (ext === ".svg" && f.size > 2 * 1024 * 1024))
          throw new Error(`${f.name}: định dạng chưa hỗ trợ, file rỗng hoặc vượt giới hạn.`);
        const image = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg"].includes(ext);
        const video = [".mp4", ".webm", ".mov"].includes(ext);
        files.push({id: newId(), name: f.name, size: f.size, blob: f, mime: f.type || (image ? "image/svg+xml" : video ? "video/mp4" : "text/plain"),
          kind: image ? (ext === ".svg" || /(?:^|[ _.-])logo(?:[ _.-]|$)/i.test(f.name) ? "logo" : "image") : video ? "video" : "document"});
      }
      const d = await readDraft(session!);
      if (saved.length + d.files.length + files.length > 24 || [...saved, ...d.files, ...files].reduce((n,f) => n+f.size, 0) > 100*1024*1024)
        throw new Error("Mỗi phiên tối đa 24 file và tổng dung lượng 100 MB.");
      await persist(d => ({...d, files: [...d.files, ...files]}));
    }).then(() => undefined),
    remove: (id) => operation(async () => {
      if (draft.files.some(f => f.id === id)) await persist(d => ({...d, files: d.files.filter(f => f.id !== id)}));
      else setSaved((await response(await fetch(`${base}/attachments/${id}`, {method: "DELETE"}))).attachments);
    }).then(() => undefined),
    role: (id, kind) => operation(async () => {
      if (draft.files.some(f => f.id === id)) await persist(d => ({...d, files: d.files.map(f => f.id === id ? {...f, kind: kind as DraftFile['kind']} : f)}));
      else setSaved((await response(await fetch(`${base}/attachments/${id}`, {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({kind})}))).attachments);
    }).then(() => undefined),
    commit: (payload, consumeText = false) => operation(async () => {
      let d = await readDraft(session!);
      // Stable IDs survive failed uploads and lost commit responses.
      const fingerprint = JSON.stringify([payload, d.files.map(f => [f.id, f.kind]), consumeText]);
      if (!d.outbox || d.outbox.fingerprint !== fingerprint) {
        if (d.outbox && !d.outbox.committed)
          await response(await fetch(`${base}/submissions/${d.outbox.id}`, {method: "DELETE"}));
        d = await persist(d => ({...d, outbox: {id: newId(), payload, fileIds: d.files.map(f => f.id), fingerprint, committed: false, text: consumeText ? d.text : undefined}}));
      }
      const out = d.outbox!;
      await response(await fetch(`${base}/submissions`, {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: out.id, payload: out.payload, file_ids: out.fileIds})}));
      for (const f of d.files) {
        const query = new URLSearchParams({name: f.name, kind: f.kind, id: f.id, submission_id: out.id});
        await response(await fetch(`${base}/attachments?${query}`, {method: "POST", headers: {"Content-Type": "application/octet-stream"}, body: f.blob}));
      }
      const result = await response(await fetch(`${base}/submissions/${out.id}/commit`, {method: "POST"}));
      setSaved(result.attachments);
      await persist(d => ({...d, files: d.files.filter(f => !out.fileIds.includes(f.id)), text: out.text !== undefined && d.text === out.text ? "" : d.text, outbox: {...out, committed: true}}));
      return out.id;
    }),
  };
}

const bytes = (n: number) => n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;

export function AttachmentPicker({ tools }: { tools: AttachmentTools }) {
  const picker = useRef<HTMLInputElement>(null);
  const id = useId();
  const locked = tools.disabled || tools.busy;
  return (
    <section aria-label="File đính kèm" className="flex min-w-0 flex-col gap-3"
      onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) e.preventDefault(); }}
      onDrop={(e) => { e.preventDefault(); e.stopPropagation(); void tools.add(e.dataTransfer.files); }}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <input id={id} ref={picker} type="file" multiple accept={ACCEPT} className="sr-only" disabled={locked}
          aria-label="Chọn file đính kèm" onChange={(e) => { if (e.target.files) void tools.add(Array.from(e.target.files)); e.target.value = ""; }} />
        <button type="button" disabled={locked} onClick={() => picker.current?.click()}
          data-swarm-id="attach-file" data-swarm-role="button"
          className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-line-strong px-3 text-sm text-fg-2 hover:bg-surface focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
            <path d="m8 13 7-7a3 3 0 0 1 4 4L9 20a5 5 0 0 1-7-7L13 2" />
          </svg>
          {tools.busy ? "Đang lưu file…" : "Đính kèm file"}
        </button>
        <span className="text-xs text-fg-3">Ảnh, logo, video, tài liệu · tối đa 25 MB/file</span>
      </div>
      {tools.files.length > 0 && (
        <ul className="grid max-h-64 gap-2 overflow-y-auto sm:grid-cols-2" aria-label="Các file đã đính kèm">
          {tools.files.map((file) => (
            <li key={file.id} className="flex min-w-0 items-start gap-3 rounded-xl border border-line bg-surface p-3">
              {file.mime.startsWith("image/") && tools.url(file.id) ? (
                // eslint-disable-next-line @next/next/no-img-element -- session-local upload preview
                <img src={tools.url(file.id)} alt={`Xem trước ${file.name}`} className="size-14 shrink-0 rounded-lg bg-elevated object-contain" />
              ) : <span className="grid size-14 shrink-0 place-items-center rounded-lg bg-elevated text-xs text-fg-2">{file.kind === "video" ? "VIDEO" : "FILE"}</span>}
              <div className="min-w-0 flex-1 text-xs">
                <a href={tools.url(file.id) || undefined} download={file.draft ? file.name : undefined} target="_blank" rel="noreferrer" className="block truncate font-medium underline underline-offset-2" title={file.name}>{file.name}</a>
                <p className="mt-1 text-fg-3">{bytes(file.size)} · {file.draft ? "bản nháp trên máy" : "đã gửi"}</p>
                {file.mime.startsWith("image/") && <select aria-label={`Vai trò của ${file.name}`} value={file.kind} disabled={locked}
                  onChange={(e) => void tools.role(file.id, e.target.value)} className="mt-2 min-h-9 max-w-full rounded-lg border border-line-strong bg-elevated px-2 text-fg">
                  <option value="image">Ảnh trên trang</option><option value="logo">Logo thương hiệu</option>
                </select>}
                {file.kind === "video" && <p className="mt-2 text-fg-3">Dùng ở phần video của trang</p>}
                {file.kind === "document" && <p className="mt-2 text-fg-3">{file.mime === "application/pdf" ? "PDF lưu kèm, chưa tự đọc nội dung" : file.text_truncated ? "Dùng trích đoạn nội dung tham khảo" : "Nội dung tham khảo"}</p>}
              </div>
              <button type="button" aria-label={`Bỏ file ${file.name}`} disabled={locked} onClick={() => void tools.remove(file.id)}
                className="grid size-9 shrink-0 place-items-center rounded-lg text-lg text-fg-3 hover:bg-elevated hover:text-danger disabled:opacity-40">×</button>
            </li>
          ))}
        </ul>
      )}
      {tools.error && <p role="alert" className="whitespace-pre-line text-sm text-danger">{tools.error}</p>}
      {tools.files.length > 0 && <p className="text-xs leading-relaxed text-fg-3">Bản nháp chỉ lưu trên trình duyệt. Bấm Gửi để lưu file cùng tin nhắn; khi đổi tài nguyên ở B7 bạn cần duyệt lại kế hoạch.</p>}
    </section>
  );
}
