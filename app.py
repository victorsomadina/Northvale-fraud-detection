import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ART = Path(__file__).parent / "artifacts"
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
GREY = "#9c9c9c"
TYPE_COLORS = {"Card-not-present": BLUE, "Account takeover": ORANGE, "Lost or stolen card": AQUA,
               "Counterfeit card": YELLOW, "Other / Not Specified": GREY}

st.set_page_config(page_title="Northvale fraud detection", page_icon=":credit_card:", layout="wide")

@st.cache_data
def load():
    needed = ["transactions_features.parquet", "scored_transactions.parquet", "model_comparison.csv",
              "feature_importance.csv", "fairness.csv", "metrics.json", "data_quality_log.csv", "features.json"]
    missing = [f for f in needed if not (ART / f).exists()]
    if missing:
        return None, missing
    cols = ["transaction_id", "ts", "month", "amount_gbp", "is_fraud", "fraud_type", "label_mature", "rule_alert",
            "channel", "merchant_category", "hour", "card_age_days", "is_foreign", "is_new_device", "device_card_count"]
    data = {
        "tx": pd.read_parquet(ART / "transactions_features.parquet", columns=cols),
        "scored": pd.read_parquet(ART / "scored_transactions.parquet"),
        "comparison": pd.read_csv(ART / "model_comparison.csv"),
        "importance": pd.read_csv(ART / "feature_importance.csv"),
        "fairness": pd.read_csv(ART / "fairness.csv"),
        "dq": pd.read_csv(ART / "data_quality_log.csv"),
        "metrics": json.loads((ART / "metrics.json").read_text()),
        "cfg": json.loads((ART / "features.json").read_text()),
    }
    data["tx"]["fraud_type"] = data["tx"].fraud_type.fillna("Other / Not Specified").where(data["tx"].is_fraud == 1)
    return data, []


@st.cache_resource
def load_model():
    import joblib
import utils.transport
import utils.session
    return joblib.load(ART / "fraud_model.joblib")


@st.cache_data
def load_features():
    return pd.read_parquet(ART / "transactions_features.parquet")


def style(fig, height=360, pct_axis=None):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, title=None),
                      font=dict(size=13), hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#ececec", zeroline=False)
    if pct_axis == "y":
        fig.update_yaxes(tickformat=".1%")
    if pct_axis == "x":
        fig.update_xaxes(tickformat=".1%")
    return fig


def daily_top_k(frame, k):
    rank = frame.groupby(frame.ts.dt.date).risk_score.rank(method="first", ascending=False)
    return (rank <= k).astype(int)


def summary(frame, flag):
    y = frame.is_fraud
    tp = ((flag == 1) & (y == 1)).sum()
    return {"alerts_per_day": flag.sum() / frame.ts.dt.date.nunique(),
            "recall": tp / max(y.sum(), 1),
            "precision": tp / max(flag.sum(), 1),
            "value": frame.loc[(flag == 1) & (y == 1), "amount_gbp"].sum()}


data, missing = load()
if data is None:
    st.error("Model outputs not found: " + ", ".join(missing))
    st.info("Run `preprocessing.ipynb` and then `explore.ipynb` to create the `artifacts/` folder, then reload this page.")
    st.stop()

tx, scored, metrics = data["tx"], data["scored"], data["metrics"]
mature = tx[tx.label_mature == 1]
CAPACITY = metrics["daily_capacity"]

st.sidebar.title("Northvale Card Services")
st.sidebar.caption("Card fraud detection: proof of concept")
page = st.sidebar.radio("Page", ["Overview", "Fraud patterns", "Rules vs model", "Daily review queue", "Run prediction", "Data quality"])
st.sidebar.divider()
st.sidebar.caption(
    f"Sample of 7,500 cardholders, 1 Jan–30 Sep 2026. Labels are as known on 5 Oct 2026. "
    f"Fraud after {data['cfg']['label_cutoff']} is not fully reported yet, so it is excluded from rates and evaluation. "
    f"Model: {metrics['best_model']}. All data is synthetic.")

if page == "Overview":
    st.title("Fraud is rising and the rules are catching less of it")

    q = mature.assign(quarter=mature.ts.dt.quarter)
    det = q.groupby("quarter").apply(lambda d: (d.is_fraud & d.rule_alert).sum() / d.is_fraud.sum())
    prec = (mature.is_fraud & mature.rule_alert).sum() / mature.rule_alert.sum()
    fraud = mature[mature.is_fraud == 1]

    c = st.columns(5)
    c[0].metric("Transactions", f"{len(tx):,}")
    c[1].metric("Labelled fraud", f"{tx.is_fraud.sum():,}", f"{mature.is_fraud.mean():.2%} of transactions", delta_color="off")
    c[2].metric("Fraud value", f"£{tx.loc[tx.is_fraud == 1, 'amount_gbp'].sum():,.0f}")
    c[3].metric("Rules: fraud caught Q3", f"{det.loc[3]:.0%}", f"{(det.loc[3] - det.loc[1]) * 100:+.0f} pts vs Q1", delta_color="normal")
    c[4].metric("Rules: alerts that are fraud", f"{prec:.0%}", "about 1 in 10", delta_color="off")

    left, right = st.columns(2)
    by_type = fraud.groupby(["month", "fraud_type"]).size().reset_index(name="fraud_txns")
    fig = px.bar(by_type, x="month", y="fraud_txns", color="fraud_type", color_discrete_map=TYPE_COLORS,
                 category_orders={"fraud_type": list(TYPE_COLORS)}, title="Fraud transactions per month, by type",
                 labels={"fraud_txns": "Fraud transactions", "month": "", "fraud_type": ""})
    fig.update_traces(marker_line_color="white", marker_line_width=1.5)
    left.plotly_chart(style(fig), width="stretch")

    monthly = mature.groupby("month").apply(lambda d: pd.Series({
        "Fraud caught by rules": (d.is_fraud & d.rule_alert).sum() / d.is_fraud.sum(),
        "Alerts that are fraud": (d.is_fraud & d.rule_alert).sum() / d.rule_alert.sum()})).reset_index()
    long = monthly.melt("month", var_name="measure", value_name="rate")
    fig = px.line(long, x="month", y="rate", color="measure", markers=True, title="Current rules, by month",
                  color_discrete_sequence=[BLUE, ORANGE], labels={"rate": "", "month": "", "measure": ""})
    fig.update_traces(line_width=2, marker_size=8)
    fig.update_yaxes(range=[0, 0.8])
    right.plotly_chart(style(fig, pct_axis="y"), width="stretch")

    st.markdown(
        "- **Account takeover** (UK, new device) and **lost or stolen card** sprees are growing. Overseas counterfeit fraud is shrinking.\n"
        "- These growing patterns slip under the rules' fixed £ thresholds, so rule detection falls through the year.\n"
        f"- At the same workload ({CAPACITY} alerts a day), the model flags far more fraud. See **Rules vs model**.")

elif page == "Fraud patterns":
    st.title("Where fraud happens")
    st.caption("Fraud rate = share of transactions in each group that are fraud (label-mature period, 1 Jan–13 Sep).")

    dims = {
        "Channel": mature.channel,
        "Merchant category": mature.merchant_category,
        "Hour of day": mature.hour,
        "Card age": pd.cut(mature.card_age_days, [-1, 45, 180, 365, 1e5], labels=["< 45 days", "45–180 days", "180–365 days", "> 1 year"]),
        "Merchant location": mature.is_foreign.map({0: "UK", 1: "Overseas"}),
        "Online device": pd.Series(pd.NA, index=mature.index).mask(mature.channel == "Online",
            mature.is_new_device.map({1: "New device (< 24h)", 0: "Known device"})),
        "Device shared across cards (online)": pd.Series(pd.NA, index=mature.index).mask(mature.channel == "Online",
            (mature.device_card_count > 1).map({True: "Used on 2+ cards", False: "One card"})),
    }
    dim = st.selectbox("Break fraud down by", list(dims))
    g = mature.assign(group=dims[dim]).dropna(subset=["group"]).groupby("group", observed=True).agg(
        transactions=("is_fraud", "size"), fraud_txns=("is_fraud", "sum")).reset_index()
    g["fraud_rate"] = g.fraud_txns / g.transactions
    g["share_of_fraud"] = g.fraud_txns / g.fraud_txns.sum()

    if dim == "Hour of day":
        fig = px.line(g, x="group", y="fraud_rate", markers=True, title="Fraud rate by hour of day",
                      labels={"group": "Hour", "fraud_rate": "Fraud rate"}, hover_data={"transactions": ":,", "fraud_txns": True})
        fig.update_traces(line_color=BLUE, line_width=2, marker_size=8)
        st.plotly_chart(style(fig, pct_axis="y"), width="stretch")
    else:
        g = g.sort_values("fraud_rate")
        fig = px.bar(g, x="fraud_rate", y="group", orientation="h", title=f"Fraud rate by {dim.lower()}",
                     labels={"group": "", "fraud_rate": "Fraud rate"},
                     hover_data={"transactions": ":,", "fraud_txns": True, "share_of_fraud": ":.1%"})
        fig.update_traces(marker_color=BLUE, marker_cornerradius=4, texttemplate="%{x:.2%}", textposition="outside")
        st.plotly_chart(style(fig, height=max(300, 42 * len(g) + 80), pct_axis="x"), width="stretch")
    st.dataframe(g.sort_values("fraud_rate", ascending=False).style.format(
        {"transactions": "{:,}", "fraud_rate": "{:.2%}", "share_of_fraud": "{:.1%}"}), hide_index=True, width="stretch")

    st.subheader("Is overseas fraud the problem?")
    f = mature[mature.is_fraud == 1].assign(quarter=lambda d: "Q" + d.ts.dt.quarter.astype(str),
                                            location=lambda d: d.is_foreign.map({0: "UK", 1: "Overseas"}))
    loc = f.groupby(["quarter", "location"]).size().reset_index(name="fraud_txns")
    loc["share"] = loc.fraud_txns / loc.groupby("quarter").fraud_txns.transform("sum")
    fig = px.bar(loc, x="quarter", y="share", color="location", color_discrete_map={"UK": BLUE, "Overseas": ORANGE},
                 title="Share of fraud transactions by merchant location", labels={"share": "", "quarter": "", "location": ""},
                 hover_data={"fraud_txns": True, "share": ":.0%"}, text_auto=".0%")
    fig.update_traces(marker_line_color="white", marker_line_width=1.5)
    st.plotly_chart(style(fig, pct_axis="y"), width="stretch")
    st.markdown("Overseas fraud is a **shrinking** share of the total. The growth is UK-based: account takeovers "
                "from new devices and contactless sprees on lost or stolen cards.")

elif page == "Rules vs model":
    st.title("Rules vs model: fraud caught at the same workload")
    test = scored[scored.period.str.startswith("Test")].copy()
    st.caption(f"Test period 1 Aug–13 Sep 2026 ({test.ts.dt.date.nunique()} days), never used for training. "
               f"Each day, the model sends its highest-risk transactions for review.")

    k = st.slider("Alerts reviewed per day (model)", 5, 100, CAPACITY, step=1,
                  help=f"The current rules raise about {CAPACITY} alerts a day on average.")
    rules = summary(test, test.rule_alert)
    model = summary(test, daily_top_k(test, k))

    c = st.columns(4)
    c[0].metric("Alerts per day", f"{model['alerts_per_day']:.0f}", f"{model['alerts_per_day'] - rules['alerts_per_day']:+.0f} vs rules", delta_color="inverse")
    c[1].metric("Fraud caught", f"{model['recall']:.0%}", f"{(model['recall'] - rules['recall']) * 100:+.0f} pts vs rules ({rules['recall']:.0%})")
    c[2].metric("Alerts that are fraud", f"{model['precision']:.0%}", f"{(model['precision'] - rules['precision']) * 100:+.0f} pts vs rules ({rules['precision']:.0%})")
    c[3].metric("Fraud value flagged", f"£{model['value']:,.0f}", f"£{model['value'] - rules['value']:+,.0f} vs rules")

    left, right = st.columns([3, 2])
    curve = pd.DataFrame([{"alerts_per_day": kk, **summary(test, daily_top_k(test, kk))} for kk in range(2, 61, 2)])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=curve.alerts_per_day, y=curve.recall, mode="lines", name="Model", line=dict(color=BLUE, width=2),
                             hovertemplate="%{x} alerts/day<br>%{y:.0%} of fraud caught<extra>Model</extra>"))
    fig.add_trace(go.Scatter(x=[rules["alerts_per_day"]], y=[rules["recall"]], mode="markers+text", name="Current rules",
                             marker=dict(color=ORANGE, size=12, line=dict(color="white", width=2)),
                             text=["Current rules"], textposition="bottom right",
                             hovertemplate="%{x:.0f} alerts/day<br>%{y:.0%} of fraud caught<extra>Rules</extra>"))
    fig.add_trace(go.Scatter(x=[k], y=[model["recall"]], mode="markers", name="Selected", showlegend=False,
                             marker=dict(color=BLUE, size=12, line=dict(color="white", width=2)),
                             hovertemplate="%{x} alerts/day<br>%{y:.0%} of fraud caught<extra>Selected</extra>"))
    fig.update_layout(title="Share of fraud caught vs alerts reviewed per day", xaxis_title="Alerts per day", yaxis_title="")
    fig.update_yaxes(range=[0, 1.02])
    left.plotly_chart(style(fig, height=380, pct_axis="y"), width="stretch")

    imp = data["importance"].head(10).iloc[::-1]
    fig = px.bar(imp, x="importance", y="feature", orientation="h", title="What drives the risk score",
                 labels={"importance": "Drop in PR-AUC when shuffled", "feature": ""})
    fig.update_traces(marker_color=BLUE, marker_cornerradius=4)
    right.plotly_chart(style(fig, height=380), width="stretch")

    st.subheader("Model comparison")
    comp = data["comparison"].rename(columns={"model": "Model", "split": "Period"})
    st.dataframe(comp[["Period", "Model", "PR-AUC", "alerts_per_day", "precision", "recall", "fraud_value_caught_gbp"]].style.format(
        {"PR-AUC": "{:.3f}", "alerts_per_day": "{:.0f}", "precision": "{:.1%}", "recall": "{:.1%}", "fraud_value_caught_gbp": "£{:,.0f}"},
        na_rep="–"), hide_index=True, width="stretch")

    st.subheader("Fairness check")
    st.caption("False-alert rate = share of a group's genuine payments sent for review. Age and region are not model inputs.")
    fair = data["fairness"]
    st.dataframe(fair.style.format({"recall": "{:.0%}", "false_alert_rate": "{:.2%}", "rules_false_alert_rate": "{:.2%}"}, na_rep="–"),
                 hide_index=True, width="stretch")

elif page == "Daily review queue":
    st.title("Daily review queue")
    st.caption("The highest-risk transactions of the day, for an analyst to check first.")

    dates = sorted(scored.ts.dt.date.unique())
    c = st.columns([1, 1, 2])
    day = c[0].date_input("Day", value=dates[-1], min_value=dates[0], max_value=dates[-1])
    n = c[1].number_input("Queue size", 5, 100, CAPACITY)
    show_outcome = c[2].toggle("Show known outcome (demo only)", value=False,
                               help="Analysts would not know this when they review the queue. Labels for 14–30 Sep are incomplete.")

    today = scored[scored.ts.dt.date == day].sort_values("risk_score", ascending=False)
    if today.empty:
        st.warning("No transactions on this day.")
        st.stop()
    period = today.period.iloc[0]
    st.info(f"{day:%A %d %B %Y}: {len(today):,} transactions. {period}.")

    queue = today.head(int(n)).reset_index(drop=True)
    queue.index = queue.index + 1
    view = pd.DataFrame({
        "Risk": queue.risk_score,
        "Time": queue.ts.dt.strftime("%H:%M"),
        "Card": queue.card_id,
        "Amount (£)": queue.amount_gbp,
        "Channel": queue.channel,
        "Merchant": queue.merchant_name,
        "Category": queue.merchant_category,
        "Country": queue.transaction_country,
        "Rules fired": queue.rules_fired.fillna("–"),
    })
    if show_outcome:
        view["Known outcome"] = queue.is_fraud.map({1: "Fraud", 0: "Genuine / not yet reported"})
    st.dataframe(view, width="stretch", height=min(38 * len(view) + 40, 720),
                 column_config={"Risk": st.column_config.ProgressColumn("Risk", min_value=0.0, max_value=1.0, format="%.2f"),
                                "Amount (£)": st.column_config.NumberColumn(format="%.2f")})

    if show_outcome:
        caught = queue.is_fraud.sum()
        st.caption(f"Known fraud in today's queue: {caught} of {int(today.is_fraud.sum())} known fraud transactions that day. "
                   f"Current rules flagged {int(today.rule_alert.sum())} transactions that day.")

    st.download_button("Download queue (CSV)", view.to_csv(index_label="Rank").encode("utf-8"),
                       file_name=f"review_queue_{day}.csv", mime="text/csv")

    with st.expander("Suggested analyst response"):
        st.markdown(
            "1. **Risk ≥ 0.9, new device or shared device:** hold the card and contact the customer before more payments go through.\n"
            "2. **Several contactless payments within an hour on a new card:** call the customer and block the card if they can't be reached.\n"
            "3. **Magstripe or overseas ATM bursts:** block the card and reissue it.\n"
            "4. **Otherwise:** review recent activity on the card and release the payment if it matches the customer's normal pattern.\n"
            "5. Record the outcome so the model can be retrained.")

elif page == "Run prediction":
    st.title("Run prediction")
    st.caption("Score transactions with the saved fraud model and see which ones are most likely to be fraud.")

    if not (ART / "fraud_model.joblib").exists():
        st.error("Model not found: artifacts/fraud_model.joblib. Run `explore.ipynb` to train and save it.")
        st.stop()
    model = load_model()
    features = data["cfg"]["numeric"] + data["cfg"]["categorical"]

    source = st.radio("Transactions to score", ["From the dataset", "Upload a file"], horizontal=True)
    if source == "From the dataset":
        all_tx = load_features()
        dates = sorted(all_tx.ts.dt.date.unique())
        picked = st.date_input("Date range", value=(dates[-1], dates[-1]), min_value=dates[0], max_value=dates[-1])
        start, end = (picked[0], picked[-1]) if isinstance(picked, (tuple, list)) else (picked, picked)
        batch = all_tx[(all_tx.ts.dt.date >= start) & (all_tx.ts.dt.date <= end)]
        sig = ("dataset", start, end)
    else:
        up = st.file_uploader("CSV or Parquet with the model's feature columns (as made by preprocessing.ipynb)",
                              type=["csv", "parquet"])
        if up is None:
            with st.expander("Columns the file needs"):
                st.write(", ".join(features))
            st.stop()
        batch = pd.read_parquet(up) if up.name.endswith(".parquet") else pd.read_csv(up)
        sig = ("upload", up.name, up.size)
        missing_cols = [f for f in features if f not in batch.columns]
        if missing_cols:
            st.error("The file is missing these feature columns: " + ", ".join(missing_cols))
            st.stop()

    c = st.columns([1, 1, 2])
    mode = c[0].radio("Flag", ["Top N per day", "Risk above a threshold"])
    if mode == "Top N per day":
        top_n = c[1].number_input("N per day", 1, 500, CAPACITY)
    else:
        threshold = c[1].slider("Risk threshold", 0.0, 1.0, 0.5, 0.01)
    c[2].metric("Transactions selected", f"{len(batch):,}")

    if batch.empty:
        st.warning("No transactions to score.")
        st.stop()

    if st.session_state.get("pred_sig") != sig:
        st.session_state.pop("pred", None)
    if st.button("Run prediction", type="primary"):
        res = batch.copy()
        res["risk_score"] = model.predict_proba(res[features])[:, 1]
        st.session_state["pred"], st.session_state["pred_sig"] = res, sig

    res = st.session_state.get("pred")
    res = None if res is None else res.copy()
    if res is None:
        st.info("Choose the transactions, then press **Run prediction**.")
        st.stop()

    if mode == "Top N per day" and "ts" in res.columns:
        res["ts"] = pd.to_datetime(res.ts)
        res["flagged"] = daily_top_k(res, int(top_n)) == 1
    elif mode == "Top N per day":
        res["flagged"] = res.risk_score.rank(method="first", ascending=False) <= int(top_n)
    else:
        res["flagged"] = res.risk_score >= threshold
    flagged = res[res.flagged].sort_values("risk_score", ascending=False)

    c = st.columns(3)
    c[0].metric("Scored", f"{len(res):,}")
    c[1].metric("Flagged as possible fraud", f"{len(flagged):,}", f"{len(flagged) / len(res):.1%} of scored", delta_color="off")
    c[2].metric("Value flagged", f"£{flagged.amount_gbp.sum():,.0f}" if "amount_gbp" in flagged else "–")

    show = [col for col in ["transaction_id", "ts", "card_id", "amount_gbp", "channel", "merchant_name",
                            "merchant_category", "transaction_country", "rules_fired"] if col in flagged.columns]
    view = flagged[["risk_score"] + show].reset_index(drop=True)
    if "rules_fired" in view:
        view["rules_fired"] = view.rules_fired.fillna("–")
    view.index = view.index + 1
    st.dataframe(view, width="stretch", height=min(38 * len(view) + 40, 720),
                 column_config={"risk_score": st.column_config.ProgressColumn("Risk", min_value=0.0, max_value=1.0, format="%.2f"),
                                "amount_gbp": st.column_config.NumberColumn("Amount (£)", format="%.2f")})

    fig = px.histogram(res, x="risk_score", nbins=50, log_y=True, title="Risk score of all scored transactions",
                       labels={"risk_score": "Risk score"}, color_discrete_sequence=[BLUE])
    st.plotly_chart(style(fig, height=300), width="stretch")

    st.download_button("Download flagged transactions (CSV)", view.to_csv(index_label="Rank").encode("utf-8"),
                       file_name="flagged_transactions.csv", mime="text/csv")
else:
    st.title("Data-quality log")
    st.caption("Every issue found in the raw extracts and how it was handled (from preprocessing.ipynb).")
    st.dataframe(data["dq"], hide_index=True, width="stretch")
