'use strict';
const $=s=>document.querySelector(s), main=$('#main'), dialog=$('#dialog');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={ws:null,media:null,user:{},rec:null,view:'overview',dirty:false,page:0};
const names={overview:'Overview',home:'Homepage',research:'Research',publication:'Publications',manual:'Manuals and guidelines',poster:'Posters and educational materials',photo:'Gallery and photographs',service:'Service directory',page:'Pages and sections',resource:'Other resources',gia:'Gia content sources',categories:'Categories and filters',media:'Media library',drafts:'Drafts',bin:'Recycle bin',users:'User management',activity:'Activity history',backups:'Settings and backups'};
const noun={home:'homepage announcement',research:'research record',publication:'publication',manual:'manual',poster:'poster',photo:'photograph',service:'service location',page:'page section',resource:'resource',gia:'Gia source'};
const groups={'Workspace':['overview','drafts'],'Public content':['home','research','publication','manual','poster','photo','service','page','resource','gia'],'Library':['categories','media','bin'],'Administration':['activity','users','backups']};
const icons={overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',home:'m3 11 9-8 9 8 M5 10v11h14V10',book:'M3 4q5-2 9 1 4-3 9-1v15q-5-2-9 1-4-3-9-1z M12 5v15',photo:'M3 4h18v16H3z M4 17l5-6 4 4 3-4 5 6 M7 8h1',service:'M12 21s7-7 7-12a7 7 0 1 0-14 0c0 5 7 12 7 12z M10 8h4',categories:'M3 6h18 M3 12h18 M3 18h18 M7 4v4 M16 10v4 M10 16v4',bin:'M3 6h18 M8 6V3h8v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',activity:'M3 12h4l3-7 4 14 3-7h4',backups:'M3 16v5h18v-5 M12 3v12 M7 10l5 5 5-5',drafts:'M4 20l4-1L20 7l-4-4L4 15z',gia:'M3 4h18v13H9l-6 4z M7 9h10 M7 13h7',users:'M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M3 21v-2a6 6 0 0 1 12 0v2 M16 7a3 3 0 0 1 0 6'};
const canEdit=()=>['admin','manager','editor'].includes(state.user.role),canPublish=()=>['admin','manager'].includes(state.user.role);
const date=t=>t?new Date(t*1000).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'}):'';
const btn=(label,act,cls='')=>'<button type="button" class="'+cls+'" data-act="'+esc(act)+'">'+esc(label)+'</button>';
const opt=(v,label,sel)=>'<option value="'+esc(v)+'"'+(v===sel?' selected':'')+'>'+esc(label)+'</option>';
const intro=(title,desc,k='Staff workspace')=>'<p class="eyebrow">'+esc(k)+'</p><h1>'+esc(title)+'</h1><p class="intro">'+esc(desc)+'</p>';
const empty=t=>'<p class="empty">'+esc(t)+'</p>';
let timer;
function notify(msg,error=false){clearTimeout(timer);const note=$('#notice');note.textContent=msg;note.classList.toggle('error',error);timer=setTimeout(()=>note.textContent='',8000);}
const showError=e=>notify(e.message||'The request could not be completed.',true);
async function api(url,body,opts={}){
  const init={cache:'no-store',...opts};
  if(body!==undefined)Object.assign(init,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':state.user.csrf},body:JSON.stringify(body)});
  const r=await fetch(url,init),data=await r.json().catch(()=>({detail:'The server could not complete this request.'}));
  if(!r.ok){if(r.status===401){state.dirty=false;location.replace('/admin/login');}throw Error(typeof data.detail==='string'?data.detail:'Check the form and try again.');}
  return data;
}
async function refresh(){state.ws=await api('/api/workspace');}
function dest(v){return state.ws.sectionNames[v]||({presentations:'Presentations',print:'Campaign print assets',learning:'Learning links',additional:'Additional resources',references:'Official national references',library:'PDF source index',capacity:'Capacity Building','data-audit':'Data Audit and Utilization',reports:'Reports',resources:'Resources',services:'Find Services',gallery:'Gallery'})[v]||names[v]||v||'Repository';}
function navigation(){$('#nav').innerHTML=Object.entries(groups).map(([group,keys])=>'<p class="navlabel">'+group+'</p>'+keys.filter(k=>state.user.role==='admin'||!['users','backups'].includes(k)).map(k=>
  '<a class="navlink" href="#'+k+'" '+(k===state.view?'aria-current="page"':'')+'><svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linejoin="round" aria-hidden="true"><path d="'+(icons[k]||(['poster','media'].includes(k)?icons.photo:icons.book))+'"/></svg>'+names[k]+'</a>').join('')).join('');}
function status(r){return r.deleted?'In recycle bin':!r.is_live?'Draft':r.has_draft?'Published · draft changes':'Published';}
function row(r){return '<button class="item" data-open="'+esc(r.id)+'">'+(r.image?'<img class="thumb" alt="" loading="lazy" src="/admin/files/'+esc(r.image)+'">':'')+'<span class="body"><strong>'+esc(r.title)+'</strong><small>'+esc(names[r.kind]+' · '+dest(r.section))+'</small></span><span class="pill '+(r.is_live?'':'draft')+'">'+status(r)+'</span></button>';}
function audit(rows){return rows.map(r=>'<div class="statusrow"><strong>'+esc(r.action)+'</strong> '+esc(r.label)+'<br><small class="date">'+esc(r.actor)+' · '+date(r.time)+'</small></div>').join('')||empty('Staff activity will appear here.');}
function overview(){const all=state.ws.items.filter(r=>!r.deleted),live=all.filter(r=>r.is_live),drafts=all.filter(r=>r.has_draft);
  const listing=(arr,key)=>arr.slice().sort((a,b)=>b[key]-a[key]).slice(0,5).map(row).join('');
  main.innerHTML=intro('Repository overview','Manage what visitors can read, download and find.','HIV/STI/TB Unit')+'<div class="metrics">'+['publication','research','manual','poster','photo','drafts'].map(k=>'<button class="metric" data-go="'+k+'"><strong>'+(k==='drafts'?drafts.length:live.filter(r=>r.kind===k).length)+'</strong><span>'+names[k]+'</span></button>').join('')+'</div><section class="panel"><h2>Quick actions</h2><div class="actions">'+(canEdit()?btn('Add a publication','new-publication')+btn('Upload a manual','new-manual')+btn('Add a photograph','new-photo')+btn('Upload a poster','new-poster')+btn('Edit the homepage','intro'):'')+'<a href="/" target="_blank" rel="noopener">View the public website ↗</a></div></section><div class="columns"><section class="panel"><h2>Recently published</h2>'+listing(live,'published')+'</section><section class="panel"><h2>Recently updated</h2>'+listing(all,'updated')+'</section></div><section class="panel"><h2>Requires attention</h2>'+(drafts.length?drafts.slice(0,6).map(row).join(''):empty('All saved items are published.'))+'</section><section class="panel"><h2>Recent staff activity</h2>'+audit(state.ws.activity.slice(0,6))+'</section>';}
function collection(k){
  const list=state.ws.items.filter(r=>k==='bin'?r.deleted:!r.deleted&&(k==='drafts'?r.has_draft:r.kind===k));
  if(k==='photo')list.sort((a,b)=>(a.homeOrder??1000)-(b.homeOrder??1000));
  main.innerHTML=intro(names[k],({home:'Edit the introduction, add an announcement or choose which photographs move across the homepage.',photo:'Choose where each photograph appears. Gallery and homepage order can be set independently.',page:'Choose an existing field or add a section with a heading, picture, list and link.',bin:'Recovered items return to drafts so staff can review them before publishing.',gia:'Gia searches the public catalogue and the additional sources published here.'})[k]||'Find an item to review, edit or publish.')+'<div class="actions">'+(canEdit()&&noun[k]?btn('Add '+noun[k],'new-'+k,'primary'):'')+(canEdit()&&k==='photo'?btn('Add several photographs','bulk'):'')+(k==='home'?btn('Manage homepage photographs','homephotos'):'')+(['page','home'].includes(k)?'<a href="/admin/page-map/#'+(k==='home'?'home':'reports')+'" target="_blank" rel="noopener">Choose text on the public page ↗</a>':'')+'</div><div class="tools"><input type="search" id="query" aria-label="Search items" placeholder="Search by title or destination"><select id="filter" aria-label="Filter items">'+opt('','All items')+(k==='page'?state.ws.sections.page.map(v=>opt(v,dest(v))).join(''):opt('live','Published')+opt('draft','Draft changes')+(k==='photo'?opt('homepage','Homepage photographs'):''))+'</select></div><div id="results"></div>';
  function draw(){const q=$('#query').value.toLowerCase().trim(),s=$('#filter').value,arr=list.filter(r=>(r.title+' '+dest(r.section)).toLowerCase().includes(q)&&(!s||(s==='live'?r.is_live:s==='draft'?r.has_draft:s==='homepage'?r.homepage:r.section===s)));
    const start=state.page*24;
    $('#results').innerHTML='<p class="sub">'+arr.length+' items</p><div class="'+(k==='photo'?'wall':'items')+'">'+(arr.slice(start,start+24).map(r=>k==='photo'?'<button class="photo-card" data-open="'+esc(r.id)+'">'+(r.image?'<img src="/admin/files/'+esc(r.image)+'" loading="lazy" alt="">':'')+'<strong>'+esc(r.title)+'</strong><small>'+esc(r.homepage?'Homepage order '+r.homeOrder:'Gallery')+'</small></button>':row(r)).join('')||empty('No items match your selection.'))+'</div><div class="tools">'+(start?btn('Previous','prev'):'')+(start+24<arr.length?btn('Next','next'):'')+'</div>';}
  state.page=0;state.draw=draw;$('#query').oninput=$('#filter').onchange=()=>{state.page=0;draw();};draw();
}
function modal(title,body){$('#dialogBody').innerHTML='<h2>'+esc(title)+'</h2>'+body;if(!dialog.open)dialog.showModal();}
$('#close').onclick=()=>dialog.close();
function field(k,label,v='',type='text',wide=false,required=false){
  const attrs='name="'+k+'"'+(required?' required':'');
  return '<label class="'+(wide?'wide':'')+'">'+esc(label)+(type==='textarea'?'<textarea '+attrs+'>'+esc(v)+'</textarea>':'<input '+attrs+' type="'+type+'" value="'+esc(v)+'">')+'</label>';}
const select=(k,label,options,v)=>'<label>'+esc(label)+'<select name="'+k+'">'+options.map(([key,t])=>opt(key,t,v)).join('')+'</select></label>';
function fileField(k,id,label){const pdf=k==='attachment';
  return '<div class="upload"><strong>'+label+'</strong><input type="hidden" name="'+k+'" value="'+esc(id||'')+'"><div id="picked-'+k+'">'+(id?(pdf?'<a href="/admin/files/'+esc(id)+'" target="_blank" rel="noopener">View current PDF</a>':'<img src="/admin/files/'+esc(id)+'" alt="Selected image">'):'No file selected')+'</div><label>Upload '+(pdf?'PDF':'image')+'<input type="file" data-upload="'+k+'" accept="'+(pdf?'application/pdf':'image/jpeg,image/png,image/webp')+'"></label>'+btn('Choose from media library','pick-'+k)+(id?btn('Clear selection','clear-'+k):'')+'</div>';}
function pick(k,id,name){$('#edit [name="'+k+'"]').value=id;$('#picked-'+k).innerHTML=id?(k==='image'?'<img src="/admin/files/'+esc(id)+'" alt="Selected image">':'<a href="/admin/files/'+esc(id)+'" target="_blank" rel="noopener">'+esc(name||'View selected PDF')+'</a>'):'No file selected';state.dirty=true;}
async function sendFile(f,cover){const res=await api('/api/media?name='+encodeURIComponent(f.name)+'&cover='+(cover?'true':'false'),undefined,{method:'POST',headers:{'X-CSRF-Token':state.user.csrf,'Content-Type':'application/octet-stream'},body:f});state.media=null;return res;}
async function editor(kind,id=null){
  const rec=id?await api('/api/records/'+encodeURIComponent(id)):{id:null,kind,revision:0,fields:{section:(state.ws.sections[kind]||[])[0]||'',gallery:true,homeOrder:1000,position:1000,categories:[]},history:[]};
  state.rec=rec;state.view=rec.kind;state.dirty=false;navigation();const k=rec.kind,f=rec.fields,fixed=rec.fixedField||rec.homeIntro;
  let h=field('title',rec.fixedField?'Page text':'Title',f.title,'text',true,true);
  if(!rec.fixedField)h+=field('description',rec.homeIntro?'Homepage paragraphs':'Description or caption',f.description,'textarea',true);
  const slots=state.ws.sections[k]||[];if(slots.length>1&&!fixed)h+=select('section','Public destination',slots.filter(s=>s!=='library'||s===f.section).map(s=>[s,dest(s)]),f.section);
  if(k==='service')h+=select('parish','Parish',[['','Choose a parish'],...state.ws.parishes.map(s=>[s,s])],f.parish)+field('address','Address',f.address,'text',true);
  if(['research','publication','manual','poster'].includes(k))h+=field('authors','Authors',f.authors);
  if(['research','publication','manual','poster','resource'].includes(k))h+=field('year','Publication year',f.year)+field('source','Issuing organisation or source',f.source);
  if(k==='manual')h+=field('edition','Version or edition',f.edition);
  if(k==='research')h+=field('doi','DOI',f.doi)+field('citation','Citation',f.citation,'textarea',true)+field('geography','Country or region',f.geography);
  if(['manual','publication','photo','poster'].includes(k))h+=field('date','Publication or photograph date',f.date,'date');
  if(k==='photo')h+=field('album','Album',f.album)+field('homeOrder','Homepage order (lower numbers appear first)',f.homeOrder,'number');
  if(['photo','page','home','poster'].includes(k)&&!fixed)h+=field('alt','Image description for screen readers',f.alt,'text',true);
  if(!fixed)h+=field('keywords','Search keywords',f.keywords)+field('position','Display order',f.position,'number');
  if((!fixed&&!['photo','service'].includes(k))||rec.linkedField)h+=field('url','Source or button web address',f.url,'text',true);
  if(['home','page'].includes(k)&&!fixed)h+=field('button','Button wording',f.button)+field('list','List (one item per line)',f.list,'textarea',true);
  const cats=state.ws.categories.filter(x=>x.kind===k);
  if(!fixed&&cats.length)h+='<fieldset class="wide"><legend>'+(k==='research'?'Research themes':'Categories')+'</legend><div class="checklist">'+cats.map(c=>'<label class="check"><input type="checkbox" name="category" value="'+esc(c.id)+'" '+(f.categories?.includes(c.id)?'checked':'')+'>'+esc(c.label)+'</label>').join('')+'</div></fieldset>';
  if(k==='photo')h+='<fieldset class="wide"><legend>Show this photograph</legend>'+['gallery','homepage'].map(key=>'<label class="check"><input type="checkbox" name="'+key+'" '+(f[key]?'checked':'')+'>'+({gallery:'In the gallery',homepage:'In the moving homepage photographs'})[key]+'</label>').join('')+'</fieldset>';
  if(k==='manual')h+='<label class="check"><input type="checkbox" name="featured" '+(f.featured?'checked':'')+'>Feature this manual</label>';
  if(!fixed&&!['gia','service'].includes(k)){if(['manual','publication','research','poster','resource'].includes(k))h+=fileField('attachment',f.attachment,'Document');h+=fileField('image',f.image,k==='photo'?'Photograph':'Front cover or image');}
  const actions=rec.deleted?(canPublish()?btn('Recover as draft','recover','primary'):''):(canEdit()?btn('Save draft','save','primary'):'')+btn('Preview','preview')+(canPublish()?btn('Publish','publish')+(rec.live?btn('Unpublish','unpublish'):'')+(rec.id?btn('Move to recycle bin','delete','danger'):''):'');
  main.innerHTML='<button data-go="'+k+'">← '+names[k]+'</button>'+intro(rec.id?'Edit '+noun[k]:'Add '+noun[k],rec.id?'Review the details and version history below.':'Save a draft to keep working privately.',names[k])+'<form id="edit" class="editor"><fieldset '+(!canEdit()||rec.deleted?'disabled':'')+'><legend>Item details</legend><div class="formgrid">'+h+'</div></fieldset><div class="footer-actions">'+actions+'</div></form>'+(rec.id?'<section class="panel"><h2>Version history</h2>'+rec.history.map((v,i)=>'<div class="statusrow"><strong>Version '+v.rev+' · '+esc(v.action)+'</strong><br><small>'+esc(v.actor)+' · '+date(v.time)+'</small> '+(i&&canEdit()&&!rec.deleted?btn('Restore as draft','version-'+v.rev):'')+'</div>').join('')+'</section>':'');
  $('#edit').oninput=()=>state.dirty=true;$('#edit').onsubmit=e=>{e.preventDefault();act('save').catch(showError);};
  $('#edit').onchange=async e=>{const input=e.target;if(!input.dataset.upload||!input.files[0])return;const key=input.dataset.upload,bar=$('#edit .footer-actions');bar.inert=true;input.disabled=true;
    try{const res=await sendFile(input.files[0],key==='attachment'&&!$('#edit [name=image]')?.value);pick(key,res.id,res.name);if(res.cover)pick('image',res.cover);notify(res.duplicate?'Existing file selected.':'File uploaded. Save the draft to attach it.');}
    catch(err){showError(err);}finally{bar.inert=false;input.disabled=false;}};
  main.focus();scrollTo(0,0);
}
function fields(){const form=$('#edit');if(!form.reportValidity())throw Error('Complete the required fields.');const f=new FormData(form),out={};
  for(const [k,v] of f){if(k==='category'||v instanceof File)continue;out[k]=['position','homeOrder'].includes(k)?Number(v):v;}
  if(form.querySelector('[name=category]'))out.categories=f.getAll('category');
  for(const k of ['gallery','homepage','featured'])if(form.elements[k])out[k]=form.elements[k].checked;return out;}
async function save(){const r=state.rec;if(!r.id)r.id=(await api('/api/records',{kind:r.kind,fields:fields()})).id;
  else if(state.dirty)await api('/api/records/'+r.id+'/save',{revision:r.revision,fields:fields()});state.rec=await api('/api/records/'+r.id);state.dirty=false;return state.rec;}
function viewOf(r){return ({manual:'capacity',publication:'reports',research:'research',poster:'resources',photo:r.fields.gallery?'gallery':'home',service:'services',home:'home',page:r.fields.section,gia:r.fields.section,resource:({capacityBuilding:'capacity',references:'capacity',dataAudit:'data-audit',dataGuides:'data-audit',operationalResearch:'research'})[r.fields.section]||'resources'})[r.kind];}
async function change(action){let r=state.rec;
  if(action==='preview'){const w=open('about:blank','_blank');if(w)w.opener=null;try{if(canEdit())r=await save();const url='/admin/preview/'+r.id+'/?item='+r.id+'#'+viewOf(r);if(w)w.location.replace(url);else modal('Preview','<a href="'+esc(url)+'" target="_blank" rel="noopener">Open private preview ↗</a>');}catch(e){if(w)w.close();throw e;}return;}
  if(action==='save'){r=await save();await refresh();await editor(r.kind,r.id);notify('Draft saved.');return;}
  if(action==='publish')r=await save();
  const message={publish:'Publish this version to the public website?',delete:'Remove this item from the public site and move it to the recycle bin?',unpublish:'Remove this item from the public website?',recover:'Recover this item as a private draft?'};
  if(message[action]&&!confirm(message[action]))return;const data={revision:r.revision};
  if(action.startsWith('version-')){if(!confirm('Restore this earlier version as a private draft?'))return;data.version=Number(action.slice(8));action='version';}
  await api('/api/records/'+r.id+'/'+action,data);state.dirty=false;await refresh();await editor(r.kind,r.id);notify(({publish:'Published to the repository.',unpublish:'Item unpublished.',delete:'Item moved to the recycle bin.',recover:'Recovered as a draft.',version:'Previous version restored as a draft.'})[action]);
}
