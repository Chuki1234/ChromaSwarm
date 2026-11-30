"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { editDraft, readDraft, newId, type ChatDraft, type DraftFile } from "@/lib/chat-drafts";

const HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");
export const ATTACHMENT_ACCEPT = ".png,.jpg,.jpeg,.webp,.gif,.avif,.svg,.mp4,.webm,.mov,.pdf,.txt,.md,.csv,.json";
const MAX_BYTES = 25 * 1024 * 1024;
export type Attachment = {
  id: string; name: string; kind: "image" | "logo" | "video" | "document";
  mime: string; size: number; text_truncated?: boolean; draft?: boolean;
};
export type AttachmentTools = {
  files: Attachment[]; busy: boolean; disabled: boolean; error: string | null;
  notice: string | null; removing: string | null;
  removalBlockedReason: (file: Attachment) => string | null;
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
export function useAttachments(session: string | undefined, disabled: boolean, savedRemovalBlockedReason: string | null): AttachmentTools {
  const [draft, setDraft] = useState<ChatDraft>(EMPTY);
  const [saved, setSaved] = useState<Attachment[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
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
  const operation = async <T,>(work: () => Promise<T>, blocked = disabled): Promise<T | null> => {
    if (!session || blocked || !loaded || working.current) return null;
    working.current = true; setBusy(true); setError(null); setNotice(null);
    try { return await work(); }
    catch (e) { setError(`${e instanceof Error ? e.message : "Không lưu được bản nháp."} Bản nháp chưa gửi vẫn được giữ.`); return null; }
    finally { working.current = false; setBusy(false); setRemoving(null); }
  };
  const acknowledge = useCallback(async (id: string) => {
    if (session) {
      await editDraft(session, d => d.outbox?.id === id ? {...d, outbox: undefined} : d);
      setDraft(d => d.outbox?.id === id ? {...d, outbox: undefined} : d);
    }
  }, [session]);
  return {
    files: [...saved.filter(s => !draft.files.some(f => f.id === s.id)), ...draft.files.map(f => ({...f, draft: true}))],
    busy, error, notice, removing, disabled: disabled || !session || !loaded,
    removalBlockedReason: (file) => !session || !loaded ? "Đang tải file đính kèm…"
      : busy ? "Đang lưu thay đổi…" : file.draft ? null : savedRemovalBlockedReason,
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
        if (!ATTACHMENT_ACCEPT.split(",").includes(ext) || !f.size || f.size > MAX_BYTES || (ext === ".svg" && f.size > 2 * 1024 * 1024))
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
      setRemoving(id);
      const name = draft.files.find(f => f.id === id)?.name ?? saved.find(f => f.id === id)?.name ?? "đính kèm";
      if (draft.files.some(f => f.id === id)) await persist(d => ({...d, files: d.files.filter(f => f.id !== id)}));
      else setSaved((await response(await fetch(`${base}/attachments/${id}`, {method: "DELETE"}))).attachments);
      setNotice(`Đã xóa file ${name}.`);
    }, !draft.files.some(f => f.id === id) && !!savedRemovalBlockedReason).then(() => undefined),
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
