from flask import Flask,render_template_string,request
import requests, datetime as dt, threading, time, os, math
from concurrent.futures import ThreadPoolExecutor
app=Flask(__name__)
sources={'Find a Tender':'https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages','Contracts Finder':'https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search'}
cache={}; lock=threading.Lock()
def fetch(name,url):
    now=dt.datetime.now(dt.timezone.utc)
    try:
        p={'stages':'tender','limit':100,('updatedFrom' if name=='Find a Tender' else 'publishedFrom'):(now-dt.timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%S')}
        r=requests.get(url,params=p,timeout=20); r.raise_for_status(); data=r.json()
        rows=[]
        for x in data['releases']:
            t=x.get('tender') or {}; end=(t.get('tenderPeriod') or {}).get('endDate')
            if t.get('status')!='active' or not end: continue
            try:
                if dt.datetime.fromisoformat(end.replace('Z','+00:00'))<=now: continue
            except ValueError: continue
            docs=t.get('documents') or []
            link=next((d['url'] for d in docs if str(d.get('url','')).startswith('https://') and d.get('documentType')=='tenderNotice'),None)
            if not link:
                if name=='Find a Tender': link='https://www.find-tender.service.gov.uk/Notice/'+str(x['id'])
                else: link='https://www.contractsfinder.service.gov.uk/Notice/'+str(x['id'])
            v=t.get('value') or {}
            rows.append(dict(title=t.get('title',''),buyer=(x.get('buyer') or {}).get('name',''),amount=v.get('amount'),currency=v.get('currency',''),end=end,url=link,source=name))
        return {'rows':rows,'status':'HTTP 200; записей '+str(len(data['releases'])),'time':now.isoformat()}
    except Exception as e: return {'rows':[],'status':'Ошибка источника: '+str(e)[:180],'time':now.isoformat()}
def scan():
    with ThreadPoolExecutor(max_workers=2) as ex:
        result=dict(zip(sources,ex.map(lambda kv:fetch(*kv),sources.items())))
    cache.update(result)
    print('SOURCE CHECK',[(k,v['status']) for k,v in result.items()],flush=True)
def worker():
    while True:
        scan(); time.sleep(600)
threading.Thread(target=worker,daemon=True).start()
@app.get('/healthz')
def health(): return {'ok':True}
@app.get('/api')
def api(): return dict(cache)
@app.get('/')
def home():
    q=request.args.get('q','').lower().strip()
    rows=[r for v in list(cache.values()) for r in v['rows'] if q in (r['title']+' '+r['buyer']).lower()]
    return render_template_string('''<!doctype html><html lang="ru"><meta name="viewport" content="width=device-width,initial-scale=1"><meta charset="utf-8"><title>AI MONEY HUNTER PRO</title><style>body{font:16px system-ui;background:#101827;color:#f1f5f9;max-width:700px;margin:auto;padding:16px}article{background:#1e293b;padding:16px;margin:12px 0;border-radius:12px}a{color:#7dd3fc}input,button{font:inherit;padding:10px;max-width:90%;margin:4px 0}small{color:#cbd5e1}h2{font-size:22px}</style><h2>AI MONEY HUNTER PRO</h2><p>Реальные данные · без вымышленных сделок</p><article><b>Источники</b>{% for name in sources %}<p>{{name}}: {{cache.get(name,{}).get('status','Первичная загрузка')}}<br><small>{{cache.get(name,{}).get('time','')}}</small></p>{% endfor %}<a href="/">Обновить экран</a></article><h2>Коммерческие закупки — {{rows|length}}</h2><form><input name="q" value="{{q}}" placeholder="Поиск на английском"><button>Найти</button></form><p>Стоимость контракта не является прибылью. Проверьте условия допуска, сроки и конфликт интересов.</p>{% for r in rows %}<article><b>{{r.title}}</b><p>{{r.buyer}}</p><p>Бюджет: {{r.amount if r.amount is not none else 'Не указан'}} {{r.currency}}</p><small>Срок: {{r.end}} · {{r.source}}</small><p><a href="{{r.url}}" rel="noopener">Оригинал закупки</a></p></article>{% endfor %}<article><h2>Арбитраж товаров — калькулятор</h2><p>Ручная проверка двух реальных объявлений. Автоматический источник цен и аукционов пока не подключён.</p><input id="buy" type="number" min="0" placeholder="Покупка USD"><input id="sell" type="number" min="0" placeholder="Продажа USD"><input id="cost" type="number" min="0" placeholder="Все расходы USD"><button onclick="calc()">Рассчитать</button><p id="out"></p><script>function calc(){let a=['buy','sell','cost'].map(x=>document.getElementById(x));let v=a.map(x=>Number(x.value));let o=document.getElementById('out');if(a.some(x=>x.value==='')||v.some(x=>!Number.isFinite(x)||x<0)||v[0]+v[2]<=0){o.textContent='Введите все суммы';return}let p=v[1]-v[0]-v[2];o.textContent='Расчётная прибыль: $'+p.toFixed(2)+'; доходность на затраты: '+(100*p/(v[0]+v[2])).toFixed(1)+'%';}</script></article><small>Contains public sector information licensed under the Open Government Licence v3.0. Обновление источников каждые 10 минут при работающем сервере.</small></html>''',rows=rows,cache=dict(cache),sources=sources,q=q)
