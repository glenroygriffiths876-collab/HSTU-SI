(() => {
  'use strict';
  const cfg = JSON.parse(document.getElementById('cms-options').textContent);
  function filters(section,kind) {
    if (!section || section.querySelector('[data-library-filters]')) return;
    const grid=section.querySelector('.hstu-refine-grid');
    if (!grid || !grid.querySelector('[data-cms-id]')) return;
    const box=document.createElement('div');box.className='toolbar-inner';box.dataset.libraryFilters='1';
    const search=document.createElement('input');search.type='search';search.placeholder=kind==='poster'?'Search these materials':'Search these publications';search.setAttribute('aria-label',search.placeholder);
    const select=document.createElement('select');select.setAttribute('aria-label','Filter by category');select.add(new Option('All categories',''));
    cfg.categories.filter(x=>x.kind===kind).forEach(x=>select.add(new Option(x.label,x.id)));
    const count=document.createElement('span');count.setAttribute('role','status');box.append(search,select,count);grid.before(box);
    function update(){let n=0;for(const c of section.querySelectorAll('[data-cms-id]')){
      const show=(!select.value||c.dataset.cmsCategory.split('|').includes(select.value))&&(c.textContent+' '+c.dataset.cmsSearch).toLowerCase().includes(search.value.trim().toLowerCase());
      c.hidden=!show;c.style.display=show?'':'none';if(show)n++;
    }count.textContent=n+(n===1?' item':' items');}
    search.addEventListener('input',update);select.addEventListener('change',update);update();
  }
  function setup(){['resources-posters','resources-presentations'].forEach(id=>filters(document.getElementById(id),'poster'));document.querySelectorAll('#view-reports .hstu-parity-group').forEach(s=>filters(s,'publication'));}
  function albums(){
    const grid=document.getElementById('hstuGalleryGrid'), search=document.getElementById('hstuGallerySearch');
    if(!grid||!search||document.getElementById('cms-album'))return;
    const names=[...new Set([...grid.querySelectorAll('[data-album]')].map(c=>c.dataset.album).filter(Boolean))];
    if(!names.length)return;
    const select=document.createElement('select');select.id='cms-album';select.setAttribute('aria-label','Gallery album');select.add(new Option('All albums',''));
    names.forEach(n=>select.add(new Option(n,n)));search.after(select);
    select.onchange=()=>{window.hstuManagedAlbum=select.value;search.dispatchEvent(new Event('input'));};
  }
  addEventListener('load',albums);setTimeout(albums,720);
  addEventListener('load',setup);setTimeout(setup,700);
  document.addEventListener('click',async e=>{const b=e.target.closest('[data-cms-share]');if(!b)return;const url='https://hstu-repository.moh.gov.jm/r/'+encodeURIComponent(b.dataset.cmsShare);
    try{if(navigator.share)await navigator.share({url});else{await navigator.clipboard.writeText(url);b.textContent='Link copied';}}catch(err){if(err.name!=='AbortError')prompt('Copy this link',url);}
  });
  if(cfg.map){
    const banner=document.createElement('div');
    banner.textContent='Page editor · Select an outlined heading, paragraph or link to edit it.';
    banner.style.cssText='position:sticky;top:0;z-index:9100;padding:9px 16px;background:#15483d;color:white;font:600 15px system-ui';
    document.body.prepend(banner);
    const sheet=document.createElement('style');sheet.textContent='[data-cms-field]{outline:2px dashed #286f5a;outline-offset:3px;cursor:pointer}';document.head.append(sheet);
    const activate=e=>{const el=e.target.closest('[data-cms-field]');if(!el)return;e.preventDefault();e.stopImmediatePropagation();location.assign('/admin/#edit/'+encodeURIComponent(el.dataset.cmsField));};
    const prepare=()=>{const heading=document.querySelector('.home-hero h1');if(heading)heading.dataset.cmsField='home-introduction';document.querySelectorAll('[data-cms-field]').forEach(n=>{n.tabIndex=0;n.setAttribute('role','button');});};
    setTimeout(prepare,700);document.addEventListener('click',activate,true);document.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')activate(e);},true);
  }
  if(cfg.focus){
    const x=cfg.focus;setTimeout(()=>{
      const selector=({research:'#refineResearchSearch',manual:'#manualSearch',photo:'#hstuGallerySearch',service:'#locationSearch'})[x.kind];
      const el=selector&&document.querySelector(selector);
      if(el&&el.offsetParent){el.value=x.title;el.dispatchEvent(new Event('input',{bubbles:true}));el.scrollIntoView({block:'center'});}
      const card=document.querySelector('[data-cms-id="'+CSS.escape(x.id)+'"]');if(card)card.scrollIntoView({block:'center'});
    },750);
  }
  if(cfg.preview)return;
  let busy=false;async function check(){if(busy||document.hidden||!navigator.onLine)return;busy=true;try{const r=await fetch('/cms-generation',{cache:'no-store'});if(r.ok&&(await r.text())!==document.documentElement.dataset.cmsGeneration)location.reload();}catch{}finally{busy=false;}}
  setInterval(check,8000);addEventListener('online',check);document.addEventListener('visibilitychange',check);
})();
