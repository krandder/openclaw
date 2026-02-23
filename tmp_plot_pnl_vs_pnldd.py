import csv
import matplotlib.pyplot as plt
from pathlib import Path

csv_path = Path('/home/ubuntu/.openclaw/media/inbound/file_56---d05ec1b0-766b-43cc-88b3-4621802036d8.csv')
out_path = Path('/home/ubuntu/.openclaw/workspace/univ131_pnl_vs_ddpnl_book01.png')

x0,y0,x1,y1 = [],[],[],[]
with csv_path.open(newline='', encoding='utf-8') as f:
    r = csv.DictReader(f)
    for row in r:
        try:
            pnl0 = float(row['pnl_0']); ddpnl0 = float(row['ddpnl_0'])
            pnl1 = float(row['pnl_1']); ddpnl1 = float(row['ddpnl_1'])
        except Exception:
            continue
        x0.append(pnl0); y0.append(ddpnl0)
        x1.append(pnl1); y1.append(ddpnl1)

fig, ax = plt.subplots(figsize=(8,6), dpi=160)
ax.scatter(x0, y0, s=16, alpha=0.55, label='ordens_pelo_book = 0')
ax.scatter(x1, y1, s=16, alpha=0.55, label='ordens_pelo_book = 1')
ax.set_title('Universo 131 | PNL x (DD/PNL)\n(pares com diferença >2%)')
ax.set_xlabel('PNL')
ax.set_ylabel('DD/PNL')
ax.grid(alpha=0.2)
ax.legend()
fig.tight_layout()
fig.savefig(out_path)
print(out_path)
print(f'n={len(x0)} pares')
