"""Bounded reference reads across document replacement and public experience selectors.

No source cookies, account storage or site-specific URLs are copied. A full/lite selector is operated
through its own UI; a page without such a selector keeps its normal experience.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time

from playwright.async_api import Error as BrowserError

from chromaswarm.playwright_engine.style_dna_scraper import SETTLE_JS, goto_ready

log = logging.getLogger(__name__)


class ReferenceReadError(RuntimeError):
    pass


class DocumentChanged(ReferenceReadError):
    pass


class ExperienceMismatch(ReferenceReadError):
    pass


class BrowserBusy(ReferenceReadError):
    pass


def public_preferences(before: list[dict], after: list[dict], option: dict) -> list[dict]:
    """Recompose a public UI choice, not a cookie jar or credential transfer.

    Only a non-HttpOnly preference key changed by the recognised experience control is eligible.
    Its exported value comes from the public option attribute, never from opaque browser storage.
    """
    value = str(option.get('value') or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', value):
        return []
    old = {c['name']:c['value']for c in before}
    result = []
    for cookie in after:
        name = cookie['name']
        if (not cookie.get('httpOnly') and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name)
                and re.search(r'mode|experience',name,re.I)
                and not re.search(r'auth|token|session|secret|credential|csrf',name,re.I)
                and cookie['value']==value and old.get(name)!=value):
            result.append({'name':name,'value':value,'source':'public-experience-control'})
    return result


def preference_script(preferences: list[dict]) -> str:
    """Initialize the captured public experience on an anonymous local preview's first load."""
    # Each preference can have a different public value; validate independently.
    allowed = [row for p in preferences for row in public_preferences([], [{**p,'httpOnly':False}], {'value':p.get('value')})]
    data = json.dumps(allowed,separators=(',',':')).replace('<','\\u003c')
    return '''(()=>{for(const p of '''+data+'''){
      const key='chroma-public-experience:'+p.name;
      try {if(sessionStorage.getItem(key))continue;
        document.cookie=encodeURIComponent(p.name)+'='+encodeURIComponent(p.value)+'; Path=/; SameSite=Lax';
        sessionStorage.setItem(key,p.value);
      }catch{}
    }})();'''


STATE = r'''() => {
 const previous=window.__chromaReadDocument;
 if(!previous||previous.root!==document.documentElement)window.__chromaReadDocument={
   root:document.documentElement,version:(previous?.version||0)+1};
 const visible=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&
   e.checkVisibility({opacityProperty:true,visibilityProperty:true})};
 const selector=e=>{const p=[];while(e&&e!==document.documentElement){
   p.unshift(e.localName+':nth-child('+([...e.parentElement.children].indexOf(e)+1)+')');e=e.parentElement}
   return 'html>'+p.join('>')};
 const full=/^full (experience|version|site)$/i, light=/^(quick|lite|light|machine) (mode|experience|version)$/i;
 const candidates=[...document.querySelectorAll('button[name="mode"],input[name="mode"],select[name="mode"],'+
   '[aria-label*="site mode" i] button,[role="tablist"][aria-label*="experience" i] [role="tab"]')];
 const modes=[];
 for(const e of candidates){
   if(e.localName==='select'){
     for(const o of e.options){const label=o.label.trim();if(!full.test(label)&&!light.test(label))continue;
       modes.push({label,value:o.value,selector:selector(e),selected:o.selected,select:true,visible:visible(e)})}
   }else{
     const label=(e.getAttribute('aria-label')||e.textContent||'').trim();
     if(!full.test(label)&&!light.test(label))continue;
     modes.push({label,value:e.value,name:e.name,form:e.form?.id||null,selector:selector(e),
       selected:['true','page'].includes(e.getAttribute('aria-current'))||e.getAttribute('aria-selected')==='true'||e.checked===true,
       popover:e.getAttribute('popovertarget'),visible:visible(e),select:false});
   }
 }
 // Only recognise a genuine pair; never infer a site experience from an isolated marketing button.
 const recognised=modes.some(o=>full.test(o.label))&&modes.some(o=>light.test(o.label));
 const body=!!document.body, navBusy=recognised&&[...document.querySelectorAll('button[disabled][aria-label*="menu" i]')].some(visible);
 const busy=[...document.querySelectorAll('[aria-busy="true"],[role="progressbar"]')].some(e=>{
   const r=e.getBoundingClientRect();return visible(e)&&(e===document.body||r.width*r.height>innerWidth*innerHeight*.5)});
 return {document:performance.timeOrigin+':'+window.__chromaReadDocument.version,url:location.href,body,ready:document.readyState,
   fonts:document.fonts?.status||'loaded',busy:busy||navBusy,modes:recognised?modes:[],
   canvases:document.querySelectorAll('canvas[data-engine],canvas').length};
}'''


CONFIRM = r'''option => {
 const dialog=option.popover&&document.getElementById(option.popover);
 if(!dialog||dialog.getAttribute('role')!=='dialog'||!dialog.checkVisibility({visibilityProperty:true}))return null;
 const title=dialog.getAttribute('aria-labelledby');
 const text=(title?document.getElementById(title)?.textContent:dialog.textContent)||'';
 if(!/experience|mode|version/i.test(text)||/terms|payment|checkout|subscribe|sign in|log in/i.test(text))return null;
 const e=[...dialog.querySelectorAll('button[type="submit"]')].find(e=>e.name===option.name&&
   e.value===option.value&&option.form&&e.form?.id===option.form);
 if(!e)return null;
 const p=[];let c=e;while(c&&c!==document.documentElement){p.unshift(c.localName+':nth-child('+
   ([...c.parentElement.children].indexOf(c)+1)+')');c=c.parentElement}return 'html>'+p.join('>');
}'''


def navigation_error(exc: Exception) -> bool:
    return isinstance(exc, DocumentChanged) or isinstance(exc, BrowserError) and any(
        s in str(exc).lower() for s in ('execution context was destroyed', 'cannot find context',
                                      'most likely because of a navigation', 'chromareferencedocumentnotready'))


class ReferencePage:
    def __init__(self, page, *, expected: str | None = None, timeout: float = 120, attempts: int = 3,
                 probe_timeout: float = 20):
        self.page, self.expected, self.timeout, self.attempts = page, expected, timeout, attempts
        self.events: list[dict] = []
        self.deadline = time.monotonic()+timeout
        self.selections = 0
        self.state: dict = {}
        self.last_status = None
        self.probe_timeout, self.busy_probes = probe_timeout, 0
        self.public_preferences: list[dict] = []

    def remaining(self) -> float:
        left = self.deadline-time.monotonic()
        if left <= 0:
            raise ReferenceReadError('Hết thời gian chờ trang ổn định và xác nhận đúng chế độ trải nghiệm.')
        return left

    def note(self, kind: str, **details):
        event = {'kind': kind, **details}
        self.events.append(event)
        log.info('clone reference: %s', event)

    async def snapshot(self, *, within_deadline: bool = True) -> dict:
        try:
            budget = min(self.probe_timeout, self.remaining()) if within_deadline else self.probe_timeout
            async with asyncio.timeout(budget):
                return await self.page.evaluate(STATE)
        except TimeoutError as exc:
            raise BrowserBusy('Browser chưa phản hồi kịp khi kiểm tra document nguồn.') from exc

    async def choose(self, option: dict):
        if self.selections >= 2:
            raise ExperienceMismatch(f'Trang không giữ được chế độ {self.expected}; chưa đọc thay bằng bản nhẹ.')
        self.selections += 1
        self.note('select_experience', label=option['label'])
        before = None
        with contextlib.suppress(Exception):
            before = await self.page.context.cookies([self.page.url])
        try:
            control = self.page.locator(option['selector'])
            if option['select']:
                await control.select_option(option['value'], timeout=min(5000, self.remaining()*1000))
            else:
                await control.click(timeout=min(5000, self.remaining()*1000))
                if option.get('popover'):
                    confirm = await self.page.evaluate(CONFIRM, option)
                    if not confirm:
                        raise ExperienceMismatch(f'Không xác nhận được điều khiển chọn {self.expected} trên trang nguồn.')
                    await self.page.locator(confirm).click(timeout=min(5000, self.remaining()*1000))
            with contextlib.suppress(Exception):
                after = await self.page.context.cookies([self.page.url])
                if before is not None:
                    self.public_preferences = public_preferences(before, after, option)
        except BrowserError as exc:
            if navigation_error(exc):
                raise
            raise ExperienceMismatch(f'Không chọn được chế độ {self.expected} bằng điều khiển nguồn: {str(exc)[:100]}') from exc

    async def ready(self) -> dict:
        stable, previous = 0, None
        while True:
            self.remaining()
            try:
                state = await self.snapshot()
                status = (state['document'], state['ready'], state['body'], state['busy'], state['fonts'],
                          tuple(o['label'] for o in state['modes'] if o['selected']))
                if status != self.last_status:
                    self.note('readiness', document=state['document'], ready=state['ready'], body=state['body'],
                              busy=state['busy'], fonts=state['fonts'], selected=list(status[-1]))
                    self.last_status = status
                if state['modes'] and self.expected is None:
                    self.expected = next(o['label'] for o in state['modes'] if o['label'].lower().startswith('full '))
                option = next((o for o in state['modes'] if o['label'].casefold()==(self.expected or '').casefold()), None)
                if self.expected and state['body'] and state['ready']!='loading' and not state['busy']:
                    if option is None:
                        raise ExperienceMismatch(f'Không còn điều khiển xác nhận chế độ {self.expected}; dừng đọc để tránh lấy nhầm giao diện.')
                    if not option['selected']:
                        await self.choose(option)
                        stable, previous = 0, None
                        await asyncio.sleep(.2)
                        continue
                eligible = state['body'] and state['ready']!='loading' and state['fonts']=='loaded' and not state['busy']
                signature = (state['document'], state['url'], bool(option and option['selected']))
                stable = stable+1 if eligible and signature==previous else 0
                previous = signature if eligible else None
                if stable >= 2:
                    self.state = state
                    return state
            except Exception as exc:
                if isinstance(exc, TimeoutError):
                    raise ReferenceReadError('Hết thời gian đo/đọc trang nguồn; chưa xác nhận được dữ liệu nhất quán.') from exc
                if isinstance(exc, BrowserBusy):
                    self.busy_probes += 1
                    self.note('browser_busy', probe=self.busy_probes, error=str(exc))
                    if self.busy_probes >= self.attempts:
                        raise
                    stable, previous = 0, None
                    await asyncio.sleep(.2)
                    continue
                if not navigation_error(exc):
                    raise
                self.note('navigation_during_ready', error=str(exc)[:180])
                stable, previous = 0, None
            await asyncio.sleep(.2)

    async def assert_same(self, initial: dict, *, within_deadline: bool = False):
        """Verify a long inspector pass with its own bounded probe.

        The preparation deadline bounds readiness/Reader retries, not the duration of a separate
        Master/scene pass. Reader explicitly keeps its extraction verification inside that deadline.
        """
        try:
            now = await self.snapshot(within_deadline=within_deadline)
        except Exception as exc:
            if navigation_error(exc):
                raise DocumentChanged('Document đang điều hướng lại khi xác nhận kết quả đọc.') from exc
            raise
        if not now['body'] or now['ready']=='loading' or now['document']!=initial['document'] or now['url']!=initial['url']:
            raise DocumentChanged('Document thay đổi trong khi đo/đọc trang nguồn.')
        if self.expected and not any(o['label'].casefold()==self.expected.casefold() and o['selected'] for o in now['modes']):
            raise DocumentChanged('Chế độ trải nghiệm thay đổi trong khi đo/đọc trang nguồn.')

    async def read(self, operation, *, settle: bool = True):
        """Retry the whole measurement, never mix measurements from two documents/experiences."""
        for attempt in range(1, self.attempts+1):
            initial = None
            try:
                initial = await self.ready()
                if settle:
                    async with asyncio.timeout(min(30, self.remaining())):
                        await self.page.evaluate(SETTLE_JS)
                    await self.assert_same(initial, within_deadline=True)
                async with asyncio.timeout(self.remaining()):
                    value = await operation()
                await self.assert_same(initial, within_deadline=True)
                self.note('read_verified', attempt=attempt, document=initial['document'], experience=self.expected)
                return value
            except Exception as exc:
                if isinstance(exc, TimeoutError):
                    raise ReferenceReadError('Hết thời gian đo/đọc trang nguồn; chưa xác nhận được dữ liệu nhất quán.') from exc
                if isinstance(exc, BrowserBusy):
                    self.note('browser_busy_recovery', attempt=attempt, error=str(exc))
                    if attempt == self.attempts:
                        raise
                    continue
                if initial and not navigation_error(exc) and not isinstance(exc, ReferenceReadError):
                    try:
                        await self.assert_same(initial, within_deadline=True)
                    except Exception as changed:
                        if navigation_error(changed):
                            exc = changed
                if not navigation_error(exc):
                    raise
                self.note('document_recovery', attempt=attempt, error=str(exc)[:180])
                if attempt==self.attempts:
                    raise ReferenceReadError('Trang liên tục tải lại khi đọc; chưa thu được một document nhất quán.') from exc
        raise AssertionError('unreachable')

    def report(self) -> dict:
        browser = getattr(getattr(self.page,'context',None),'browser',None)
        return {'status':'verified', 'selected':self.expected, 'document':self.state.get('document'),
                'url':self.state.get('url'), 'events':list(self.events),
                'public_preferences':list(self.public_preferences),
                'browser':getattr(browser,'_cs_launch',{}),
                'scope':'document and experience consistency; not pixel or motion acceptance'}


async def open_reference(page, url: str, *, expected: str | None = None, timeout: float = 120) -> ReferencePage:
    ref = ReferencePage(page, expected=expected, timeout=timeout)
    await goto_ready(page, url, timeout_ms=min(45000, int(timeout*1000)))
    await ref.ready()
    return ref
