import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from app import store as db,engine
from app.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    for k in ('QH_MODE','QH_REDIS','QH_API_KEY','QH_ENDPOINT'):monkeypatch.delenv(k,raising=False)
    monkeypatch.setattr(db,'engine',sa.create_engine('sqlite:///'+str(tmp_path/'qa.db')))
    monkeypatch.setattr(db,'cache',db.Cache())
    with TestClient(app) as c:
        login(c)
        yield c

def login(c,k='ops'):
    c.headers['authorization']=c.post('/api/login/'+k).json()['token']
def ask(c,q='这单拆封了还能退吗？',order='A101',**kwargs):
    o=engine.ORDERS.get(order,dict(shop='A',cat='wear'))
    r=c.post('/api/ask',json=dict(q=q,order=order,shop=o['shop'],cat=o['cat'],**kwargs))
    assert r.status_code==200
    return r.json()

def test_questions(client):
    assert ask(client,order='')['route']=='追问'
    assert '吊牌' in ask(client,'A101','')['text']
    assert '不支持' in ask(client,order='B201')['text']
    assert '不支持' in ask(client,order='A102')['text']
    assert ask(client,order='A090')['refs'][0]['version']==1
    assert '超过' in ask(client,order='A104')['text']

def test_acl(client):
    login(client,'one')
    for k in ['B201','A102']:
        assert client.post('/api/ask',json={'q':'退货运费谁承担','order':k}).status_code==403
        assert client.post('/api/ask',json={'q':k}).status_code==403
    assert client.get('/api/source/B-WEAR-01-v1').status_code==404
    assert client.get('/api/manage').status_code==403
    assert 'trace' not in ask(client)
def test_faq(client,monkeypatch):
    def fail(*a):pytest.fail('unexpected downstream call')
    monkeypatch.setattr(engine.search,'retrieve',fail)
    monkeypatch.setattr(engine,'generate',fail)
    r=ask(client,'退货运费谁承担')
    assert r['route']=='FAQ' and sum(r['trace']['calls'].values())==0
    assert ask(client,'退货运费谁承担')['route']=='缓存'
def test_withdraw(client):
    for q in ('退货运费谁承担','退货的邮费算谁的'):
        assert ask(client,q)['refs']
        assert ask(client,q)['route']=='缓存'
    k='A-WEAR-02-v1'
    assert client.post('/api/withdraw/'+k).is_success
    for q in ('退货运费谁承担','退货的邮费算谁的'):
        assert not ask(client,q)['refs']
    assert client.get('/api/source/'+k).status_code==404
