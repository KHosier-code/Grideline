import json, numpy as np, pandas as pd
from game2_harness import *
df = load()
SIT = ["rest_diff", "hfa", "div_game"]
QB_A = ["qb_edge", "qb_cpoe_edge", "qb_new_edge"]
QB_M = ["qb_edge_prev", "qb_cpoe_edge_prev", "qb_new_edge_prev"]
BASE_T = ["epa_edge", "pass_edge", "rush_edge", "success_edge"]
GT_T = ["gt_epa_edge", "gt_pass_epa_edge", "gt_rush_epa_edge", "gt_success_edge"]
KF_T = ["kf_epa_edge", "kf_pass_epa_edge", "kf_rush_epa_edge", "kf_success_edge"]
specs = {
 "live (actual QB)": BASE_T + QB_A + SIT,
 "live (Monday QB)": BASE_T + QB_M + SIT,
 "live Monday + prev_share": BASE_T + QB_M + SIT + ["prev_share_edge"],
 "garbage-time filtered (Monday QB)": GT_T + QB_M + SIT,
 "early-down EPA + base (Monday QB)": BASE_T + ["ed_epa_edge"] + QB_M + SIT,
 "decayed points + base (Monday QB)": BASE_T + ["pts_edge"] + QB_M + SIT,
 "KF EPA set (Monday QB)": KF_T + QB_M + SIT,
 "KF EPA set + KF pts (Monday QB)": KF_T + ["kf_pts_edge"] + QB_M + SIT,
 "KF wepa + pass/rush (Monday QB)": ["kf_wepa_edge", "kf_pass_epa_edge", "kf_rush_epa_edge", "kf_success_edge"] + QB_M + SIT,
 "KF + base (Monday QB)": KF_T + BASE_T + QB_M + SIT,
 "KF + base + pts (Monday QB)": KF_T + BASE_T + ["kf_pts_edge", "pts_edge"] + QB_M + SIT,
 "KF pts only + QB (Monday QB)": ["kf_pts_edge"] + QB_M + SIT,
 "KF EPA set (actual QB)": KF_T + QB_A + SIT,
 "KF + base (actual QB)": KF_T + BASE_T + QB_A + SIT,
}
rows = []
preds = {}
for name, feats in specs.items():
    for alpha in (10, 100):
        p = walk(df, ridge(feats, alpha))
        preds[f"{name} a{alpha}"] = p
        e = evaluate(df, p, f"{name} a{alpha}")
        rows.append(e)
        d, h = e["dev"], e["hold"]
        print(f"{name+' a'+str(alpha):48s} MAE {d['mae']:.3f}/{h['mae']:.3f} (close {d['mae_close']:.3f}/{h['mae_close']:.3f} open {d['mae_open']:.3f}/{h['mae_open']:.3f}) "
              f"ATSc {d['ats_close']['pct']:.3f}/{h['ats_close']['pct']:.3f} ATSo {d['ats_open']['pct']:.3f}/{h['ats_open']['pct']:.3f} "
              f"o4 {d['open4']['w']}-{d['open4']['l']} {d['open4']['pct']:.3f} / {h['open4']['w']}-{h['open4']['l']} {h['open4']['pct']} "
              f"clvr {d['clv_corr']:.3f}/{h['clv_corr']:.3f} LL {d['logloss']:.4f}/{h['logloss']:.4f}")
pd.DataFrame(preds).assign(game_id=df.game_id.values).to_parquet("preds_run1.parquet")
json.dump(rows, open("run1.json", "w"), indent=1)
