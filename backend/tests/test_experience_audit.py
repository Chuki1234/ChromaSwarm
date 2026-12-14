import asyncio
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer

from chromaswarm.clone.experience_audit import audit_urls,checkpoints,compare
from chromaswarm.clone.reference_page import public_preferences,preference_script


def test_public_experience_is_recomposed_without_authentication_storage():
    after=[{'name':'site-experience','value':'full','httpOnly':False},
           {'name':'auth-mode','value':'full','httpOnly':False},
           {'name':'session-mode','value':'full','httpOnly':False},
           {'name':'another-mode','value':'opaque-secret','httpOnly':False},
           {'name':'hidden-experience','value':'full','httpOnly':True}]
    result=public_preferences([],after,{'value':'full'})
    assert result==[{'name':'site-experience','value':'full','source':'public-experience-control'}]
    assert not public_preferences(after,after,{'value':'full'})
    payload=preference_script(result)
    assert 'opaque-secret'not in payload and 'auth-mode'not in payload and 'site-experience'in payload


def test_scroll_checkpoints_include_sections_and_both_page_ends_with_a_bound():
    points=checkpoints(30000,900,[{'top':1250}],budget=40)
    assert points[0]==0 and points[-1]==29100 and len(points)<=40
    assert checkpoints(400,900)==[0]


def test_static_fallback_or_changed_renderer_cannot_pass_native_evidence():
    def report(context):
        return {'frames':[{'facts':{'scroll_y':0,'canvases':[{'selector':'#scene','context':context}]}}],
                'interactions':[],'unverified':[],'keyboard':{},'page_errors':[]}
    original=report({'kind':'webgl2','draws':10})
    for substitute in (None,{'kind':'2d','draws':99},{'kind':'webgl2','draws':0}):
        result=compare(original,report(substitute))
        assert result['status']=='failed'and not result['exact_pixels']


SITE='''<!doctype html><style>body{margin:0;height:1000px}button{position:fixed;top:12px;left:12px;width:110px;height:42px}button:hover{background:rgb(12,120,200)}#panel{position:fixed;top:60px;background:#ddd}canvas{position:fixed;right:0;top:0;width:100px;height:100px}</style>
<h1>Anonymous fixture</h1><button id="menu" type="button" aria-expanded="false">Menu</button><p id="panel" hidden>Menu content</p>
<form><button style="top:300px" aria-expanded="false">Do not submit</button></form>
<button id="unsafe" style="top:400px" onclick="fetch('/forbidden')">Unclassified action</button>
<canvas width="100" height="100"></canvas><script>
document.querySelector('#menu').onclick=()=>{const b=document.querySelector('#menu');b.setAttribute('aria-expanded',b.getAttribute('aria-expanded')==='true'?'false':'true');document.querySelector('#panel').hidden=b.getAttribute('aria-expanded')!=='true'};
const g=document.querySelector('canvas').getContext('2d');function draw(){g.clearRect(0,0,100,100);g.fillRect(scrollY/10,10,20,20);requestAnimationFrame(draw)}draw();
</script>'''


def test_native_capture_compares_scroll_and_clicks_without_submitting_forms(tmp_path):
    (tmp_path/'source.html').write_text(SITE)
    (tmp_path/'built.html').write_text(SITE.replace("b.setAttribute('aria-expanded',b.getAttribute('aria-expanded')==='true'?'false':'true')","void 0"))
    requested=[]
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):requested.append(self.path);super().do_GET()
    server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        result=asyncio.run(audit_urls(base+'/source.html',base+'/built.html',tmp_path/'evidence',
                        points=[0,120,300],viewport=(320,240),control_budget=3,page_budget=50))
    finally:server.shutdown();server.server_close()
    assert len(result['source']['frames'])==3 and len(result['built']['frames'])==3,result
    assert result['source']['wheel']['verified']
    assert any(f['kind']=='control-state'for f in result['failures']),result
    assert not any('/forbidden'in p for p in requested)
    assert (tmp_path/'evidence/index.html').is_file()
    assert json.loads((tmp_path/'evidence/EXPERIENCE.json').read_text())['status']=='failed'


def test_discovered_assets_go_back_through_build_and_qa_gates(tmp_path):
    from tests.test_build import FakeBuild
    from tests.test_clone import fake_reader,drive
    from chromaswarm.state_machine.graph import Deps,PipelineRunner
    class NativeBuild(FakeBuild):
        def __init__(self):super().__init__();self.native_calls=0
        async def native_experience(self,*args,**kwargs):
            self.native_calls+=1;self.log.append('native')
            return {'status':'observed','failures':[],'unverified':[],
                    'asset_discovery':{'added':1 if self.native_calls==1 else 0,'assets':2,'bytes':20}}
    b=NativeBuild();runner=PipelineRunner(Deps(artifacts_root=tmp_path,clone_reader=fake_reader(),build=b))
    async def run():
        await drive(runner,'native-flow',['clone',{'url':'https://fixture.test/'}])
        return await runner.answer('native-flow',{'approve':True})
    result=asyncio.run(run());p=result['pipeline']
    assert p.step.value=='B12'and p.clone.runtime_asset_rounds==1 and p.clone.native_audit_runs==2
    assert b.log.count('integrate')==2 and b.log.count('qa')==1
    assert b.log.index('native')<b.log.index('qa')


def test_native_failure_blocks_otherwise_exact_clone_verdict():
    from types import SimpleNamespace
    from chromaswarm.clone.verdict import judge
    clone=SimpleNamespace(sketch={},inspection=None,motion_report={},visual_motion=None,
                          native_experience={'status':'failed'})
    p=SimpleNamespace(clone=clone,qa_passed=True,qa_failures=[],clone_compare={},clone_fidelity=100)
    assert judge(p,{'passed':10,'total':10,'pct':100,'sections':[]}).status=='failed'
