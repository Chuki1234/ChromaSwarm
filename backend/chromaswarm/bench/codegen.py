"""The contestants: one brief, one Next.js page written by each model, one repair turn on a compile error.

Every model gets the same system prompt, the same screenshot tiles and the same DESIGN.md, with the same
settings (temperature, reasoning off where allowed, output budget). The answer must hold two fenced files:
`app/page.tsx` and `app/bench.css`. Generated code runs on this machine (next dev), so it is checked first:
only React / Next imports and the page's own CSS; no Node APIs, network calls or eval.
"""

from __future__ import annotations

import base64
import re
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from chromaswarm.agents.llm import Completion, LLMConfig, LLMError, OpenAICompatChat, is_openrouter, openrouter_catalogue
from chromaswarm.bench.refs import Ref, ref_dir

MODELS = {
    "sonnet": "anthropic/claude-sonnet-5.5",
    "qwen-max": "qwen/qwen3.8-max-0902",
    "qwen-flash": "qwen/qwen3.8-flash",
}
FILES = ("app/page.tsx", "app/bench.css")
MAX_OUTPUT = 32000
TEMPERATURE = 0.2
TIMEOUT = 600.0

SYSTEM = """You are a senior frontend engineer. Rebuild the reference web page shown in the screenshots as a
Next.js 16 App Router page. The goal is a 100% faithful clone of its interface at 1440px wide: the same sections in
the same order, the same layout, sizes, spacing, colours, typography, radii, visual weight and effects.

How the result is judged (every item is checked by measuring your page in a browser; all must pass):
- Every section of the brief exists, in order; its height within ±10% (at least ±48px); its top / bottom padding
  within ±16px.
- Every component DESIGN.md lists for a section exists (heading, text, link, button, image, input, card), paired by
  kind and place, at its x / y (±24px or ±3% / ±8%), width (±16px or ±15%) and, except text, height (±12px or ±25%);
  text size ±1px and the same weight step; text colour, button / card fill near-equal; radius ±2px.
- Every effect DESIGN.md lists for a section is really on the page (hover lift / zoom, reveal on scroll, stagger,
  parallax, marquee, sticky blurred header, underline links…), built with CSS / React only.
- Master QA passes: text contrast (WCAG), no horizontal scroll and no overlapping pieces at 1440 / 1024 / 768 /
  375px, tap targets ≥48px (and ≥8px apart) on phones, a visible focus style, no console errors.

You receive: the full-page screenshot of the reference at 1440px (in tiles, top to bottom) and its DESIGN.md
(every number in it was measured on the reference: colour / type tokens, spacing, components, and each section
with its frame, padding and components at their x, y, width and height).

Rules:
- Return exactly two files, each in its own fenced code block whose info string is the path:
  ```tsx app/page.tsx``` and ```css app/bench.css```. Nothing else is needed; explanations are ignored.
- app/page.tsx: the default export is the page. It must `import "./bench.css";`. You may add "use client" and use
  React state for interactions. Allowed imports: "react", "next/link", "next/font/google", and "./bench.css".
  No other packages, no Node APIs, no fetch, no eval. Fonts: next/font/google or an @import of Google Fonts in CSS.
- Wrap every section listed in the brief in an element with data-swarm-section="<id>", using the exact ids, in the
  listed order, one element per section. Inside, build the section's real structure (headings, text, buttons,
  links, inputs, images, cards).
- Pictures: use <img src="/placeholder.svg" alt="..."> sized exactly like the reference's picture. Do not
  reference any external image.
- Words: do not copy the reference's text. Write neutral sample text of about the same length in each place
  (DESIGN.md gives the character count of each text piece), so lines wrap the same way.
- Desktop (1440px) is what is measured; keep it usable down to 375px wide (no horizontal scroll)."""


@dataclass
class Generation:
    files: dict[str, str]
    usage: dict = field(default_factory=dict)  # prompt_tokens, completion_tokens, cost
    seconds: float = 0.0
    raw: str = ""
    error: str | None = None  # the answer had no usable page / broke the code rules


class ParseError(ValueError):
    pass


# ------------------------------------------------------------------ brief

def brief(ref: Ref) -> str:
    rows = "\n".join(f"{n}. id `{s.id}` · {s.name} ({s.structure}) · y {s.top}px · height {s.height}px"
                     for n, s in enumerate(ref.sections, 1))
    return (f"# Reference page\nPage height at 1440px: {ref.page_height}px.\n\n"
            f"## Sections, in order (wrap each in data-swarm-section=\"<id>\")\n{rows}\n\n"
            f"## DESIGN.md (measured on the reference)\n\n{ref.design_md}")


def images(ref: Ref, root: Path | None = None) -> list[str]:
    folder = ref_dir(ref.name) if root is None else ref_dir(ref.name, root)
    return ["data:image/jpeg;base64," + base64.b64encode((folder / t).read_bytes()).decode() for t in ref.tiles]


def improve_prompt(ref: Ref, files: dict[str, str], failed: list[str], qa: list[str], round_no: int) -> str:
    """A repair round towards 100%: the brief (text), what the measurement found different, the QA failures and
    the current code. No screenshots again: every differing item already states its target numbers."""
    code = "\n\n".join(f"```{'tsx' if p.endswith('tsx') else 'css'} {p}\n{c}\n```" for p, c in files.items())
    diffs = "\n".join(f"- {x}" for x in failed) or "- (none)"
    checks = "\n".join(f"- {x}" for x in qa) or "- (none)"
    return (f"Repair round {round_no}. Your page was measured against the reference. Fix every item below so the "
            "clone matches the reference 100%, without breaking what already matches. Return both files again, complete, "
            "in the same format (```tsx app/page.tsx``` and ```css app/bench.css```).\n\n"
            f"## Items that differ from DESIGN.md (reference value → your value)\n{diffs}\n\n"
            f"## Master QA failures\n{checks}\n\n## Your files\n{code}\n\n{brief(ref)}")


def repair_prompt(files: dict[str, str], error: str) -> str:
    code = "\n\n".join(f"```{'tsx' if p.endswith('tsx') else 'css'} {p}\n{c}\n```" for p, c in files.items())
    return ("Your page does not run. Fix it and return both files again, complete, in the same format "
            "(```tsx app/page.tsx``` and ```css app/bench.css```). Keep the design; only fix what breaks.\n\n"
            f"## Error\n```\n{error[:4000]}\n```\n\n## Your files\n{code}")


# ------------------------------------------------------------------ answer

_FENCE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)
_PATH = re.compile(r"(app/page\.tsx|app/bench\.css)")


def parse(text: str) -> dict[str, str]:
    """The two files out of a model answer. The path comes from the fence's info string, the line just before
    the fence, or the code's own first-line comment; else by language (tsx/jsx -> page, css -> stylesheet)."""
    files: dict[str, str] = {}
    for m in _FENCE.finditer(text or ""):
        info, body = m.group(1).strip(), m.group(2)
        before = text[max(0, m.start() - 120):m.start()].strip().splitlines()[-1:] or [""]
        first = body.lstrip().splitlines()[0] if body.strip() else ""
        hit = _PATH.search(info) or _PATH.search(before[0]) or _PATH.search(first)
        lang = info.split()[0].lower() if info else ""
        path = hit.group(1) if hit else ("app/page.tsx" if lang in ("tsx", "jsx", "typescript", "ts")
                                         else "app/bench.css" if lang == "css" else None)
        if path and path not in files:
            files[path] = body.rstrip() + "\n"
    if "app/page.tsx" not in files:
        raise ParseError("no app/page.tsx code block in the answer")
    files.setdefault("app/bench.css", "/* (no stylesheet returned) */\n")
    return files


_IMPORT = re.compile(r"""(?:^|\n)\s*import\s+(?:[^'";]*?\s+from\s+)?["']([^"']+)["']""")
ALLOWED = {"react", "next/link", "next/font/google", "./bench.css"}
FORBIDDEN = re.compile(r"\b(require\s*\(|process\.|child_process|eval\s*\(|new\s+Function|fetch\s*\(|"
                       r"XMLHttpRequest|WebSocket|import\s*\(|__dirname|globalThis\.process)")


def check_code(files: dict[str, str]) -> str | None:
    """None when the page only uses what the rules allow; else why it may not run here."""
    page = files.get("app/page.tsx", "")
    bad = sorted({m for m in _IMPORT.findall(page) if m not in ALLOWED})
    if bad:
        return f"imports not allowed: {', '.join(bad)} (only react, next/link, next/font/google, ./bench.css)"
    if m := FORBIDDEN.search(page):
        return f"code not allowed in the page: {m.group(0).strip()}"
    if re.search(r"url\(\s*['\"]?(https?:)?//(?!fonts\.(googleapis|gstatic)\.com)", files.get("app/bench.css", "")):
        return "external url() in the stylesheet (only Google Fonts are allowed)"
    return None


# ------------------------------------------------------------------ models

def chat_for(key: str, catalogue: dict | None = None) -> tuple[OpenAICompatChat, int, dict]:
    """The contestant's client (OpenRouter key from backend/.env), its output budget and its prices."""
    cfg = LLMConfig.from_env()
    if cfg is None or not is_openrouter(cfg.base_url):
        raise LLMError("the benchmark needs CHROMASWARM_LLM_BASE_URL=OpenRouter and a key in backend/.env")
    model = MODELS[key]
    catalogue = catalogue if catalogue is not None else openrouter_catalogue(cfg.base_url)
    meta = catalogue.get(model)
    if meta is None:
        raise LLMError(f"{model} is not in the OpenRouter catalogue")
    limit = (meta.get("top_provider") or {}).get("max_completion_tokens") or MAX_OUTPUT
    chat = OpenAICompatChat(replace(cfg, model=model, timeout=TIMEOUT), catalogue=catalogue)
    return chat, min(MAX_OUTPUT, int(limit)), meta.get("pricing") or {}


def cost(usage: dict, pricing: dict) -> float:
    """USD of one turn: OpenRouter's own figure when sent, else tokens × catalogue prices."""
    if isinstance(usage.get("cost"), (int, float)):
        return float(usage["cost"])
    return (usage.get("prompt_tokens", 0) * float(pricing.get("prompt", 0) or 0)
            + usage.get("completion_tokens", 0) * float(pricing.get("completion", 0) or 0))


def _turn(chat, user: str, imgs: list[str] | None, max_tokens: int) -> tuple[Completion, float]:
    t0 = time.monotonic()
    out = chat.complete(SYSTEM, user, images=imgs, max_tokens=max_tokens, temperature=TEMPERATURE)
    return out, time.monotonic() - t0


def _generation(out: Completion, seconds: float) -> Generation:
    try:
        files = parse(out.text)
    except ParseError as e:
        reason = f"{e}" + (" (answer cut off at the output limit)" if out.finish_reason == "length" else "")
        return Generation(files={}, usage=out.usage, seconds=seconds, raw=out.text, error=reason)
    return Generation(files=files, usage=out.usage, seconds=seconds, raw=out.text, error=check_code(files))


def generate(chat, ref: Ref, max_tokens: int, root: Path | None = None) -> Generation:
    out, seconds = _turn(chat, brief(ref), images(ref, root), max_tokens)
    return _generation(out, seconds)


def repair(chat, files: dict[str, str], error: str, max_tokens: int) -> Generation:
    out, seconds = _turn(chat, repair_prompt(files, error), None, max_tokens)
    return _generation(out, seconds)


def improve(chat, ref: Ref, files: dict[str, str], failed: list[str], qa: list[str], round_no: int,
            max_tokens: int) -> Generation:
    out, seconds = _turn(chat, improve_prompt(ref, files, failed, qa, round_no), None, max_tokens)
    return _generation(out, seconds)
