"""English Wikipedia one-hop corpus builder. Python 3.10+."""
import argparse, hashlib, json, re, time, zipfile
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict, Counter
import requests

URL = 'https://en.wikipedia.org/w/api.php'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf8')
    tmp.replace(path)

def read_seeds(path):
    with zipfile.ZipFile(path) as z:
        prefix = 'coverage_sources/'
        rows = json.loads(z.read(prefix+'manifest.json'))
        blobs = {}
        for row in rows:
            name = row['raw_file']
            if not re.fullmatch('[a-f0-9]+[.]json', name) or row.get('hop',0):
                raise ValueError(name)
            b = z.read(prefix+name)
            page = json.loads(b)['query']['pages'][0]
            if sha(b)!=row['sha256'] or page['pageid']!=row['page_id']:
                raise ValueError(name)
            blobs[name] = b
            side = name[:-5]+'.source.json'
            blobs[side] = z.read(prefix+side)
        if len(rows)!=30 or len({x['page_id'] for x in rows})!=30:
            raise ValueError('Expected 30 original seeds')
        return rows, blobs

class API:
    def __init__(self, root, contact):
        self.root = root/'cache'
        self.session = requests.Session()
        self.session.headers['User-Agent'] = f'EwhaNLP-OneHop/1.0 ({contact})'
        self.last = 0

    def __call__(self, **kw):
        params = dict(action='query', format='json', formatversion=2, maxlag=5, **kw)
        key = sha(json.dumps(params,sort_keys=True).encode())
        path = self.root/(key+'.json')
        if path.exists():
            return json.loads(path.read_bytes())
        for attempt in range(6):
            time.sleep(max(0, self.last+1-time.monotonic()))
            self.last = time.monotonic()
            delay = 5*2**attempt
            try:
                r = self.session.get(URL,params=params,timeout=45,allow_redirects=False)
                if r.status_code in (429,500,502,503,504):
                    if r.headers.get('Retry-After','').isdigit():
                        delay = max(delay,int(r.headers['Retry-After']))
                    raise RuntimeError(r.status_code)
                r.raise_for_status()
                if r.status_code!=200:
                    raise ValueError(r.status_code)
                data = r.json()
                if 'error' in data:
                    if data['error']['code'] in ('maxlag','ratelimited'):
                        raise RuntimeError(data['error'])
                    raise ValueError(data['error'])
                if not isinstance(data['query']['pages'],list):
                    raise ValueError('Unexpected API format')
                result = dict(data=data,url=r.url,at=datetime.now(timezone.utc).isoformat())
                save(path,result)
                return result
            except (requests.Timeout,requests.ConnectionError,RuntimeError,requests.exceptions.JSONDecodeError) as e:
                if attempt==5:
                    raise
                print('Retry',e,delay,flush=True)
                time.sleep(delay)

def links(api, row):
    cont, titles = {}, set()
    while True:
        d = api(pageids=row['page_id'],prop='links|info',plnamespace=0,pllimit=500,**cont)['data']
        p = d['query']['pages'][0]
        if p['pageid'] != row['page_id']:
            raise ValueError(row['title'])
        titles.update(x['title'] for x in p.get('links',[]) if x['ns']==0)
        if 'continue' not in d:
            return sorted(titles)
        cont = d['continue']

def rank(rows, blobs, graph):
    refs = Counter((r['domain'],t) for r in rows for t in graph[r['title']])
    seeds = {r['title'] for r in rows}
    result = {}
    for r in rows:
        body = json.loads(blobs[r['raw_file']])['query']['pages'][0]['extract'].casefold()
        candidates = []
        for t in graph[r['title']]:
            if ('(identifier)' in t.casefold() or t.casefold() in {
                'isbn','doi','issn','pubmed','pubmed central','jstor','oclc','internet archive',
                'wayback machine','google books','digital object identifier','wikimedia commons',
                'international standard book number','arxiv','bibcode','s2cid','pmid'}):
                continue
            if t in seeds or t.startswith(('List of ','Index of ','Outline of ')) or t.endswith('(disambiguation)') or t.isdigit():
                continue
            label = re.sub(r' \([^()]+\)$','',t).casefold()
            if len(label)<3:
                continue
            count = body.count(label)
            shared = refs[r['domain'],t]
            score = min(count,10)+3*(shared-1)+2*(label in body[:1500])
            candidates.append(dict(title=t,score=score,mentions=count,refs=shared))
        result[r['title']] = sorted(candidates,key=lambda x:(-x['score'],x['title']))
    return result

def build(api, rows, blobs, root, k):
    graph = {}
    for r in rows:
        graph[r['title']] = links(api,r)
        print(r['title'],len(graph[r['title']]),flush=True)
    ranked = rank(rows,blobs,graph)
    save(root/'links.json',graph)
    save(root/'ranked.json',ranked)
    if not k:
        return
    seen = {r['page_id'] for r in rows}
    tried, added, rejected = set(), [], []
    queues = {s:iter(v) for s,v in ranked.items()}
    for i in range(k):
        for r in rows:
            seed = r['title']
            for item in queues[seed]:
                t = item['title']
                if t in tried:
                    continue
                tried.add(t)
                resp = api(titles=t,prop='extracts|info|pageprops',ppprop='disambiguation',
                           exlimit=1,explaintext=1,inprop='url',redirects=1)
                d = resp['data']
                p = d['query']['pages'][0]
                if ('missing' in p or p.get('ns')!=0 or p.get('pageid') in seen
                    or 'disambiguation' in p.get('pageprops',{}) or not p.get('extract','').strip()):
                    rejected.append(t)
                    continue
                pid = p['pageid']
                seen.add(pid)
                b = json.dumps(d,ensure_ascii=False).encode()
                name = sha(t.encode())[:16]
                meta = dict(requested_title=t,api_url=resp['url'],raw_file=name+'.json',
                            sha256=sha(b),retrieved_at=resp['at'])
                blobs[name+'.json'] = b
                blobs[name+'.source.json'] = json.dumps(meta,ensure_ascii=False).encode()
                added.append(dict(**meta,domain=r['domain'],included=True,page_id=pid,
                                  title=p['title'],revision_url='https://en.wikipedia.org/w/index.php?oldid='+str(p['lastrevid']),
                                  hop=1,seed=seed,score=item['score']))
                print(len(added),seed,'->',p['title'],flush=True)
                break
    dest = root/f'onehop_k{k}.zip'
    tmp = dest.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for name,b in blobs.items():
            z.writestr('coverage_sources/'+name,b)
        z.writestr('coverage_sources/manifest.json',json.dumps(rows+added,indent=2,ensure_ascii=False))
    tmp.replace(dest)
    save(root/f'summary_k{k}.json',dict(total=len(rows)+len(added),added=len(added),
         by_domain=Counter(x['domain'] for x in added),rejected=rejected,documents=added))
    print(dest,len(rows)+len(added))

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,default=Path('coverage_sources.zip'))
    parser.add_argument('--out',type=Path,default=Path('run'))
    parser.add_argument('--per-seed',type=int,default=10)
    parser.add_argument('--contact')
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    rows, blobs = read_seeds(args.input)
    print('Verified:',Counter(r['domain'] for r in rows))
    if not args.check:
        if not args.contact or args.per_seed<0:
            parser.error('Provide --contact and a nonnegative --per-seed')
        build(API(args.out,args.contact),rows,blobs,args.out,args.per_seed)
