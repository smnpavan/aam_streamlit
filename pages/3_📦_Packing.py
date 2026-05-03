"""Packing — KG-by-variety totals + per-order printable labels with box codes."""
from datetime import date
import html
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import VARIETY_DISPLAY, PRICES, variety_summary

st.set_page_config(page_title="Packing", page_icon="📦", layout="wide")
st.title("📦 Packing list")

db.init_db()
orders = db.fetch_all()
if not orders:
    st.info("No orders yet.")
    st.stop()

zones = db.list_zones()
zone_lookup = {z['id']: z for z in zones}

df = pd.DataFrame(orders)

scope = st.radio(
    "Show packing for:",
    ["Pending + Packed", "All orders", "Bangalore only", "Outside Bangalore only", "By zone"],
    horizontal=True,
)
if scope == "Pending + Packed":
    df = df[df['status'].isin(['Pending', 'Packed'])]
elif scope == "Bangalore only":
    df = df[df['region'] == 'bangalore']
elif scope == "Outside Bangalore only":
    df = df[df['region'] == 'outside']
elif scope == "By zone" and zones:
    chosen = st.multiselect("Zones", [f"{z['code']} · {z['name']}" for z in zones])
    if chosen:
        zone_codes = [c.split(' ·')[0] for c in chosen]
        chosen_ids = [z['id'] for z in zones if z['code'] in zone_codes]
        df = df[df['zone_id'].isin(chosen_ids)]

st.write(f"**{len(df)}** order(s) in scope")

# ---- Variety totals ----
st.subheader("🥭 Total KG to source / pack")
totals = []
for k, label in VARIETY_DISPLAY.items():
    kg = float(df[k].sum())
    if kg > 0:
        totals.append({
            'Variety': label,
            'KG': round(kg, 2),
            'Boxes (~3kg)': round(kg / 3, 1),
            '₹/KG': PRICES[k],
            'Revenue ₹': round(kg * PRICES[k], 0),
        })
if totals:
    tt = pd.DataFrame(totals)
    st.dataframe(tt, hide_index=True, use_container_width=True)
    st.metric("Grand total", f"{tt['KG'].sum():.1f} KG · ₹ {tt['Revenue ₹'].sum():,.0f}")

st.divider()
st.subheader("🏷️ Per-order packing labels (printable)")

label_style = """
<style>
.labels-wrap { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 10px; }
.label { border: 2px dashed #c97; padding: 10px 14px; border-radius: 8px; background: #fffbf3; page-break-inside: avoid; font-family: -apple-system, Segoe UI, sans-serif; }
.label h3 { margin: 0 0 4px 0; color: #c97000; font-size: 1.05em; }
.label .box { float:right; background:#c97; color:white; padding:2px 8px; border-radius:6px; font-size:0.85em; }
.label p { margin: 3px 0; font-size: 0.9em; }
.label ul { margin: 4px 0 6px 18px; padding: 0; }
.label li { font-size: 0.9em; }
.label .small { font-size: 0.78em; color: #555; }
.label .total { font-weight: 700; color: #b35400; }
@media print { .label { background: white; } }
</style>
"""

label_blocks = []
for _, o in df.iterrows():
    items = [f"{label}: {o[k]:g} KG" for k, label in VARIETY_DISPLAY.items() if o[k] > 0]
    if not items:
        continue
    addr = html.escape(str(o['address'] or ''))
    instr = html.escape(str(o['special_instructions'] or ''))
    name = html.escape(str(o['name'] or ''))
    phone = html.escape(str(o['phone'] or ''))
    box_code = html.escape(str(o.get('box_code') or '—'))
    if o.get('zone_id') and o['zone_id'] in zone_lookup:
        z = zone_lookup[o['zone_id']]
        zone_label = html.escape(f"{z['code']} · {z['name']}")
    else:
        zone_label = html.escape(str(o['zone'] or ''))
    label_blocks.append(
        f"<div class='label'>"
        f"<span class='box'>{box_code}</span>"
        f"<h3>#{o['id']} · {name}</h3>"
        f"<p><b>{phone}</b> · {zone_label}</p>"
        f"<ul>{''.join(f'<li>{html.escape(i)}</li>' for i in items)}</ul>"
        f"<p class='total'>Total: {o['total_kg']:g} KG · ₹ {o['total_amount']:.0f}</p>"
        f"<p class='small'>{addr}</p>"
        + (f"<p class='small'>📌 {instr}</p>" if instr else '')
        + "</div>"
    )

if label_blocks:
    st.markdown(label_style + f"<div class='labels-wrap'>{''.join(label_blocks)}</div>", unsafe_allow_html=True)
    full_html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Packing labels {date.today()}</title>{label_style}</head>"
        f"<body><h1>🥭 Packing — {date.today()}</h1>"
        f"<div class='labels-wrap'>{''.join(label_blocks)}</div></body></html>"
    )
    st.download_button(
        "⬇️ Download printable HTML (open in browser → print)",
        full_html.encode('utf-8'),
        f"packing_labels_{date.today()}.html",
        "text/html",
    )
else:
    st.info("No labels to print — no orders with quantity > 0 in scope.")
