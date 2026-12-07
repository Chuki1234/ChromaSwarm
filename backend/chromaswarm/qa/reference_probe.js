/* Master reference inspection. DOM facts only; semantic image names come from vision separately. */
({ boxes, section }) => {
  const round = n => Math.round(n * 100) / 100;
  const roots = [document];
  const elements = [];
  for (let n = 0; n < roots.length; n++) {
    for (const e of roots[n].querySelectorAll('*')) {
      if (e.matches('html,body') || e.closest('chromaswarm-overlay,chromaswarm-handover,script,style,noscript,template')) continue;
      elements.push(e);
      if (e.shadowRoot) roots.push(e.shadowRoot);
    }
  }
  const state = window.__csReferenceInspection ||= { next: 0, elements: new Map() };
  const visibleBox = (e, viewport=false) => {
    const r=e.getBoundingClientRect(); let left=r.left,right=r.right,top=r.top,bottom=r.bottom;
    let p=e.parentElement || e.getRootNode().host;
    while(p){const s=getComputedStyle(p),b=p.getBoundingClientRect();
      if(/hidden|clip|scroll|auto/.test(s.overflowX)){left=Math.max(left,b.left);right=Math.min(right,b.right);}
      if(/hidden|clip|scroll|auto/.test(s.overflowY)){top=Math.max(top,b.top);bottom=Math.min(bottom,b.bottom);}
      p=p.parentElement || p.getRootNode().host;
    }
    if(viewport){left=Math.max(0,left);right=Math.min(innerWidth,right);top=Math.max(0,top);bottom=Math.min(innerHeight,bottom);}
    return {x:left+scrollX,y:top+scrollY,width:Math.max(0,right-left),height:Math.max(0,bottom-top)};
  };
  state.visibleBox=visibleBox;
  const idOf = e => {
    if (!state.elements.has(e)) state.elements.set(e, `m${++state.next}`);
    return state.elements.get(e);
  };
  const path = e => {
    const parts = [];
    while (e && e !== document.body) {
      const root = e.getRootNode();
      const siblings = e.parentElement ? [...e.parentElement.children] : [...root.children];
      parts.unshift(`${e.localName}:nth-child(${siblings.indexOf(e) + 1})`);
      if (e.parentElement) e = e.parentElement;
      else if (root.host) { parts.unshift('>>>'); e = root.host; }
      else break;
    }
    return 'body > ' + parts.join(' > ').replaceAll(' > >>> > ', ' >>> ');
  };
  const kindOf = (e, s) => {
    const tag = e.localName, role = e.getAttribute('role');
    if (tag === 'canvas' || tag === 'spline-viewer' || tag === 'model-viewer') return 'canvas';
    if (tag === 'img' || tag === 'image') return 'image';
    if (tag === 'svg') return 'icon';
    if (tag === 'video' || tag === 'iframe') return tag;
    if (tag === 'button' || ['button','tab','switch','checkbox','radio','menuitem','combobox'].includes(role)) return 'button';
    if (tag === 'a') return 'link';
    if (['input','textarea','select'].includes(tag)) return 'input';
    if (/^h[1-6]$/.test(tag)) return 'heading';
    if (e.closest('svg,canvas,spline-viewer,model-viewer')) return null;
    if (s.backgroundImage !== 'none' && /url\(/.test(s.backgroundImage)) return 'background-image';
    if (['article','li','fieldset'].includes(tag) || e.getAttribute('data-component') ||
        (e.children.length && (parseFloat(s.borderTopWidth) > 0 || s.boxShadow !== 'none' ||
         (parseFloat(s.borderRadius) > 0 && !['transparent','rgba(0, 0, 0, 0)'].includes(s.backgroundColor))))) return 'card';
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return 'text';
    if (['::before','::after'].some(p=>!['none','normal'].includes(getComputedStyle(e,p).content)) ||
        (!e.children.length && (parseFloat(s.borderTopWidth)>0 || !['transparent','rgba(0, 0, 0, 0)'].includes(s.backgroundColor)))) return 'icon';
    if (['header','footer','nav','section','form','main','details','summary'].includes(tag) ||
        (e.children.length > 1 && /flex|grid/.test(s.display))) return 'container';
    return null;
  };
  const boxOf = e => {
    const r = e.getBoundingClientRect();
    return { x: round(r.left + scrollX), y: round(r.top + scrollY), width: round(r.width), height: round(r.height) };
  };
  const visible = (e, s, r) => r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden' &&
    Number(s.opacity) !== 0 && e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true});
  const clipped = [];
  const candidates = elements.flatMap(e => {
    const s = getComputedStyle(e), r = boxOf(e);
    if (!visible(e, s, r)) return [];
    const kind = kindOf(e,s); if (!kind) return [];
    const painted=visibleBox(e);
    if(!painted.width || !painted.height){clipped.push({kind,name:(e.getAttribute('aria-label')||e.getAttribute('alt')||e.localName).slice(0,180),box:r});return [];}
    // Prefer the nearest actual section ancestor; geometry is the fallback when the Reader has no selector.
    const ancestor = e.closest('[data-swarm-section]')?.getAttribute('data-swarm-section');
    const root = e.closest('section,header,footer,nav');
    const rootBox = root ? boxOf(root) : null;
    const rootsByDistance = rootBox ? Object.entries(boxes).map(([id,b])=>({id,distance:Math.abs(rootBox.y-b.top)+
      Math.abs(rootBox.x-(b.left||0))+Math.abs(rootBox.width-b.width)+Math.abs(rootBox.height-b.height)})).sort((a,b)=>a.distance-b.distance) : [];
    const owner = rootsByDistance[0]?.distance <= Math.max(64,(rootBox?.height||0)*.1) ? rootsByDistance[0].id : null;
    const hits = Object.entries(boxes).filter(([,b]) => r.y + Math.min(r.height/2, 10) >= b.top &&
      r.y + Math.min(r.height/2, 10) < b.top + b.height);
    const spansPage = kind==='container' && Object.values(boxes).filter(b=>b.top>=r.y && b.top+b.height<=r.y+r.height).length>2;
    const sid = ancestor && boxes[ancestor] ? ancestor : owner || (spansPage ? 'page' : hits.sort((a,b)=>a[1].height-b[1].height)[0]?.[0] || 'page');
    return [{e,s,r,kind,sid}];
  });
  const selected = new Set(candidates.map(c=>c.e));
  const items = candidates.filter(c=>c.sid===section).map(({e,s,r,kind,sid}) => {
    const id = idOf(e); e.setAttribute('data-cs-inspect',id);
    let parent = e.parentElement;
    while(parent && !selected.has(parent)) parent=parent.parentElement;
    const text = (e.innerText || e.textContent || '').trim().replace(/\s+/g,' ').slice(0,240);
    const name = e.getAttribute('aria-label') || e.getAttribute('alt') || e.getAttribute('title') ||
      e.getAttribute('data-component') || (/^(heading|text|link|button)$/.test(kind) ? text : '') || e.id || e.localName;
    const closestCard = e.closest('article,li,[data-component],[class*="card" i]');
    const context = (closestCard?.innerText || e.parentElement?.innerText || '').trim().replace(/\s+/g,' ').slice(0,500);
    const media = /^(image|background-image|canvas|video|icon|iframe)$/.test(kind) ? {
      source: (e.currentSrc || e.src || e.getAttribute('href') || s.backgroundImage || '').slice(0,2000),
      alt: e.getAttribute('alt') || '', context,
      natural_width: e.naturalWidth || e.videoWidth || null, natural_height: e.naturalHeight || e.videoHeight || null,
      object_fit:s.objectFit, object_position:s.objectPosition, background_size:s.backgroundSize,
      background_position:s.backgroundPosition, transform:s.transform,
      rendering: window.__csCanvasContexts?.get(e) || (e.localName==='spline-viewer'?'spline':e.localName==='model-viewer'?'model-viewer':null),
    } : null;
    return {id,section:sid,parent:parent?idOf(parent):null,kind,name:name.slice(0,180),tag:e.localName,
      selector:path(e),target:`[data-cs-inspect="${id}"]`,box:r,visible_box:visibleBox(e),
      section_position:{x:round(r.x-(boxes[sid]?.left||0)),y:round(r.y-(boxes[sid]?.top||0))},
      style:{color:s.color,background:s.backgroundColor,border:s.border,border_radius:s.borderRadius,
        padding:s.padding,margin:s.margin,gap:s.gap,display:s.display,position:s.position,
        font_family:s.fontFamily,font_size:s.fontSize,font_weight:s.fontWeight,line_height:s.lineHeight,
        letter_spacing:s.letterSpacing,text_align:s.textAlign}, media,
      pseudos:['::before','::after'].flatMap(p=>{const t=getComputedStyle(e,p);return t.content && !['none','normal','""'].includes(t.content)
        ? [{kind:p,content:t.content,color:t.color,background:t.backgroundColor,width:t.width,height:t.height,font_size:t.fontSize}] : [];}),
      visited:false};
  });
  const hiddenControls = elements.filter(e=>e.matches('button,a[href],input,select,textarea,[role="button"],[role="tab"]') &&
    !visible(e,getComputedStyle(e),boxOf(e))).length;
  return {items,hidden_controls:hiddenControls,clipped_components:clipped,shadow_roots:roots.length-1};
}
