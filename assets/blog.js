'use strict';
(() => {
 const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
 const nav=$('#nav'),menu=$('#menu'),params=new URLSearchParams(location.search);
 function toggle(n){nav.classList.toggle('open',n);menu.setAttribute('aria-expanded',String(n))}
 menu.onclick=()=>toggle(!nav.classList.contains('open'));
 document.addEventListener('click',ev=>{if (!ev.target.closest('.bar')) toggle(false)});
 document.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&nav.classList.contains('open')){toggle(false);menu.focus()}});
 all('details[id]').forEach(d=>{if('#'+d.id===location.hash)d.open=true});
 const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/[\s·、，。]+/g,'');
 const match=(v,q)=>q.trim().split(/\s+/).every(t=>normalize(v).includes(normalize(t)));
 function listen(f,filter,reset=()=>{}){
  f.addEventListener('input',filter);
  f.addEventListener('change',filter);
  f.onsubmit=e=>{e.preventDefault();filter()};
  f.onreset=()=>{reset();requestAnimationFrame(filter)};
 }
 if($('#filters')){
  const form=$('#filters'),q=$('#query'),cat=$('#category'),tag=$('#tag'),sort=$('#sort'),list=$('.entries');
  const items=all('[data-post]');
  q.value=params.get('q')||'';tag.value=params.get('tag')||'';
  if(location.hash==='#query')q.focus();
  fetch('search-index.json',{cache:'no-cache'}).then(r=>r.json()).then(raw=>{
   const index=new Map(raw.map(x=>[x.slug,x]));
   if(items.some(x=>!index.has(x.dataset.post)))throw Error();
   function filter(){
    let n=0;
    const ordered=sort.selectedIndex?[...items].reverse():items;
    for(const card of ordered){
     const d=index.get(card.dataset.post);
     card.hidden=!((!cat.value||d.category===cat.value||d.tags.includes(cat.value))&&(!tag.value||d.tags.includes(tag.value))&&match([d.title,d.summary,d.category,...d.tags,d.text].join(' '),q.value));
     list.appendChild(card);
     if(!card.hidden)n++;
    }
    $('#count').textContent=n?'共 '+n+' 篇文章':'没有匹配的文章。试试别的词，或重置筛选。';
   }
   listen(form,filter);filter();
  }).catch(()=>{$('#count').textContent='搜索索引暂不可用，仍可浏览全部文章。';form.hidden=true});
 }
 if($('.reader .prose')&&$('.progress')){
  const body=$('.prose');
  const update=()=>{const rect=body.getBoundingClientRect();$('.progress').style.width=Math.min(100,Math.max(0,100*(innerHeight-rect.top)/rect.height))+'%'};
  update();addEventListener('scroll',update,{passive:true});addEventListener('resize',update);addEventListener('load',update);
  $('#copy').onclick=async()=>{
   const address=$('link[rel=canonical]').href;
   try{await navigator.clipboard.writeText(address);$('#copy-state').textContent='已复制链接'}catch{$('#copy-state').textContent='请长按或选中复制 '+address}
  };
 }
 all('.switch button').forEach(button=>button.onclick=()=>{
  all('.switch button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
  all('.film').forEach(el=>el.hidden=button.textContent!=='全部'&&button.textContent!==el.dataset.kind);
  $('#empty').hidden=!!$('.film:not([hidden])');
 });
 let ids=new Set(),saved=false;
 try{ids=new Set(JSON.parse(localStorage.getItem('nx-picks')||'[]'))}catch{}
 function showDetail(){
  const rows=all('.detail');
  if(!rows.length)return;
  const target=rows.find(d=>'#'+d.id===location.hash);
  for(const d of rows)d.hidden=!!target&&target!==d;
  $('.all-group').hidden=!target;
  if(target){document.title=target.querySelector('h2').textContent+' · 多管局 · NexoLife.';requestAnimationFrame(()=>window.scrollTo(0,0))}
 }
 showDetail();addEventListener('hashchange',showDetail);
 const finder=$('#finder');
 function mark(){
  all('[data-save]').forEach(b=>{
   const yes=ids.has(b.dataset.save);
   b.setAttribute('aria-pressed',String(yes));
   b.setAttribute('aria-label',(yes?'移出待选清单 · ':'加入待选清单 · ')+b.closest('article').querySelector('h2,h3').textContent);
   b.title=b.getAttribute('aria-label');
  });
  if(!finder)return;
  $('#saved').textContent=(saved?'查看全部服务':'待选清单')+' ('+ids.size+')';
  $('#saved').setAttribute('aria-pressed',String(saved));
  const category=$('#group').value,mode=$('#mode').value,q=$('#need').value;
  let n=0;
  for(const card of all('[data-service]')){
   const d=card.dataset;
   card.hidden=!!((saved&&!ids.has(d.service))||(category&&d.cat!==category)||!d.mode.includes(mode)||!match(card.textContent+' '+d.terms,q));
   if(!card.hidden)n++;
  }
  $('#count').textContent=n?'共 '+n+' 项服务'+(saved?' · 仅保存在此浏览器':''):saved&&!ids.size?'清单里还没有服务。点击书签即可加入。':'暂时没找到合适的服务。可以重置筛选，或在下方说明其他需求。';
 }
 all('[data-save]').forEach(b=>b.onclick=()=>{
  const id=b.dataset.save;
  ids.has(id)?ids.delete(id):ids.add(id);
  mark();
  try{localStorage.setItem('nx-picks',JSON.stringify([...ids]))}catch{b.setAttribute('title','此浏览器无法保存，下次打开时清单会重置')}
 });
 if(finder){
  if(params.get('cat')&&[...$('#group').options].some(o=>o.value===params.get('cat')))$('#group').value=params.get('cat');
  ids=new Set([...ids].filter(id=>all('[data-service]').some(x=>x.dataset.service===id)));
  listen(finder,mark,()=>{saved=false});
  $('#saved').onclick=()=>{saved=!saved;mark()};
 }
 mark();
 const form=$('#inquiry');
 if(!form)return;
 const fields=form.elements,receipt=$('#receipt'),button=form.querySelector('[type=submit]');
 let uuid=crypto.randomUUID(),started=Date.now();
 const service=fields.service;
 const sync=()=>{
  const option=service.selectedOptions[0],mode=fields.mode;
  for(const o of mode.options)o.disabled=!option.dataset.mode.includes(o.textContent);
  if(mode.selectedOptions[0]?.disabled)mode.value=[...mode.options].find(o=>!o.disabled).value;
  $('#scope').textContent=(option.dataset.state==='仅咨询'?'仅作需求咨询，不接受实际预约。':(option.dataset.state==='意向征集'||option.dataset.state==='筹备中')?'当前处于'+option.dataset.state+'阶段，暂不收款，提交后将登记意向并沟通方案。':'')+(mode.value==='线下'?(/^(enterprise|e-biz-)/.test(service.value)?'企业现场服务需先确认出行范围。':'多管局线下限广州、清远，请填城市名。'):'全国线上沟通。');
 };
 if([...service.options].some(x=>x.value===params.get('service')))service.value=params.get('service');
 service.onchange=sync;fields.mode.onchange=sync;sync();
 form.oninput=()=>{uuid=crypto.randomUUID()};
 form.onsubmit=async e=>{
  e.preventDefault();
  const payload=Object.fromEntries(new FormData(form));
  if(payload.mode==='线下'&&!/^(enterprise|e-biz-)/.test(payload.service)&&!/广州|清远/.test(payload.area)){receipt.textContent='多管局线下服务请填写广州或清远及大致区域。';fields.area.focus();return}
  if(!/^(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\+?86[- ]?)?1[3-9][0-9]{9}|[a-z][a-z0-9_-]{3,35})$/i.test(payload.contact.trim())){receipt.textContent='请填写大陆手机号、英文开头的微信号或电子邮箱。';fields.contact.focus();return}
  Object.assign(payload,{consent:fields.consent.checked,nonce:uuid,elapsed:Date.now()-started});
  button.disabled=true;button.textContent='正在提交…';receipt.textContent='正在等待服务端确认，请稍候。';
  const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),20000);
  try{
   const r=await fetch(form.dataset.endpoint,{method:'POST',credentials:'omit',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:abort.signal,referrerPolicy:'no-referrer'});
   const result=await r.json();
   if(r.status===201&&/^NX-[A-F0-9]{12}$/.test(result.number)){
    form.reset();form.hidden=true;
    receipt.textContent='需求已收到。请保存编号 '+result.number+'。我会按你留下的方式联系，双方确认后再安排。';
   }else if(r.status===429)receipt.textContent='提交过于频繁，请稍后再试，或通过下方抖音私信联系。';
   else if(r.status===422)receipt.textContent='请核对服务方式、区域、联系方式和需求描述。请勿包含网址、详细地址或敏感号码。';
   else throw Error();
  }catch{receipt.textContent='暂时无法确认是否写入。请保留当前内容并重试，或通过下方抖音私信联系。'}
  finally{clearTimeout(timer);button.disabled=false;button.textContent='确认提交';receipt.focus()}
 };
 form.hidden=false;
})();
