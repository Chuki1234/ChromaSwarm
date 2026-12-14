"""Isolated QA instrumentation. Never injected into a user's preview or exported app.

Network/bootstrap runs normally. RAF, performance.now and CSS/Web Animations are stepped together,
anchored to component readiness. The same sequence is replayed without screenshot auto-fast-forward.
"""

STEP_CLOCK = r'''(() => {
  const callbacks=new Map(), animations=new Map(), contexts=new Map(), timers=new Map();
  let time=0, next=1, native=window.__chromaNativeBootstrap===true;
  const realNow=performance.now.bind(performance);
  const realDate=Date.now.bind(Date),raf=window.requestAnimationFrame.bind(window),cancelRaf=window.cancelAnimationFrame.bind(window);
  const nativeRafs=new Map(),nativeTimers=new Map();
  const created=realNow();
  let epoch=Date.now();
  Object.defineProperty(performance,'now',{value:()=>native?realNow():time, configurable:true});
  Date.now=()=>native?realDate():epoch+time;
  window.requestAnimationFrame=fn=>{const id=next++;callbacks.set(id,fn);
    if(native)nativeRafs.set(id,raf(t=>{nativeRafs.delete(id);callbacks.delete(id);fn(t)}));return id};
  window.cancelAnimationFrame=id=>{callbacks.delete(id);if(nativeRafs.has(id))cancelRaf(nativeRafs.get(id));nativeRafs.delete(id)};
  const timeout=window.setTimeout.bind(window), clearNative=window.clearTimeout.bind(window);
  const fireNative=id=>{const t=timers.get(id);nativeTimers.delete(id);if(!t||!native)return;
    if(t.interval===null)timers.delete(id);else {t.wall=realNow()+t.interval;nativeTimers.set(id,timeout(()=>fireNative(id),t.interval))}
    t.fn(...t.args);};
  const timer=(fn,delay,args,interval)=>{
    if(typeof fn!=='function')return timeout(fn,delay,...args);
    const id=next++;timers.set(id,{fn,args,due:time+Math.max(0,Number(delay)||0),wall:realNow()+Math.max(0,Number(delay)||0),interval});
    if(native)nativeTimers.set(id,timeout(()=>fireNative(id),Math.max(0,Number(delay)||0)));return id;
  };
  window.setTimeout=(fn,delay=0,...args)=>timer(fn,delay,args,null);
  window.setInterval=(fn,delay=0,...args)=>timer(fn,delay,args,Math.max(1,Number(delay)||1));
  window.clearTimeout=window.clearInterval=id=>{timers.delete(id);if(nativeTimers.has(id))clearNative(nativeTimers.get(id));nativeTimers.delete(id)};
  const get=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(type,...args){
    const context=get.call(this,type,...args);
    if(context && !contexts.has(this)){
      const record={type,draws:0};contexts.set(this,record);
      for(const name of type==='2d'?['fill','stroke','fillRect','strokeRect','drawImage','putImageData','fillText','strokeText']:
        ['drawArrays','drawElements','drawArraysInstanced','drawElementsInstanced']){
        const original=context[name];if(typeof original!=='function')continue;
        context[name]=function(...values){record.draws++;return original.apply(this,values)};
      }
    }
    return context;
  };
  const sync=()=>{
    for(const a of document.getAnimations()){
      if(!animations.has(a))animations.set(a,{start:time, state:a.playState});
      const record=animations.get(a);
      if(record.state!=='paused'){a.pause();a.currentTime=Math.max(0,time-record.start)}
    }
  };
  window.__cvClock={
    freeze(){if(!native)return;time=realNow();epoch=realDate()-time;native=false;
      for(const id of nativeRafs.values())cancelRaf(id);nativeRafs.clear();
      for(const id of nativeTimers.values())clearNative(id);nativeTimers.clear();
      for(const t of timers.values())t.due=time+Math.max(0,t.wall-realNow());
      for(const a of document.getAnimations())animations.set(a,{start:time-(Number(a.currentTime)||0),state:a.playState});sync();},
    bootstrap(){if(native)return;for(const [id,t] of [...timers])if(t.wall<=realNow()){
      if(t.interval===null)timers.delete(id);else {t.wall+=t.interval;t.due=time+t.interval}t.fn(...t.args)}},
    step(ms){if(native)throw Error('Freeze after native readiness before stepping');sync();time+=ms;
      for(const [id,t] of [...timers])if(t.due<=time){if(t.interval===null)timers.delete(id);else t.due+=t.interval;t.fn(...t.args)}
      const list=[...callbacks.values()];callbacks.clear();for(const fn of list)fn(time);sync();},
    inspect(selector){const e=document.querySelector(selector);if(!e)return null;
      const r=e.getBoundingClientRect(),s=getComputedStyle(e),c=e.matches('canvas')?e:e.querySelector('canvas');
      const active=document.getAnimations().filter(a=>a.effect?.target===e || e.contains(a.effect?.target));
      return {tag:e.localName,box:{x:r.x,y:r.y,width:r.width,height:r.height},opacity:s.opacity,transform:s.transform,
        buffer:c?{width:c.width,height:c.height}:null,draws:c?(contexts.get(c)?.draws||0):null,
        media:e.matches('video')?{ready:e.readyState,time:e.currentTime}:null,
        animation:active.map(a=>({name:a.animationName||a.transitionProperty||'web-animation',time:a.currentTime,
          timing:{duration:a.effect.getTiming().duration,delay:a.effect.getTiming().delay,easing:a.effect.getTiming().easing,
            iterations:String(a.effect.getTiming().iterations)},keyframes:a.effect.getKeyframes()})),
        wall_ms:Math.round(realNow()-created),time,pending_timers:timers.size};},
    async seekVideos(ms){for(const v of document.querySelectorAll('video')){
      v.pause();const r=v.getBoundingClientRect();
      if(!r.width || !r.height || r.bottom<=0 || r.top>=innerHeight || r.right<=0 || r.left>=innerWidth)continue;
      if(v.readyState<2 || !Number.isFinite(v.duration) || v.duration<=0)continue;
      const t=v.loop?(ms/1000)%v.duration:Math.min(ms/1000,v.duration);
      if(Math.abs(v.currentTime-t)<.001)continue;
      await new Promise((resolve,reject)=>{const done=()=>{clearNative(timer);v.removeEventListener('seeked',done);resolve()};
        const timer=timeout(()=>{v.removeEventListener('seeked',done);reject(Error('Video seek did not decode'))},3000);
        v.addEventListener('seeked',done,{once:true});v.currentTime=t;});
    }},
    hide(selector){const e=document.querySelector(selector);if(!e)throw Error('Missing target');
      const original=e.getAttribute('style');e.style.setProperty('visibility','hidden','important');
      return original;},
    restore(selector,original){const e=document.querySelector(selector);if(!e)return;
      if(original===null)e.removeAttribute('style');else e.setAttribute('style',original);}
  };
})();'''
