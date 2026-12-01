"""Cloud uploads shared by Creative and Clone. No base64 in graph checkpoints.

Only committed database rows identify files used by the build. Original filenames never
become filesystem paths; media are validated before being served or exported.
"""
from __future__ import annotations

import hashlib
import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_FILES = 24
SAFE_SESSION = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
SAFE_ID = re.compile(r"^[a-f0-9]{32}$")
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".gif": "image/gif", ".avif": "image/avif", ".svg": "image/svg+xml",
         ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
         ".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain",
         ".csv": "text/plain", ".json": "text/plain"}
Role = Literal["image", "logo", "video", "document"]


class Attachment(BaseModel):
    id: str
    name: str
    filename: str
    kind: Role
    mime: str
    size: int
    submission_id: str = ""
    sha256: str = ""
    text: str = ""
    text_truncated: bool = False

    @property
    def public_path(self) -> str:
        return f"/media/{self.filename}"


def session_dir(root: Path, session: str) -> Path:
    if not SAFE_SESSION.fullmatch(session):
        raise ValueError("Mã phiên không hợp lệ.")
    folder = root / session
    if folder.is_symlink() or folder.resolve().parent != root.resolve():
        raise ValueError("Thư mục phiên không hợp lệ.")
    return folder


def _svg(data: bytes) -> bytes:
    if len(data) > 2 * 1024 * 1024 or re.search(br"<!\s*(?:DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("SVG không hợp lệ hoặc quá lớn (tối đa 2 MB).")
    try:
        node = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError("Không đọc được SVG.") from e
    allowed = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan",
               "defs", "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern", "use", "title", "desc"}
    if node.tag.split("}")[-1] != "svg":
        raise ValueError("File không phải SVG.")
    for el in node.iter():
        if el.tag.split("}")[-1] not in allowed:
            raise ValueError("SVG có script, nội dung nhúng hoặc thành phần không được hỗ trợ.")
        for key, value in el.attrib.items():
            local = key.split("}")[-1].lower()
            compact = re.sub(r"\s+", "", value).lower()
            if (local.startswith("on") or local == "base" or "javascript:" in compact or "@import" in compact or "\\" in compact
                    or (local in {"href", "src"} and not value.startswith("#"))
                    or any(not target.strip(" \"'").startswith("#") for target in re.findall(r"url\((.*?)\)", value, re.I))):
                raise ValueError("SVG không được chứa mã chạy hoặc liên kết bên ngoài.")
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(node, encoding="utf-8", xml_declaration=True)


def validate_file(name: str, data: bytes, role: str | None = None) -> tuple[bytes, str, str, Role, str, bool]:
    if not name or len(name) > 180 or any(c in name for c in ("/", "\\", "\x00", "\r", "\n")):
        raise ValueError("Tên file không hợp lệ.")
    ext = Path(name).suffix.lower()
    mime = TYPES.get(ext)
    if not mime:
        raise ValueError("Định dạng chưa hỗ trợ. Dùng ảnh, SVG, MP4/WebM/MOV, PDF, TXT, MD, CSV hoặc JSON.")
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValueError("File rỗng hoặc vượt quá 25 MB.")
    text, truncated = "", False
    if ext == ".svg":
        data = _svg(data)
    elif mime.startswith("image/"):
        valid = ((ext in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8\xff"))
                 or (ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
                 or (ext == ".gif" and data[:6] in (b"GIF87a", b"GIF89a"))
                 or (ext == ".webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP")
                 or (ext == ".avif" and data[4:8] == b"ftyp" and any(x in data[8:48] for x in (b"avif", b"avis"))))
        if not valid:
            raise ValueError("Nội dung ảnh không khớp định dạng file.")
    elif mime.startswith("video/"):
        valid = (data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:4096] if ext == ".webm" else
                 data[4:8] == b"ftyp" or (ext == ".mov" and data[4:8] in (b"moov", b"mdat", b"wide")))
        if not valid:
            raise ValueError("Nội dung video không khớp định dạng file.")
    elif ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("Nội dung file không phải PDF.")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise ValueError("Tệp văn bản cần mã hóa UTF-8.") from e
        if "\x00" in text:
            raise ValueError("Tệp văn bản chứa dữ liệu nhị phân.")
        truncated, text = len(text) > 16000, text[:16000]
    kind: Role = ("logo" if ext == ".svg" or re.search(r"(?:^|[ _.-])logo(?:[ _.-]|$)", name, re.I) else "image") if mime.startswith("image/") else ("video" if mime.startswith("video/") else "document")
    if role is not None:
        if role not in ("image", "logo", "video", "document") or (role in ("image", "logo")) != mime.startswith("image/") or (role == "video") != mime.startswith("video/"):
            raise ValueError("Vai trò tài nguyên không phù hợp định dạng file.")
        kind = role  # type: ignore[assignment]
    return data, ext, mime, kind, text, truncated


class AttachmentStore:
    def __init__(self, root: Path, session: str, repo=None):
        from chromaswarm.attachment_repository import repository
        session_dir(root, session)  # Validate the session, but never create a local upload directory.
        self.session = session
        self.repo = repo or repository()

    def list(self) -> list[Attachment]:
        return [Attachment.model_validate(r) for r in self.repo.list(self.session)]

    def get(self, id_: str) -> Attachment:
        row = next((r for r in self.list() if r.id == id_), None)
        if row is None:
            raise FileNotFoundError("Không tìm thấy file đính kèm.")
        return row

    def data(self, row: Attachment) -> bytes:
        data = self.repo.data(self.session, row.model_dump())
        if hashlib.sha256(data).hexdigest() != row.sha256:
            raise ValueError("File lưu trữ không khớp checksum.")
        return data

    def add(self, name: str, data: bytes, role: str | None = None,
            *, submission_id: str | None = None, id_: str | None = None) -> Attachment:
        data, ext, mime, kind, text, truncated = validate_file(name, data, role)
        direct = submission_id is None  # Used by tests/import tools; the HTTP API requires a send batch.
        mid, id_ = submission_id or uuid.uuid4().hex, id_ or uuid.uuid4().hex
        if not SAFE_ID.fullmatch(mid) or not SAFE_ID.fullmatch(id_):
            raise ValueError("Mã file/lần gửi không hợp lệ.")
        if direct:
            self.repo.begin(self.session, mid, {"type": "attachments"}, [id_])
        submission = self.repo.submission(self.session, mid)
        if id_ not in submission['expected_ids']:
            raise ValueError("File không thuộc lần gửi này.")
        row = Attachment(id=id_, filename=id_ + ext, name=name, mime=mime, kind=kind, size=len(data),
                         submission_id=mid, sha256=hashlib.sha256(data).hexdigest(), text=text, text_truncated=truncated)
        old = self.repo.find(self.session, id_)
        if old:
            if old != row.model_dump():
                raise ValueError("Mã file đã dùng cho nội dung khác.")
            return Attachment.model_validate(old)
        if submission['status'] != 'uploading':
            raise ValueError("Lần gửi đã được lưu, không nhận thêm file.")
        self.repo.put(self.session, mid, row.model_dump(), data)
        if direct:
            self.repo.commit(self.session, mid)
        return row

    def change_role(self, id_: str, role: str) -> Attachment:
        row = self.get(id_)
        kind = validate_file(row.name, self.data(row), role)[3]
        row = row.model_copy(update={"kind": kind})
        self.repo.update(self.session, row.model_dump())
        return row

    def remove(self, id_: str) -> None:
        self.repo.remove(self.session, self.get(id_).model_dump())


def apply_to_state(p, root: Path) -> None:
    """Called on a node copy, so attachments never bypass LangGraph's user interrupts."""
    from chromaswarm.state_machine.pipeline_state import Asset
    rows = AttachmentStore(root, p.session_id).list()
    p.attachments = [r.model_dump(exclude={"text"}) for r in rows]
    p.assets = [a for a in p.assets if not a.upload_id]
    remaining = 24000
    for row in rows:
        if row.text and remaining:
            excerpt = row.text[:remaining]
            p.assets.append(Asset(kind="copy", path_or_text=excerpt, note=f"Tệp đính kèm: {row.name}", upload_id=row.id))
            remaining -= len(excerpt)


def public_rows(store: AttachmentStore) -> list[dict]:
    return [r.model_dump(exclude={"text", "filename"}) for r in store.list()]
