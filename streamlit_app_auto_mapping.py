import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, timezone
from dateutil import parser


st.set_page_config(page_title="Signal → Action → Result (Auto-Mapping)", layout="wide")
st.title("Signal → Action → Result — Auto-Mapping")
st.caption("Upload raw CSVs (HubSpot, GA4/Web, GitHub, Apollo/Common Room). I will auto-map to one schema, score, and recommend actions.")

REQUIRED = ["account","person","role_title","persona","signal_type","source","url","timestamp"]

# ---------- Sidebar settings ----------
st.sidebar.header("Scoring Settings")
default_weights = {
    "Developer": {"docs_view": 4, "github_star": 6, "sdk_page": 8},
    "Executive": {"pricing_view": 8, "case_study_view": 6, "roi_page": 10},
}
weights = {}
for persona in ["Developer","Executive"]:
    st.sidebar.markdown(f"**{persona}**")
    weights[persona] = {}
    for sig, val in default_weights[persona].items():
        weights[persona][sig] = st.sidebar.number_input(f"{persona} — {sig}", min_value=0, max_value=50, value=int(val))

st.sidebar.divider()
st.sidebar.subheader("Context Boosts")
same_acct_bonus = st.sidebar.number_input("Same account has both personas (bonus)", 0, 50, 5)
repeat_24h_mult = st.sidebar.slider("Repeat by same person within 24h (×multiplier)", 1.0, 2.0, 1.2, 0.1)

st.sidebar.divider()
st.sidebar.subheader("Thresholds")
thresholds = {"Developer": st.sidebar.number_input("Developer play threshold", 0, 100, 12),
              "Executive": st.sidebar.number_input("Executive play threshold", 0, 100, 10)}

st.sidebar.divider()
st.sidebar.subheader("Export")
export_requested = st.sidebar.button("Export Leads & Actions as CSV")

# ---------- Helpers ----------
def parse_time(x):
    # Always return a tz-naive UTC datetime (consistent type)
    try:
        dt = parser.parse(str(x))
    except Exception:
        return None
    if isinstance(dt, datetime):
        if dt.tzinfo is not None:
            # convert any tz-aware time to UTC, then strip tzinfo
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        # if tz-naive, leave as-is (treated as UTC-naive for uniformity)
        return dt
    return None

def infer_persona_from_title(title: str) -> str:
    if not isinstance(title, str):
        return "Executive"
    t = title.lower()
    dev_tokens = ["engineer","developer","devops","sre","platform","software","backend","frontend","full stack","full-stack"]
    exec_tokens = ["vp","vice","cto","director","head","chief","leadership","manager"]
    if any(tok in t for tok in dev_tokens):
        return "Developer"
    if any(tok in t for tok in exec_tokens):
        return "Executive"
    return "Executive"

def guess_source(df_lower, filename):
    cols = set(df_lower.columns)
    name = filename.lower()
    if "last page seen" in cols or "last activity date" in cols:
        return "hubspot"
    if "client_id" in cols or "page_path" in cols or "event_timestamp" in cols:
        return "website"
    if "event_type" in cols or "repo" in cols or "actor_login" in cols:
        return "github"
    if "last_engagement_time" in cols or "last_clicked_url" in cols or "channel" in cols:
        return "apollo"
    if "common room" in name:
        return "commonroom"
    return "unknown"

def guess_url(df_lower):
    for c in ["page_path","last page seen","last_clicked_url","url","page_location","repo"]:
        if c in df_lower.columns:
            return df_lower[c].astype(str)
    return pd.Series(["/unknown"]*len(df_lower))

def guess_timestamp(df_lower):
    for c in ["last activity date","event_timestamp","created_at","last_engagement_time","timestamp","time","date"]:
        if c in df_lower.columns:
            return df_lower[c].apply(parse_time)
    return pd.Series([None]*len(df_lower))

def guess_account(df_lower):
    for c in ["company","account","organization","org","account_name"]:
        if c in df_lower.columns:
            return df_lower[c].astype(str)
    return pd.Series(["Unknown"]*len(df_lower))

def guess_person(df_lower):
    for c in ["email","user_email","actor_email","contact_email"]:
        if c in df_lower.columns:
            return df_lower[c].astype(str)
    if "actor_login" in df_lower.columns:
        return df_lower["actor_login"].astype(str) + "@github"
    return pd.Series([""]*len(df_lower))

def guess_role_title(df_lower):
    for c in ["job title","title","user_title","role","position"]:
        if c in df_lower.columns:
            return df_lower[c].astype(str)
    return pd.Series(["Unknown"]*len(df_lower))

def classify_signal_type(url_series, df_lower):
    out = []
    for i, raw in enumerate(url_series.fillna("").astype(str)):
        u = raw.lower()
        stype = "other"
        if "/pricing" in u:
            stype = "pricing_view"
        elif "/case-study" in u or "/casestudy" in u or "/customers" in u:
            stype = "case_study_view"
        elif "/roi" in u or "value" in u:
            stype = "roi_page"
        elif "/docs" in u or "/documentation" in u or "/quickstart" in u:
            stype = "docs_view"
        elif "/sdk" in u:
            stype = "sdk_page"
        if stype == "other" and "event_type" in df_lower.columns:
            ev = str(df_lower.loc[df_lower.index[i], "event_type"]).lower()
            if "watch" in ev or "star" in ev:
                stype = "github_star"
            elif "issue" in ev:
                stype = "github_issue"
        out.append(stype)
    return pd.Series(out)

def infer_persona(url_series, role_series):
    out = []
    for u, role in zip(url_series.fillna(""), role_series.fillna("")):
        u_l = str(u).lower()
        if "/docs" in u_l or "/sdk" in u_l or "github" in u_l:
            out.append("Developer")
        elif "/pricing" in u_l or "/case-study" in u_l or "/roi" in u_l:
            out.append("Executive")
        else:
            out.append(infer_persona_from_title(role))
    return pd.Series(out)

def automap_unify(df_raw: pd.DataFrame, filename: str) -> pd.DataFrame:
    df_lower = df_raw.copy()
    df_lower.columns = [c.lower().strip() for c in df_lower.columns]

    url = guess_url(df_lower)
    ts = guess_timestamp(df_lower)
    account = guess_account(df_lower)
    person = guess_person(df_lower)
    role_title = guess_role_title(df_lower)
    persona = infer_persona(url, role_title)
    source = pd.Series([guess_source(df_lower, filename)]*len(df_lower))
    signal_type = classify_signal_type(url, df_lower)

    unified = pd.DataFrame({
        "account": account,
        "person": person,
        "role_title": role_title,
        "persona": persona,
        "signal_type": signal_type,
        "source": source,
        "url": url,
        "timestamp": ts,
    })

    unified["timestamp"] = unified["timestamp"].apply(parse_time)
    unified = unified.dropna(subset=["timestamp"]).reset_index(drop=True)

    unified.loc[unified["url"]=="", "url"] = "/unknown"
    unified.loc[unified["persona"]=="", "persona"] = "Executive"
    unified.loc[unified["role_title"]=="", "role_title"] = "Unknown"
    unified.loc[unified["account"]=="", "account"] = "Unknown"
    unified.loc[unified["source"]=="", "source"] = "unknown"
    return unified

def event_base_score(row):
    return weights.get(row.get("persona",""),{}).get(row.get("signal_type",""),0)

def recommend_action(persona, score):
    if persona == "Developer":
        if score >= thresholds["Developer"]:
            return "Send SDK quickstart + 15-min office hours invite"
        elif score >= 6:
            return "Share code sample snippet"
        else:
            return "Nurture: follow on LI, invite to community"
    else:
        if score >= thresholds["Executive"]:
            return "Send 2-slide ROI + 20-min discovery invite"
        elif score >= 6:
            return "Share 1-pager value prop + case study link"
        else:
            return "Nurture: engage via LI, light touch email"

def action_channel(rec):
    if ("SDK" in rec) or ("code" in rec):
        return "Email or GitHub DM"
    if ("ROI" in rec) or ("discovery" in rec) or ("value prop" in rec):
        return "Email"
    return "LinkedIn + Email"

# ---------- Step 1: Upload raw CSVs ----------
st.header("1) Upload one or more raw CSVs")
raw_files = st.file_uploader("Upload CSV files (multiple allowed)", type=["csv"], accept_multiple_files=True)

if not raw_files:
    st.info("Upload raw CSVs from HubSpot, GA4/Web, GitHub, Apollo, etc. I will auto-map them.")
    st.stop()

unified_list = []
for f in raw_files:
    try:
        df_raw = pd.read_csv(f)
        uni = automap_unify(df_raw, f.name)
        if len(uni)==0:
            st.warning(f"{f.name}: no rows after mapping (timestamps missing?).")
        unified_list.append(uni)
    except Exception as e:
        st.error(f"{f.name}: failed to map — {e}")

if len(unified_list)==0:
    st.error("No valid rows found after auto-mapping. Check your files.")
    st.stop()

events = pd.concat(unified_list, ignore_index=True)

st.subheader("Unified (auto-mapped) preview")
st.dataframe(events.head(50), use_container_width=True)

# ---------- Step 2: Score & Prioritize ----------
st.header("2) Score & Prioritize")

events = events.sort_values("timestamp")
events["base_score"] = events.apply(event_base_score, axis=1)

scores = events.copy()
scores["score"] = scores["base_score"]

# repeat within 24h multiplier per person
for i, row in scores.iterrows():
    base = row["base_score"]
    if base <= 0:
        continue
    mask = (scores["person"] == row["person"]) & \
           (scores["timestamp"] < row["timestamp"]) & \
           (scores["timestamp"] >= row["timestamp"] - timedelta(hours=24))
    if mask.any():
        scores.at[i, "score"] = base * repeat_24h_mult

# account-level multi-persona bonus
acct_personas = scores.groupby("account")["persona"].apply(lambda s: set(s.unique())).to_dict()
scores["account_bonus"] = scores["account"].map(lambda a: same_acct_bonus if len(acct_personas.get(a, set())) >= 2 else 0)
scores["score"] = scores["score"] + scores["account_bonus"]

st.write("**Signals (scored):**")
st.dataframe(scores.sort_values("timestamp", ascending=False), use_container_width=True)

# ---------- Lead Inbox & Actions ----------
st.header("3) Lead Inbox & Recommended Actions")

lead_cols = ["account","person","role_title","persona"]
lead_inbox = scores.groupby(lead_cols, as_index=False).agg(
    last_signal_at=("timestamp","max"),
    score=("score","sum"),
    signals=("signal_type","count"),
)

def rec(row):
    if row["persona"] == "Developer":
        if row["score"] >= thresholds["Developer"]:
            return "Send SDK quickstart + 15-min office hours invite"
        elif row["score"] >= 6:
            return "Share code sample snippet"
        else:
            return "Nurture: follow on LI, invite to community"
    else:
        if row["score"] >= thresholds["Executive"]:
            return "Send 2-slide ROI + 20-min discovery invite"
        elif row["score"] >= 6:
            return "Share 1-pager value prop + case study link"
        else:
            return "Nurture: engage via LI, light touch email"

lead_inbox["recommended_action"] = lead_inbox.apply(rec, axis=1)
lead_inbox = lead_inbox.sort_values(["score","last_signal_at"], ascending=[False, False]).reset_index(drop=True)

st.subheader("Lead Inbox (prioritized)")
st.dataframe(lead_inbox, use_container_width=True)

actions = []
for _, r in lead_inbox.iterrows():
    rec_text = r["recommended_action"]
    channel = "Email or GitHub DM" if ("SDK" in rec_text or "code" in rec_text) else ("Email" if ("ROI" in rec_text or "discovery" in rec_text or "value prop" in rec_text) else "LinkedIn + Email")
    actions.append({
        "account": r["account"],
        "person": r["person"],
        "persona": r["persona"],
        "score": r["score"],
        "recommended_action": rec_text,
        "channel": channel,
        "due_date": (datetime.now() + timedelta(days=1)).date().isoformat(),
        "status": "open",
    })
actions_df = pd.DataFrame(actions)

st.subheader("Actions (Next best steps)")
st.dataframe(actions_df, use_container_width=True)

if export_requested:
    st.download_button("Download Leads CSV", lead_inbox.to_csv(index=False).encode("utf-8"), "leads_scored.csv", "text/csv")
    st.download_button("Download Actions CSV", actions_df.to_csv(index=False).encode("utf-8"), "actions_recommended.csv", "text/csv")
    st.success("Use the buttons above to download.")
