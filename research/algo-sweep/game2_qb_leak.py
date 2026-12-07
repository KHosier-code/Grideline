import numpy as np, pandas as pd
from game2_harness import *
df = load()
P = pd.read_parquet("preds_run1.parquet")
m = df.margin.values; o = df.open.values; c = df.spread_line.values
def season_tab(p, label):
    d = p - o
    pk = np.where(np.abs(d) >= 4, np.sign(d), 0)
    r = res(pk, m - o); rc = res(pk, m - c)
    out = {s: rec(r, df.season.values == s) for s in TEST}
    print(label, " | ".join(f"{s}:{v['w']}-{v['l']}" for s, v in out.items()), "| all", rec(r), "close", rec(rc))
season_tab(P["live (actual QB) a10"].values, "actual QB ")
season_tab(P["live (Monday QB) a10"].values, "Monday QB ")
# split by whether either team's starter differed from its previous start
chg = df.qb_change_any.values == 1
for name in ("live (actual QB) a10", "live (Monday QB) a10"):
    d = P[name].values - o; pk = np.where(np.abs(d) >= 4, np.sign(d), 0); r = res(pk, m - o)
    print(name, "QB changed games", rec(r, chg), "no change", rec(r, ~chg), "share of 4+ picks in changed games", round(float((pk != 0)[chg].sum() / (pk != 0).sum()), 3))
print("games with a starter change vs previous start:", int(chg.sum()), "of", len(df))
