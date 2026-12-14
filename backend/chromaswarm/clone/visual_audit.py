"""General Clone visual/motion acceptance: render -> subtract background -> compare -> retain evidence.

Every scenario uses the same viewport, DPR, scroll, pointer and stepped timeline in fresh anonymous
contexts. A second reference run checks repeatability. Unsupported clocks/random/worker-driven effects
remain unverified; identical DOM boxes or a moving canvas alone never certify an exact clone.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from playwright.async_api import async_playwright

from chromaswarm.clone.visual_clock import STEP_CLOCK
from chromaswarm.clone.visual_pixels import compare_sequence

def timeline(duration_ms: int = 4500, fps: int = 30) -> tuple[int, ...]:
    if duration_ms <= 0 or not 1 <= fps <= 60:
        raise ValueError('duration must be positive; fps must be 1..60')
    return tuple(sorted({0, duration_ms, *(round(i*1000/fps) for i in range(int(duration_ms*fps/1000)+1))}))


CHECKPOINTS = timeline()
VIEWPORTS = ((1440, 900), (390, 844))

DISCOVER = r'''(hints) => {
 const selector=e=>{if(e.id)return '#'+CSS.escape(e.id);const parts=[];let c=e;
   while(c && c!==document.body){parts.unshift(c.localName+':nth-child('+([...c.parentElement.children].indexOf(c)+1)+')');c=c.parentElement}
   return 'body>'+parts.join('>')};
 const elements=new Set(document.querySelectorAll('canvas,video,model-viewer,spline-viewer,lottie-player,dotlottie-player,iframe,svg,img[src*=".gif"]'));
 const metadata=new Map(),unresolved=[];for(const hint of hints){try{const e=document.querySelector(hint.selector);
   if(e){elements.add(e);metadata.set(e,hint)}else unresolved.push({...hint,kind:'unresolved',unresolved:true});
 }catch{unresolved.push({...hint,kind:'unresolved',unresolved:true})}}
 for(const a of document.getAnimations())if(a.effect?.target)elements.add(a.effect.target);
 const picked=[];
 for(const e of elements){const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(r.width<8 || r.height<8 || s.display==='none')continue;
   // A canvas covers the Spline/model wrapper; do not audit the same pixels twice.
   if(e.matches('spline-viewer,model-viewer') && e.querySelector('canvas'))continue;
   const meta=metadata.get(e)||{};
   picked.push({...meta,selector:selector(e),kind:e.localName,section:meta.section||e.closest('[data-swarm-section]')?.getAttribute('data-swarm-section'),
     box:{x:r.x,y:r.y+scrollY,width:r.width,height:r.height},scroll_y:Math.max(0,Math.floor(r.y+scrollY-80))});
 }
 return [...picked,...unresolved];
}'''


async def _step(page, ms: float) -> None:
    await page.evaluate('''async ms=>{let left=ms;do{const dt=Math.min(left,1000/60);window.__cvClock.step(dt);
      left-=dt;await Promise.resolve();}while(left>.0001)}''', ms)


async def _ready(page, selector: str | None = None, timeout: float = 25) -> dict | None:
    deadline, stable, previous = time.monotonic()+timeout, 0, None
    while time.monotonic() < deadline:
        await page.evaluate('window.__cvClock.bootstrap()')
        # Once a canvas has drawn, hold that first frame while layout/fonts/network settle.
        # Extra RAF(0) calls during a slow load otherwise advance frame-count-driven postprocessing
        # by different amounts on source and clone, despite their identical virtual timestamps.
        rendered = selector and await page.evaluate('s=>!!window.__cvClock.inspect(s)?.draws', selector)
        if not rendered:
            await _step(page, 0)
        state = await page.evaluate('''selector=>{
          if(!selector)return {fonts:document.fonts.status,exists:!!document.body};
          const d=window.__cvClock.inspect(selector);return d && {...d,fonts:document.fonts.status};
        }''', selector)
        images_ready = await page.evaluate('''() => [...document.images].every(e=>{const r=e.getBoundingClientRect();
          return !r.width || !r.height || r.bottom<=0 || r.right<=0 || r.top>=innerHeight || r.left>=innerWidth || e.complete && e.naturalWidth>0})''')
        if state and images_ready and state.get('fonts') == 'loaded' and (state.get('draws') is None or state.get('draws', 0) > 0) and (not state.get('media') or state['media']['ready'] >= 2):
            signature = json.dumps([state.get('tag'), state.get('box'), state.get('buffer')], sort_keys=True)
            stable = stable+1 if signature == previous else 0
            previous = signature
            if stable >= 3:
                return state
        await asyncio.sleep(.08)
    raise TimeoutError(f'Visual target did not become render-ready: {selector}')


async def _context(browser, viewport, dpr, *, prepare=False):
    ctx = await browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=dpr,
                                    reduced_motion='no-preference', locale='en-US', timezone_id='UTC')
    await ctx.add_init_script(('window.__chromaNativeBootstrap=true;\n'if prepare else '')+STEP_CLOCK)
    return ctx


async def _open(page, url, *, prepare=False, expected=None, built=False):
    if not prepare:
        await page.goto(url,wait_until='domcontentloaded',timeout=45000)
        return None
    from chromaswarm.clone.reference_page import open_reference
    from urllib.parse import urlsplit
    ref=await open_reference(page,url,expected=expected,timeout=180)
    if built and urlsplit(page.url).netloc!=urlsplit(url).netloc:
        raise ValueError('Preview left its origin during visual preparation')
    await page.evaluate('window.__cvClock.freeze()')
    return ref


async def discover(browser, url: str, viewport: tuple[int, int], dpr: float = 1, hints=(), *, prepare=False, expected=None) -> list[dict]:
    ctx = await _context(browser, viewport, dpr,prepare=prepare)
    try:
        page = await ctx.new_page()
        ref=await _open(page,url,prepare=prepare,expected=expected)
        await _ready(page)
        # Bring lazy-mounted scenes into existence. This discovery run is separate from every measurement.
        height = await page.evaluate('document.documentElement.scrollHeight')
        for y in range(0, min(height, 50000), viewport[1]):
            await page.evaluate('y=>scrollTo({top:y,behavior:"instant"})', y)
            await _step(page, 0)
            await asyncio.sleep(.03)
        await page.evaluate('scrollTo({top:0,behavior:"instant"})')
        await _step(page, 0)
        inventory=await page.evaluate(DISCOVER, list(hints))
        if ref:await ref.assert_same(ref.state)
        return inventory
    finally:
        await ctx.close()


async def capture(browser, url: str, target: dict, viewport: tuple[int, int], folder: Path,
                  *, dpr: float = 1, checkpoints=CHECKPOINTS, built: bool = False,
                  prepare=False, expected=None) -> tuple[list[dict], dict]:
    ctx = await _context(browser, viewport, dpr,prepare=prepare)
    frames, errors = [], []
    selector = target.get('built_selector') if built else target.get('reference_selector')
    selector = selector or target['selector']
    folder.mkdir(parents=True, exist_ok=True)
    try:
        page = await ctx.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)[:300]))
        ref=await _open(page,url,prepare=prepare,expected=expected,built=built)
        await page.evaluate('y=>scrollTo({top:y,behavior:"instant"})', target.get('scroll_y', 0))
        ready = await _ready(page, selector)
        # A duplicate selector is ambiguous, never silently take the first component.
        if await page.locator(selector).count() != 1:
            raise ValueError('Visual target selector is not unique')
        pointer = target.get('pointer')
        if not pointer and target.get('hover'):
            box = ready['box']
            pointer = [box['x']+box['width']*.8, box['y']+box['height']*.4]
        current, pointer_sent = 0, False
        keep = set(checkpoints) if len(checkpoints)<=16 else {0,100,250,500,1000,2000,4000,checkpoints[-1]}
        for ms in checkpoints:
            at = target.get('pointer_at_ms', 500)
            if pointer and not pointer_sent and current <= at <= ms:
                await _step(page, at-current)
                current = at
                x, y = pointer
                await page.mouse.move(x, y)
                pointer_sent = True
            await _step(page, ms-current)
            current = ms
            await page.evaluate('ms=>window.__cvClock.seekVideos(ms)', ms)
            # Explicitly keep animations. Disabling animations would skip the very entrance being tested.
            dom = await page.evaluate('s=>window.__cvClock.inspect(s)', selector)
            if not dom or not dom['box']['width'] or not dom['box']['height']:
                raise ValueError('Visual target disappeared or has no box')
            image = await page.screenshot(animations='allow', scale='css')
            original = await page.evaluate('s=>window.__cvClock.hide(s)', selector)
            try:
                background = await page.screenshot(animations='allow', scale='css')
            finally:
                await page.evaluate('([s,v])=>window.__cvClock.restore(s,v)', [selector, original])
            stem = f'{ms:05d}'
            if ms in keep:
                (folder / f'{stem}.png').write_bytes(image)
                (folder / f'{stem}-background.png').write_bytes(background)
            frames.append({'ms': ms, 'image': image, 'background': background, 'dom': dom})
        (folder/'capture.json').write_text(json.dumps({'ready': ready, 'errors': errors, 'selector': selector,
                                                      'frames': [{'ms': f['ms'], 'dom': f['dom']} for f in frames]}, indent=2))
        if ref:await ref.assert_same(ref.state)
        return frames, {'ready': ready, 'errors': errors, 'selector': selector, 'pointer': pointer,
                        'experience':ref.report()if ref else None}
    except Exception:
        try:
            diagnostic = await page.evaluate('''s=>({target:window.__cvClock?.inspect(s),images:[...document.images].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height&&r.bottom>0&&r.top<innerHeight}).map(e=>({src:e.currentSrc||e.src,complete:e.complete,width:e.naturalWidth}))})''', selector)
            (folder/'error.json').write_text(json.dumps(diagnostic,indent=2))
            (folder/'error.png').write_bytes(await page.screenshot(animations='allow',scale='css'))
        except Exception:
            pass
        raise
    finally:
        await ctx.close()


async def audit_urls(reference_url: str, built_url: str, out: Path, *, targets: list[dict] | None = None,
                     viewports=VIEWPORTS, dpr: float = 1, checkpoints=CHECKPOINTS,
                     target_budget: int = 24, repeat_reference: bool = True, hints=(),prepare=False,
                     expected=None,audit_budget_seconds: float | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    result = {'status': 'unverified', 'method': 'frozen-background-subtraction + foreground-IoU + bbox + SSIM + temporal checkpoints',
              'timeline': 'component-ready, stepped RAF/performance/CSS; real network readiness reported separately',
              'thresholds': {'bbox_css_px': 1, 'iou': .99, 'ssim': .995, 'changed_fraction': .01},
              'strict_exact_required': True, 'dpr': dpr, 'targets': [], 'unverified': [], 'exact_pixels': False}
    result['sampling'] = {'checkpoints_ms': list(checkpoints), 'duration_ms': checkpoints[-1] if checkpoints else 0,
                          'dense': len(checkpoints)>16}
    result['preparation']={'native_bootstrap':prepare,'expected':expected,
                           'scope':'post-ready timeline; loading/entrance before readiness not certified'if prepare else 'stepped from initial load'}
    started=time.monotonic()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        try:
            for viewport in viewports:
                applicable = [h for h in hints if h.get('measured_width', viewport[0]) == viewport[0]]
                try:
                    inventory = targets if targets is not None else await discover(browser, reference_url, viewport, dpr, applicable,prepare=prepare,expected=expected)
                except Exception as exc:
                    result['unverified'].append({'viewport':viewport,'reason':'discovery: '+str(exc)[:400]})
                    continue
                inventory = sorted(inventory, key=lambda t:(t.get('scroll_y',0), str(t.get('section') or '')))
                if len(inventory) > target_budget:
                    result['unverified'].append({'viewport': viewport, 'reason': 'target budget exceeded',
                                                 'targets': inventory[target_budget:]})
                for i, target in enumerate(inventory[:target_budget]):
                    if audit_budget_seconds is not None and time.monotonic()-started>=audit_budget_seconds:
                        result['unverified'].append({'viewport':viewport,'reason':'visual audit time budget exceeded',
                                                     'targets':inventory[i:]})
                        break
                    folder = out / f'{viewport[0]}x{viewport[1]}-{i:03d}'
                    folder.mkdir(parents=True, exist_ok=True)
                    item = {'id': target.get('id', str(i)), 'kind': target.get('kind', 'effect'),
                            'viewport': viewport, 'scenario': target, 'artifact': folder.name, 'status': 'unverified'}
                    try:
                        if target.get('unresolved'):
                            raise ValueError('Motion Inspector target was not found on the reference; no silent skip')
                        ref, rm = await capture(browser, reference_url, target, viewport, folder/'reference', dpr=dpr, checkpoints=checkpoints,prepare=prepare,expected=expected)
                        paired = {**target, 'pointer': rm['pointer']}  # same screen coordinates, never re-center on a misplaced clone
                        generated, gm = await capture(browser, built_url, paired, viewport, folder/'built', dpr=dpr, checkpoints=checkpoints, built=True,prepare=prepare,expected=expected)
                        # CV over dense full-resolution frames must not block Studio/WebSocket's event loop.
                        comparison = await asyncio.to_thread(compare_sequence, ref, generated, folder)
                        item.update(comparison)
                        item['reference_capture'], item['built_capture'] = rm, gm
                        if repeat_reference:
                            repeat, _ = await capture(browser, reference_url, paired, viewport, folder/'reference-repeat', dpr=dpr, checkpoints=checkpoints,prepare=prepare,expected=expected)
                            repeat_folder = folder/'repeatability'
                            repeat_folder.mkdir(exist_ok=True)
                            repeatability = await asyncio.to_thread(compare_sequence, ref, repeat, repeat_folder)
                            item['repeatability'] = repeatability
                            if repeatability['status'] != 'passed' or not repeatability['exact_pixels']:
                                item['status'] = 'unverified'
                                item['reason'] = 'Reference is not repeatable under this clock; no exact animation claim'
                        else:
                            item['status'] = 'unverified'
                            item['reason'] = 'Reference repeatability was not measured'
                        if item['status'] == 'passed' and not item['exact_pixels']:
                            item['status'] = 'within_tolerance'  # cannot be labelled 100% / exact
                            item['reason'] = 'Within geometry/appearance tolerance, but displayed pixels still differ'
                    except Exception as exc:
                        item.update(status='unverified', reason=str(exc)[:500])
                    result['targets'].append(item)
                    (out/'VISUAL_MOTION.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
        finally:
            await browser.close()
    items = result['targets']
    result['exact_pixels'] = bool(items) and not result['unverified'] and all(i['status']=='passed' and i['exact_pixels'] for i in items)
    result['status'] = 'passed' if result['exact_pixels'] else 'failed' if any(i['status']=='failed' for i in items) else 'unverified'
    if not items and targets is None and not result['unverified']:
        result['status'] = 'not_applicable'  # successful discovery at every viewport, no visual/effect target
    elif not items:
        result['unverified'].append({'reason': 'No visual target was measured'})
    (out/'VISUAL_MOTION.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def render_report(report: dict) -> str:
    lines = ['# VISUAL_MOTION — đối chiếu vật thể và chuyển động', '', f"Trạng thái: **{report['status']}**",
             '', 'Chỉ đạt chính xác khi mọi frame đã đo khớp pixel và lượt nguồn lặp lại được. Không dùng khung canvas làm kích thước vật thể.',
             '', '| Target | Viewport | Kết quả | Frame khớp pixel | Lý do |', '|---|---|---|---|---|']
    for item in report.get('targets', []):
        frames = item.get('frames', [])
        exact = sum(bool(f.get('empty') or f.get('exact_pixels')) for f in frames)
        lines.append(f"| {item['id']} ({item['kind']}) | {item['viewport']} | {item['status']} | {exact}/{len(frames)} | {item.get('reason','')} |")
    sampling = report.get('sampling', {})
    lines += ['', f"Cửa sổ đo: {sampling.get('duration_ms', '?')} ms; {len(sampling.get('checkpoints_ms', []))} checkpoint."]
    lines += ['', f"Chưa kiểm chứng/budget: {len(report.get('unverified', []))}",
              '', 'Phương pháp: background subtraction trên ảnh đóng băng; bounding box theo tọa độ màn hình, silhouette IoU, SSIM và checkpoint thời gian.',
              'Không căn chỉnh/dời/phóng ảnh trước khi chấm. Mốc thời gian tính từ component-ready; độ trễ tải mạng được ghi riêng.',
              'Đạt các checkpoint không chứng minh toàn bộ mọi frame, mọi viewport, mọi thao tác hoặc shader/worker không điều khiển được.']
    return '\n'.join(lines)+'\n'


def main() -> None:
    """Reproduce the same QA method outside a generation session, without calling a model."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', required=True)
    parser.add_argument('--built', required=True)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--viewport', action='append', help='WIDTHxHEIGHT; repeat for multiple viewports')
    parser.add_argument('--selector', action='append', help='Known unique target selector; otherwise discover')
    parser.add_argument('--hover', action='store_true')
    parser.add_argument('--dpr', type=float, default=1)
    parser.add_argument('--duration-ms', type=int, default=4500)
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--max-targets', type=int, default=24)
    args = parser.parse_args()
    try:
        viewports = [tuple(map(int, v.lower().split('x'))) for v in args.viewport] if args.viewport else VIEWPORTS
        if any(len(v) != 2 or min(v) <= 0 for v in viewports) or args.dpr <= 0 or args.max_targets < 1:
            raise ValueError('Positive viewport dimensions, DPR and target budget required')
        checkpoints = timeline(args.duration_ms, args.fps)
    except ValueError as exc:
        parser.error(str(exc))
    targets = [{'id': s, 'selector': s, 'hover': args.hover} for s in args.selector] if args.selector else None
    report = asyncio.run(audit_urls(args.reference, args.built, args.out, targets=targets, viewports=viewports,
                                   dpr=args.dpr, checkpoints=checkpoints, target_budget=args.max_targets))
    (args.out/'VISUAL_MOTION.md').write_text(render_report(report), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'exact_pixels': report['exact_pixels'],
                      'targets': len(report['targets']), 'report': str(args.out/'VISUAL_MOTION.json')}))


if __name__ == '__main__':
    main()
