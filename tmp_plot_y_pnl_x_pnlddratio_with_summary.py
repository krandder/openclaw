import csv
import statistics as st
import matplotlib.pyplot as plt
from pathlib import Path

csv_path = Path('/home/ubuntu/.openclaw/media/inbound/file_56---d05ec1b0-766b-43cc-88b3-4621802036d8.csv')
out_path = Path('/home/ubuntu/.openclaw/workspace/univ131_y_pnl_x_pnl_over_dd_book01_midpoint.png')

x0,y0,x1,y1 = [],[],[],[]
up_pcts = []      # pnl1 > pnl0  => (pnl1-pnl0)/|pnl0|
down_pcts = []    # pnl0 > pnl1  => (pnl0-pnl1)/|pnl1|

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

        if pnl1 > pnl0 and abs(pnl0) > 0:
            up_pcts.append((pnl1 - pnl0) / abs(pnl0) * 100.0)
        elif pnl0 > pnl1 and abs(pnl1) > 0:
            down_pcts.append((pnl0 - pnl1) / abs(pnl1) * 100.0)

fig, ax = plt.subplots(figsize=(8,6), dpi=170)
ax.scatter(x0, y0, s=16, alpha=0.50, label='ordens_pelo_book = 0')
ax.scatter(x1, y1, s=16, alpha=0.50, label='ordens_pelo_book = 1')

# midpoint marker (mean x,y) for each series
mx0,my0 = st.mean(x0), st.mean(y0)
mx1,my1 = st.mean(x1), st.mean(y1)
ax.scatter([mx0],[my0], marker='x', s=150, linewidths=2.2, color='tab:blue')
ax.scatter([mx1],[my1], marker='x', s=150, linewidths=2.2, color='tab:orange')

ax.set_title('Universo 131 | eixo X = PNL/DD, eixo Y = PNL\n(pares com diferença >2%)')
ax.set_xlabel('PNL/DD')
ax.set_ylabel('PNL')
ax.grid(alpha=0.2)
ax.legend()
fig.tight_layout()
fig.savefig(out_path)

print(out_path)
print(f'n_pares={len(x0)}')
print(f'midpoint_book0=({mx0:.6f},{my0:.2f})')
print(f'midpoint_book1=({mx1:.6f},{my1:.2f})')

if up_pcts:
    print(f'up_count={len(up_pcts)}')
    print(f'up_mean_pct={st.mean(up_pcts):.6f}')
    print(f'up_max_pct={max(up_pcts):.6f}')
else:
    print('up_count=0')

if down_pcts:
    print(f'down_count={len(down_pcts)}')
    print(f'down_mean_pct={st.mean(down_pcts):.6f}')
    print(f'down_max_pct={max(down_pcts):.6f}')
else:
    print('down_count=0')
