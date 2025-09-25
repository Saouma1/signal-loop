
# Mapping Mode App

Run:
```
pip install streamlit pandas python-dateutil
streamlit run streamlit_app_with_mapping.py
```

Steps:
1) Upload a raw CSV (HubSpot/GA4/GitHub/Apollo/etc.).
2) Map columns to the required fields: account, person, role_title, persona, signal_type, source, url, timestamp.
3) (Optional) Force persona / set fixed source / set fixed signal_type.
4) Add to staging. Repeat for more files.
5) Score & Prioritize → see Signals, Lead Inbox, Actions.
6) Export Leads and Actions as CSV.
