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
  addEventListener('load',setup);setTimeout(setup,700);
  document.addEventListener('click',async e=>{const b=e.target.closest('[data-cms-share]');if(!b)return;const url='https://hstu-repository.moh.gov.jm/r/'+encodeURIComponent(b.dataset.cmsShare);
    try{if(navigator.share)await navigator.share({url});else{await navigator.clipboard.writeText(url);b.textContent='Link copied';}}catch(err){if(err.name!=='AbortError')prompt('Copy this link',url);}
  });
  if(cfg.preview)return;
  let busy=false;async function check(){if(busy||document.hidden||!navigator.onLine)return;busy=true;try{const r=await fetch('/cms-generation',{cache:'no-store'});if(r.ok&&(await r.text())!==document.documentElement.dataset.cmsGeneration)location.reload();}catch{}finally{busy=false;}}
  setInterval(check,8000);addEventListener('online',check);document.addEventListener('visibilitychange',check);
})();
