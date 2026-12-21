import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.family"] = "Malgun Gothic"
src = Path(__file__).with_name("out") / "seoul_cross.json"
out = sys.argv[1]
R = json.loads(src.read_text(encoding="utf-8"))["add_shop"]
groups = [f"동네 지표 모델\n'{r['fixed_grade']}'" for r in R]
base = [r["fixed_rate"] * 100 for r in R]
vals = [[c["rate"] * 100 for c in r["cells"]] for r in R]
ratios = [r["ratio"] for r in R]
cols = ["#84b9f3", "#257de0", "#0f4a96"]
names = ["전체 모델(동네+면적·층·가맹) 낮음", "전체 모델 보통", "전체 모델 높음"]
TXT, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
fig, ax = plt.subplots(figsize=(9, 5.3), dpi=160)
w, gap = 0.24, 0.02
for gi in range(3):
    for k in range(3):
        x = gi + (k - 1) * (w + gap)
        h = vals[gi][k]
        ax.add_patch(FancyBboxPatch((x - w/2, 0), w, h, boxstyle="round,pad=0,rounding_size=0.03",
                                    mutation_aspect=40, fc=cols[k], ec="none", label=names[k] if gi == 0 else None))
        ax.text(x, h + 0.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=9, color=TXT,
                zorder=5, bbox=dict(fc="white", ec="none", pad=1))
    ax.plot([gi - 0.42, gi + 0.42], [base[gi]] * 2, ls=(0, (4, 3)), lw=1.5, color=MUTED, zorder=1,
            label="동네 지표 모델 등급만 볼 때" if gi == 0 else None)
lo, hi = min(ratios), max(ratios)
ax.set_xlim(-0.6, 2.6); ax.set_ylim(0, 47)
ax.set_xticks(range(3)); ax.set_xticklabels(groups, fontsize=10, color=TXT)
ax.set_ylabel("실제 2년 내 폐업률 (%)", color=TXT)
ax.yaxis.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#bdbdbd"); ax.tick_params(colors=MUTED, length=0)
ax.set_title(f"같은 동네 지표 등급 안에서도 면적·층·가맹을 더하면 폐업률이 {lo:.1f}~{hi:.1f}배 갈림",
             loc="left", fontsize=12, color=TXT, pad=30)
ax.text(0, 1.035, "2024년 개업 9,990곳. 동네 지표 모델 = 업종·자치구 + 행정동 상권 CSV 지표(서울시 화면의 3년 생존율 제외, 서울시 서비스의 등급 아님)",
        transform=ax.transAxes, fontsize=8, color=MUTED)
ax.legend(loc="upper left", frameon=False, fontsize=8.5, ncol=2)
fig.tight_layout(); fig.savefig(out, facecolor="white")
