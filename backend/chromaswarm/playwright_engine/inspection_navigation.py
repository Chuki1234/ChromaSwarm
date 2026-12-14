"""Keep inspection navigation local: visible targets never recenter the page.

Use DOM scrolling rather than Playwright's stability wait: moving marquee targets
are intentionally unstable during the motion pass.
"""

VISIBLE_RECT = """e => {
 const r=e.getBoundingClientRect();
 let l=Math.max(0,r.left),t=Math.max(0,r.top),rr=Math.min(innerWidth,r.right),b=Math.min(innerHeight,r.bottom);
 for(let p=e.parentElement || e.getRootNode().host;p;p=p.parentElement || p.getRootNode().host){
   const s=getComputedStyle(p),q=p.getBoundingClientRect();
   if(/hidden|clip|scroll|auto/.test(s.overflowX)){l=Math.max(l,q.left);rr=Math.min(rr,q.right)}
   if(/hidden|clip|scroll|auto/.test(s.overflowY)){t=Math.max(t,q.top);b=Math.min(b,q.bottom)}
 }
 return {x:l,y:t,width:Math.max(0,rr-l),height:Math.max(0,b-t)};
}"""

REVEAL = """async e => {
 const r=e.getBoundingClientRect(),v=(""" + VISIBLE_RECT + """)(e);
 if(v.width>=Math.min(32,r.width) && v.height>=Math.min(32,r.height))return false;
 e.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
 await new Promise(resolve=>{requestAnimationFrame(resolve);setTimeout(resolve,50)});
 return true;
}"""
