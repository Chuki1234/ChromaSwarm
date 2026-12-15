"""Capture a rendered document and its public browser resources, like saving DevTools' DOM/network output.

This is a frontend bundle, not server source code. Missing resources are explicit in the manifest.
No authentication cookies, authorization headers, browser storage or credentials are exported.
An explicitly selected public experience option may be recomposed locally; no cookie jar is copied.

Where a file is saved is where the rebuilt app serves it:
* the page's own origin, a plain path: `root/<path>` → `/<path>`, so the original scripts find their files
  exactly where they look for them (also paths they put together at run time) and are not rewritten;
* anything else (other hosts, query strings, paths the dev server owns): `assets/…` → `/reference/assets/…`,
  with the references to it rewritten.
The scripts then run and may redraw the page, dropping the `data-swarm-section` marks: `SECTIONS_JS`, added to
the saved page, puts them back.
"""
from __future__ import annotations

import contextlib
import asyncio
import hashlib
import base64
import json
import logging
import mimetypes
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

from chromaswarm.clone.browser import launch_chromium
from playwright.async_api import async_playwright

from chromaswarm import frame
from chromaswarm.playwright_engine.style_dna_scraper import SETTLE_JS

PREFIX = '/reference/'
log = logging.getLogger(__name__)
ROOT_DIR = 'root'
PLAIN = re.compile(r'^[A-Za-z0-9._~@-]+$')
UNSAFE = re.compile(r'[^A-Za-z0-9._~@-]+')
OWNED = {'_next', 'reference', '__nextjs'}  # first path segments the rebuilt app serves itself
URLS = re.compile(r'''url\(\s*["']?([^"')]+)["']?\s*\)|@import\s+["']([^"']+)["']''', re.I)
IMPORTS = re.compile(r'''(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s*)["']([^"']+)["']''')
MAX_FILE = 50 * 1024 * 1024
MAX_TOTAL = 250 * 1024 * 1024
MAX_FILES = 1000
MAX_LINKED = 8  # pages the cloned page leads to, opened only to save the files they ask for
CANVAS_FALLBACK_SECONDS = 12  # optional stills must not wait for endlessly moving/hidden canvases
LINKED_TYPES = {'script', 'stylesheet', 'image', 'font', 'media'}  # files, never the data an API answers
FETCH_ASSET = re.compile(r'\.(js|mjs|splinecode|glb|gltf|bin|ktx2?|basis|hdr|exr|wasm|lottie|svg|png|jpe?g|webp|avif|gif|woff2?|ttf|glsl|vert|frag|wgsl|mp3|wav|ogg|oga|m4a|aac|flac|mp4|webm|m3u8|ts)$', re.I)


def record_source_responses(page) -> None:
    """Attach before navigation: retain the actual frontend bytes negotiated by the browser.

    Re-fetching an optimized image with APIRequestContext's Accept:*/* can return JPEG while the browser
    got AVIF at that same URL. That changes rendered pixels, alpha matting and measured silhouettes.
    Never retain API payloads, cookies or authorization headers. Partial video responses are re-fetched.
    """
    cache = {'bodies': {}, 'bytes': 0, 'pending': set(), 'image_accept': None,
             'document': None, 'document_request': None, 'backend_reads': set(),
             'requests': set(), 'activity': time.monotonic()}
    page._cs_source_capture = cache

    async def save(response):
        request = response.request
        path = urlsplit(response.url).path
        mime = response.headers.get('content-type', '').split(';')[0]
        if (request.method == 'GET' and request.resource_type in ('fetch','xhr') and path.startswith('/api/')
                and urlsplit(response.url).netloc == urlsplit(page.url).netloc):
            cache['backend_reads'].add(path)  # dependency metadata only, never API response data
        if request.resource_type == 'document' and request.frame == page.main_frame:
            cache['document_request'] = request
            if response.status == 200 and mime == 'text/html':
                try:
                    data = await response.body()
                    if len(data) <= MAX_FILE and cache['document_request'] is request:
                        cache['document'] = (response.url, data.decode('utf-8'))
                except Exception:
                    pass
            return
        if request.method!='GET':
            return
        json_read=request.resource_type in ('fetch','xhr') and (path.endswith('.json') or mime=='application/json' or mime.endswith('+json'))
        asset_json = json_read and '/api/' not in path
        if response.status != 200 or not (request.resource_type in LINKED_TYPES or FETCH_ASSET.search(path)
                                           or mime.startswith(('image/','font/','audio/','video/')) or asset_json):
            return
        if request.resource_type == 'image':
            cache['image_accept'] = request.headers.get('accept') or cache['image_accept']
        try:
            if int(response.headers.get('content-length') or 0) > MAX_FILE or cache['bytes'] >= MAX_TOTAL:
                return
            data = await response.body()
            if len(data) > MAX_FILE or cache['bytes'] + len(data) > MAX_TOTAL:
                return
            if asset_json:
                doc = json.loads(data)
                if not isinstance(doc, dict) or not (all(k in doc for k in ('layers','fr','w','h'))
                     or isinstance(doc.get('asset'),dict) and doc['asset'].get('version')
                     or isinstance(doc.get('metadata'),dict) and doc['metadata'].get('type') in ('Object','Geometry')):
                    if urlsplit(response.url).netloc==urlsplit(page.url).netloc:
                        cache['backend_reads'].add(path)  # extensionless flags/config/API: metadata only
                    return  # Lottie/glTF/Three assets only, not arbitrary JSON API data
            key = response.url.split('#')[0]
            previous = cache['bodies'].get(key)
            cache['bytes'] += len(data) - (len(previous[0]) if previous else 0)
            cache['bodies'][key] = (data, mime)
        except Exception:
            pass  # unloaded/streaming responses remain explicit fetches in capture_source

    def queue(response):
        cache['activity'] = time.monotonic()
        task = asyncio.create_task(save(response))
        cache['pending'].add(task)
        task.add_done_callback(cache['pending'].discard)
    page.on('response', queue)
    def requested(request):
        path = urlsplit(request.url).path
        if request.resource_type in LINKED_TYPES or FETCH_ASSET.search(path):
            cache['requests'].add(request)
            cache['activity'] = time.monotonic()
    def finished(request):
        cache['requests'].discard(request)
        cache['activity'] = time.monotonic()
    page.on('request', requested)
    page.on('requestfinished', finished)
    page.on('requestfailed', finished)


async def drain_source_responses(page, timeout: float = 5) -> dict:
    """Allow click-triggered requests to start and bodies to finish, without waiting on endless APIs.

    Playwright's cached ``networkidle`` load state can already be satisfied when a click resolves.
    Waiting only on response tasks at that instant misses requests whose response has not arrived yet.
    """
    cache = getattr(page, '_cs_source_capture', {})
    deadline = time.monotonic() + timeout
    earliest = time.monotonic() + .3
    while time.monotonic() < deadline:
        await asyncio.sleep(.05)
        if (time.monotonic() >= earliest and not cache.get('requests') and not cache.get('pending')
                and time.monotonic() - cache.get('activity', 0) >= .2):
            break
    return cache


def saved_segment(part: str) -> str:
    """One folder or file name that reads the same on disk and in an address. The server decodes an address
    before it looks for the file, so a name holding "%40" is never found; "@" and "~" stay as they are."""
    if PLAIN.match(part):
        return part
    suffix = Path(part).suffix
    if not PLAIN.match(suffix):
        suffix = ''
    stem = UNSAFE.sub('_', part.removesuffix(suffix))[:80]
    return f'{stem}-{hashlib.sha256(part.encode()).hexdigest()[:8]}{suffix}'


def asset_name(url: str) -> str:
    u = urlsplit(url)
    host = hashlib.sha256(f'{u.scheme}://{u.netloc}'.encode()).hexdigest()[:12]
    parts = [saved_segment(p) for p in u.path.split('/') if p and p not in ('.', '..')]
    path = '/'.join(parts) or 'index'
    if u.query:
        path += '-' + hashlib.sha256(u.query.encode()).hexdigest()[:12] + Path(path).suffix
    return f'assets/{host}/{path}'


def root_path(url: str, page_url: str) -> str | None:
    """The path a file of the page's own origin keeps in the rebuilt app, or None when it cannot keep it."""
    u, page = urlsplit(url), urlsplit(page_url)
    # Next's dpl parameter is a deployment cache key, not a distinct public asset route.
    # Preserve real image-transform/content query parameters under their hashed addresses.
    if (u.scheme, u.netloc) != (page.scheme, page.netloc) or (u.query and
            any(key!='dpl'for key,_ in parse_qsl(u.query,keep_blank_values=True))):
        return None
    parts = [p for p in u.path.split('/') if p]
    if not parts or u.path.endswith('/') or parts[0] in OWNED or '.' not in parts[-1]:
        return None
    if any(p in ('.', '..') or not PLAIN.match(p) for p in parts):
        return None
    return '/'.join(parts)


def local_url(name: str) -> str:
    """The address the rebuilt app serves a saved file at."""
    return '/' + name[len(ROOT_DIR) + 1:] if name.startswith(ROOT_DIR + '/') else PREFIX + name


def script_prefixes(mapping: dict[str, str]) -> dict[tuple[str, str], str]:
    """Relocate bundle folders, never a public folder with files kept at their original addresses.

    A query-bearing /static/file is saved under assets/, but that does not mean /static/cube.splinecode
    moved too. Rewriting that whole folder breaks scene loads and URLs assembled by the source runtime.
    """
    kept = set()
    prefixes = {}
    for url, name in mapping.items():
        u = urlsplit(url)
        first = u.path.strip('/').split('/')[0]
        if '/' not in u.path.strip('/') or not first:
            continue
        key = (f'{u.scheme}://{u.netloc}', '/' + first + '/')
        if name.startswith(ROOT_DIR + '/'):
            kept.add(key)
        else:
            prefixes[key] = PREFIX + '/'.join(name.split('/')[:3]) + '/'
    return {k: v for k, v in prefixes.items() if k not in kept}


def rewrite_imports(text: str, url: str, mapping: dict[str, str]) -> str:
    """Point a script's imports at the saved files; an import that already resolves there is left as written."""
    def sub(m):
        spec = m.group(1)
        absolute = urljoin(url, spec)
        if absolute not in mapping:
            return m.group(0)
        target = local_url(mapping[absolute])
        if spec.startswith(('.', '/')) and urljoin(local_url(mapping[url]), spec) == target:
            return m.group(0)
        return m.group(0).replace(spec, target)
    return IMPORTS.sub(sub, text)


def rewrite_css(text: str, base: str, mapping: dict[str, str]) -> str:
    def sub(m):
        raw = m.group(1) or m.group(2)
        if raw.startswith(('data:', '#', 'blob:')):
            return m.group(0)
        absolute = urljoin(base, raw)
        target = local_url(mapping[absolute]) if absolute in mapping else absolute
        return f'url("{target}")' if m.group(1) else f'@import "{target}"'
    return URLS.sub(sub, text)


def rewrite_next_flight(html: str, prefixes: dict[str, str]) -> str:
    """Relocate literal Next Flight data without corrupting UTF-8 length-prefixed text rows.

    Replacing a path inside a T row changes its declared byte count. React then consumes the next
    row as part of that text and reports a closed connection even though every script loaded.
    Parse JSON literals only; never evaluate source JavaScript. A row can span several push scripts.
    """
    chunks = []
    for script in re.finditer(r'<script\b[^>]*>(.*?)</script\s*>', html, re.I | re.S):
        literal = re.fullmatch(r'\s*self\.__next_f\.push\((\[.*\])\)\s*;?\s*', script[1], re.S)
        if not literal:
            continue
        try:
            row = json.loads(literal[1])
        except (ValueError, TypeError):
            continue
        if isinstance(row, list) and len(row)==2 and row[0] in (1,3) and isinstance(row[1], str):
            chunks.append((script, row))
    if not chunks or not prefixes:
        return html
    def relocate(text):
        for before, after in prefixes.items():
            text = text.replace('"'+before, '"'+after).replace("'"+before, "'"+after).replace('`'+before, '`'+after)
        return text
    binary = any(row[0]==3 for _,row in chunks)
    data = b''.join(row[1].encode('utf-8') if row[0]==1 else base64.b64decode(row[1],validate=True)
                    for _,row in chunks)
    output, pos = [], 0
    header_pattern = re.compile(rb'([0-9a-f]*):')  # resource hints have an empty id, e.g. :HL[…]
    length_tags = {bytes((tag,)) for tag in b'TAOobUSsLlGgMmV'}
    length_pattern = re.compile(rb'([TAOobUSsLlGgMmV])([0-9a-f]+),')
    while pos < len(data):
        header = header_pattern.match(data, pos)
        if header is None:
            raise ValueError('Không xác nhận được framing của Next Flight; chưa xuất bootstrap bị thay đổi.')
        start = header.end()
        if data[start:start+1] in length_tags:
            length = length_pattern.match(data, start)
            if length is None:
                raise ValueError('Next Flight text row thiếu byte length hợp lệ.')
            content = length.end()
            end = content+int(length[2],16)
            if end > len(data):
                raise ValueError('Next Flight bootstrap chưa đầy đủ; không dùng stream bị cắt.')
            if length[1]==b'T':
                rewritten = relocate(data[content:end].decode('utf-8')).encode('utf-8')
                output.append(header[0]+b'T'+format(len(rewritten),'x').encode()+b','+rewritten)
            else:
                output.append(data[pos:end])  # typed-array/ArrayBuffer bytes are opaque, not URL text
        else:
            newline = data.find(b'\n', start)
            end = newline+1 if newline >= 0 else len(data)
            output.append(relocate(data[pos:end].decode('utf-8')).encode('utf-8'))
        pos = end
    # Push the complete preserved stream once; later original push positions remain empty pushes.
    # Splitting rewritten UTF-8/surrogate pairs at the old byte boundaries would corrupt the stream.
    payload = b''.join(output)
    rewritten = base64.b64encode(payload).decode('ascii') if binary else payload.decode('utf-8')
    replacements = {}
    for index, (script, row) in enumerate(chunks):
        row[:] = [3 if binary else 1, rewritten if index == 0 else '']
        body = 'self.__next_f.push('+json.dumps(row, ensure_ascii=False, separators=(',',':')).replace('<','\\u003c')+')'
        replacements[script.start(1)] = body
    for script, _ in reversed(chunks):
        html = html[:script.start(1)]+replacements[script.start(1)]+html[script.end(1):]
    return html


def rewrite_scene_asset(data: bytes, url: str, mapping: dict[str, str]) -> bytes:
    """glTF/Lottie/Three JSON can name buffers and textures by absolute or relative URL."""
    try:
        doc = json.loads(data)
    except (ValueError, UnicodeError):
        return data
    if not isinstance(doc, dict) or not (all(k in doc for k in ('layers','fr','w','h'))
        or isinstance(doc.get('asset'),dict) and doc['asset'].get('version')
        or isinstance(doc.get('metadata'),dict) and doc['metadata'].get('type') in ('Object','Geometry')):
        return data
    def walk(value):
        if isinstance(value, str):
            resolved = urljoin(url, value)
            return local_url(mapping[resolved]) if resolved in mapping else value
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value
    return json.dumps(walk(doc), ensure_ascii=False).encode()


# Added to the saved page. A mark goes back on the element at its recorded place (checked by tag, and by height
# at the captured width); once the page has had time to draw, a section that moved is found by its box.
SECTIONS_JS = r"""(marks, width) => {
  const at = path => path.reduce((e, i) => e && e.children[i], document.body);
  const cost = (e, b) => { const r = e.getBoundingClientRect(); if (!r.width || !r.height) return Infinity;
    return Math.abs(r.top + scrollY - b.top) + Math.abs(r.height - b.height) + Math.abs(r.width - b.width) + Math.abs(r.left - b.left); };
  let drawn = false, waiting = false;
  const mark = () => {
    waiting = false;
    for (const s of marks) {
      if (document.querySelector(`[data-swarm-section="${s.id}"]`)) continue;
      let e = at(s.path);
      if (!e || e.tagName !== s.tag || e.hasAttribute('data-swarm-section')
          || innerWidth === width && Math.abs(e.getBoundingClientRect().height - s.box.height) > Math.max(48, s.box.height * .25)) {
        e = null;
        if (drawn && innerWidth === width) {
          let best = Math.max(120, s.box.height * .25);
          for (const c of document.querySelectorAll('section,header,footer,main,div,nav,article')) {
            const d = c.hasAttribute('data-swarm-section') ? Infinity : cost(c, s.box);
            if (d < best) { best = d; e = c; }
          }
        }
      }
      if (e) e.setAttribute('data-swarm-section', s.id);
    }
  };
  const soon = () => { if (!waiting) { waiting = true; setTimeout(mark, 100); } };
  new MutationObserver(soon).observe(document.documentElement, { childList: true, subtree: true });
  addEventListener('load', soon);
  for (const ms of [2500, 6000]) setTimeout(() => { drawn = true; mark(); }, ms);
}"""


def manifest_files(data: bytes, url: str) -> list[str]:
    """The pictures a web app manifest names (icons, screenshots, shortcut icons)."""
    try:
        m = json.loads(data)
        entries = [*m.get('icons', []), *m.get('screenshots', []),
                   *(i for s in m.get('shortcuts', []) for i in s.get('icons', []))]
        return [urljoin(url, e['src']) for e in entries if isinstance(e, dict) and e.get('src')]
    except (ValueError, TypeError, AttributeError):
        return []


async def merge_runtime_assets(page, out: Path) -> dict:
    """Keep new public frontend responses discovered by real interactions, without touching app code.

    B11 sends the build back through B8-B10 when this adds resources. Existing source bytes are never
    replaced and API payloads never enter the capture cache. The generated preview is not patched.
    """
    manifest_path = out / 'SOURCE_MANIFEST.json'
    if not manifest_path.is_file():
        return {'added':0,'files':[]}
    cache = await drain_source_responses(page)
    manifest = json.loads(manifest_path.read_text())
    mapping = {r['url']:r['file']for r in manifest['resources']}
    new = []
    planned_bytes = manifest['bytes']
    for url, (data,mime) in cache.get('bodies', {}).items():
        if url in mapping or len(mapping)>=MAX_FILES or len(data)>MAX_FILE or planned_bytes+len(data)>MAX_TOTAL:
            continue
        kept = root_path(url, manifest['url'])
        name = f'{ROOT_DIR}/{kept}' if kept else asset_name(url)
        if not Path(name).suffix:
            name += mimetypes.guess_extension(mime) or '.bin'
        if (out / name).exists():
            continue
        mapping[url] = name
        new.append((url,name,data,mime))
        planned_bytes += len(data)
    prefixes = script_prefixes(mapping)
    added = []
    for url,name,data,mime in new:
        if urlsplit(url).path.endswith(('.gltf','.json')):
            data = rewrite_scene_asset(data,url,mapping)
        elif 'css' in mime:
            data = rewrite_css(data.decode('utf-8'),url,mapping).encode()
        elif 'javascript' in mime or urlsplit(url).path.endswith(('.js','.mjs')):
            text = rewrite_imports(data.decode('utf-8'),url,mapping)
            origin = f'{urlsplit(url).scheme}://{urlsplit(url).netloc}'
            for (host,prefix),local in prefixes.items():
                if host==origin:
                    for quote in ('"',"'",'`'):
                        text = text.replace(quote+prefix,quote+local)
            data = text.encode()
        target = out / name
        if target.exists():
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        manifest['bytes'] += len(data)
        manifest['resources'].append({'url':url,'file':name,'mime':mime})
        added.append(name)
    manifest['assets'] = len(manifest['resources'])
    manifest['backend_reads'] = sorted(set(manifest.get('backend_reads', [])) | cache.get('backend_reads',set()))
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return {'added':len(added),'files':added,'assets':manifest['assets'],'bytes':manifest['bytes']}


async def capture_source(page, out: Path, boxes: dict[str, dict], *, experience: dict | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    base = page.url
    cache = getattr(page, '_cs_source_capture', {})
    if cache.get('pending'):
        await asyncio.wait(list(cache['pending']), timeout=5)
    resources = await page.evaluate(r'''() => {
      const urls=new Set(performance.getEntriesByType('resource').filter(r=>['link','script','img','css','video','audio'].includes(r.initiatorType)
        || /\.(js|mjs|splinecode|glb|gltf|bin|ktx2?|hdr|exr|mp3|wav|ogg|oga|m4a|aac|flac|mp4|webm|m3u8|ts)(\?|$)/i.test(new URL(r.name,location.href).pathname)).map(r=>r.name));
      for(const e of document.querySelectorAll('[src],[srcset],[imagesrcset],link[href],video[poster]')){
        if(e.src)urls.add(e.src); if(e.currentSrc)urls.add(e.currentSrc); if(e.poster)urls.add(e.poster);
        if(e.tagName==='LINK' && /stylesheet|icon|preload|modulepreload|manifest/.test(e.rel))urls.add(e.href);
        const srcset=e.srcset || e.getAttribute('imagesrcset');
        if(srcset && !srcset.startsWith('data:'))for(const v of srcset.split(','))urls.add(new URL(v.trim().split(/\s+/)[0],document.baseURI).href);
      }
      const sheets=[...document.styleSheets,...document.adoptedStyleSheets];
      const inline=sheets.filter(s=>!s.href && (!s.ownerNode || s.ownerNode.tagName!=='STYLE')).map(s=>{try{return [...s.cssRules].map(r=>r.cssText).join('\n');}catch{return '';}});
      const css=[...document.querySelectorAll('style')].map(s=>s.textContent).join('\n');
      const manifests=[...document.querySelectorAll('link[rel="manifest"]')].map(e=>e.href);
      const images=new Set();for(const e of document.querySelectorAll('img,link[as="image"]')){
        for(const v of [e.src,e.currentSrc,e.href])if(v)images.add(new URL(v,document.baseURI).href);
        const srcset=e.srcset || e.getAttribute('imagesrcset') || '';
        if(!srcset.startsWith('data:'))for(const v of srcset.split(','))if(v.trim())images.add(new URL(v.trim().split(/\s+/)[0],document.baseURI).href);
      }
      return {manifests,urls:[...urls],images:[...images],inline,css,shadow:!![...document.querySelectorAll('*')].find(e=>e.shadowRoot),frames:document.querySelectorAll('iframe').length};
    }''')
    pending = list(resources['urls'])
    pending.extend(cache.get('bodies', {}))  # textures/shaders/Lottie/glTF fetched outside DOM/CSS URLs
    pending += [urljoin(base, m.group(1) or m.group(2)) for m in URLS.finditer(resources['css'] + '\n' + '\n'.join(resources['inline']))]
    mapping, bodies, failures, seen = {}, {}, [], set()
    total = 0

    async def fetch(url):
        captured = cache.get('bodies', {}).get(url)
        if captured:
            return captured
        log.debug('Fetching frontend resource %s', url)
        headers = {'Accept': cache.get('image_accept') or 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8'} if url in resources['images'] else {}
        response = await page.context.request.get(url, timeout=20000, headers=headers)
        try:
            if not response.ok:
                raise ValueError(f'HTTP {response.status}')
            if int(response.headers.get('content-length') or 0) > MAX_FILE:
                raise ValueError('resource byte budget exceeded')
            return await response.body(), response.headers.get('content-type', '').split(';')[0]
        finally:
            await response.dispose()

    while pending and len(seen) < MAX_FILES:
        # Bounded batches keep one slow font/media URL from serialising every other download.
        # Commit in discovery order so byte/count budgets remain deterministic.
        batch = []
        while pending and len(batch)<4 and len(seen)<MAX_FILES:
            url = pending.pop(0).split('#')[0]
            if url in seen or urlsplit(url).scheme not in ('http', 'https'):
                continue
            seen.add(url)
            batch.append(url)
        fetched = await asyncio.gather(*(fetch(url) for url in batch), return_exceptions=True)
        for url, result in zip(batch, fetched):
            try:
                if isinstance(result, BaseException):
                    raise result
                data, mime = result
                if len(data) > MAX_FILE or total + len(data) > MAX_TOTAL:
                    raise ValueError('resource byte budget exceeded')
                kept = root_path(url, base)
                name = f'{ROOT_DIR}/{kept}' if kept else asset_name(url)
                # A URL without an extension (font/style APIs, optimized images) still needs its correct MIME on disk.
                if not Path(name).suffix:
                    name += mimetypes.guess_extension(mime) or '.bin'
                mapping[url] = name
                bodies[url] = (data, mime)
                total += len(data)
                if url in resources['manifests']:
                    pending.extend(manifest_files(data, url))  # a visible browser loads these although the page never does
                elif 'css' in mime or urlsplit(url).path.endswith('.css'):
                    pending.extend(urljoin(url, m.group(1) or m.group(2)) for m in URLS.finditer(data.decode('utf-8', errors='replace')))
                elif 'javascript' in mime or urlsplit(url).path.endswith(('.js', '.mjs')):
                    pending.extend(urljoin(url, m.group(1)) for m in IMPORTS.finditer(data.decode('utf-8', errors='replace')) if m.group(1).startswith(('.', '/', 'http')))
            except Exception as exc:
                failures.append({'url': url, 'reason': str(exc)[:180]})
    for url in pending:
        if url not in seen and urlsplit(url).scheme in ('http', 'https'):
            failures.append({'url': url, 'reason': 'resource count budget exceeded'})
    # Bundles with root-relative public paths (e.g. Webpack/Next chunks) retain their folder structure locally.
    root_prefixes = script_prefixes(mapping)
    for url, (data, mime) in bodies.items():
        if urlsplit(url).path.endswith(('.gltf','.json')):
            data = rewrite_scene_asset(data, url, mapping)
        elif 'css' in mime or urlsplit(url).path.endswith('.css'):
            data = rewrite_css(data.decode('utf-8', errors='replace'), url, mapping).encode()
        elif 'javascript' in mime or urlsplit(url).path.endswith(('.js', '.mjs')):
            text = rewrite_imports(data.decode('utf-8', errors='replace'), url, mapping)
            origin = f'{urlsplit(url).scheme}://{urlsplit(url).netloc}'
            for (host, prefix), local in root_prefixes.items():
                if host == origin:
                    text = text.replace('"' + prefix, '"' + local).replace("'" + prefix, "'" + local).replace('`' + prefix, '`' + local)
            data = text.encode()
        target = out / mapping[url]
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError as exc:  # one address is both a file and a folder: keep it under its hashed name
            mapping[url] = asset_name(url)
            target = out / mapping[url]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            failures.append({'url': url, 'reason': f'saved under another name: {str(exc)[:120]}'})
    # Canvas pixels provide a fallback if its source JS cannot re-create a GPU/server-dependent scene.
    canvases = []
    canvas_deadline = time.monotonic() + CANVAS_FALLBACK_SECONDS
    # Handles keep identity if React removes a canvas mid-capture. nth() locators would instead wait
    # for a now-missing index or capture another canvas which moved into that index.
    for i, canvas in enumerate(await page.query_selector_all('canvas')):
        try:
            left = canvas_deadline-time.monotonic()
            if left <= 0:
                raise ValueError('optional canvas fallback time budget exceeded')
            name = f'canvas-{i}.png'
            async with asyncio.timeout(min(3, left)):
              still = await canvas.evaluate(r'''(e,key) => {
              if(!e.isConnected)return {skip:'canvas was detached during capture'};
              e.setAttribute('data-cs-fallback',key);
              const r=e.getBoundingClientRect();
              if(!r.width||!r.height||!e.width||!e.height||!e.checkVisibility({opacityProperty:true,visibilityProperty:true}))
                return {skip:'canvas is hidden or empty'};
              if(e.width*e.height>16777216)return {skip:'canvas pixel budget exceeded'};
              // Read a 2D buffer directly; it needs neither scrolling nor a stable animation frame.
              try {if(e.getContext('2d'))return {png:e.toDataURL('image/png')}}catch{}
              if(r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight)
                return {skip:'GPU canvas outside viewport; its runtime/assets are retained'};
              return {clip:{x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height}};
            }''', str(i))
            if still.get('skip'):
                raise ValueError(still['skip'])
            if still.get('png'):
                (out / name).write_bytes(base64.b64decode(still['png'].split(',', 1)[1]))
            else:
                left = canvas_deadline-time.monotonic()
                if left <= 0:
                    raise ValueError('optional canvas fallback time budget exceeded')
                # Page capture samples the compositor now. Locator.screenshot waits for stable bounds
                # and scrolls the canvas, which can never settle for an animated fixed-position scene.
                await page.screenshot(path=str(out / name), clip=still['clip'], animations='allow',
                                      timeout=min(3000, left*1000))
            canvases.append({'index': i, 'key':str(i), 'src': PREFIX + name})
        except Exception as exc:
            reason = 'optional canvas fallback timed out' if isinstance(exc, TimeoutError) else str(exc) or type(exc).__name__
            failures.append({'url': f'canvas:{i}', 'reason': reason[:180]})
    # A hydrated canvas is not server HTML. Bootstrapping it again can play the entrance twice and
    # restart the scene at a different scale/phase. Prefer the original SSR bootstrap only when it
    # contains the same headline and all of its entry scripts were captured. Empty client-only shells
    # retain the rendered snapshot (their content may otherwise depend on an unavailable API).
    bootstrap = None
    with contextlib.suppress(Exception):
        # Keep the browser's actual SSR response, including completed streamed bootstrap data.
        # Refetches can be challenged or choose another experience despite identical public URLs.
        captured = getattr(page, '_cs_source_capture', {}).get('document')
        candidate = captured[1] if captured and captured[0] == base else None
        if candidate is None:
            response = await page.context.request.get(base, timeout=15000)
            try:
                if response.ok and 'text/html' in response.headers.get('content-type', ''):
                    candidate = await response.text()
            finally:
                await response.dispose()
        if candidate:
            if len(candidate.encode()) <= MAX_FILE:
                bootstrap = await page.evaluate(r'''({html,urls}) => {
                  const raw=new DOMParser().parseFromString(html,'text/html');
                  const headline=document.querySelector('h1')?.textContent?.trim();
                  const scripts=[...raw.querySelectorAll('script[src]')];
                  // SSR may already include placeholder/2D canvases. Only a client-created canvas
                  // is needed to identify a hydrated scene; a placeholder must not force a second
                  // hydration of the live DOM (with already-consumed framework stream markers).
                  const hydration=raw.querySelector('script#__NEXT_DATA__,[data-server-rendered]')
                    || [...raw.scripts].some(s=>s.textContent.includes('self.__next_f'));
                  return (hydration || document.querySelectorAll('canvas').length>raw.querySelectorAll('canvas').length) && headline
                    && raw.querySelector('h1')?.textContent?.trim()===headline && scripts.length
                    && scripts.every(s=>urls.includes(new URL(s.getAttribute('src'),document.baseURI).href)) ? html : null;
                }''', {'html': candidate, 'urls': list(mapping)})
    public_mapping={url:local_url(name)for url,name in mapping.items()}
    for url,name in mapping.items():
        if name.startswith(ROOT_DIR+'/'):
            u=urlsplit(url)
            public_mapping.setdefault(urlunsplit((u.scheme,u.netloc,u.path,'','')),local_url(name))
    document = await page.evaluate(r'''({mapping,boxes,inline,canvases,scriptPrefixes,sections,dead,bootstrap}) => {
      const root=bootstrap ? new DOMParser().parseFromString(bootstrap,'text/html').documentElement : document.documentElement.cloneNode(true);
      const live=[...document.querySelectorAll('*')], src=bootstrap ? [root,...root.querySelectorAll('*')] : live, dst=[root,...root.querySelectorAll('*')];
      const asset=(v)=>{try{const u=new URL(v,document.baseURI);return mapping[u.href] ? mapping[u.href]+u.hash : u.href;}catch{return v;}};
      const css=v=>v.replace(/url\(\s*(['"]?)([^'"\)]+)\1\s*\)/g,(_,q,u)=>`url("${u.startsWith('data:')||u.startsWith('#')?u:asset(u)}")`);
      for(let i=0;i<src.length;i++){
        const a=src[i],b=dst[i];if(!b)continue;
        for(const name of ['src','poster','data'])if(a.hasAttribute(name))b.setAttribute(name,asset(a.getAttribute(name)));
        if(a.hasAttribute('href'))b.setAttribute('href',a.getAttribute('href').startsWith('#')?a.getAttribute('href'):asset(a.getAttribute('href')));
        if(a.hasAttribute('action'))b.setAttribute('action',new URL(a.getAttribute('action'),document.baseURI).href);
        if(a.hasAttribute('style'))b.setAttribute('style',css(a.getAttribute('style')));
        if(a.tagName==='STYLE')b.textContent=css(a.textContent);
        if(a.tagName==='SCRIPT' && !a.src && !a.textContent.includes('self.__next_f')){let text=a.textContent;for(const [from,to] of Object.entries(scriptPrefixes))text=text.replaceAll('"'+from,'"'+to).replaceAll("'"+from,"'"+to).replaceAll('`'+from,'`'+to);b.textContent=text;}
        for(const attr of ['srcset','imagesrcset']){const value=a.getAttribute(attr);
          if(value && !value.startsWith('data:'))b.setAttribute(attr,value.split(',').map(v=>{const [u,...d]=v.trim().split(/\s+/);return [asset(u),...d].join(' ');}).join(', '));}
        b.removeAttribute('integrity');b.removeAttribute('nonce');
        if(a.tagName==='META' && /content-security-policy/i.test(a.httpEquiv))b.remove();
        if(a.tagName==='BASE')b.remove();
        // The source's analytics backend is outside a frontend clone. Do not replay its beacon
        // against localhost or forward visitor telemetry to the source account.
        if(a.tagName==='SCRIPT' && a.hasAttribute('data-cf-beacon'))b.remove();
        // An icon / manifest / preload the original itself cannot load: nothing shows, only a console error.
        if(a.tagName==='LINK' && /icon|preload|manifest/.test(a.rel) && dead.includes(a.href.split('#')[0]))b.remove();
      }
      // Instrument the original section elements without adding wrappers or changing layout.
      const marks=[];
      for(const [id,box] of Object.entries(boxes)){
        let best=null,score=Infinity,from=null;
        for(let i=0;i<live.length;i++){
          const el=live[i];if(!/^(SECTION|HEADER|FOOTER|MAIN|DIV|NAV|ARTICLE)$/.test(el.tagName))continue;
          const r=el.getBoundingClientRect();if(!r.width||!r.height)continue;
          const cost=Math.abs(r.top+scrollY-box.top)+Math.abs(r.height-box.height)+Math.abs(r.width-box.width)+Math.abs(r.left-box.left);
          if(cost<score){score=cost;best=bootstrap ? el : dst[i];from=el;}
        }
        if(best && !best.hasAttribute('data-swarm-section')){
          if(!bootstrap)best.setAttribute('data-swarm-section',id);
          const path=[];let e=from;
          while(e && e!==document.body && e.parentElement){path.unshift([...e.parentElement.children].indexOf(e));e=e.parentElement;}
          if(e===document.body)marks.push({id,path,tag:from.tagName,box:{top:box.top,left:box.left,width:box.width,height:box.height}});
        }
      }
      const head=root.querySelector('head');
      for(const text of inline){const s=document.createElement('style');s.textContent=css(text);head.appendChild(s);}
      for(const c of canvases){const target=root.querySelector(`canvas[data-cs-fallback="${c.key}"]`);
        if(target){target.style.backgroundImage=`url("${c.src}")`;target.style.backgroundSize='100% 100%';}}
      for(const e of root.querySelectorAll('[data-cs-fallback]'))e.removeAttribute('data-cs-fallback');
      for(const e of root.querySelectorAll('chromaswarm-overlay,chromaswarm-handover,[data-codex-overlay]'))e.remove();
      const marker=document.createElement('script');marker.setAttribute('data-cs-sections','');
      marker.textContent=`(${sections})(${JSON.stringify(marks).replace(/</g,'\\u003c')},${innerWidth})`;
      root.querySelector('body')?.appendChild(marker);
      return '<!DOCTYPE html>\n'+root.outerHTML;
    }''', {'mapping': public_mapping, 'boxes': boxes, 'inline': resources['inline'], 'canvases': canvases, 'sections': SECTIONS_JS, 'bootstrap': bootstrap, 'dead': [f['url'] for f in failures], 'scriptPrefixes': {prefix: local for (host, prefix), local in root_prefixes.items() if host == f'{urlsplit(base).scheme}://{urlsplit(base).netloc}'}})
    document = rewrite_next_flight(document, {prefix:local for (host,prefix),local in root_prefixes.items()
                                            if host == f'{urlsplit(base).scheme}://{urlsplit(base).netloc}'})
    preferences = (experience or {}).get('public_preferences', [])
    if preferences:
        from chromaswarm.clone.reference_page import preference_script
        tag = '<script data-chroma-public-experience>'+preference_script(preferences)+'</script>'
        document = re.sub(r'(<head\b[^>]*>)',lambda m:m[0]+tag,document,count=1,flags=re.I)
    (out / 'index.html').write_text(document, encoding='utf-8')
    limitations = ['Server source, authentication and APIs are not contained in browser DOM/assets.']
    if resources['shadow']:
        limitations.append('Shadow DOM may need its component runtime to initialize.')
    if resources['frames']:
        limitations.append('Embedded cross-origin iframe documents still load from their original URLs.')
    manifest = {'url': base, 'entry': 'index.html', 'entry_mode': 'ssr-bootstrap' if bootstrap else 'rendered-snapshot', 'assets': len(mapping), 'bytes': total,
                'backend_reads': sorted(cache.get('backend_reads', [])),
                'public_preferences':preferences,
                'resources': [{'url': url, 'file': name, 'mime': bodies[url][1]} for url, name in mapping.items()],
                'failures': failures, 'limitations': limitations, 'sections': list(boxes)}
    (out / 'SOURCE_MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return {k: manifest[k] for k in ('url', 'entry', 'entry_mode', 'assets', 'bytes', 'failures', 'limitations',
                                     'sections', 'backend_reads', 'public_preferences')}


def linked_targets(controls: list[dict]) -> list[str]:
    """The other pages of the same site a button or link of the cloned page leads to (from the effect check)."""
    out = []
    for c in controls:
        action = c.get('action') or {}
        path = str(action.get('target') or '')
        if action.get('kind') == 'internal' and not action.get('broken') and path.startswith('/') and path != '/':
            out.append(path)
    return list(dict.fromkeys(out))[:MAX_LINKED]


async def capture_linked(page_url: str, paths: list[str], out: Path, snapshot: dict) -> tuple[dict, int]:
    """Those pages are not rebuilt, but the saved app routes to them itself and asks for their files. Each is
    opened once (hidden, signed in to nothing) and the files of the page's own origin it loads are saved at
    their own paths; nothing already saved is replaced. A file the original cannot serve is noted as such.
    Returns the updated snapshot and how many files were added."""
    manifest = json.loads((out / 'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
    have = {r['url'] for r in manifest['resources']} | {f['url'] for f in manifest['failures']}
    added, opened = 0, []
    async with async_playwright() as pw:
        browser = await launch_chromium(pw)
        try:
            for path in paths[:MAX_LINKED]:
                page = await browser.new_page(viewport=frame.viewport())
                seen: list[tuple[str, int, str]] = []
                page.on('response', lambda r: seen.append((r.url.split('#')[0], r.status, r.request.resource_type)))
                try:
                    await page.goto(urljoin(page_url, path), wait_until='load', timeout=30000)
                    with contextlib.suppress(Exception):
                        await page.wait_for_load_state('networkidle', timeout=8000)
                    with contextlib.suppress(Exception):
                        await page.evaluate(SETTLE_JS)
                        await page.wait_for_load_state('networkidle', timeout=5000)
                    opened.append(path)
                except Exception as exc:  # noqa: BLE001 — one page never stops the others
                    manifest['failures'].append({'url': urljoin(page_url, path), 'reason': str(exc)[:180]})
                for url, status, kind in seen:
                    kept = root_path(url, page_url)
                    if kind not in LINKED_TYPES or url in have or not kept or len(manifest['resources']) >= MAX_FILES:
                        continue
                    have.add(url)
                    target = out / ROOT_DIR / kept
                    try:
                        if status >= 400:
                            raise ValueError(f'HTTP {status}')
                        response = await page.context.request.get(url, timeout=20000)
                        if not response.ok:
                            raise ValueError(f'HTTP {response.status}')
                        data = await response.body()
                        if len(data) > MAX_FILE or manifest['bytes'] + len(data) > MAX_TOTAL:
                            raise ValueError('resource byte budget exceeded')
                        if not target.exists():
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_bytes(data)
                            added += 1
                            manifest['bytes'] += len(data)
                            manifest['resources'].append({'url': url, 'file': f'{ROOT_DIR}/{kept}',
                                                          'mime': response.headers.get('content-type', '').split(';')[0]})
                    except Exception as exc:  # noqa: BLE001
                        manifest['failures'].append({'url': url, 'reason': str(exc)[:180]})
                await page.close()
        finally:
            await browser.close()
    manifest['assets'], manifest['linked'] = len(manifest['resources']), opened
    (out / 'SOURCE_MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return {**snapshot, **{k: manifest[k] for k in ('assets', 'bytes', 'failures', 'linked')}}, added
