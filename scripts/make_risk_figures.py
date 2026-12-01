
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter
from sklearn.metrics import precision_recall_curve, f1_score

ROOT = Path(r"D:\A_NGIT")
OUT = ROOT / "docs" / "risk_model_assets_py"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "Segoe UI", "Arial"],
    "axes.unicode_minus": False,
    "figure.dpi": 160,
    "savefig.dpi": 240,
    "axes.titleweight": "bold",
    "axes.titlesize": 18,
    "axes.labelcolor": "#334155",
    "xtick.color": "#475569",
    "ytick.color": "#475569",
})
sns.set_theme(style="whitegrid", context="talk", font="Microsoft YaHei")
PALETTE = ["#0f766e", "#0ea5e9", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6"]

# ---------- load real transaction data ----------
from backend.ml.features import load_tables, engineer_frame

raw = load_tables(str(ROOT / "backend" / "data" / "indian_fraud"))
sample = raw.sample(n=min(16000, len(raw)), random_state=42).copy()
y = sample["Fraud_Flag"].astype(int).to_numpy()
features = engineer_frame(sample)
pipe = joblib.load(ROOT / "backend" / "models" / "transaction_pipeline.joblib")
proba = pipe.predict_proba(features)[:, 1]
score = proba * 100

# ---------- 1 correlation heatmap ----------
num_cols = [
    "Amount", "LogAmount", "AmountToLimit", "CustomerAge", "AnnualIncome",
    "MerchantRating", "TransactionHour", "IsNight", "IsInternational",
    "StateMismatch", "CityMismatch", "CustomerTenureYears",
    "MerchantRiskNum",
]
cn = {
    "Amount": "交易金额", "LogAmount": "金额对数", "AmountToLimit": "额度占比",
    "CustomerAge": "客户年龄", "AnnualIncome": "年收入", "MerchantRating": "商户评分",
    "TransactionHour": "交易小时", "IsNight": "夜间交易", "IsInternational": "跨境交易",
    "StateMismatch": "省不一致", "CityMismatch": "市不一致",
    "CustomerTenureYears": "客户年限", "MerchantRiskNum": "商户风险",
}
corr_df = features[num_cols].copy()
corr_df["欺诈标签"] = y
corr_df = corr_df.rename(columns=cn)
corr = corr_df.corr(numeric_only=True)
plt.figure(figsize=(13.5, 11))
mask = np.triu(np.ones_like(corr, dtype=bool), k=1)
sns.heatmap(
    corr, mask=mask, annot=True, fmt=".2f", cmap="vlag", center=0,
    square=True, linewidths=0.6, linecolor="white",
    cbar_kws={"shrink": 0.72, "label": "Pearson 相关系数"},
    annot_kws={"size": 9},
)
plt.title("交易风控特征相关性矩阵", pad=18)
plt.xlabel("")
plt.ylabel("")
plt.xticks(rotation=38, ha="right")
plt.yticks(rotation=0)
plt.tight_layout()
plt.savefig(OUT / "fig1_feature_correlation.png", bbox_inches="tight", facecolor="white")
plt.close()

# ---------- 2 risk distribution ----------
fig, ax = plt.subplots(figsize=(12.5, 6.2))
sns.histplot(score[y == 0], bins=55, stat="density", color="#0ea5e9", alpha=0.35, label="正常交易", ax=ax, element="step", fill=True)
sns.kdeplot(score[y == 0], color="#0ea5e9", linewidth=2.2, ax=ax)
sns.histplot(score[y == 1], bins=55, stat="density", color="#ef4444", alpha=0.42, label="欺诈交易", ax=ax, element="step", fill=True)
sns.kdeplot(score[y == 1], color="#ef4444", linewidth=2.2, ax=ax)
ax.axvline(88.78, color="#f59e0b", linestyle="--", linewidth=2)
ax.text(88.78 + 1.2, ax.get_ylim()[1] * 0.86, "模型阈值 88.78", color="#b45309", fontsize=12, fontweight="bold")
ax.set_xlabel("交易欺诈概率（0–100）")
ax.set_ylabel("密度")
ax.set_title("交易风控模型输出分布：欺诈与正常交易", pad=14)
ax.legend(frameon=False, loc="upper left")
ax.set_xlim(0, 100)
sns.despine(ax=ax, left=True)
plt.tight_layout()
plt.savefig(OUT / "fig2_risk_distribution.png", bbox_inches="tight", facecolor="white")
plt.close()

# ---------- 3 threshold tradeoff ----------
prec, rec, thr = precision_recall_curve(y, proba)
f1s = 2 * prec * rec / np.clip(prec + rec, 1e-9, None)
idx = int(np.argmax(f1s[:-1]))
fig, ax = plt.subplots(figsize=(12.5, 6.2))
ax.plot(thr, prec[:-1], color="#0f766e", linewidth=2.4, label="Precision")
ax.plot(thr, rec[:-1], color="#0ea5e9", linewidth=2.4, label="Recall")
ax.plot(thr, f1s[:-1], color="#f59e0b", linewidth=2.8, label="F1")
best_t = float(thr[idx])
ax.axvline(best_t, color="#ef4444", linestyle="--", linewidth=1.8)
ax.scatter([best_t], [f1s[idx]], color="#ef4444", s=90, zorder=5)
ax.annotate(f"best F1={f1s[idx]:.3f}\nthreshold={best_t:.3f}",
            xy=(best_t, f1s[idx]), xytext=(best_t + 0.08, max(0.25, f1s[idx] - 0.22)),
            arrowprops=dict(arrowstyle="->", color="#ef4444", lw=1.4),
            color="#991b1b", fontsize=12, fontweight="bold")
ax.set_xlim(0, 1)
ax.set_ylim(0, 1.05)
ax.set_xlabel("判定阈值")
ax.set_ylabel("指标值")
ax.set_title("阈值调参：Precision / Recall / F1 权衡", pad=14)
ax.legend(frameon=False, loc="lower left")
sns.despine(ax=ax)
plt.tight_layout()
plt.savefig(OUT / "fig3_threshold_tradeoff.png", bbox_inches="tight", facecolor="white")
plt.close()

# ---------- 4 feature importance ----------
model = pipe.named_steps["model"]
names = list(pipe.named_steps["prep"].get_feature_names_out())
imp = pd.Series(model.feature_importances_, index=names).sort_values(ascending=False).head(15)
short = {
    "num__Amount": "交易金额", "num__AnnualIncome": "年收入",
    "num__CustomerTenureYears": "客户年限", "num__AmountToLimit": "额度占比",
    "num__MerchantRiskNum": "商户风险", "num__LogAmount": "金额对数",
    "num__TransactionHour": "交易小时", "num__IsNight": "夜间交易",
    "num__IsInternational": "跨境交易", "num__CustomerAge": "客户年龄",
    "num__MerchantRating": "商户评分", "num__StateMismatch": "省不一致",
    "num__CityMismatch": "市不一致", "num__CardExpired": "卡过期",
    "num__AmountOverLimit": "超额交易",
    "CreditLimit": "信用额度", "TransactionMonth": "交易月份",
    "TransactionDayOfWeek": "交易日", "TransactionStatus_Successful": "交易成功",
    "TransactionStatus_Failed": "交易失败", "MerchantCategory_Airline": "航空商户",
}
imp.index = [short.get(x, x.replace("num__", "").replace("cat__", "")) for x in imp.index]
fig, ax = plt.subplots(figsize=(12.5, 7.2))
colors = sns.color_palette("crest", len(imp))[::-1]
bars = ax.barh(imp.index[::-1], imp.values[::-1], color=colors, height=0.66)
ax.set_title("交易风控模型特征重要性 Top 15", pad=14)
ax.set_xlabel("LightGBM importance")
ax.set_ylabel("")
for b in bars:
    ax.text(b.get_width() * 1.005, b.get_y() + b.get_height() / 2, f"{b.get_width():,.0f}",
            va="center", fontsize=10, color="#475569")
ax.set_xlim(0, max(imp.values) * 1.14)
sns.despine(ax=ax, left=True)
plt.tight_layout()
plt.savefig(OUT / "fig4_feature_importance.png", bbox_inches="tight", facecolor="white")
plt.close()

# ---------- 5 radar ----------
labels = ["话术操控\n16 / 20", "资金诱导\n28 / 30", "信息窃取\n23 / 25", "渠道异常\n10 / 15", "身份伪装\n6 / 10"]
caps = np.array([20, 30, 25, 15, 10])
vals = np.array([16, 28, 23, 10, 6])
norm = vals / caps
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
norm = np.concatenate([norm, [norm[0]]])
angles += angles[:1]
fig = plt.figure(figsize=(8.8, 8.2))
ax = plt.subplot(111, polar=True)
ax.set_theta_offset(np.pi / 2)
ax.set_theta_direction(-1)
for r in [0.25, 0.5, 0.75, 1.0]:
    ax.plot(angles, [r] * len(angles), color="#e2e8f0", linewidth=1)
ax.plot(angles, norm, color="#0f766e", linewidth=3)
ax.fill(angles, norm, color="#14b8a6", alpha=0.22)
ax.scatter(angles[:-1], norm[:-1], color="#0f766e", s=70, zorder=5)

ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels, fontsize=12)
ax.set_ylim(0, 1.0)
ax.set_yticks([0.25, 0.5, 0.75, 1.0])
ax.set_yticklabels(["25", "50", "75", "100"], color="#94a3b8", fontsize=9)
ax.set_title("五维风险画像（示例：账户备案/验证码场景）", pad=28, fontsize=18)
ax.grid(color="#e2e8f0")
plt.tight_layout()
plt.savefig(OUT / "fig5_dimension_radar.png", bbox_inches="tight", facecolor="white")
plt.close()

# ---------- 6 chain floors ----------
chains = json.loads((ROOT / "backend" / "data" / "detection_chains.json").read_text(encoding="utf-8"))
rows = sorted([(c["name"], int(c["score_floor"])) for c in chains], key=lambda x: x[1])
fig, ax = plt.subplots(figsize=(13, 8))
names = [r[0] for r in rows]
values = [r[1] for r in rows]
colors = ["#ef4444" if v >= 90 else "#f59e0b" if v >= 85 else "#0ea5e9" for v in values]
bars = ax.barh(names, values, color=colors, height=0.62, alpha=0.92)
for b, v in zip(bars, values):
    ax.text(v + 0.8, b.get_y() + b.get_height() / 2, f"{v}", va="center", fontsize=12, fontweight="bold", color="#334155")
ax.set_xlim(70, 100)
ax.set_xlabel("组合链风险下限")
ax.set_title("14 条组合检测链的风险下限", pad=16)
ax.axvline(85, color="#94a3b8", linestyle=":", linewidth=1.4)
ax.axvline(90, color="#ef4444", linestyle=":", linewidth=1.4)
sns.despine(ax=ax, left=True)
plt.tight_layout()
plt.savefig(OUT / "fig6_chain_floors.png", bbox_inches="tight", facecolor="white")
plt.close()

print("done", len(list(OUT.glob("*.png"))), "figures")
print("sample", len(sample), "fraud", int(y.sum()), "bestF1", round(float(f1s[idx]), 3), "bestT", round(best_t, 3))