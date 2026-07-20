# 🍫 Forecast Bias Monitor

A Streamlit app for demand planners in chocolate manufacturing. Upload **Lag-0 forecast** and **shipped units** for the last 12 months and instantly identify SKUs that breach an **X% bias threshold for Y consecutive months** — with X and Y fully user-selectable.

## Features

- **Configurable bias rule** — choose the threshold X (1–100%), the consecutive-month count Y, the denominator (actuals or forecast), and the direction (absolute, over-forecast only, under-forecast only).
- **Flexible aggregation** — evaluate the rule at SKU total, SKU × Cluster, SKU × Sub-Cluster, SKU × Country, or SKU × Customer Group level.
- **Cascading regional filters** — Cluster (EMEA North / Central / South, MEA) → Sub-Cluster (Nordics, DACH, Benelux, Adria, Iberia, Gulf, …) → Country, plus Brand and Customer Group filters.
- **Flagged SKU table** with current streak, longest streak, average and latest bias, downloadable as CSV.
- **SKU drill-down** — forecast vs shipped bars and monthly bias line against the threshold bands.
- **Regional bias heatmap** by cluster, sub-cluster, country, brand, or customer group.
- **Sample dataset included** — 54 SKUs, 6 brands, 33 countries, 13 sub-clusters, 4 clusters, 6 customer groups, 12 months, ~20k rows.

## Expected CSV format

| Column | Example |
|---|---|
| Month | 2025-07 |
| SKU | CHOC-1000 |
| SKU_Description | Velvet Noir Dark 70% 180g |
| Brand | Velvet Noir |
| Cluster | EMEA North |
| Sub_Cluster | Nordics |
| Country | Sweden |
| Customer_Group | Grocery Retail |
| Forecast_Lag0 | 481 |
| Shipped_Units | 322 |

Bias% = (Forecast − Shipped) ÷ denominator × 100. Positive = over-forecast.

## Run locally

```bash
pip install -r requirements.txt
python generate_data.py   # optional: regenerate the sample dataset
streamlit run app.py
```

## Deploy on Streamlit Community Cloud via GitHub

1. Create a new GitHub repository (e.g. `forecast-bias-monitor`).
2. Push these files:
   ```bash
   git init
   git add .
   git commit -m "Forecast bias monitor app"
   git branch -M main
   git remote add origin https://github.com/<your-username>/forecast-bias-monitor.git
   git push -u origin main
   ```
3. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub.
4. Click **New app** → select your repo → branch `main` → main file `app.py` → **Deploy**.
5. The app builds from `requirements.txt` and goes live at `https://<your-app>.streamlit.app`.

## Project structure

```
├── app.py                  # Streamlit application
├── generate_data.py        # Synthetic dataset generator
├── sample_data.csv         # 12-month sample dataset (54 SKUs)
├── requirements.txt
├── .streamlit/config.toml  # Chocolate-toned theme
└── README.md
```
