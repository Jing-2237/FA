'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => n.toLocaleString('en-US');
const tag = i => '#'+String(i).padStart(4,'0');
const initialNotes = ([
 [2,['TI','镓的熔点写在温度计上','文字检索给出 29.7646 °C。找玻璃罐和温度计的照片无需这个数值，写绘图提示时才需要它。']],
 [1,['TI','先知道冠军是谁，再找他的照片','题目只给了赛事和项目。文字结果出现 Mohamed Amer 后，下一轮才用他的名字搜索照片。']],
 [303,['TTI','从榜首查到“富岳”，再到神户','先查榜首的机器名，再按名称查冷却技术和所在地。第三轮找地图时，查询里出现了刚查到的城市。']],
 [8,['TII','没有找到风景图，换个说法再搜','第一次图搜拿到了印刷质感，另两项未返回所需图片。下一轮把澳大利亚风景改写为内陆剪影。']],
 [4900,['II','三位作家，两次搜人像','题目已给出三个人名。第二轮加上高清、官方等限定词，未写出新的思考。比较两次返回和最后选中的三张图。']],
 [1980,['TII','“助教共 3 人”从哪里来？','返回文字提到教师总数，不能据此推出助教人数。绘图提示却写入了具体人数。这条记录说明用词重合也可能缺少依据。']]
]);
async function load(url, compressed=false) {
 const res=await fetch(url);
 if(!res.ok) throw Error('HTTP '+res.status);
 if(!compressed) return res.json();
 const b=await res.blob();
 const magic=new Uint8Array(await b.slice(0,2).arrayBuffer());
 if(magic[0]!==31||magic[1]!==139) return b.text();
 if(!window.DecompressionStream) throw Error('请使用支持 gzip 解压的新版浏览器');
 return new Response(b.stream().pipeThrough(new DecompressionStream('gzip'))).text();
}
async function rawLine(id){
 const chunk=Math.floor((id-1)/64);
 if(!cache.has(chunk)){
   const content=await load('data/raw-'+String(chunk).padStart(3,'0')+'.bin',true);
   if(cache.size>=6) cache.delete(cache.keys().next().value);
   cache.set(chunk,content.split('\n'));
 }
 return cache.get(chunk)[(id-1)%64];
}
const textOf = m => typeof m.content==='string'?m.content:m.content.map(v=>v.text||'').join('');
const callOf = m => JSON.parse(textOf(m).match(/<tool_call>\s*([\s\S]*?)\s*<\/tool_call>/)[1]);
const refs = s => [...s.matchAll(/\[(external|internal) image (\d+)\]([^\[]+)\[\/\1 image \2\]/g)].map(m=>[m[2],m[3].trim()]);
function photo(path,label,used=false){
 const f=paths[path];
 return f?'<button class="photo '+(used?'used':'')+'" data-photo="media/'+esc(f)+'"><img src="media/'+esc(f)+'" alt="'+esc(label)+'" title="点击查看大图"></button>':'';
}
const details=(title,body,open=false)=>'<details'+(open?' open':'')+'><summary>'+title+'</summary><pre class="result">'+esc(body)+'</pre></details>';
function timeline(a){
 const ms=a.messages, selected=callOf(ms.at(-2)).arguments.images||[];
 let html='<section class="panel" id="step0"><div class="flex"><h3>用户要求</h3><small>question</small></div><div class="paragraph">'+esc(a.question)+'</div>'+details('系统指令 · system',textOf(ms[0]))+details('含工具说明的完整用户消息 · user',textOf(ms[1]))+'</section>';
 for(let j=2;j<ms.length;j+=2){
  const call=callOf(ms[j]),draw=call.name==='draw',args=call.arguments;
  const thought=textOf(ms[j]).match(/<think>([\s\S]*?)<\/think>/)?.[1].trim();
  const output=textOf(ms[j+1]), images=refs(output);
  html+='<section class="panel" id="step'+j/2+'"><div class="flex"><h3>'+(draw?'最终绘图':'第 '+j/2+' 轮 · '+(call.name==='image_search'?'图片搜索':'文字搜索'))+'</h3><small>'+esc(call.name)+'</small></div><h4>记录中的思考</h4>'+(thought?'<div class="paragraph">'+esc(thought)+'</div>':'<div class="muted">本轮未记录思考文本。</div>');
  if(draw){
   html+='<h4>绘图提示</h4><div class="paragraph">'+esc(args.prompt)+'</div><h4>传入绘图工具的参考图 · '+selected.length+' 张</h4>';
   if(selected.length) html+='<div class="refgrid">'+selected.map((p,k)=>'<div>'+photo(p,'IMAGE'+(k+1))+'<span>[IMAGE'+(k+1)+']<br>'+esc(p)+'</span></div>').join('')+'</div>';
  }else{
   html+='<h4>查询 · '+args.query.length+' 条</h4>'+args.query.map((t,k)=>'<div class="query"><span>0'+(k+1)+'</span><div>'+esc(t)+'</div></div>').join('');
   if(images.length) html+='<h4>返回图片 · '+images.length+' 张</h4><div class="refgrid">'+images.map(([n,p])=>{
    const k=selected.indexOf(p);
    return '<div>'+photo(p,'检索图 '+n,k>=0)+'<span>检索图 '+esc(n)+(k>=0?' → IMAGE'+(k+1):'')+'<br>'+esc(p)+'</span></div>';
   }).join('')+'</div>';
  }
  html+=details('完整工具返回 · tool_response',output)+details('完整调用消息 · assistant',textOf(ms[j]))+'</section>';
 }
 return html;
}
async function read(id,wantZh,version){
 const r=records[id-1], sample=samples.get(id), fromList=back&&matches.includes(id)&&selectedOnly===wantZh;
 const [raw,cn,map]=await Promise.all([rawLine(id),sample?load('zh/'+id+'.json'):null,paths||load('media/paths.json')]);
 if(version!==serial) return;
 paths=map;
 const orig=JSON.parse(raw);
 let zh=!!(cn&&wantZh),mode='view';
 const ids=fromList?matches:wantZh&&sample?[...samples.keys()]:null;
 const pos=ids?ids.indexOf(id):id-1;
 let returnTo=back;
 if(fromList){
  const [base,query]=back.split('?'),params=new URLSearchParams(query);
  if(pos>=size)params.set('page',Math.floor(pos/size)+1);else params.delete('page');
  returnTo=base+(params.size?'?'+params:'');
  back=returnTo;
 }
 function jump(delta){
  const other=ids?ids[pos+delta]:id+delta;
  if(!other||!records[other-1]) return '';
  return '<a href="#read/'+other+(wantZh&&sample?'/zh':'')+'">'+(delta<0?'← 上一条':'下一条 →')+'</a>';
 }
 const viewer='https://huggingface.co/datasets/Jing2237/FA/viewer/default/'+r[4]+'?row='+r[5];
 const used=callOf(orig.messages.at(-2)).arguments.images||[];
 const strip=sample&&used.length?'<h4>绘图参考 · '+used.length+'</h4><div class="refgrid">'+used.map((p,k)=>'<div>'+photo(p,'IMAGE'+(k+1))+'<span>IMAGE'+(k+1)+'</span></div>').join('')+'</div>':'';
 const target=refs(textOf(orig.messages.at(-1)))[0]?.[1]||'';
 $('reader').innerHTML='<div class="tools"><a href="'+(fromList?esc(returnTo):wantZh?'#cases':'#browse')+'">← '+(fromList?'返回筛选结果':wantZh?'全部双语样本':'全部原文')+'</a><div class="toolbar">'+jump(-1)+jump(1)+'</div></div>'+
 '<div class="titleblock"><b class="meta">'+tag(id)+'</b><h1 class="page-title">'+(sample?esc(sample[1]):'检索生图轨迹')+'</h1></div><div class="flex subline">'+trail(r[2])+'<small>'+r[1]+' 级　·　'+(r[4]==='train'?'训练':'验证')+'集　·　上游行号 '+r[3]+'　·　'+r[2].length+' 轮搜索 / '+r[9]+' 条查询</small></div>'+
 (sample?.[2]?'<div class="summary"><b>阅读提示　</b>'+sample[2]+'</div>':'')+
 '<div class="rowhead"><div class="tabset lang"><button id="orig">原文</button>'+(cn?'<button id="zh">完整中文</button>':'')+'</div><div class="tabset"><button id="view">逐轮阅读</button><button id="line">原始格式</button><button id="pretty">缩进 JSON</button></div><button class="smallbtn" id="save">下载原文 JSONL ↓</button></div>'+
 '<div class="translation" id="notice"></div><div class="readerGrid"><div id="body"></div><aside class="rail"><div class="panel"><div class="flex"><h3>最终生成图</h3><small>'+(sample?'点击放大':'预览')+'</small></div>'+(sample?photo(target,'最终生成图 '+tag(id)):'<div class="photo"><img data-thumb="'+id+'" alt="最终生成图预览"></div>')+'<div class="footpath">'+esc(target)+'</div><a class="smallbtn" target="_blank" rel="noopener" href="'+viewer+'">Hugging Face ↗</a>'+strip+'</div><div class="panel steps"  id="steps"></div></aside></div>';
 function render(){
  const a=zh?cn:orig;
  $('notice').textContent=zh&&sample[4]?'中文阅读版 · 检索返回含机器翻译，专名与数值请对照原文。':'';
  $('notice').hidden=!$('notice').textContent;
  for(const [key,active] of Object.entries({orig:!zh,zh,view:mode==='view',line:mode==='line',pretty:mode==='pretty'})){
   if(!$(key)) continue;
   $(key).classList.toggle('active',active);$(key).setAttribute('aria-pressed',active);
  }
  $('steps').hidden=mode!=='view';
  $('steps').innerHTML=['用户要求',...routeName(r[2]).split(' → '),'最终绘图'].map((s,i)=>'<a class="jump" href="#step'+i+'" data-step="step'+i+'">'+String(i).padStart(2,'0')+'　'+s+'</a>').join('');
  if(mode==='view') $('body').innerHTML=timeline(a);
  else{
   $('body').innerHTML='<p class="muted">'+(zh?'中文译文，沿用原字段和消息顺序。':mode==='line'?'AB.jsonl 原始单行，按屏幕宽度折行。':'仅调整显示缩进，原始单行见「原始格式」。')+'</p><pre id="json" class="json"></pre>';
   $('json').textContent=mode==='line'&&!zh?raw:JSON.stringify(a,null,mode==='line'?0:2);
  }
 }
 for(const k of ['view','line','pretty']) $(k).onclick=()=>{mode=k;render()};
 $('orig').onclick=()=>{zh=false;render()};
 if(cn) $('zh').onclick=()=>{zh=true;render()};
 $('save').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([raw+'\n'],{type:'application/x-ndjson'}));
  a.download='FA-'+id+'.jsonl';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
 };
 render();
 if(!sample) fillPhotos();
}
$('reader').onclick=e=>{
 const b=e.target.closest('[data-photo],[data-step]');
 if(!b) return;
 e.preventDefault();
 if(b.dataset.step){$(b.dataset.step).scrollIntoView();return}
 $('large').src=b.dataset.photo;$('imgName').textContent=b.querySelector('img').alt;$('zoom').showModal();
};
$('close').onclick=()=>$('zoom').close();
$('zoom').onclick=e=>{if(e.target===$('zoom')) $('zoom').close()};
const samples=new Map(), notes=new Map(initialNotes);
let catalogue, records, paths, serial=0;
const cache=new Map(), packs=new Map();
const routeName = ops => [...ops].map(x=>x==='I'?'图搜':'文搜').join(' → ');
const trail = ops => '<span class="trail">'+routeName(ops)+'</span>';
$('bars').innerHTML=[748,3749,1920,549,120,22].map((n,i)=>'<a href="#browse/round'+(i+1)+'" style="--height:'+n*82/3749+'%"><b>'+num(n)+'</b><span>'+(i+1)+' 轮</span></a>').join('');
async function getCatalogue(){
 if(catalogue)return;
 const entries=await load('media/catalog.json');
 for(const [id,title,q,ops,auto] of entries){
  samples.set(id,[ops,title,notes.get(id)?.[2],q,auto]);
 }
 catalogue=entries;
}
async function thumbnail(id){
 if(samples.has(id))return 'media/p'+id+'.jpg';
 const key=Math.floor((id-1)/12),slot=(id-1)%12;
 if(!packs.has(key)){
  const job=fetch('data/photo-'+String(key).padStart(3,'0')+'.bin').then(async res=>{
   if(!res.ok) throw Error('HTTP '+res.status);
   const buf=await res.arrayBuffer(),view=new DataView(buf);
   let pos=48;
   return Array.from({length:12},(_,k)=>{
    const length=view.getUint32(k*4,true),start=pos;pos+=length;
    return new Blob([buf.slice(start,pos)],{type:'image/jpeg'});
   });
  }).catch(err=>{packs.delete(key);throw err});
  packs.set(key,job);
  if(packs.size>72)packs.delete(packs.keys().next().value);
 }
 return URL.createObjectURL((await packs.get(key))[slot]);
}
function releasePhotos(){
 for(const img of document.querySelectorAll('img[data-thumb]')){
  if(img.src.startsWith('blob:'))URL.revokeObjectURL(img.src);
 }
}
async function fillPhotos(){
 for(const el of document.querySelectorAll('img[data-thumb]:not([src])')){
  thumbnail(Number(el.dataset.thumb)).then(url=>{
   if(el.isConnected) el.src=url;
   else if(url.startsWith('blob:')) URL.revokeObjectURL(url);
  }).catch(()=>{el.alt='预览读取失败，打开原文'});
 }
}
const groups={all:'全部轨迹',query:'新词进入后续查询',draw:'新词只进入绘图提示',none:'两处均未检出',chain:'连续两次承接'};
for(let i=1;i<=6;i++) groups['round'+i]=i+' 轮搜索';
function preset(r,g){
 if(g.startsWith('round'))return r[2].length===Number(g.slice(-1));
 if(g==='chain')return r[6]>0;
 if(g==='query')return r[7]>0;
 if(g==='draw')return r[2].length>1&&!r[7]&&r[8]>0;
 if(g==='none')return r[2].length>1&&!r[7]&&!r[8];
 return true;
}
let matches=[],back='',gallery=true,selectedOnly=true;
const size=36;
function browse(group,featured){
 if(!Object.hasOwn(groups,group))group='all';
 selectedOnly=featured;
 const params=new URLSearchParams(location.hash.split('?')[1]);
 gallery=params.get('view')!=='list';
 $('browser').innerHTML=
 '<div class="library"><div class="switch"><a href="#cases" class="'+(featured?'chosen':'')+'">双语精选 <sup>36</sup></a><a href="#browse" class="'+(!featured?'chosen':'')+'">全部原文 <sup>7,108</sup></a></div>'+
 '<div class="toolbar modes"><button id="grid" title="图册" aria-label="图册"><svg viewBox="0 0 16 16"><path d="M1 1H7V7H1ZM9 1H15V7H9ZM1 9H7V15H1ZM9 9H15V15H9Z"/></svg>图册</button><button id="list" title="列表" aria-label="列表"><svg viewBox="0 0 16 16"><path d="M0 2H16V4H0ZM0 7H16V9H0ZM0 12H16V14H0Z"/></svg>列表</button></div></div>'+
 '<div class="filters"><label class="find"><svg viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg><input type="search" aria-label="搜索问题或编号" placeholder="'+(featured?'搜索中文、原文或编号':'搜索原文或编号，如 #7108')+'" id="search"></label>'+
 '<select id="group" aria-label="轨迹类型">'+Object.entries(groups).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select>'+
 '<select aria-label="等级" id="grade"><option value="">全部等级</option><option>A</option><option>B</option></select><select aria-label="数据划分" id="split"><option value="">全部划分</option><option value="train">训练集</option><option value="validation">验证集</option></select><button id="reset">重置</button><div class="toolbar" id="paging"></div></div>'+
 '<div id="hits"></div><div class="tools" id="bottom"></div>';
 $('group').value=group;
 for(const id of ['search','grade','split']) $(id).value=params.get(id)||'';
 let page=1;
 function refresh(target=1){
  releasePhotos();
  const q=$('search').value.trim().toLowerCase(),g=$('group').value;
  const n=/^#?\d+$/.test(q)?Number(q.replace('#','')):null;
  const rows=featured?[...samples.keys()]:records.map((_,k)=>k+1);
  matches=rows.filter(id=>{
   const r=records[id-1],s=samples.get(id);
   return preset(r,g)&&(!$('grade').value||$('grade').value===r[1])&&(!$('split').value||$('split').value===r[4])&&
    (n!==null?n===id:!q||r[0].toLowerCase().includes(q)||s&&[s[1],s[3]].some(t=>t.toLowerCase().includes(q)));
  });
  const max=Math.max(1,Math.ceil(matches.length/size));
  page=Math.min(max,Math.max(1,Math.trunc(Number(target))||1));
  const u=new URLSearchParams();
  for(const id of ['search','grade','split']) if($(id).value) u.set(id,$(id).value);
  if(!gallery)u.set('view','list');
  if(page>1)u.set('page',page);
  back=(featured?'#cases':'#browse')+(g==='all'?'':'/'+g)+(u.size?'?'+u:'');
  if(location.hash||back!=='#cases')history.replaceState(null,'',back);
  $('grid').setAttribute('aria-pressed',gallery);$('list').setAttribute('aria-pressed',!gallery);
  const prev='<button title="上一页" aria-label="上一页" data-page="-1" '+(page===1?'disabled':'')+'>‹</button>';
  const next='<button title="下一页" aria-label="下一页" data-page="1" '+(page===max?'disabled':'')+'>›</button>';
  $('paging').innerHTML='<span aria-live="polite">'+num(matches.length)+' 条</span>'+(max>1?prev+'<input id="pageNum" class="pagebox" type="number" min="1" max="'+max+'" value="'+page+'" aria-label="页码"> / '+max+next:'');
  $('bottom').innerHTML=max>1?prev+'第 '+page+' / '+max+' 页'+next:'';
  $('hits').className=gallery?'gallery':'listing';
  $('hits').innerHTML=matches.slice((page-1)*size,page*size).map(id=>{
   const [q,grade,ops,,split,,,,,batch]=records[id-1],s=samples.get(id);
   const title=featured?s[1]:q;
   return '<a id="item'+id+'" href="#read/'+id+(featured?'/zh':'')+'"><div class="frame"><img data-thumb="'+id+'" '+(s?'src="media/p'+id+'.jpg"':'')+' alt="'+tag(id)+' 生成图"></div>'+
    '<div class="description"><div class="subject" title="'+esc(featured?s[3]:q)+'">'+esc(title)+'</div>'+
    (featured?'<p>'+esc(s[3])+'</p>':'')+'</div><div class="byline"><span>'+tag(id)+'</span>'+trail(ops)+'<span class="extra">'+batch+' 条查询</span>'+
    '<span class="level">'+grade+'<span class="extra"> · '+(split==='train'?'训练':'验证')+'</span></span></div></a>';
  }).join('')||'<div class="empty">没有符合条件的记录。'+(featured?'<a href="#browse?search='+encodeURIComponent(q)+'">在全部原文中搜索 →</a>':'')+'</div>';
  if($('pageNum'))$('pageNum').onchange=e=>refresh(e.target.value);
  fillPhotos();
 }
 $('browser').onclick=e=>{
  if(e.target.dataset.page){refresh(page+Number(e.target.dataset.page));scrollTo(0,0)}
 };
 $('reset').onclick=()=>{for(const id of ['search','grade','split']) $(id).value='';$('group').value='all';refresh()};
 $('grid').onclick=()=>{gallery=true;refresh(page)};
 $('list').onclick=()=>{gallery=false;refresh(page)};
 for(const id of ['search','grade','split','group']) $(id).oninput=()=>refresh();
 refresh(params.get('page'));
}
async function route(){
 const v=++serial;
 const [screen,param,lang]=location.hash.slice(1).split('?')[0].split('/');
 const report=screen==='analysis',detail=screen==='read',featured=screen!=='browse'||param==='bilingual';
 $('zoom').close();
 const current=$('reader').dataset.item;
 const returning=back&&(back===location.hash||!location.hash&&back==='#cases')&&current;
 releasePhotos();
 $('browser').replaceChildren();$('reader').replaceChildren();delete $('reader').dataset.item;
 $('report').hidden=!report;$('browser').hidden=report||detail;$('reader').hidden=!detail;
 $('na').classList.toggle('active',report);$('nc').classList.toggle('active',!report);
 scrollTo(0,0);
 if(report){back='';return}
 const area=$(detail?'reader':'browser');
 area.innerHTML='<p class="empty">正在读取数据…</p>';
 try{
  await Promise.all([getCatalogue(),records?null:load('data/index.bin',true).then(s=>records=JSON.parse(s))]);
  if(v!==serial)return;
  if(!detail){
   browse(param,featured);
   if(returning&&$('item'+current)&&$('item'+current).getBoundingClientRect().bottom>innerHeight)$('item'+current).scrollIntoView({block:'center'});
  }else if(/^\d+$/.test(param)&&records[Number(param)-1]){
   $('reader').dataset.item=param;await read(Number(param),lang==='zh',v);
  }else location.replace('#browse');
 }catch(err){
  if(v!==serial)return;
  area.innerHTML='<div class="empty">读取失败。'+esc(err.message)+'　<button id="retry">重新加载</button>　<a href="#browse">返回原文库</a></div>';
  $('retry').onclick=route;
 }
}
window.addEventListener('hashchange',route);
route();
