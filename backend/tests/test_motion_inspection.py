"""Motion targets remain tied to actual effect owners, including canvas and clipped tracks."""
import asyncio

from playwright.async_api import async_playwright

from chromaswarm.clone import motion
from chromaswarm.clone.motion_check import CANVAS_JS, probe_models, visit_motion_targets
from chromaswarm.qa.reference_inspector import CONTEXT_HOOK
from chromaswarm.playwright_engine.swarm import SwarmOverlay

SITE = '''<!doctype html><style>body{margin:0}.frame{overflow:hidden;width:280px;height:120px;margin:40px}
#track{width:600px;height:100px;animation:slide 1.5s linear infinite}
@keyframes slide{from{transform:translateX(-30px)}to{transform:translateX(-180px)}}
canvas{width:200px;height:180px;display:block;margin:24px}#spacer{height:850px}
</style><section id=hero><div class=frame><div id=track>Animated cards</div></div>
<canvas id=first aria-label="Flat drawing"></canvas><div id=spacer></div><canvas id=second></canvas></section>
<script>document.querySelector('#first').getContext('2d').fillRect(0,0,300,150);
document.querySelector('#second').getContext('2d').fillRect(0,0,300,150);</script>'''


def test_effect_targets_are_stable_and_cursor_visits_the_actual_owner():
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch()
            page=await browser.new_page(viewport={"width":900,"height":700})
            await page.evaluate(CONTEXT_HOOK)
            await page.set_content(SITE)
            overlay=await SwarmOverlay.attach(page,instant=True)
            post=await page.evaluate(motion.POST_JS)
            again=await page.evaluate(motion.POST_JS)
            track=post['marquee'][0]
            targets=await visit_motion_targets(page, [('marquee',track),('loop',track)],
                                              {"hero":{"top":0,"height":1800}},overlay)
            owner=await page.locator(track['selector']).get_attribute('id')
            at=await page.evaluate("window.__chromaSwarm.pos('inspector')")
            await browser.close()
            return track,again,targets,owner,at
    track,again,targets,owner,at=asyncio.run(run())
    assert owner=='track' and track['selector']==again['marquee'][0]['selector']
    assert len(targets)==1 and targets[0]['status']=='observed'
    assert targets[0]['effects']==['marquee','loop'] and targets[0]['section']=='hero'
    assert at['visible'] and 40 <= at['x'] <= 320  # clipped region, not track's negative left edge


def test_canvas_measurement_uses_the_correct_scrolled_canvas_and_hides_overlay():
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch()
            page=await browser.new_page(viewport={"width":900,"height":700})
            await page.evaluate(CONTEXT_HOOK)
            await page.set_content(SITE)
            overlay=await SwarmOverlay.attach(page,instant=True)
            canvases=await page.evaluate(CANVAS_JS)
            report=await probe_models(page,{"hero":{"top":0,"height":1800,"width":900}},overlay)
            owner=await page.evaluate("document.querySelector('[data-cs-motion=\"'+window.__csMotionTargets.ids.get(document.querySelector('#second'))+'\"]').id")
            await browser.close()
            return canvases,report,owner
    canvases,report,owner=asyncio.run(run())
    assert len({c['selector'] for c in canvases})==2 and all(c['rendering']=='2d' for c in canvases)
    assert len(report)==2 and owner=='second'
    assert all(not c.animating and not c.pointer for c in report)  # static canvas stays static even with a moving overlay
    assert all(c.colour=='#000000' for c in report)  # crop is the canvas, not the white page above it


def test_css_3d_svg_and_open_shadow_canvas_have_separate_targets():
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch()
            page=await browser.new_page(viewport={"width":900,"height":700})
            await page.evaluate(CONTEXT_HOOK)
            await page.set_content('''<!doctype html><div id=cube style="width:160px;height:160px;transform-style:preserve-3d">Cube</div>
              <svg width=180 height=180><rect width=40 height=40><animate attributeName=x values="0;50;0" dur=2s repeatCount=indefinite /></rect></svg>
              <div id=host></div><script>document.querySelector('#host').attachShadow({mode:'open'}).innerHTML=
              '<canvas width=200 height=200 aria-label="Shadow canvas"></canvas>';
              document.querySelector('#host').shadowRoot.querySelector('canvas').getContext('2d');</script>''')
            scenes=await page.evaluate(motion.SCENES_JS)
            canvases=await page.evaluate(CANVAS_JS)
            names=[await page.locator(s['selector']).get_attribute('id') for s in scenes]
            await browser.close()
            return scenes,canvases,names
    scenes,canvases,names=asyncio.run(run())
    assert {s['rendering'] for s in scenes}=={'css-3d','svg-animation'} and 'cube' in names
    assert len(canvases)==1 and canvases[0]['rendering']=='2d' and canvases[0]['name']=='Shadow canvas'
