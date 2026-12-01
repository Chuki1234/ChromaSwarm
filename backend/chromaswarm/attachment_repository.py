"""Supabase is the source of truth. No upload or manifest is written to disk.

The in-memory implementation is an explicitly injected test double, never a runtime fallback.
"""
from __future__ import annotations

import copy
import os
import threading
from urllib.parse import quote

import httpx

BUCKET = "chat-attachments"


class StorageUnavailable(RuntimeError):
    pass


class SupabaseAttachments:
    def __init__(self, url=None, key=None, client=None):
        self.url = (os.environ.get("SUPABASE_URL", "") if url is None else url).rstrip("/")
        self.key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "") if key is None else key
        self.client = client or httpx.Client(timeout=60)
        self.cache: dict[str, list[dict]] = {}

    @property
    def enabled(self):
        return bool(self.url and self.key)

    def request(self, method, path, **kwargs):
        if not self.enabled:
            raise StorageUnavailable("Chưa cấu hình Supabase. Bản nháp vẫn được giữ trên trình duyệt.")
        headers = {"apikey": self.key, "Authorization": f"Bearer {self.key}", **kwargs.pop("headers", {})}
        try:
            r = self.client.request(method, self.url + path, headers=headers, **kwargs)
        except httpx.HTTPError as e:
            raise StorageUnavailable("Không kết nối được nơi lưu file. Bản nháp vẫn được giữ để gửi lại.") from e
        if not r.is_success:
            # Never return auth headers, URLs containing credentials, or arbitrary upstream bodies.
            if r.status_code < 500 and path.startswith("/rest/v1/rpc/"):
                message = r.json().get("message", "Không lưu được lần gửi.")
                raise ValueError(str(message)[:250])
            raise StorageUnavailable(f"Supabase không lưu/đọc được file (HTTP {r.status_code}). Hãy thử gửi lại.")
        return r

    def begin(self, sid, mid, payload, ids):
        return self.request("POST", "/rest/v1/rpc/begin_chat_submission",
                            json={"sid": sid, "mid": mid, "body": payload, "ids": ids}).json()

    def submission(self, sid, mid):
        rows = self.request("GET", "/rest/v1/chat_submissions", params={"session_id": "eq." + sid, "id": "eq." + mid}).json()
        if not rows:
            raise FileNotFoundError("Không có lần gửi này.")
        return rows[0]

    def commit(self, sid, mid):
        row = self.request("POST", "/rest/v1/rpc/commit_chat_submission", json={"sid": sid, "mid": mid}).json()
        self.cache.pop(sid, None)
        return row

    def list(self, sid):
        if not self.enabled:
            return []  # Offline graph sessions without files still work; uploads fail explicitly.
        if sid not in self.cache:
            rows = self.request("GET", "/rest/v1/chat_attachments", params={
                "select": "metadata,chat_submissions!inner(status)", "session_id": "eq." + sid,
                "chat_submissions.status": "neq.uploading", "order": "created_at.asc,id.asc"}).json()
            self.cache[sid] = [r["metadata"] for r in rows]
        return copy.deepcopy(self.cache[sid])

    def find(self, sid, id_):
        rows = self.request("GET", "/rest/v1/chat_attachments", params={"session_id": "eq." + sid, "id": "eq." + id_}).json()
        return rows[0]["metadata"] if rows else None

    def put(self, sid, mid, row, data):
        path = f"{sid}/{mid}/{row['filename']}"
        # The deterministic path makes retries safe after a lost storage response.
        endpoint = f"/storage/v1/object/{BUCKET}/{quote(path, safe='/')}"
        try:
            self.request("POST", endpoint, content=data,
                         headers={"Content-Type": row["mime"], "x-upsert": "false"})
        except StorageUnavailable:
            if self.request("GET", endpoint).content != data:
                raise StorageUnavailable("File tải lại không trùng bản nháp. Hãy chọn file lại.")
        self.request("POST", "/rest/v1/chat_attachments?on_conflict=session_id,id",
                     headers={"Prefer": "resolution=ignore-duplicates"},
                     json={"session_id": sid, "submission_id": mid, "id": row["id"], "metadata": row, "object_path": path})

    def data(self, sid, row):
        path = f"{sid}/{row['submission_id']}/{row['filename']}"
        return self.request("GET", f"/storage/v1/object/{BUCKET}/{quote(path, safe='/')}").content

    def abandon(self, sid, mid):
        if self.submission(sid, mid)['status'] != 'uploading':
            raise ValueError("Tin nhắn đã gửi không thể hủy như bản nháp.")
        rows = self.request("GET", "/rest/v1/chat_attachments", params={"session_id": "eq." + sid, "submission_id": "eq." + mid}).json()
        for row in rows:
            self.remove(sid, row['metadata'])
        self.request("DELETE", "/rest/v1/chat_submissions", params={"session_id": "eq." + sid, "id": "eq." + mid, "status": "eq.uploading"})

    def claim(self, sid, mid):
        rows = self.request("PATCH", "/rest/v1/chat_submissions", params={"session_id": "eq." + sid, "id": "eq." + mid,
                            "status": "eq.queued"}, json={"status": "processing"}, headers={"Prefer": "return=representation"}).json()
        return bool(rows)

    def finish(self, sid, mid, error=None):
        self.request("PATCH", "/rest/v1/chat_submissions", params={"session_id": "eq." + sid, "id": "eq." + mid},
                     json={"status": "error" if error else "done", "error": error})

    def update(self, sid, row):
        self.request("PATCH", "/rest/v1/chat_attachments", params={"session_id": "eq." + sid, "id": "eq." + row["id"]},
                     json={"metadata": row})
        self.cache.pop(sid, None)

    def remove(self, sid, row):
        path = f"{sid}/{row['submission_id']}/{row['filename']}"
        self.request("DELETE", f"/storage/v1/object/{BUCKET}", json={"prefixes": [path]})
        self.request("DELETE", "/rest/v1/chat_attachments", params={"session_id": "eq." + sid, "id": "eq." + row["id"]})
        self.cache.pop(sid, None)


class MemoryAttachments:
    """Offline tests only; same visibility, idempotency, quotas and byte transport contract."""
    enabled = True

    def __init__(self):
        self.messages, self.files, self.blobs = {}, {}, {}
        self.lock = threading.RLock()

    def begin(self, sid, mid, payload, ids):
        with self.lock:
            key = (sid, mid)
            old = self.messages.get(key)
            if old and (old["payload"] != payload or old["expected_ids"] != ids):
                raise ValueError("Mã lần gửi đã dùng cho nội dung khác")
            if not old:
                self.messages[key] = dict(session_id=sid, id=mid, payload=copy.deepcopy(payload), expected_ids=ids, status="uploading", error=None)
            return copy.deepcopy(self.messages[key])

    def submission(self, sid, mid):
        if (sid, mid) not in self.messages:
            raise FileNotFoundError("Không có lần gửi này.")
        return copy.deepcopy(self.messages[sid, mid])

    def list(self, sid):
        return [copy.deepcopy(r) for (s, _), r in self.files.items()
                if s == sid and self.messages[s, r['submission_id']]['status'] != 'uploading']

    def find(self, sid, id_):
        return copy.deepcopy(self.files.get((sid, id_)))

    def put(self, sid, mid, row, data):
        self.files[sid, row['id']] = copy.deepcopy(row)
        self.blobs[sid, row['id']] = bytes(data)

    def data(self, sid, row):
        return self.blobs[sid, row['id']]

    def commit(self, sid, mid):
        from chromaswarm.attachments import MAX_FILES, MAX_TOTAL_BYTES
        with self.lock:
            m = self.messages[sid, mid]
            if m['status'] == 'uploading':
                if any((sid, id_) not in self.files for id_ in m['expected_ids']):
                    raise ValueError("Chưa tải lên đủ file, hãy gửi lại")
                rows = self.list(sid) + [r for (s, _), r in self.files.items() if s == sid and r['submission_id'] == mid]
                if len(rows) > MAX_FILES or sum(r['size'] for r in rows) > MAX_TOTAL_BYTES:
                    raise ValueError("Mỗi phiên tối đa 24 file và tổng dung lượng 100 MB.")
                m['status'] = 'queued'
            return copy.deepcopy(m)

    def abandon(self, sid, mid):
        if self.submission(sid, mid)['status'] != 'uploading':
            raise ValueError("Tin nhắn đã gửi không thể hủy như bản nháp.")
        for (s, _), row in list(self.files.items()):
            if s == sid and row['submission_id'] == mid:
                self.remove(sid, row)
        self.messages.pop((sid, mid))

    def claim(self, sid, mid):
        with self.lock:
            m = self.messages[sid, mid]
            if m['status'] != 'queued':
                return False
            m['status'] = 'processing'
            return True

    def finish(self, sid, mid, error=None):
        self.messages[sid, mid].update(status='error' if error else 'done', error=error)

    def update(self, sid, row):
        self.files[sid, row['id']] = copy.deepcopy(row)

    def remove(self, sid, row):
        self.files.pop((sid, row['id']), None)
        self.blobs.pop((sid, row['id']), None)


_repository = None


def repository():
    global _repository
    if _repository is None:
        _repository = SupabaseAttachments()
    return _repository
