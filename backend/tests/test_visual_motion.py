"""False-positive regressions: equal canvas boxes, wrong object; motion, missing data and strict QA gate."""
import asyncio
from types import SimpleNamespace

import cv2
import numpy as np

from chromaswarm.clone.visual_pixels import compare_frames, compare_sequence
from chromaswarm.clone.visual_audit import audit_urls, timeline
from chromaswarm.clone.verdict import judge


def picture(x=60, y=40, w=70, h=60, color=(80, 110, 130), blank=False):
    image = np.full((160, 240, 3), (20, 24, 28), np.uint8)
    if not blank:
        cv2.rectangle(image, (x, y), (x+w-1, y+h-1), color, -1)
    return cv2.imencode('.png', image)[1].tobytes()


BG = picture(blank=True)


def test_dense_timeline_includes_entrance_and_animation_loop_boundary():
    checkpoints=timeline()
    assert checkpoints[0]==0 and checkpoints[-1]==4500 and len(checkpoints)==136
    assert max(b-a for a,b in zip(checkpoints,checkpoints[1:]))<=34


def test_equal_canvas_with_oversized_or_displaced_object_fails():
    a = picture()
    exact, _ = compare_frames(a, BG, a, BG)
    assert exact['passed'] and exact['exact_pixels']
    for b in (picture(w=100), picture(x=80), picture(h=100), BG):
        mismatch, diff = compare_frames(a, BG, b, BG)
        assert not mismatch['passed'] and diff
    assert exact['reference'] == {'x': 60, 'y': 40, 'width': 70, 'height': 60}


def test_equal_bounds_with_wrong_material_or_effect_fails():
    actual, _ = compare_frames(picture(), BG, picture(color=(140, 80, 30)), BG)
    assert actual['bbox_error_px'] == 0 and actual['foreground_iou'] == 1
    assert not actual['passed'] and actual['ssim'] < .995


def test_invisible_matte_difference_is_not_a_displayed_pixel_difference():
    # An opaque object hides this 1-level background difference completely.
    bg = np.full((160,240,3), (20,24,28), np.uint8)
    bg[60,80,0] += 1
    other_bg = cv2.imencode('.png',bg)[1].tobytes()
    result,_ = compare_frames(picture(), BG, picture(), other_bg)
    assert result['passed'] and result['exact_pixels']


def test_opaque_canvas_background_does_not_become_the_object_bounds():
    backing = cv2.imencode('.png', np.zeros((160,240,3), np.uint8))[1].tobytes()
    roi = {'x':0,'y':0,'width':240,'height':160}
    actual,_ = compare_frames(picture(),backing,picture(w=100),backing, reference_roi=roi,built_roi=roi)
    assert actual['reference'] == {'x':60,'y':40,'width':70,'height':60}
    assert actual['built']['width'] == 100 and not actual['passed']


def test_empty_or_wrong_resolution_is_not_success():
    assert not compare_frames(BG, BG, BG, BG)[0]['passed']
    small = cv2.imencode('.png', np.zeros((80, 120, 3), np.uint8))[1].tobytes()
    assert compare_frames(picture(), BG, small, small)[0]['reason'] == 'viewport/DPR mismatch'


def test_temporal_check_catches_delayed_entrance_and_different_motion(tmp_path):
    def frame(ms, image): return {'ms': ms, 'image': image, 'background': BG}
    source = [frame(0, BG), frame(100, picture()), frame(500, picture(x=70))]
    assert compare_sequence(source, source, tmp_path)['exact_pixels']
    delayed = [frame(0, BG), frame(100, BG), frame(500, picture(x=70))]
    assert compare_sequence(source, delayed, tmp_path)['status'] == 'failed'
    assert compare_sequence(source, source[:-1], tmp_path)['status'] == 'failed'
    assert compare_sequence([frame(0, BG)], [frame(0, BG)], tmp_path)['status'] == 'failed'


def test_visual_failure_or_unverified_blocks_otherwise_perfect_verdict():
    p = SimpleNamespace(qa_passed=True, qa_failures=[], clone_compare={}, clone_fidelity=100,
                        clone=SimpleNamespace(sketch={}, inspection=None, motion_report={'models': [{}]}, visual_motion=None))
    conformance = {'passed': 10, 'total': 10, 'pct': 100, 'sections': []}
    assert judge(p, conformance).status == 'failed'
    for status in ('failed', 'unverified', 'within_tolerance'):
        p.clone.visual_motion = {'status': status}
        assert judge(p, conformance).status == 'failed'
    p.clone.visual_motion = {'status': 'passed'}
    assert judge(p, conformance).status == 'failed'
    p.clone.visual_motion = {'status': 'passed', 'exact_pixels': True}
    assert judge(p, conformance).status == 'success'


CANVAS = '''<!doctype html><style>body{margin:0;background:#14181c}canvas{position:absolute;left:40px;top:30px;width:160px;height:120px}</style>
<canvas id="scene" width="160" height="120"></canvas><script>
const c=document.querySelector('canvas'),g=c.getContext('2d');
function frame(t){g.clearRect(0,0,160,120);g.fillStyle='#4e9cde';g.fillRect(20+t/100,20,SIZE,40);requestAnimationFrame(frame)}
requestAnimationFrame(frame);
</script>'''


def test_native_bootstrap_runs_before_freeze_and_transfers_timers_to_stepped_clock(tmp_path):
    from playwright.async_api import async_playwright
    from chromaswarm.clone.visual_clock import STEP_CLOCK
    path=tmp_path/'native.html'
    path.write_text('''<h1>Native bootstrap</h1><script>
window.framesSeen=0;window.ticks=0;
function draw(){framesSeen++;requestAnimationFrame(draw)}requestAnimationFrame(draw);
window.intervalId=setInterval(()=>ticks++,20);
</script>''')
    async def run():
        async with async_playwright()as pw:
            browser=await pw.chromium.launch()
            try:
                context=await browser.new_context()
                await context.add_init_script('window.__chromaNativeBootstrap=true;'+STEP_CLOCK)
                page=await context.new_page();await page.goto(path.as_uri());await asyncio.sleep(.12)
                before=await page.evaluate('({frames:framesSeen,ticks,now:performance.now()})')
                await page.evaluate('__cvClock.freeze()')
                frozen=await page.evaluate('({frames:framesSeen,ticks,now:performance.now()})')
                await asyncio.sleep(.1)
                after=await page.evaluate('({frames:framesSeen,ticks,now:performance.now()})')
                await page.evaluate('__cvClock.step(40)')
                stepped=await page.evaluate('({frames:framesSeen,ticks,now:performance.now()})')
                await page.evaluate('clearInterval(intervalId);__cvClock.step(100)')
                stopped=await page.evaluate('ticks')
                return before,frozen,after,stepped,stopped
            finally:await browser.close()
    before,frozen,after,stepped,stopped=asyncio.run(run())
    assert before['frames']>0 and before['ticks']>0
    assert frozen==after
    assert stepped['frames']==after['frames']+1 and stepped['ticks']>after['ticks']
    assert stepped['now']==after['now']+40 and stopped==stepped['ticks']


def test_real_2d_capture_detects_wrong_internal_size_and_replays_motion(tmp_path):
    original, copy = tmp_path/'source.html', tmp_path/'copy.html'
    original.write_text(CANVAS.replace('SIZE', '50'))
    copy.write_text(CANVAS.replace('SIZE', '85'))
    target = [{'selector': '#scene', 'kind': 'canvas', 'scroll_y': 0}]
    common = dict(targets=target, viewports=((300, 220),), checkpoints=(0, 100, 500), repeat_reference=True)
    bad = asyncio.run(audit_urls(original.as_uri(), copy.as_uri(), tmp_path/'bad', **common))
    assert bad['status'] == 'failed', bad
    copy.write_text(CANVAS.replace('SIZE', '50'))
    good = asyncio.run(audit_urls(original.as_uri(), copy.as_uri(), tmp_path/'good', **common))
    assert good['status'] == 'passed' and good['exact_pixels'], good
    frames = good['targets'][0]['frames']
    assert frames[0]['reference']['x'] < frames[-1]['reference']['x']


def test_css_entrance_wrong_timing_fails_even_when_final_frame_matches(tmp_path):
    html = '''<!doctype html><style>body{margin:0;background:#14181c}
#effect{position:absolute;left:60px;top:40px;width:70px;height:60px;background:#80a0b0;animation:appear DURATIONms linear both}
@keyframes appear{from{opacity:0;transform:scale(.5)}to{opacity:1;transform:scale(1)}}</style><div id="effect"></div>'''
    a,b = tmp_path/'a.html',tmp_path/'b.html'
    a.write_text(html.replace('DURATION','500'));b.write_text(html.replace('DURATION','1000'))
    result = asyncio.run(audit_urls(a.as_uri(), b.as_uri(), tmp_path/'css', targets=[{'selector':'#effect','kind':'effect'}],
                                   viewports=((300,220),), checkpoints=(0,100,250,1000), repeat_reference=True))
    assert result['status'] == 'failed', result


def test_js_timer_entrance_is_stepped_and_wrong_delay_is_detected(tmp_path):
    html='''<!doctype html><style>body{margin:0;background:#14181c}
#effect{position:absolute;left:60px;top:40px;width:70px;height:60px;background:#80a0b0;opacity:0}
#effect.on{opacity:1}</style><div id="effect"></div><script>
setTimeout(()=>document.querySelector('#effect').className='on',DELAY);</script>'''
    a,b=tmp_path/'a.html',tmp_path/'b.html'
    a.write_text(html.replace('DELAY','1000'));b.write_text(html.replace('DELAY','2000'))
    result=asyncio.run(audit_urls(a.as_uri(),b.as_uri(),tmp_path/'timer',targets=[{'selector':'#effect','kind':'effect'}],
                                 viewports=((300,220),),checkpoints=(0,1000,1250,2500),repeat_reference=True))
    assert result['status']=='failed',result


def test_hover_hints_are_audited_and_missing_inspector_targets_are_not_skipped(tmp_path):
    html='''<!doctype html><style>body{margin:0;background:#14181c}
#effect{position:absolute;left:60px;top:40px;width:70px;height:60px;background:#80a0b0}
#effect:hover{background:COLOR}</style><div id="effect"></div>'''
    a,b=tmp_path/'a.html',tmp_path/'b.html'
    a.write_text(html.replace('COLOR','#ee9999'));b.write_text(html.replace('COLOR','#9999ee'))
    result=asyncio.run(audit_urls(a.as_uri(),b.as_uri(),tmp_path/'hover',hints=[{'selector':'#effect','hover':True}],
                                 viewports=((300,220),),checkpoints=(0,500,1000),repeat_reference=True))
    assert result['status']=='failed',result
    missing=asyncio.run(audit_urls(a.as_uri(),b.as_uri(),tmp_path/'missing',hints=[{'selector':'#missing'}],
                                  viewports=((300,220),),checkpoints=(0,100),repeat_reference=True))
    assert missing['status']=='unverified' and missing['targets'][0]['status']=='unverified'


def test_network_wait_does_not_add_extra_canvas_frames(tmp_path):
    """Identical frame-count-driven effects must not drift because one page loads its images later."""
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class Site(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_GET(self):
            if self.path.startswith('/image'):
                time.sleep(.4 if 'slow' in self.path else .01)
                data, mime = BG, 'image/png'
            else:
                data = ('''<body style="margin:0"><canvas id="scene" width="240" height="160"></canvas>
<img style="width:10px;height:10px" src="/image?''' + ('slow' if 'slow' in self.path else 'fast') + '''">
<script>const c=document.querySelector('canvas'),g=c.getContext('2d');let n=0;
function draw(){g.clearRect(0,0,240,160);g.fillStyle='#4488cc';g.fillRect(20+(n++%100),30,50,40);requestAnimationFrame(draw)}
''' + ('requestAnimationFrame(draw)' if 'slow' in self.path else 'draw()') + '''</script>''').encode()
                mime = 'text/html'
            self.send_response(200);self.send_header('Content-Type',mime);self.end_headers();self.wfile.write(data)
    server = ThreadingHTTPServer(('127.0.0.1',0),Site)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        result=asyncio.run(audit_urls(base+'/fast',base+'/slow',tmp_path/'network',targets=[{'selector':'#scene'}],
                                     viewports=((300,220),),checkpoints=(0,100,500)))
    finally:
        server.shutdown();server.server_close()
    assert result['status']=='passed' and result['exact_pixels'], result


def test_build_runtime_passes_motion_inspector_hints_to_visual_acceptance(tmp_path, monkeypatch):
    from chromaswarm.build.runtime import LocalBuildRuntime
    from chromaswarm.clone import visual_audit
    runtime = LocalBuildRuntime(tmp_path, headed=False)
    session = runtime._s('test')
    session.base_url, session.route = 'http://localhost:3003', '/demo'
    calls = []
    async def audit(reference, built, out, **kwargs):
        calls.append((reference, built, kwargs['hints']))
        out.mkdir(parents=True, exist_ok=True)
        return {'status':'unverified','targets':[],'unverified':[{'reason':'fixture'}]}
    monkeypatch.setattr(visual_audit, 'audit_urls', audit)
    report = asyncio.run(runtime.visual_motion('test','https://source.test/',{
        'targets':[{'selector':'#scene','section':'hero'}],
        'controls':[{'selector':'#button','changes':['backgroundColor']}]}))
    assert report['status']=='unverified' and calls[0][:2]==('https://source.test/','http://localhost:3003/demo')
    assert calls[0][2][0]['section']=='hero' and calls[0][2][1]['hover']
    assert all(h['measured_width']>0 for h in calls[0][2])
    assert (tmp_path/'test/artifacts/visual-motion/VISUAL_MOTION.md').exists()
