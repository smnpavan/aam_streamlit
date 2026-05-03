"""Mango Orders - Home / Dashboard."""
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import VARIETY_DISPLAY, PRICES

st.set_page_config(page_title="Mango Orders", page_icon="🥭", layout="wide")
st.title("🥭 Mango Pre-order Dashboard")

db.init_db()
orders = db.fetch_all()

if not orders:
    st.info("No orders yet. Open the **📥 Import** page from the sidebar to upload your Google Forms .xlsx.")
    st.stop()

df = pd.DataFrame(orders)

# ---- Top KPIs ----
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Orders", len(df))
c2.metric("Total KG", f"{df['total_kg'].sum():.1f}")
c3.metric("Revenue ₹", f"{df['total_amount'].sum():,.0f}")
c4.metric("Bangalore", int((df['region'] == 'bangalore').sum()))
c5.metric("Outside BLR", int((df['region'] == 'outside').sum()))

# ---- Action-required KPIs ----
c1, c2, c3, c4 = st.columns(4)
six_plus = int(df['has_six_plus'].sum()) if 'has_six_plus' in df.columns else 0
missing_pin = int((df['pincode'] == '').sum())
missing_gmap = int((df['gmap_link'] == '').sum())
unassigned_zone = int(df['zone_id'].isna().sum()) if 'zone_id' in df.columns else len(df)
c1.metric("⚠️ 6 KG+ to confirm", six_plus, help="Customers who selected '6 KG or More' — exact KG still pending")
c2.metric("⚠️ No pincode", missing_pin)
c3.metric("⚠️ No Google map", missing_gmap)
c4.metric("⚠️ Pincode not in any zone", unassigned_zone)

st.divider()

# ---- Status & dispatch chart ----
col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Order status")
    st.bar_chart(df['status'].value_counts())

with col_b:
    st.subheader("Dispatch progress")
    if 'dispatch_stage1_at' in df.columns:
        rows = pd.DataFrame({
            'Stage': ['1 · Farm → Hub', '2 · Hub → Zone landmark', '3 · Landmark → Door (Porter)'],
            'Count': [
                df['dispatch_stage1_at'].notna().sum(),
                df['dispatch_stage2_at'].notna().sum(),
                df['dispatch_stage3_at'].notna().sum(),
            ],
        }).set_index('Stage')
        st.bar_chart(rows)
    else:
        st.info("Dispatch stages will populate as you mark them on the 🚚 Dispatch page.")

st.divider()

# ---- Variety totals ----
st.subheader("🥭 KG to source / pack by variety")
variety_rows = []
for k, label in VARIETY_DISPLAY.items():
    kg = float(df[k].sum())
    if kg > 0:
        variety_rows.append({
            'Variety': label,
            'KG': round(kg, 2),
            '₹/KG': PRICES[k],
            'Revenue ₹': round(kg * PRICES[k], 0),
        })
if variety_rows:
    vt = pd.DataFrame(variety_rows).sort_values('KG', ascending=False)
    st.dataframe(vt, hide_index=True, use_container_width=True)
else:
    st.info("No variety quantities recorded yet.")

st.divider()

# ---- Zonal split (custom zones first, then pincode fallback) ----
st.subheader("📍 Zonal breakdown")
zones = db.list_zones()
if zones:
    rows = []
    for z in zones:
        zo = df[df['zone_id'] == z['id']] if 'zone_id' in df.columns else pd.DataFrame()
        rows.append({
            'Zone': f"{z['code']} · {z['name']}",
            'Pincodes': ', '.join(z['pincodes']) or '—',
            'Orders': len(zo),
            'KG': round(float(zo['total_kg'].sum()) if not zo.empty else 0, 1),
            '₹': int(round(float(zo['total_amount'].sum()) if not zo.empty else 0)),
        })
    rows.append({
        'Zone': '— Unassigned —',
        'Pincodes': '',
        'Orders': int(df['zone_id'].isna().sum()) if 'zone_id' in df.columns else len(df),
        'KG': round(float(df[df['zone_id'].isna()]['total_kg'].sum()) if 'zone_id' in df.columns else 0, 1),
        '₹': int(round(float(df[df['zone_id'].isna()]['total_amount'].sum()) if 'zone_id' in df.columns else 0)),
    })
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
else:
    st.info("No custom zones yet — go to **🗺️ Zones Setup** to create them. Showing pincode-grouping below in the meantime.")
    blr = df[df['region'] == 'bangalore']
    if not blr.empty:
        z = (blr.groupby('zone')
                .agg(orders=('id', 'count'), kg=('total_kg', 'sum'), amount=('total_amount', 'sum'))
                .reset_index().sort_values('orders', ascending=False))
        z['kg'] = z['kg'].round(1); z['amount'] = z['amount'].round(0)
        st.dataframe(z, hide_index=True, use_container_width=True)

# ---- Outside Bangalore ----
out = df[df['region'] == 'outside']
if not out.empty:
    st.subheader("📦 Outside Bangalore")
    o = (out.groupby('zone')
            .agg(orders=('id', 'count'), kg=('total_kg', 'sum'), amount=('total_amount', 'sum'))
            .reset_index().sort_values('orders', ascending=False))
    o['kg'] = o['kg'].round(1); o['amount'] = o['amount'].round(0)
    st.dataframe(o, hide_index=True, use_container_width=True)
