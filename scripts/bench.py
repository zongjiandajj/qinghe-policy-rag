"""Run from the repository root with python -m scripts.bench in an isolated QA environment."""
from pathlib import Path
import json,os,random,sys
from app import eval as ev,engine,search,store as db,govern
from app.data import seed,ORDERS
from app.vector import COL,client,BUDGET
from app.main import app
from fastapi.testclient import TestClient

OUT=Path('docs/results')
OUT.mkdir(exist_ok=True)
def save(name,x):
    (OUT/(name+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def bootstrap():
    assert os.environ['QH_MODE']=='BGE-M3' and COL.startswith('qh_qa_') and db.engine.url.database.startswith('qh_qa_')
    assert os.environ['QH_REDIS'].endswith('/9')
    assert not engine.online()
    db.init()
    for j in db.rows(db.jobs):
        if j['state']!='done':
            result=govern.process(j['id'],True)
            print(result,flush=True)
            assert result['state']=='done'
    return db.identity('ops')
def evaluate(u):
    docs=db.rows(db.policies)
    limits={'documents':len(docs),'children':sum(len(search.chunks(p)) for p in docs),'sha256':db.digest(docs),
         'budget':BUDGET,'seed':17,'mode':'INT8 CPU / BGE-M3 + bge-reranker-v2-m3','source':'合成数据，按预设业务规则指定证据'}
    assert sorted(seed(),key=lambda p:p['id'])==docs
    random.seed(17)
    ev.compare(u,'换货','A101','hybrid') # warm both models
    dev=[ev.run(u,'dev','hybrid',w) for w in [.6,.3,.8]]
    best=max(dev,key=lambda r:(r['recall'],r['rr']))['weight']
    print('selected weight',best,flush=True)
    os.environ['QH_WEIGHT']=str(best)
    test=[ev.run(u,'test',m,best) for m in ('dense','hybrid')]
    save('retrieval',dict(config=limits,dev=dev,weight=best,test=test))
    print([{k:v for k,v in r.items() if k!='rows'} for r in test],flush=True)
    cases=[('退货运费谁承担','02'),('优惠券可以叠加吗','03'),('多久发货','04'),('退款一般多久到账','05'),('怎么开发票','07'),('大号尺寸是多少','09'),
           ('这单拆封了还能退吗？','01'),('不支持七天无理由','01'),('支持七天无理由','01'),('能换一件吗','06'),('什么时候发货','04'),
           ('运费要我付吗','02'),('小号尺寸是多少',''),('能赔付吗',''),('我的退款到账了吗？',''),('怎么申请发票','07')]
    trace=[]
    for q,target in cases:
        a=engine.ask(u,engine.Ask(q=q,order='A101',fresh=True,session='bench'))
        trace.append(dict(q=q,target=ev.gold('A101',target),answer=a))
    faq=[r for r in trace if r['answer']['route']=='FAQ']
    errs=[r for r in faq if [p['id'] for p in r['answer']['refs']]!=r['target'] or r['answer']['text']!=r['answer']['refs'][0]['body']]
    summary=dict(n=len(trace),direct=len(faq),wrong=len(errs),p95=ev.pct([r['answer']['trace']['ms']['总计'] for r in faq]),
       extract_p95=ev.pct([r['answer']['trace']['ms']['生成'] for r in trace if '生成' in r['answer']['trace']['ms']]))
    save('routing',dict(summary=summary,rows=trace))
    print(summary,flush=True)
    assert not errs and all(sum(x['answer']['trace']['calls'].values())==0 for x in faq)

def withdrawal(u):
    k='A-WEAR-02-v1'
    def count():return len(client().query(COL,filter=f'parent == "{k}"',output_fields=['id'],consistency_level='Strong'))
    checks=[]
    def query(q):
        r=engine.ask(u,engine.Ask(q=q,order='A101',session='withdraw'))
        checks.append([q,r['route'],[p['id'] for p in r['refs']]])
        return r
    qs=['退货运费谁承担','退货的邮费算谁的']
    db.cache.expire_answers()
    for q,route in zip(qs,['FAQ','RAG']):
        assert query(q)['route']==route
        assert query(q)['route']=='缓存'
    before=count()
    govern.paused.set()
    govern.change(k,'withdraw',u)
    during=count()
    assert before==during>0
    for q in qs:assert not query(q)['refs']
    assert db.cache.read('faq:'+k)
    govern.paused.clear()
    for task in [k+':withdrawn',k+':withdrawn',k+':live']:
        assert govern.process(task,True)['state']=='done'
    after=count()
    assert after==0 and not db.cache.read('faq:'+k)
    save('withdraw',dict(checks=checks,before=before,during=during,after=after,wrong=0))
    print('withdraw ok',flush=True)

def access():
    with TestClient(app) as c:
        c.headers['authorization']=c.post('/api/login/one').json()['token']
        results={}
        for q in ['退货运费谁承担','拆封了能退吗','我的退款到账了吗？']:
            for oid in ['B201','A102']:
                r=c.post('/api/ask',json=dict(q=q,order=oid))
                results[q+oid]=r.status_code
                assert r.status_code==403
        for path in ['source/B-WEAR-01-v1','log','manage']:
            r=c.get('/api/'+path)
            results[path]=r.status_code
            assert r.status_code in (403,404)
        r=c.post('/api/compare',json=dict(q='拆封了能退吗',order='B201'))
        results['compare']=r.status_code
        assert r.status_code==403
        save('access',dict(checks=results,leaks=0))
        print('access ok',flush=True)

if __name__=='__main__':
    u=bootstrap()
    if 'skip-eval' not in sys.argv:evaluate(u)
    access()
    withdrawal(u)
