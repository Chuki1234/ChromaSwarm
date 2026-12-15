import asyncio
from types import SimpleNamespace

import pytest

from chromaswarm.clone.browser import launch_chromium


def test_clone_uses_regular_chromium_and_keeps_launch_options(monkeypatch):
    calls=[]
    async def launch(**options):
        calls.append(options);return SimpleNamespace(version='test')
    pw=SimpleNamespace(chromium=SimpleNamespace(launch=launch))
    monkeypatch.delenv('CHROMASWARM_CLONE_BROWSER_CHANNEL',raising=False)
    browser=asyncio.run(launch_chromium(pw,headless=True,args=['--window-position=0,0']))
    assert calls==[{'channel':'chromium','headless':True,'args':['--window-position=0,0']}]
    assert browser._cs_launch['channel']=='chromium'
    monkeypatch.setenv('CHROMASWARM_CLONE_BROWSER_CHANNEL','shell')
    asyncio.run(launch_chromium(pw,headless=True))
    assert calls[-1]=={'headless':True}
    monkeypatch.setenv('CHROMASWARM_CLONE_BROWSER_CHANNEL','invalid')
    with pytest.raises(ValueError):asyncio.run(launch_chromium(pw))


def test_native_browser_records_the_actual_canvas_renderer(tmp_path,monkeypatch):
    from playwright.async_api import async_playwright
    from chromaswarm.clone.experience_audit import HOOK,FACTS
    monkeypatch.delenv('CHROMASWARM_CLONE_BROWSER_CHANNEL',raising=False)
    async def run():
        async with async_playwright()as pw:
            browser=await launch_chromium(pw)
            try:
                page=await browser.new_page();await page.add_init_script(HOOK)
                path=tmp_path/'gpu.html';path.write_text('<canvas width="100" height="100"></canvas><script>const g=document.querySelector("canvas").getContext("webgl2");g.clearColor(1,0,0,1);g.clear(g.COLOR_BUFFER_BIT)</script>')
                await page.goto(path.as_uri());return await page.evaluate(FACTS),browser._cs_launch
            finally:await browser.close()
    facts,metadata=asyncio.run(run())
    assert metadata['channel']=='chromium'
    assert facts['canvases'][0]['context']['kind']=='webgl2'
    assert facts['canvases'][0]['context']['renderer']


def test_shared_runtime_keeps_creative_launch_and_uses_native_clone_checker(tmp_path,monkeypatch):
    from chromaswarm.build.runtime import LocalBuildRuntime
    calls=[]
    async def launch(**options):
        calls.append(options);return SimpleNamespace(version='test')
    monkeypatch.delenv('CHROMASWARM_CLONE_BROWSER_CHANNEL',raising=False)
    runtime=LocalBuildRuntime(tmp_path,headed=False)
    for sid,clone in [('creative',False),('clone',True)]:
        session=runtime._s(sid);session.clone_mode=clone
        session.pw=SimpleNamespace(chromium=SimpleNamespace(launch=launch))
        asyncio.run(runtime._checker(session))
    assert calls==[{'headless':True},{'channel':'chromium','headless':True}]


def test_reopened_saved_clone_restores_its_browser_mode_without_rewriting_app(tmp_path,monkeypatch):
    import json
    from unittest.mock import AsyncMock
    from chromaswarm.build.runtime import LocalBuildRuntime
    runtime=LocalBuildRuntime(tmp_path,headed=False);s=runtime._s('saved')
    root=s.workspace.root;(root/'public/reference').mkdir(parents=True)
    (root/'package.json').write_text('{}')
    manifest=root/'public/reference/SOURCE_MANIFEST.json'
    content=json.dumps({'url':'https://sample.test/','sections':['hero'],'experience':{'selected':'Full experience'}})
    manifest.write_text(content)
    monkeypatch.setattr(s.workspace,'install',AsyncMock())
    monkeypatch.setattr(s.server,'start',AsyncMock(return_value='http://localhost:3300'))
    monkeypatch.setattr(runtime,'_open_window',AsyncMock())
    monkeypatch.setattr(runtime,'handover',AsyncMock())
    assert asyncio.run(runtime.reopen('saved','http://localhost:3300/',[]))=='http://localhost:3300'
    assert s.clone_mode and s.source_snapshot and s.source_experience['selected']=='Full experience'
    assert manifest.read_text()==content


def test_continuous_source_network_does_not_replace_document_or_error_gates(tmp_path):
    from unittest.mock import AsyncMock
    from playwright.async_api import TimeoutError as PlaywrightTimeout,Error
    from chromaswarm.build.runtime import LocalBuildRuntime
    runtime=LocalBuildRuntime(tmp_path,headed=False);s=runtime._s('streaming')
    s.source_snapshot=True
    s.page=SimpleNamespace(wait_for_load_state=AsyncMock(side_effect=PlaywrightTimeout('still streaming')))
    assert asyncio.run(runtime._network_quiet(s))is False
    assert s.page.wait_for_load_state.call_args.kwargs=={'timeout':1500}
    assert s.network_warnings[0]['kind']=='continuous-network'
    s.page.wait_for_load_state=AsyncMock(side_effect=Error('Page closed'))
    with pytest.raises(Error):asyncio.run(runtime._network_quiet(s))
    s.source_snapshot=False
    s.page.wait_for_load_state=AsyncMock(side_effect=PlaywrightTimeout('still streaming'))
    with pytest.raises(PlaywrightTimeout):asyncio.run(runtime._network_quiet(s))
    assert s.page.wait_for_load_state.call_args.kwargs=={}
