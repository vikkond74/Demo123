"""
Generate a rich synthetic demand-planning dataset for a chocolate producer.

Output: sample_data.csv with 12 months of Lag-0 Forecast vs Shipped Units at
SKU x Country x Customer Group granularity, including the regional hierarchy
(Cluster -> Sub-Cluster -> Country) and Brand.

Run:  python generate_data.py
"""

import numpy as np
import pandas as pd

np.random.seed(42)

# ---------------------------------------------------------------- hierarchy
# Cluster -> Sub-Cluster -> Countries
REGION_TREE = {
    "EMEA North": {
        "Nordics": ["Sweden", "Norway", "Denmark", "Finland"],
        "UK & Ireland": ["United Kingdom", "Ireland"],
        "Baltics": ["Estonia", "Latvia", "Lithuania"],
    },
    "EMEA Central": {
        "DACH": ["Germany", "Austria", "Switzerland"],
        "Benelux": ["Belgium", "Netherlands", "Luxembourg"],
        "CEE": ["Poland", "Czech Republic", "Hungary", "Romania"],
    },
    "EMEA South": {
        "Iberia": ["Spain", "Portugal"],
        "Italy & Malta": ["Italy", "Malta"],
        "Adria": ["Croatia", "Slovenia", "Serbia"],
        "Greece & Cyprus": ["Greece", "Cyprus"],
    },
    "MEA": {
        "Gulf": ["United Arab Emirates", "Saudi Arabia"],
        "Levant & North Africa": ["Egypt", "Morocco"],
        "Sub-Saharan": ["South Africa"],
    },
}

CUSTOMER_GROUPS = [
    "Grocery Retail",
    "Discounters",
    "Convenience & Petrol",
    "E-Commerce",
    "Travel Retail",
    "Wholesale & Distributors",
]

# Brand -> (product families, base volume multiplier)
BRANDS = {
    "Velvet Noir": (["Dark 70%", "Dark 85%", "Dark Sea Salt", "Dark Orange"], 1.0),
    "ChocoLux": (["Milk Classic", "Milk Hazelnut", "Milk Caramel", "White Vanilla"], 1.6),
    "Cocoa Kids": (["Milk Bar Mini", "Choco Animals", "Surprise Egg"], 1.3),
    "Praliné Royale": (["Assorted Box", "Truffle Box", "Seasonal Gift Box"], 0.7),
    "NutriCocoa": (["Protein Bar", "No Added Sugar Bar", "Vegan Oat Bar"], 0.5),
    "Baker's Gold": (["Baking Drops", "Cocoa Powder", "Couverture Block"], 0.9),
}

PACKS = ["100g", "180g", "300g", "4-Pack", "12-Pack"]

# ---------------------------------------------------------------- build SKUs
skus = []
sku_id = 1000
for brand, (families, mult) in BRANDS.items():
    for fam in families:
        for pack in np.random.choice(PACKS, size=np.random.randint(2, 4), replace=False):
            skus.append(
                {
                    "SKU": f"CHOC-{sku_id}",
                    "SKU_Description": f"{brand} {fam} {pack}",
                    "Brand": brand,
                    "Volume_Mult": mult,
                }
            )
            sku_id += 7
print(f"SKUs generated: {len(skus)}")

# ------------------------------------------------- months (last 12 full months)
months = pd.period_range(end=pd.Timestamp("2026-06-30"), periods=12, freq="M")
month_labels = [str(m) for m in months]  # e.g. 2025-07

# seasonality: chocolate peaks Oct-Dec, Easter bump Mar/Apr, summer dip
SEASONALITY = {
    1: 0.95, 2: 1.00, 3: 1.10, 4: 1.05, 5: 0.90, 6: 0.80,
    7: 0.75, 8: 0.80, 9: 1.00, 10: 1.15, 11: 1.30, 12: 1.45,
}

# country size factor
COUNTRY_SIZE = {}
for cluster, subs in REGION_TREE.items():
    for sub, countries in subs.items():
        for c in countries:
            COUNTRY_SIZE[c] = np.random.uniform(0.3, 1.0)
for big in ["Germany", "United Kingdom", "Italy", "Spain", "Poland", "Netherlands", "Saudi Arabia"]:
    COUNTRY_SIZE[big] = np.random.uniform(1.5, 2.5)

rows = []
for sku in skus:
    # each SKU sells in a random subset of countries and customer groups
    all_countries = [
        (cl, sub, c)
        for cl, subs in REGION_TREE.items()
        for sub, cs in subs.items()
        for c in cs
    ]
    n_markets = np.random.randint(6, 16)
    market_idx = np.random.choice(len(all_countries), size=n_markets, replace=False)
    groups = np.random.choice(
        CUSTOMER_GROUPS, size=np.random.randint(2, 5), replace=False
    )

    # SKU-level bias personality — some SKUs are systematically over-forecast,
    # some under-forecast, most are roughly unbiased with noise
    personality = np.random.choice(
        ["chronic_over", "chronic_under", "drifting", "clean"],
        p=[0.15, 0.10, 0.15, 0.60],
    )

    for mi in market_idx:
        cluster, sub, country = all_countries[mi]
        for grp in groups:
            base = (
                np.random.lognormal(mean=7.2, sigma=0.6)
                * sku["Volume_Mult"]
                * COUNTRY_SIZE[country]
                * (1.4 if grp in ("Grocery Retail", "Discounters") else 0.7)
            )
            for m, label in zip(months, month_labels):
                season = SEASONALITY[m.month]
                actual = base * season * np.random.uniform(0.85, 1.15)

                if personality == "chronic_over":
                    fc = actual * np.random.uniform(1.15, 1.55)
                elif personality == "chronic_under":
                    fc = actual * np.random.uniform(0.55, 0.85)
                elif personality == "drifting":
                    # bias grows over the horizon
                    drift = 1 + (list(months).index(m) / 11) * np.random.uniform(0.2, 0.5)
                    fc = actual * drift * np.random.uniform(0.95, 1.05)
                else:
                    fc = actual * np.random.uniform(0.90, 1.10)

                rows.append(
                    {
                        "Month": label,
                        "SKU": sku["SKU"],
                        "SKU_Description": sku["SKU_Description"],
                        "Brand": sku["Brand"],
                        "Cluster": cluster,
                        "Sub_Cluster": sub,
                        "Country": country,
                        "Customer_Group": grp,
                        "Forecast_Lag0": round(fc),
                        "Shipped_Units": round(actual),
                    }
                )

df = pd.DataFrame(rows)
df.to_csv("sample_data.csv", index=False)
print(f"Rows written: {len(df):,}")
print(f"Unique SKUs: {df['SKU'].nunique()}")
print(f"Countries: {df['Country'].nunique()}, Sub-clusters: {df['Sub_Cluster'].nunique()}, Clusters: {df['Cluster'].nunique()}")
