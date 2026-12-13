"""Run from the mmlu-passage-query-expansion repository root."""
import argparse, hashlib, json, os, tempfile, zipfile
from pathlib import Path
from mmlu.wiki_index import build_indexes as b
import gc
import time

ROOT = Path(__file__).resolve().parent / 'mmlu' / 'wiki_index'
BASE = ROOT / 'expanded_build'

def lines(path):
    with path.open(encoding='utf8') as f:
        return [json.loads(line) for line in f if line.strip()]

def dump(path, rows):
    with path.open('w', encoding='utf8') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=True)+'\n')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--name', default='onehop_build')
    parser.add_argument('--bm25-only', action='store_true')
    parser.add_argument('--check', action='store_true')
    a = parser.parse_args()
    if not a.name.isidentifier():
        parser.error('Use a folder name such as onehop_k10')
    target = ROOT / a.name
    old = lines(BASE/'chunks.jsonl')
    ids = [r['chunk_id'] for r in old]
    seen = {int(r['page_id']) for r in old}
    docs = []
    with zipfile.ZipFile(a.archive) as z:
        prefix = 'coverage_sources/'
        for m in json.loads(z.read(prefix+'manifest.json')):
            if m.get('hop') != 1 or int(m['page_id']) in seen:
                continue
            raw = z.read(prefix+m['raw_file'])
            p = json.loads(raw)['query']['pages'][0]
            if (hashlib.sha256(raw).hexdigest()!=m['sha256'] or p['pageid']!=m['page_id']
                    or not p['extract'].strip()):
                raise ValueError(m['raw_file'])
            seen.add(p['pageid'])
            docs.append(dict(page_id=p['pageid'],title=p['title'],text=p['extract'],
                domain=m['domain'],retrieved_at=m['retrieved_at'],url=m['revision_url'],seed=m['seed']))
    if not docs:
        parser.error('No new hop=1 pages. Use run/onehop_k10.zip from expand.py.')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp)/'index'
        stage.mkdir()
        src = stage/'added_documents.jsonl'
        dump(src,docs)
        new = b.load_chunks(src)
        chunks = old + new
        print(f'Base {len(old)} chunks + {len(docs)} new pages / {len(new)} chunks = {len(chunks)} chunks')
        if a.check:
            return
        if target.exists():
            parser.error('Output exists. Choose another --name.')
        if not a.bm25_only:
            import faiss
            key = os.environ.get('UPSTAGE_API_KEY')
            if not key:
                parser.error('Set UPSTAGE_API_KEY')
            meta = json.loads((BASE/'faiss_metadata.json').read_bytes())
            idx = faiss.read_index(str(BASE/'wiki.faiss'))
            if (meta['row_to_chunk_id']!=ids or meta['passage_model']!=b.PASSAGE_MODEL
                    or meta['query_model']!=b.QUERY_MODEL or idx.ntotal!=len(ids)
                    or idx.d!=1024 or idx.metric_type!=faiss.METRIC_INNER_PRODUCT):
                raise ValueError('Base index mismatch')
            cache = ROOT/'.wiki_embedding_cache'
            cache.mkdir(exist_ok=True)
            b.build_faiss(new,stage,cache,key)
            delta = faiss.read_index(str(stage/'wiki.faiss'))
            idx.add(delta.reconstruct_n(0,delta.ntotal))
            if idx.ntotal!=len(chunks):
                raise ValueError('Vector count mismatch')
            faiss.write_index(idx,str(stage/'wiki.faiss'))
            meta['row_to_chunk_id'] = [r['chunk_id'] for r in chunks]
            b.write_json(stage/'faiss_metadata.json',meta)
        dump(stage/'chunks.jsonl',chunks)
        b.write_json(stage/'bm25_index.json',b.build_bm25(chunks))
        if not a.bm25_only:
            del idx
            del delta
            gc.collect()

        for attempt in range(10):
            try:
                stage.rename(target)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(2)
        print(target)

if __name__=='__main__':
    main()
