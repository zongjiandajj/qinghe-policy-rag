"""Synthetic question families with explicitly assigned evidence IDs."""
import math,os,time
from . import store as db,search
from .data import ORDERS,TODAY

CASES=[
 ('dev','退货运费','衣服退回去邮费算谁的','A101','02'),
 ('dev','换货','买错尺码能换一件吗','A103','06'),
 ('dev','发票','开票需要提供什么','B201','07'),
 ('dev','优惠叠加','满减和券可以同时使用吗','A102','03'),
 ('test','拆封','这单拆封了还能退吗？','A101','01'),
 ('test','拆封','外包装已经打开能否退货','B201','01'),
 ('test','拆封','洁面乳拆封了能退吗','A102','01'),
 ('test','拆封','我签收二十多天了，能退货吗','A090','01'),
 ('test','规格','大号衬衫胸围有多少厘米','A101','09'),
 ('test','规格','小号的衣长是多少','A103','010'),
 ('test','规格','洁面乳容量有多大','B202','09'),
 ('test','物流','现货付款后什么时候发出','A101','04'),
 ('test','物流','预售商品几天能发货','B201','04'),
 ('test','改址','发货之后能改收货地址吗','A101','08'),
 ('test','退款','一般退款需要几天','A102','05'),
 ('test','物流和改址','现货多久发出，发出后还能改地址吗','A101','04 08'),
 ('test','规格和拆封','大号胸围多少，拆了外包装能退货吗','A101','09 01'),
]
def gold(oid,codes):
    o=ORDERS[oid]
    prefix=o['shop']+'-'+o['cat'].upper()+'-'
    return [prefix+k+('-v2' if k=='01' and prefix=='A-WEAR-' and oid!='A090' else '-v1') for k in codes.split()]

def compare(u,q,oid,mode,weight=.6):
    db.require(db.allowed(u,ORDERS.get(oid)))
    o=dict(ORDERS[oid],applied=TODAY)
    docs=db.snapshot(u,o)
    t=dict(question=q,order=oid,mode=mode,filters=o,ms={},calls=dict(vector=0,cross=0,model=0))
    start=time.perf_counter()
    rank=search.retrieve(q,docs,t,mode,weight)
    t['ms']['检索']=round(1000*(time.perf_counter()-start),2)
    t['parents']=list(dict.fromkeys(k.split('#')[0] for k,_ in rank))
    db.require(docs==db.snapshot(db.identity(u['id']),o),'权限或政策已变化，请重试',409)
    return t

def score(ids,target):
    return dict(recall=len(set(ids[:5])&set(target))/len(target),hit=int(any(i in target for i in ids[:5])),
        rr=next((1/n for n,k in enumerate(ids,1) if k in target),0.))
def pct(values):
    return sorted(values)[math.ceil(.95*len(values))-1] if values else None
def run(u,split,mode,weight):
    rows=[]
    for part,family,q,oid,codes in CASES:
        if part!=split:continue
        t=compare(u,q,oid,mode,weight)
        target=gold(oid,codes)
        rows.append(dict(t,family=family,target=target,**score(t['parents'],target)))
    return dict(split=split,mode=mode,weight=weight,n=len(rows),p95_ms=pct([r['ms']['检索'] for r in rows]),
        **{k:round(sum(r[k] for r in rows)/len(rows),5) for k in ['recall','hit','rr']},rows=rows)
