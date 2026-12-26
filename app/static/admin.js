async function managePage(){const d=await api('manage');$('manage').innerHTML='<article class="pad">'+d.docs.map(p=>'<p>'+esc(p.id)+' '+esc(p.body)+' · '+p.status+'</p>').join('')+'</article>'}
function labPage(){$('lab').innerHTML='<article class="pad"><pre>'+esc(JSON.stringify(last||'请先提问',null,2))+'</pre></article>'}
