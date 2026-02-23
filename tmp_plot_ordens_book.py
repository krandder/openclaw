import csv
import matplotlib.pyplot as plt
from pathlib import Path

csv_path = Path('/home/ubuntu/.openclaw/media/inbound/file_56---d05ec1b0-766b-43cc-88b3-4621802036d8.csv')
out_path = Path('/home/ubuntu/.openclaw/workspace/univ131_ordens_book_diff_gt2pct_scatter.png')

x=[]
y=[]
rows=[]
with csv_path.open(newline='', encoding='utf-8') as f:
    r=csv.DictReader(f)
    for row in r:
        try:
            dx=float(row['delta_pnl_pct'])*100
            dy=float(row['delta_ddpnl_pct'])*100
        except Exception:
            continue
        x.append(dx); y.append(dy); rows.append(row)

fig, ax = plt.subplots(figsize=(8,6), dpi=160)
ax.scatter(x,y,s=18,alpha=0.65,edgecolors='none')
ax.axvline(0,color='gray',lw=1)
ax.axhline(0,color='gray',lw=1)
ax.axvline(2,color='orange',lw=1,ls='--')
ax.axvline(-2,color='orange',lw=1,ls='--')
ax.axhline(2,color='orange',lw=1,ls='--')
ax.axhline(-2,color='orange',lw=1,ls='--')
ax.set_title('Universo 131 | ΔPNL vs Δ(DD/PNL)\n(ordens_pelo_book: 0 → 1, filtro > 2%)')
ax.set_xlabel('ΔPNL (%)')
ax.set_ylabel('Δ(DD/PNL) (%)')
ax.grid(alpha=0.2)

# annotate top 5 by max abs delta
ranked = sorted(zip(x,y,rows), key=lambda t:max(abs(t[0]),abs(t[1])), reverse=True)[:5]
for dx,dy,row in ranked:
    label = f"{row.get('numero_0','?')}→{row.get('numero_1','?')}"
    ax.annotate(label, (dx,dy), textcoords='offset points', xytext=(4,4), fontsize=7)

fig.tight_layout()
fig.savefig(out_path)
print(out_path)
print(f'points={len(x)}')
print(f'min/max ΔPNL%: {min(x):.2f}/{max(x):.2f}')
print(f'min/max Δ(DD/PNL)%: {min(y):.2f}/{max(y):.2f}')
