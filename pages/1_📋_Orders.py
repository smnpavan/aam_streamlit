"""Orders — filterable table with variety breakdown, inline status edits, per-order detail."""
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import is_bangalore, get_zone, variety_summary, VARIETY_DISPLAY, calculate_total

st.set_page_config(page_title="Orders", page_icon="📋", layout="wide")
st.title("📋 All orders")

db.init_db()
orders = db.fetch_all()
if not orders:
    st.info("No orders yet. Use the Import page to upload your Excel.")
    st.stop()

zones = db.list_zones()
zone_lookup = {z['id']: z for z in zones}

# Add derived fields for display
for o in orders:
    o['varieties'] = variety_summary(o)
    if o.get('zone_id') and o['zone_id'] in zone_lookup:
        o['zone_label'] = f"{zone_lookup[o['zone_id']]['code']} · {zone_lookup[o['zone_id']]['name']}"
    else:
        o['zone_label'] = o.get('zone') or '—'

df = pd.DataFrame(orders)

# ---- Sidebar filters ----
with st.sidebar:
    st.header("Filters")
    statuses = st.multiselect("Status", sorted(df['status'].unique()), default=list(df['status'].unique()))
    regions = st.multiselect("Region", sorted(df['region'].unique()), default=list(df['region'].unique()))
    zone_options = sorted(df['zone_label'].unique())
    zone_filter = st.multiselect("Zone", zone_options)
    text_search = st.text_input("Search (name / phone / email / address / box)")
    only_six = st.checkbox("Only 6 KG+ to confirm")
    only_missing = st.checkbox("Only orders missing pincode/gmap")

filtered = df[df['status'].isin(statuses) & df['region'].isin(regions)]
if zone_filter:
    filtered = filtered[filtered['zone_label'].isin(zone_filter)]
if text_search:
    s = text_search.lower()
    mask = filtered.apply(
        lambda r: (
            s in str(r['name']).lower() or s in str(r['phone'])
            or s in str(r['email']).lower() or s in str(r['address']).lower()
            or s in str(r.get('box_code', '')).lower()
        ),
        axis=1,
    )
    filtered = filtered[mask]
if only_six:
    filtered = filtered[filtered['has_six_plus'] == 1]
if only_missing:
    filtered = filtered[(filtered['pincode'] == '') | (filtered['gmap_link'] == '')]

st.write(f"Showing **{len(filtered)}** of {len(df)} orders")

display_cols = [
    'id', 'box_code', 'name', 'phone', 'status', 'delivery_mode',
    'varieties', 'total_kg', 'total_amount',
    'has_six_plus', 'region', 'zone_label', 'pincode',
    'address', 'gmap_link', 'special_instructions', 'email',
]
display_cols = [c for c in display_cols if c in filtered.columns]

editable = ['status', 'delivery_mode']
edited = st.data_editor(
    filtered[display_cols].copy(),
    column_config={
        'status': st.column_config.SelectboxColumn('status', options=['Pending', 'Packed', 'Out for Delivery', 'Delivered', 'Cancelled']),
        'delivery_mode': st.column_config.SelectboxColumn('delivery_mode', options=['Pickup', 'Door (Porter)']),
        'total_amount': st.column_config.NumberColumn('amount', format='₹ %.0f'),
        'total_kg': st.column_config.NumberColumn('kg', format='%.1f'),
        'has_six_plus': st.column_config.CheckboxColumn('6KG+'),
        'box_code': st.column_config.TextColumn('box'),
        'varieties': st.column_config.TextColumn('varieties', width='large'),
    },
    disabled=[c for c in display_cols if c not in editable],
    hide_index=True,
    use_container_width=True,
    height=500,
    key='orders_editor',
)

if st.button("💾 Save status / delivery-mode changes", type='primary'):
    original = filtered.set_index('id')
    updated = edited.set_index('id')
    changes = 0
    for oid in updated.index:
        upd = {}
        if original.loc[oid, 'status'] != updated.loc[oid, 'status']:
            upd['status'] = updated.loc[oid, 'status']
        if original.loc[oid, 'delivery_mode'] != updated.loc[oid, 'delivery_mode']:
            upd['delivery_mode'] = updated.loc[oid, 'delivery_mode']
        if upd:
            db.update_fields(int(oid), upd)
            changes += 1
    if changes:
        st.success(f"Saved {changes} change(s).")
        st.rerun()
    else:
        st.info("No changes to save.")

st.divider()

# ---- Per-order edit ----
st.subheader("✏️ Edit a single order")
order_ids = filtered['id'].tolist()
if not order_ids:
    st.info("No orders match the filters.")
    st.stop()

sel = st.selectbox(
    "Pick an order",
    order_ids,
    format_func=lambda i: f"#{i} · {filtered[filtered['id']==i]['name'].iloc[0]} ({filtered[filtered['id']==i]['phone'].iloc[0]})",
)
o = next(o for o in orders if o['id'] == sel)

st.markdown(f"**Variety breakdown:** {o['varieties']}")

with st.form(f"edit_{sel}"):
    cc1, cc2 = st.columns(2)
    with cc1:
        new_name = st.text_input("Name", o['name'])
        new_phone = st.text_input("Phone", o['phone'])
        new_pincode = st.text_input("Pincode", o['pincode'])
        new_gmap = st.text_input("Google Maps link", o['gmap_link'])
    with cc2:
        # Per-variety KG editing
        st.markdown("**Variety KG**")
        new_v = {}
        for k, label in VARIETY_DISPLAY.items():
            new_v[k] = st.number_input(label, min_value=0.0, max_value=100.0, step=0.5, value=float(o.get(k) or 0), key=f"v_{sel}_{k}")
    new_address = st.text_area("Address", o['address'])
    new_notes = st.text_area("Internal notes", o.get('notes') or '')
    submitted = st.form_submit_button("Save")

if submitted:
    region = 'bangalore' if is_bangalore(new_pincode) else ('outside' if new_pincode else 'unknown')
    zone = get_zone(new_pincode)
    updates = {
        'name': new_name, 'phone': new_phone, 'pincode': new_pincode,
        'gmap_link': new_gmap, 'address': new_address, 'notes': new_notes,
        'region': region, 'zone': zone,
    }
    # Variety updates
    merged = dict(o); merged.update(new_v)
    updates.update(new_v)
    updates['total_kg'] = sum(merged.get(k) or 0 for k in VARIETY_DISPLAY)
    updates['total_amount'] = calculate_total(merged)
    db.update_fields(int(sel), updates)
    # Trigger zone reassignment if pincode changed
    if new_pincode != o['pincode']:
        db.reassign_orders_by_pincode()
    st.success("Saved.")
    st.rerun()
