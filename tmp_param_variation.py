import psycopg2, csv
from collections import defaultdict

HOST='177.154.180.250'; PORT=5432; USER='kelvinbot'; PWD='eeH1eek0'; DB='gmro_m2'; UNIV=130

conn=psycopg2.connect(host=HOST,port=PORT,user=USER,password=PWD,dbname=DB)
cur=conn.cursor()
cur.execute('''
SELECT numero, parametros_str,
       (pnl::double precision/NULLIF(drawdown::double precision,0)) AS pnl_dd
FROM m2_cenarios
WHERE iduniverso=%s
  AND parametros_str IS NOT NULL
  AND pnl IS NOT NULL
  AND drawdown IS NOT NULL
  AND drawdown > 0
''',(UNIV,))
rows=cur.fetchall()

cur.execute('SELECT id::int, parametro FROM m2_parametros')
param_name={r[0]:r[1] for r in cur.fetchall()}
cur.close(); conn.close()

scenarios=[]
all_pids=set()
for numero,pstr,pdd in rows:
    kv=[]
    for tok in pstr.split('|'):
        if '=' not in tok:
            continue
        a,b=tok.split('=',1)
        try:
            pid=int(a); val=int(b)
        except Exception:
            continue
        kv.append((pid,val))
        all_pids.add(pid)
    kv.sort()
    scenarios.append((numero,pdd,kv))

parsed=[]
for numero,pdd,kv in scenarios:
    d={pid:val for pid,val in kv}
    toks=[f"{pid}={val}" for pid,val in kv]
    parsed.append((numero,pdd,d,toks))

agg=defaultdict(lambda: [0.0,0])  # sum_abs, n

for pid in sorted(all_pids):
    groups=defaultdict(list)  # signature -> list[(val,pdd)]
    pref=f"{pid}="
    for numero,pdd,d,toks in parsed:
        if pid not in d:
            continue
        sig='|'.join(tok for tok in toks if not tok.startswith(pref))
        groups[sig].append((d[pid], pdd))

    for vals in groups.values():
        if len(vals) < 2:
            continue
        by_val=defaultdict(list)
        for v,pdd in vals:
            by_val[v].append(pdd)
        uniq=sorted((v, sum(lst)/len(lst)) for v,lst in by_val.items())
        if len(uniq) < 2:
            continue
        for i in range(len(uniq)-1):
            v1,p1=uniq[i]
            v2,p2=uniq[i+1]
            delta=abs(p2-p1)
            k=(pid,v1,v2)
            agg[k][0]+=delta
            agg[k][1]+=1

out=[]
for (pid,v1,v2),(s,n) in agg.items():
    mean=s/n
    out.append((mean,pid,v1,v2,n,s))
out.sort(key=lambda x:(x[0],-x[4],x[1],x[2],x[3]))

csv_path='/home/ubuntu/.openclaw/workspace/param_change_pnldd_rank.csv'
with open(csv_path,'w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['rank','param_id','param_name','from_val','to_val','contexts_n','mean_abs_delta_pnldd','sum_abs_delta_pnldd'])
    for i,(mean,pid,v1,v2,n,s) in enumerate(out, start=1):
        w.writerow([i,pid,param_name.get(pid,''),v1,v2,n,f"{mean:.8f}",f"{s:.8f}"])

txt_path='/home/ubuntu/.openclaw/workspace/param_change_pnldd_top30.txt'
with open(txt_path,'w') as f:
    for i,(mean,pid,v1,v2,n,s) in enumerate(out[:30], start=1):
        f.write(f"{i:02d}. pid={pid} ({param_name.get(pid,'?')}): {v1}->{v2} | n={n} | mean_abs_delta={mean:.8f}\n")

print(f"rows={len(out)}")
print(csv_path)
print(txt_path)
