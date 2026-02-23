import csv
import matplotlib.pyplot as plt
from pathlib import Path

csv_path = Path('/home/ubuntu/.openclaw/media/inbound/file_56---d05ec1b0-766b-43cc-88b3-4621802036d8.csv')
out_path = Path('/home/ubuntu/.openclaw/workspace/univ131_y_pnl_x_pnl_over_dd_book01.png')

x0,y0,x1,y1 = [],[],[],[]
with csv_path.open(newline='', encoding='utf-8') as f:
    r = csv.DictReader(f)
    for row in r:
        try:
            pnl0 = float(row['pnl_0']); dd0 = float(row['dd_0'])
            pnl1 = float(row['pnl_1']); dd1 = float(row['dd_1'])
            if dd0 == 0 or dd1 == 0:
                continue
            pnldd0 = pnl0 / dd0
            pnldd1 = pnl1 / dd1
        except Exception:
            continue
        x0.append(pnldd0); y0.append(pnl0)
        x1.append(pnldd1); y1.append(pnl1)

fig, ax = plt.subplots(figsize=(8,6), dpi=160)
ax.scatter(x0, y0, s=16, alpha=0.55, label='ordens_pelo_book = 0')
ax.scatter(x1, y1, s=16, alpha=0.55, label='ordens_pelo_book = 1')
ax.set_title('Universo 131 | eixo X = PNL/DD, eixo Y = PNL\n(pares com diferença >2%)')
ax.set_xlabel('PNL/DD')
ax.set_ylabel('PNL')
ax.grid(alpha=0.2)
ax.legend()
fig.tight_layout()
fig.savefig(out_path)
print(out_path)
print(f'n={len(x0)} pares')
