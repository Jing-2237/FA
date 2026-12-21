'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => n.toLocaleString('en-US');
const tag = i => '#'+String(i).padStart(4,'0');
const samples = new Map([
 [2,['TI','镓的熔点写在温度计上','文字检索给出 29.7646 °C。找玻璃罐和温度计的照片无需这个数值，写绘图提示时才需要它。']],
 [1,['TI','先知道冠军是谁，再找他的照片','题目只给了赛事和项目。文字结果出现 Mohamed Amer 后，下一轮才用他的名字搜索照片。']],
 [303,['TTI','从榜首查到“富岳”，再到神户','先查榜首的机器名，再按名称查冷却技术和所在地。第三轮找地图时，查询里出现了刚查到的城市。']],
 [8,['TII','没有找到风景图，换个说法再搜','第一次图搜拿到了印刷质感，另两项未返回所需图片。下一轮把澳大利亚风景改写为内陆剪影。']],
 [4900,['II','三位作家，两次搜人像','题目已给出三个人名。第二轮加上高清、官方等限定词，未写出新的思考。比较两次返回和最后选中的三张图。']],
 [1980,['TII','“助教共 3 人”从哪里来？','返回文字提到教师总数，不能据此推出助教人数。绘图提示却写入了具体人数。这条记录说明用词重合也可能缺少依据。']]
]);
const routeName = ops => [...ops].map(x=>x==='I'?'图搜':'文搜').join(' → ');
const trail = ops => '<div class="trail">'+[...ops].map(x=>x==='I'?'<span class="tag img">图</span>':'<span class="tag">文</span>').join('')+'</div>';
$('bars').innerHTML=[748,3749,1920,549,120,22].map((n,i)=>'<a href="#browse/round'+(i+1)+'" style="--height:'+n*82/3749+'%"><b>'+num(n)+'</b><span>'+(i+1)+' 轮</span></a>').join('');
$('casesList').innerHTML = [...samples].map(([i,[op,title,note]])=>
 '<a class="case" href="#read/'+i+'/zh"><img src="media/p'+i+'.jpg" alt="'+esc(title)+'"><div class="pad"><div class="meta">'+tag(i)+'　/　'+routeName(op)+'</div><h3>'+esc(title)+'</h3><p>'+esc(note)+'</p><div class="flex linkrow">阅读原文与中文 <span>↗</span></div></div></a>').join('');

let records, paths, serial=0;
const cache = new Map();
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
const groups={all:'全部轨迹',bilingual:'有完整中文',query:'新词进入后续查询',draw:'新词只进入绘图提示',none:'两处均未检出',chain:'连续两次承接'};
for(let i=1;i<=6;i++) groups['round'+i]=i+' 轮搜索';
const preset = (r,id,g) => ({
 all:true,bilingual:samples.has(id),query:r[7]>0,draw:r[2].length>1&&!r[7]&&r[8]>0,
 none:r[2].length>1&&!r[7]&&!r[8],chain:r[6]>0,['round'+r[2].length]:true
})[g];
let matches=[], back='', pageNum=1;
function browse(group){
 if(!Object.hasOwn(groups,group)) group='all';
 $('browser').innerHTML='<div class="kicker">FA　/　原文库</div><h1 class="page-title">全部原文</h1><p class="intro">按发布版 JSONL 行号排列。文、图分别代表文字搜索和图片搜索，每个标记对应一次调用。6 条代表样本附完整中文和原图。</p>'+
 '<div class="filters"><input type="search" aria-label="搜索原始问题或编号" placeholder="搜索原始问题或输入编号，如 #0303" id="search"><select id="group" aria-label="轨迹类型">'+Object.entries(groups).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select>'+
 '<select aria-label="等级" id="grade"><option value="">全部等级</option><option>A</option><option>B</option></select><select aria-label="数据划分" id="split"><option value="">全部划分</option><option value="train">训练集</option><option value="validation">验证集</option></select><button id="reset">重置</button></div><div class="tools"><strong id="count" aria-live="polite"></strong><div class="toolbar" id="paging"></div></div><div id="hits"></div><div class="tools" id="bottom"></div>';
 $('group').value=group;
 const params=new URLSearchParams(location.hash.split('?')[1]);
 for(const id of ['search','grade','split']) $(id).value=params.get(id)||'';
 function refresh(page=1){
  const q=$('search').value.trim().toLowerCase(),g=$('group').value;
  const n=/^#?\d+$/.test(q)?Number(q.replace('#','')):null;
  matches=[];
  records.forEach((r,k)=>{
   if(preset(r,k+1,g)&&(!$('grade').value||$('grade').value===r[1])&&(!$('split').value||$('split').value===r[4])&&(n===null?r[0].toLowerCase().includes(q):n===k+1)) matches.push(k+1);
  });
  const max=Math.max(1,Math.ceil(matches.length/12));
  pageNum=Math.min(max,Math.max(1,Math.trunc(Number(page))||1));
  const u=new URLSearchParams();
  for(const id of ['search','grade','split']) if($(id).value) u.set(id,$(id).value);
  if(pageNum>1) u.set('page',pageNum);
  back='#browse/'+g+(u.size?'?'+u:'');
  history.replaceState(null,'',back);
  $('count').textContent='共 '+num(matches.length)+' 条';
  const prev='<button class="smallbtn" data-page="-1" '+(pageNum===1?'disabled':'')+'>上一页</button>';
  const next='<button class="smallbtn" data-page="1" '+(pageNum===max?'disabled':'')+'>下一页</button>';
  $('paging').innerHTML=prev+'<input id="pageNum" class="pagebox" type="number" min="1" max="'+max+'" value="'+pageNum+'" aria-label="页码"> / '+max+next;
  $('bottom').innerHTML=matches.length?prev+'第 '+pageNum+' / '+max+' 页'+next:'';
  $('hits').innerHTML=matches.slice((pageNum-1)*12,pageNum*12).map(id=>{
   const [q,grade,ops,,split]=records[id-1];
   return '<a href="#read/'+id+'"><span class="num">'+tag(id)+'</span><div>'+(samples.has(id)?'<b class="label">双语　</b>':'')+esc(q)+'</div>'+trail(ops)+'<small>'+grade+' · '+(split==='train'?'训练':'验证')+'</small><span class="arrow">↗</span></a>';
  }).join('')||'<div class="empty">没有找到匹配的记录，请更改筛选条件。</div>';
  $('pageNum').onchange=e=>refresh(e.target.value);
 }
 $('browser').onclick=e=>{
  if(e.target.dataset.page){refresh(pageNum+Number(e.target.dataset.page));scrollTo(0,0)}
 };
 $('reset').onclick=()=>{for(const id of ['search','grade','split']) $(id).value='';$('group').value='all';refresh()};
 for(const id of ['search','grade','split','group']) $(id).oninput=()=>refresh();
 refresh(params.get('page'));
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
async function remote(id,r,version){
 const el=$('remote');
 try{
  const obj=await load('https://datasets-server.huggingface.co/rows?dataset=Jing2237%2FFA&config=default&split='+r[4]+'&offset='+r[5]+'&length=1');
  const row=obj.rows[0].row,src=new URL(row.preview.src);
  if(Number(row.id)!==id||src.protocol!=='https:') throw Error();
  if(serial!==version||!el.isConnected) return;
  const img=new Image();
  img.alt='最终图预览';
  img.onload=()=>{el.replaceChildren(img);el.className='photo'};
  img.onerror=()=>{el.textContent='请在下方链接查看图片。'};
  img.src=src.href;
 }catch{el.textContent='请在下方链接查看图片。'}
}
async function read(id,wantZh,version){
 const r=records[id-1], sample=samples.get(id), fromList=back&&matches.includes(id)&&!wantZh;
 const [raw,cn,map]=await Promise.all([rawLine(id),sample?load('zh/'+id+'.json'):null,paths||load('media/paths.json')]);
 if(version!==serial) return;
 paths=map;
 const orig=JSON.parse(raw);
 let zh=!!(cn&&wantZh),mode='view';
 const ids=fromList?matches:wantZh&&sample?[...samples.keys()]:null;
 const pos=ids?ids.indexOf(id):id-1;
 function jump(delta){
  const other=ids?ids[pos+delta]:id+delta;
  if(!other||!records[other-1]) return '';
  return '<a href="#read/'+other+(wantZh&&sample?'/zh':'')+'">'+(delta<0?'← 上一条':'下一条 →')+'</a>';
 }
 const viewer='https://huggingface.co/datasets/Jing2237/FA/viewer/default/'+r[4]+'?row='+r[5];
 const target=refs(textOf(orig.messages.at(-1)))[0]?.[1]||'';
 $('reader').innerHTML='<div class="tools"><a href="'+(fromList?esc(back):wantZh?'#cases':'#browse')+'">← '+(fromList?'返回筛选结果':wantZh?'全部双语样本':'全部原文')+'</a><div class="toolbar">'+jump(-1)+jump(1)+'</div></div>'+
 '<div class="titleblock"><b class="meta">'+tag(id)+'</b><h1 class="page-title">'+(sample?sample[1]:'检索生图轨迹')+'</h1></div><div class="flex subline">'+trail(r[2])+'<small>'+r[1]+' 级　·　'+(r[4]==='train'?'训练':'验证')+'集　·　上游行号 '+r[3]+'　·　'+r[2].length+' 轮搜索 / '+r[9]+' 条查询</small></div>'+
 (sample?'<div class="summary"><b>阅读提示　</b>'+sample[2]+'</div>':'')+
 '<div class="rowhead"><div class="tabset lang"><button id="orig">原文</button>'+(cn?'<button id="zh">完整中文</button>':'')+'</div><div class="tabset"><button id="view">逐轮阅读</button><button id="line">原始格式</button><button id="pretty">缩进 JSON</button></div><button class="smallbtn" id="save">下载原文 JSONL ↓</button></div>'+
 '<div class="readerGrid"><div id="body"></div><aside class="rail"><div class="panel"><div class="flex"><h3>最终生成图</h3><small>'+(sample?'点击放大':'在线预览')+'</small></div>'+(sample?photo(target,'最终生成图 '+tag(id)):'<p id="remote">正在加载 Hugging Face 预览…</p>')+'<div class="footpath">'+esc(target)+'</div><a class="smallbtn" target="_blank" rel="noopener" href="'+viewer+'">Hugging Face ↗</a></div><div class="panel steps" id="steps"></div></aside></div>';
 function render(){
  const a=zh?cn:orig;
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
 if(!sample) remote(id,r,version);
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
async function route(){
 const v=++serial;
 const [screen,param,lang]=location.hash.slice(1).split('?')[0].split('/');
 const list=screen==='browse',detail=screen==='read',cases=screen==='cases';
 $('zoom').close();
 $('report').hidden=detail||list;$('browser').hidden=!list;$('reader').hidden=!detail;
 for(const [key,val] of Object.entries({na:!(list||detail||cases),nc:cases||detail&&lang==='zh',nb:list||detail&&lang!=='zh'})) $(key).classList.toggle('active',val);
 if(!list&&!detail){back='';if(cases)$('cases').scrollIntoView();else scrollTo(0,0);return}
 scrollTo(0,0);
 const area=$(list?'browser':'reader');
 area.innerHTML='<p class="empty">正在读取数据…</p>';
 try{
  records??=JSON.parse(await load('data/index.bin',true));
  if(v!==serial) return;
  if(list) browse(param);
  else if(/^\d+$/.test(param)&&records[Number(param)-1]) await read(Number(param),lang==='zh',v);
  else location.replace('#browse');
 }catch(err){
  if(v!==serial)return;
  area.innerHTML='<div class="empty">读取失败。'+esc(err.message)+'　<button id="retry">重新加载</button>　<a href="#browse">返回原文库</a></div>';
  $('retry').onclick=route;
 }
}
window.addEventListener('hashchange',route);
route();
