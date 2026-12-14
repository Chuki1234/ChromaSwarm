"""Native scroll/effect/interaction evidence for B11, independent of exact-pixel acceptance.

No website names or source-specific coordinates. Anonymous contexts, calibrated wheel input, actual
scrollY checkpoints, real pointer/keyboard events. Never submit a form or click an unclassified CTA.
The report can disprove a working clone; it cannot certify every frame from a finite sample.
"""
from __future__ import annotations

import asyncio
import html
import json
import math
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

from chromaswarm.clone.reference_page import open_reference
from chromaswarm.clone.source import record_source_responses
from chromaswarm.playwright_engine.inspection_navigation import REVEAL

HOOK = r'''(() => {
 const contexts=new WeakMap(),get=HTMLCanvasElement.prototype.getContext;
 window.__chromaExperienceContexts=contexts;
 HTMLCanvasElement.prototype.getContext=function(kind,...args){const ctx=get.call(this,kind,...args);
  if(ctx&&!contexts.has(this)){const info={kind,draws:0};contexts.set(this,info);
   for(const name of kind==='2d'?['drawImage','fillRect']:['drawArrays','drawElements','drawArraysInstanced','drawElementsInstanced']){
    const fn=ctx[name];if(typeof fn==='function')ctx[name]=function(...v){info.draws++;return fn.apply(this,v)};
   }}return ctx;};
})();'''

FACTS = r'''() => {
 const box=e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y,width:r.width,height:r.height}};
 const selector=e=>{if(e.id)return '#'+CSS.escape(e.id);const p=[];let c=e;while(c&&c!==document.body){
   p.unshift(c.localName+':nth-child('+([...c.parentElement.children].indexOf(c)+1)+')');c=c.parentElement}return 'body>'+p.join('>')};
 const visible=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>=12&&r.height>=12&&
   r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth&&+s.opacity>.8&&e.checkVisibility({visibilityProperty:true,opacityProperty:true})};
 const name=e=>(e.getAttribute('aria-label')||e.textContent||'').replace(/\s+/g,' ').trim().slice(0,180);
 const controls=[];
 for(const e of document.querySelectorAll('button,[role="tab"],[aria-pressed]')){
   if(!visible(e)||e.disabled||e.form||e.getAttribute('form')||e.matches('button[type="submit"]'))continue;
   const label=name(e),media=/video|reel|film|animation/i.test(label)&&/play|watch/i.test(label)
     &&e.closest('section')?.querySelector('video,canvas');
   if(!media&&!e.hasAttribute('aria-expanded')&&!e.hasAttribute('aria-pressed')&&!e.hasAttribute('aria-haspopup')&&!e.hasAttribute('aria-controls')&&e.getAttribute('role')!=='tab')continue;
   controls.push({selector:selector(e),name:label,role:e.getAttribute('role')||'button',kind:media?'media':'state',scroll_y:scrollY});
 }
 return {url:location.href,scroll_y:scrollY,height:document.documentElement.scrollHeight,viewport:[innerWidth,innerHeight],
   ui:{overflow:document.documentElement.style.overflow,fullscreen:!!document.fullscreenElement,
       dialogs:[...document.querySelectorAll('[role="dialog"],dialog')].filter(visible).map(e=>name(e))},
   headings:[...document.querySelectorAll('h1,h2')].map(e=>({text:name(e),box:box(e),opacity:getComputedStyle(e).opacity})),
   canvases:[...document.querySelectorAll('canvas')].filter(visible).map(e=>({selector:selector(e),box:box(e),context:window.__chromaExperienceContexts.get(e)||null})),
   media:[...document.querySelectorAll('video')].map(e=>({src:e.currentSrc,ready:e.readyState,time:e.currentTime,paused:e.paused})),
   live:[...document.querySelectorAll('[aria-live],[role="status"]')].map(e=>e.textContent.trim().slice(0,300)),controls,
   links:[...document.querySelectorAll('a[href]')].filter(visible).map(e=>({selector:selector(e),name:name(e),href:e.href,scroll_y:scrollY}))};
}'''

CONTROL = r'''e=>{const s=getComputedStyle(e);return {expanded:e.getAttribute('aria-expanded'),pressed:e.getAttribute('aria-pressed'),
 selected:e.getAttribute('aria-selected'),checked:e.getAttribute('aria-checked'),text:e.textContent.trim(),
 style:{color:s.color,background:s.backgroundColor,transform:s.transform,opacity:s.opacity,border:s.borderColor}}}'''


def checkpoints(height: float, viewport_height: int, boxes=(), budget: int = 40) -> list[int]:
    """Dense first screens + section starts; bounded omissions remain explicit in the report."""
    end=max(0,round(height-viewport_height))
    quarter=max(40,round(viewport_height/4))
    points={0,end,*range(0,min(end,4*viewport_height)+1,quarter),
            *range(4*viewport_height,end+1,max(1,viewport_height)),
            *(max(0,min(end,round(b.get('top',0))))for b in boxes)}
    ordered=sorted(points)
    if len(ordered)<=budget:return ordered
    return sorted({ordered[round(i*(len(ordered)-1)/(budget-1))]for i in range(budget)})


async def wheel_to(page, target: float, gain: float, *, step: int = 60):
    current=await page.evaluate('scrollY')
    # Track the intended distance, not the lagging smooth-scroll position, to avoid overshoot.
    while abs(target-current)>1:
        dy=math.copysign(min(step,abs(target-current)),target-current)
        await page.mouse.wheel(0,dy/gain)
        current+=dy
        await asyncio.sleep(.06)
    await asyncio.sleep(.7)
    for _ in range(10):
        if abs(await page.evaluate('scrollY')-target)<=3:break
        await asyncio.sleep(.1)


async def calibrate(page) -> dict:
    await page.mouse.move(4,4)
    await page.mouse.wheel(0,40);await asyncio.sleep(1.1)
    moved=await page.evaluate('scrollY')
    if moved<2:
        return {'gain':1,'moved':moved,'verified':False}
    gain=max(.2,min(8,moved/40))
    await page.mouse.wheel(0,-40);await asyncio.sleep(1.1)
    return {'gain':gain,'moved':moved,'verified':True}


async def locate(page, control):
    locator=page.locator(control['selector'])
    if await locator.count()==1:return locator
    fallback=page.get_by_role(control['role'],name=control['name'],exact=True)
    if await fallback.count()==1:return fallback
    raise ValueError('Control cannot be resolved uniquely on this page')


async def capture_page(browser, url, out, *, expected=None, points=None, controls=None, boxes=(),
                       control_budget=32, page_budget=420, on_resources=None, built=False,
                       viewport=(1440,900)):
    out.mkdir(parents=True,exist_ok=True)
    report={'url':url,'status':'unverified','frames':[],'interactions':[],'links':[],
            'page_errors':[],'network_errors':[],'unverified':[]}
    started=time.monotonic()
    def save():(out/'capture.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    context=await browser.new_context(viewport={'width':viewport[0],'height':viewport[1]},device_scale_factor=1,
                                     reduced_motion='no-preference',record_video_dir=str(out/'video'),
                                     record_video_size={'width':viewport[0],'height':viewport[1]})
    await context.add_init_script(HOOK)
    page=await context.new_page();page.set_default_timeout(4000)
    record_source_responses(page)
    page.on('pageerror',lambda e:report['page_errors'].append(str(e)[:500]))
    page.on('response',lambda r:report['network_errors'].append({'url':r.url,'status':r.status})if r.status>=400 else None)
    video=page.video
    inventory={}
    try:
        async with asyncio.timeout(page_budget):
            ref=await open_reference(page,url,expected=expected,timeout=min(180,page_budget))
            report['experience']=ref.report()
            if built and urlsplit(page.url).netloc!=urlsplit(url).netloc:
                raise ValueError('Preview left its own origin during preparation')
            report['wheel']=await calibrate(page)
            initial=await page.evaluate(FACTS);report['initial']=initial
            targets=points if points is not None else checkpoints(initial['height'],viewport[1],boxes)
            for i,target in enumerate(targets):
                await ref.assert_same(ref.state)
                await wheel_to(page,min(target,max(0,initial['height']-viewport[1])),report['wheel']['gain'])
                await ref.assert_same(ref.state)
                name=f'{i:03d}.jpg'
                await page.screenshot(path=str(out/name),type='jpeg',quality=84,animations='allow',scale='css',timeout=10000)
                facts=await page.evaluate(FACTS)
                report['frames'].append({'target_y':target,'file':name,'seconds':round(time.monotonic()-started,2),'facts':facts})
                for c in facts['controls']:inventory.setdefault(c['selector'],c)
                for link in facts['links']:
                    if link not in report['links']:report['links'].append(link)
                save()
            queue=controls if controls is not None else list(inventory.values())
            report['control_inventory']=queue
            if len(queue)>control_budget:
                report['unverified'].append({'reason':'interaction budget exceeded','controls':queue[control_budget:]})
            for index,c in enumerate(queue[:control_budget]):
                item={'name':c['name'],'selector':c['selector'],'kind':c['kind'],'status':'unverified'}
                try:
                    async with asyncio.timeout(12):
                        await wheel_to(page,c['scroll_y'],report['wheel']['gain'],step=120)
                        target=await locate(page,c)
                        await target.evaluate(REVEAL,timeout=2500)
                        await page.mouse.move(2,2);await asyncio.sleep(.08)
                        item['before']=await target.evaluate(CONTROL,timeout=2500)
                        item['before_ui']=(await page.evaluate(FACTS))['ui']
                        rect=await target.bounding_box(timeout=2500)
                        if not rect:raise ValueError('Control has no visible box')
                        await page.mouse.move(rect['x']+rect['width']/2,rect['y']+min(rect['height']/2,20))
                        await asyncio.sleep(.3)
                        item['hover']=await target.evaluate(CONTROL,timeout=2500)
                        await target.click(timeout=3000)
                        await asyncio.sleep(1.3 if c['kind']=='media'else .7)
                        item['after']=await target.evaluate(CONTROL,timeout=2500)
                        item['facts']=await page.evaluate(FACTS)
                        item['image']=f'interaction-{index:02d}.jpg'
                        await page.screenshot(path=str(out/item['image']),type='jpeg',quality=82,animations='allow',timeout=7000)
                        if urlsplit(page.url).netloc!=urlsplit(url).netloc:
                            raise ValueError('Interaction left the tested origin')
                        if c['kind']=='media':
                            await page.keyboard.press('Escape');await asyncio.sleep(.8)
                        elif item['after'].get('expanded')=='true':
                            await target.click(timeout=2500);await asyncio.sleep(.3)
                        item['status']='observed'
                except Exception as exc:
                    item['reason']=str(exc)[:400]
                    await page.keyboard.press('Escape')
                report['interactions'].append(item);save()
            # Safe keyboard probes for canvas/application controls, never Enter or form submission.
            await wheel_to(page,0,report['wheel']['gain'],step=120)
            await page.keyboard.press('Escape')
            before=await page.evaluate(FACTS)
            await page.keyboard.press('ArrowRight');await asyncio.sleep(.3)
            right=await page.evaluate(FACTS)
            await page.keyboard.press('ArrowLeft');await asyncio.sleep(.3)
            left=await page.evaluate(FACTS)
            report['keyboard']={'before':before['live'],'right':right['live'],'left':left['live']}
            await ref.assert_same(ref.state)
            report['status']='observed'
    except Exception as exc:
        report['unverified'].append({'reason':str(exc)[:500]})
        try:await page.screenshot(path=str(out/'error.jpg'),type='jpeg',quality=80,timeout=5000)
        except Exception:pass
    finally:
        if on_resources:
            try:report['asset_discovery']=await on_resources(page)
            except Exception as exc:report['unverified'].append({'reason':'asset discovery: '+str(exc)[:300]})
        report['elapsed_seconds']=round(time.monotonic()-started,2);save()
        await context.close()
        if video:
            report['video']=(await video.path()).relative_to(out).as_posix();save()
    return report


def compare(source, built) -> dict:
    failures=[];unverified=[*source.get('unverified',[]),*built.get('unverified',[])]
    for a,b in zip(source['frames'],built['frames']):
        if abs(a['facts']['scroll_y']-b['facts']['scroll_y'])>5:
            failures.append({'kind':'scroll-position','source':a['facts']['scroll_y'],'built':b['facts']['scroll_y']})
        generated={c['selector']:c for c in b['facts']['canvases']}
        for canvas in a['facts']['canvases']:
            ctx=canvas.get('context')or{}
            if ctx.get('kind')in('webgl','webgl2','webgpu')and ctx.get('draws',0)>0:
                match=generated.get(canvas['selector'])
                if match is None:
                    unverified.append({'reason':'source canvas selector unresolved','selector':canvas['selector']})
                elif (match.get('context')or{}).get('kind')!=ctx.get('kind'):
                    failures.append({'kind':'renderer-type','selector':canvas['selector'],
                                     'source':ctx.get('kind'),'built':(match.get('context')or{}).get('kind')})
                elif not (match.get('context')or{}).get('draws'):
                    failures.append({'kind':'inactive-renderer','selector':canvas['selector'],'scroll_y':a['facts']['scroll_y']})
    if len(source['frames'])!=len(built['frames']):unverified.append({'reason':'scroll sequence incomplete'})
    for a,b in zip(source['interactions'],built['interactions']):
        if a['status']!='observed':
            unverified.append({'reason':'source interaction not activated','name':a['name']});continue
        if b['status']!='observed':
            failures.append({'kind':'interaction','name':a['name'],'reason':b.get('reason')});continue
        for state in ('expanded','pressed','selected','checked'):
            if a['after'][state]!=b['after'][state]:
                failures.append({'kind':'control-state','name':a['name'],'state':state,
                                 'source':a['after'][state],'built':b['after'][state]})
        changed={k for k,v in a['hover']['style'].items()if v!=a['before']['style'][k]}
        copied={k for k,v in b['hover']['style'].items()if v!=b['before']['style'][k]}
        if changed-copied:
            failures.append({'kind':'hover-effect','name':a['name'],'missing_properties':sorted(changed-copied)})
        if a['kind']=='media' and a.get('facts',{}).get('ui')!=b.get('facts',{}).get('ui'):
            failures.append({'kind':'media-ui-state','name':a['name'],'source':a.get('facts',{}).get('ui'),
                             'built':b.get('facts',{}).get('ui')})
    if source.get('keyboard')!=built.get('keyboard'):
        failures.append({'kind':'keyboard-live-state','source':source.get('keyboard'),'built':built.get('keyboard')})
    if built.get('page_errors'):failures.append({'kind':'pageerror','errors':built['page_errors']})
    return {'status':'failed'if failures else 'unverified'if unverified else 'observed',
            'failures':failures,'unverified':unverified,'exact_pixels':False,
            'scope':'finite native scroll and safe interaction observations; not exact animation acceptance'}


async def audit_urls(reference_url, built_url, out: Path, *, expected=None, boxes=(), on_resources=None,
                     headed=False, control_budget=32, page_budget=420,viewport=(1440,900),points=None):
    out.mkdir(parents=True,exist_ok=True)
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(headless=not headed)
        try:
            source=await capture_page(browser,reference_url,out/'source',expected=expected,boxes=boxes,
                        control_budget=control_budget,page_budget=page_budget,on_resources=on_resources,viewport=viewport,points=points)
            built=await capture_page(browser,built_url,out/'built',expected=expected,built=True,
                        points=[f['target_y']for f in source['frames']],controls=source.get('control_inventory',[]),
                        control_budget=control_budget,page_budget=page_budget,viewport=viewport)
        finally:await browser.close()
    result={**compare(source,built),'source':source,'built':built,
            'method':'calibrated native wheel + actual scrollY + WebGL draws + native hover/click/keyboard',
            'asset_discovery':source.get('asset_discovery',{'added':0})}
    (out/'EXPERIENCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (out/'EXPERIENCE.md').write_text(render_report(result))
    rows=[]
    for a,b in zip(source['frames'],built['frames']):
        rows.append('<tr><td>'+str(round(a['facts']['scroll_y']))+'</td>'+''.join(
            '<td><a href="'+side+'/'+f['file']+'"><img width="100%" src="'+side+'/'+f['file']+'"></a></td>'
            for side,f in [('source',a),('built',b)])+'</tr>')
    (out/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Clone experience comparison</title>'
        '<style>body{font:16px system-ui;margin:24px}table{width:100%;table-layout:fixed}td{vertical-align:top}th:first-child{width:80px}</style>'
        '<h1>Native scroll / interaction comparison</h1><p>'+html.escape(result['status'])+
        ' · finite samples, not 100% pixel acceptance</p><a href="EXPERIENCE.md">Report</a>'
        '<table><tr><th>scrollY</th><th>Source</th><th>Clone</th></tr>'+''.join(rows)+'</table>')
    return result


def render_report(report):
    lines=['# EXPERIENCE — cuộn, effect và tương tác',f"Trạng thái: **{report['status']}**",'',
           'Ảnh/video theo scrollY thực; không đóng băng animation, không tự coi draw call là chứng nhận pixel.',
           'Không submit form hoặc bấm CTA chưa phân loại. Các phần vượt budget/chưa kích hoạt được được ghi rõ.',
           f"Sai khác: {len(report.get('failures',[]))}; chưa kiểm chứng: {len(report.get('unverified',[]))}.",'']
    for key in ('source','built'):
        r=report.get(key,{})
        lines.append(f"- {key}: {len(r.get('frames',[]))} mốc; {len(r.get('interactions',[]))} thao tác; {r.get('status','unverified')}.")
    lines+=['','```json',json.dumps({'failures':report.get('failures',[]),'unverified':report.get('unverified',[])},ensure_ascii=False,indent=2),'```']
    return '\n'.join(lines)+'\n'
