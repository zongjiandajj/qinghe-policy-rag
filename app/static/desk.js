const $=id=>document.getElementById(id), esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
let me,session,last,epoch=0
function warn(s){$('notice').textContent=s;$('notice').hidden=false;setTimeout(()=>$('notice').hidden=true,3200)}
async function api(path,body){
 const headers={Authorization:me?.token||''},form=body instanceof FormData
 if(!form)headers['Content-Type']='application/json'
 const res=await fetch('/api/'+path,{method:body?'POST':'GET',headers,body:form?body:JSON.stringify(body)})
 const obj=await res.json()
 if(!res.ok){const msg=typeof obj.detail=='string'?obj.detail:'请检查输入';warn(msg);throw Error(msg)}
 return obj
}
function reset(){
 epoch++;session=crypto.randomUUID();last=null
 $('feed').innerHTML='<div class="welcome"><i>✳</i><h2>今天，买家想了解什么？</h2><p>先提问，再按提示补充订单号。点击回答下方的引用，即可核对原文。</p></div>'
 $('source').textContent='回答引用政策后，点击条款查看适用日期、具体条件和例外。'
 $('q').value='';$('send').disabled=false
}
async function login(){
 reset();me=await api('login/'+$('role').value,{})
 document.querySelectorAll('nav button').forEach((b,i)=>b.hidden=i>0&&!me.user.ops)
 $('manage').innerHTML=$('lab').innerHTML=''
 $('scope').innerHTML=me.user.scopes.map(s=>{const [a,b]=s.split('/');return '<option value="'+s+'">'+me.shops[a]+' · '+me.cats[b]+'</option>'}).join('')
 $('mode').textContent='●  '+Object.values(me.mode).join('  ·  ')
 orders();tab(0)
}
function orders(id=''){
 $('order').innerHTML='<option value="">暂未关联</option>'+me.orders.filter(o=>o.shop+'/'+o.cat===$('scope').value).map(o=>'<option value="'+o.id+'">'+o.id+' · '+o.item+' · '+o.size+'</option>').join('')
 $('order').value=id;detail()
}
function detail(){
 const o=me.orders.find(x=>x.id===$('order').value)
 $('detail').textContent=o?'购买 '+o.bought+'  /  签收 '+o.received:'可选择订单，或在对话中输入订单号。'
}
function tab(i){
 ;['desk','manage','lab'].forEach((x,j)=>$(x).hidden=i!==j)
 document.querySelectorAll('nav button').forEach((b,j)=>b.classList.toggle('on',i===j))
 $('title').textContent=['客服问答台','知识管理台','检索与评测台'][i]
 if(i===1)managePage();if(i===2)labPage()
}
function scope(){const [shop,cat]=$('scope').value.split('/');return {shop,cat,order:$('order').value,session}}
async function source(k){
 const p=await api('source/'+encodeURIComponent(k))
 $('source').innerHTML='<em>'+esc(p.id)+'</em><h3>'+esc(p.title)+'</h3>'+esc(p.source)+'<mark>'+esc(p.body)+'</mark>按'+({bought:'购买日',received:'签收日',applied:'申请日'})[p.basis]+'适用<br>'+p.start+' 至 '+(p.end?p.end+' 前':'长期有效')
 $('source').scrollIntoView({block:'nearest',behavior:'smooth'})
}
function bubble(html,mine=false){
 $('feed').insertAdjacentHTML('beforeend','<div class="bubble '+(mine?'mine':'')+'">'+html+'</div>')
 $('feed').scrollTop=$('feed').scrollHeight
}
async function send(q){
 if(!q.trim()||$('send').disabled)return
 const e=epoch;$('send').disabled=true;$('q').value='';bubble(esc(q),true)
 try{
 const r=await api('ask',{q,...scope()});if(e!==epoch)return
 last=r.trace
 const o=me.orders.find(x=>x.id===r.order)
 if(o){$('scope').value=o.shop+'/'+o.cat;orders(o.id)}
 $('source').textContent='点击回答中的条款查看原文。'
 bubble('<em>'+r.route+'</em> '+esc(r.order)+'<p>'+esc(r.text)+'</p>'+esc(r.reason)+r.refs.map(p=>'<button class="ref" data-key="'+esc(p.id)+'">§ '+esc(p.title)+' · v'+p.version+' ↗</button>').join('')+(r.handoff?'<details><summary>转人工摘要</summary><pre>'+esc(JSON.stringify(r.handoff,null,2))+'</pre></details>':'')+(r.trace?'<small>'+r.trace.ms['总计']+' ms</small>':''))
 }finally{$('send').disabled=false}
}
$('feed').onclick=e=>{if(e.target.dataset.key)source(e.target.dataset.key)}
$('compose').onsubmit=e=>{e.preventDefault();send($('q').value)}
$('q').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send($('q').value)}}
for(const s of ['这单拆封了还能退吗？','退货运费谁承担','我的退款到账了吗？']){const b=document.createElement('button');b.textContent=s;b.onclick=()=>send(s);$('prompts').append(b)}
$('role').onchange=login;$('scope').onchange=()=>orders();$('order').onchange=detail
login()
