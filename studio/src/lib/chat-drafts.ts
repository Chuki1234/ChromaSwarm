/** Browser-only drafts. Blob bytes never leave this device until commitDraft is called. */
export type DraftFile = {
  id: string; name: string; kind: "image" | "logo" | "video" | "document";
  mime: string; size: number; blob: Blob;
};
export type Outbox = { id: string; payload: Record<string, unknown>; fileIds: string[]; fingerprint: string; committed: boolean; text?: string };
export type ChatDraft = { session: string; files: DraftFile[]; text: string; outbox?: Outbox };
const DB = "chromaswarm-chat-drafts";
const STORE = "drafts";
export const newId = () => crypto.randomUUID().replaceAll("-", "");

async function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "session" });
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("Không mở được bản nháp. Hãy đóng tab cũ và thử lại."));
    request.onsuccess = () => resolve(request.result);
  });
}

export async function readDraft(session: string): Promise<ChatDraft> {
  const db = await open();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readonly");
      const request = tx.objectStore(STORE).get(session);
      tx.oncomplete = () => resolve(request.result ?? { session, files: [], text: "" });
      tx.onabort = () => reject(tx.error);
      tx.onerror = () => reject(tx.error);
    });
  } finally { db.close(); }
}

// Read and write in one transaction, so text edits cannot overwrite an incoming file save.
export async function editDraft(session: string, change: (d: ChatDraft) => ChatDraft): Promise<ChatDraft> {
  const db = await open();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      const get = store.get(session);
      let saved: ChatDraft;
      get.onsuccess = () => {
        try { saved = change(get.result ?? { session, files: [], text: "" }); store.put(saved); }
        catch (e) { tx.abort(); reject(e); }
      };
      tx.oncomplete = () => resolve(saved);
      tx.onabort = () => reject(tx.error ?? new Error("Không lưu được bản nháp trên trình duyệt."));
      tx.onerror = () => reject(tx.error);
    });
  } finally { db.close(); }
}
