import os,secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI,Depends,Header
from fastapi.staticfiles import StaticFiles
from . import store as db,engine
from .data import USERS,SHOPS,CATS,ORDERS,TODAY

@asynccontextmanager
async def lifespan(app):
    db.init()
    yield

app=FastAPI(title='青禾 · 政策问答',lifespan=lifespan)

def user(authorization:str=Header('')):
    k=db.cache.read('login:'+authorization)
    db.require(k,'请选择模拟身份',401)
    return db.identity(k)
def admin(u=Depends(user)):
    db.require(u['ops'])
    return u

@app.get('/health')
def health():
    with db.engine.connect() as c:c.execute(db.sa.text('SELECT 1'))
    if db.cache.redis:db.cache.redis.ping()
    return dict(sql=db.engine.name,cache='Redis' if db.cache.redis else '内存',search=os.getenv('QH_MODE','BM25'),generation='原文提取')

@app.post('/api/login/{key}')
def login(key:str):
    u=db.identity(key)
    token=secrets.token_urlsafe(24)
    db.cache.set('login:'+token,key,86400)
    return dict(token=token,user=u,orders=[o for o in ORDERS.values() if db.allowed(u,o)],shops=SHOPS,cats=CATS,today=TODAY,mode=health())
@app.post('/api/ask')
def ask(a:engine.Ask,u=Depends(user)):
    return engine.ask(u,a)
@app.get('/api/source/{key}')
def source(key:str,u=Depends(user)):
    with db.engine.connect() as c:p=db.get(c,db.policies,key)
    db.require(db.allowed(u,p) and p['status']=='live','条款不可用',404)
    return p
@app.get('/api/manage')
def manage(u=Depends(admin)):
    return dict(docs=[p for p in db.rows(db.policies) if db.allowed(u,p)])
@app.post('/api/withdraw/{key}')
def withdraw(key:str,u=Depends(admin)):
    with db.engine.begin() as c:
        p=db.get(c,db.policies,key,True)
        db.require(db.allowed(u,p) and p['status']=='live')
        p.update(status='withdrawn')
        db.update(c,db.policies,key,p)
        db.job(c,p)
    return {'status':'withdrawn'}

app.mount('/',StaticFiles(directory='app/static',html=True))
