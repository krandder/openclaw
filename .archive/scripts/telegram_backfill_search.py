#!/usr/bin/env python3
import argparse, json, re, pathlib

PATTERNS = [
    re.compile(r"password\s*[:=]\s*([^\s,;]+)", re.I),
    re.compile(r"senha\s*[:=]\s*([^\s,;]+)", re.I),
    re.compile(r"postgres(?:ql)?://[^\s]+", re.I),
    re.compile(r"PGPASSWORD\s*=\s*([^\s]+)", re.I),
]

def iter_texts(obj):
    if isinstance(obj, dict):
        # Telegram export often has message text as string or list
        if 'text' in obj:
            t = obj['text']
            if isinstance(t, str):
                yield t
            elif isinstance(t, list):
                parts=[]
                for x in t:
                    if isinstance(x,str): parts.append(x)
                    elif isinstance(x,dict) and isinstance(x.get('text'),str): parts.append(x['text'])
                if parts: yield ''.join(parts)
        for v in obj.values():
            yield from iter_texts(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from iter_texts(x)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('export_json', help='Telegram export result.json path')
    ap.add_argument('--query', default='senha password postgres pgpassword db', help='extra keyword filter')
    ap.add_argument('--limit', type=int, default=30)
    args=ap.parse_args()

    p=pathlib.Path(args.export_json)
    data=json.loads(p.read_text(errors='ignore'))
    kws=[k.lower() for k in args.query.split() if k.strip()]
    hits=[]
    for txt in iter_texts(data):
        low=txt.lower()
        if kws and not any(k in low for k in kws):
            continue
        caps=[]
        for rg in PATTERNS:
            m=rg.search(txt)
            if m:
                caps.append(m.group(0)[:200])
        if caps:
            hits.append({'text':txt[:500], 'matches':caps})
    print(json.dumps({'hits':hits[:args.limit], 'total':len(hits)}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
