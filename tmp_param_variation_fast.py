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

# Parse and normalize parameter vectors
all_pids=set()
parsed=[]
for numero,pstr,pdd in rows:
    d={}
    for tok in pstr.split('|'):
        if '=' not in tok:
            continue
        a,b=tok.split('=',1)
        try:
            pid=int(a); val=int(b)
        except Exception:
            continue
        d[pid]=val
        all_pids.add(pid)
    parsed.append((numero,pdd,d))

pids=sorted(all_pids)
pid_to_idx={pid:i for i,pid in enumerate(pids)}

# collect value domains per parameter
vals_by_pid=defaultdict(set)
for _,_,d in parsed:
    for pid,val in d.items():
        vals_by_pid[pid].add(val)
adj_by_pid={}
for pid in pids:
    arr=sorted(vals_by_pid[pid])
    m={}
    for i,v in enumerate(arr):
        lo=arr[i-1] if i>0 else None
        up=arr[i+1] if i+1<len(arr) else None
        m[v]=(lo,up)
    adj_by_pid[pid]=m

# map full vector -> average pnl_dd (in case duplicates)
vec_vals=defaultdict(list)
for _,pdd,d in parsed:
    vec=tuple(d.get(pid,None) for pid in pids)
    if None in vec:
        continue
    vec_vals[vec].append(pdd)

vec_pdd={vec:(sum(vs)/len(vs)) for vec,vs in vec_vals.items()}

agg=defaultdict(lambda:[0.0,0])  # sum abs delta, n contexts

# Evaluate one-parameter adjacent changes only
for vec,pdd in vec_pdd.items():
    vec_list=list(vec)
    for j,pid in enumerate(pids):
        base_v=vec[j]
        lo,up=adj_by_pid[pid].get(base_v,(None,None))
        for nv in (lo,up):
            if nv is None:
                continue
            vec_list[j]=nv
            nvec=tuple(vec_list)
            npdd=vec_pdd.get(nvec)
            if npdd is not None:
                v1,v2=(base_v,nv) if base_v<nv else (nv,base_v)
                key=(pid,v1,v2)
                delta=abs(npdd-pdd)
                agg[key][0]+=delta
                agg[key][1]+=1
        vec_list[j]=base_v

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
