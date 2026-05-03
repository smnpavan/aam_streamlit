"""Dispatch tracker — three stages: Farm->Hub, Hub->Zone landmark, Landmark->Door (porter only)."""
from datetime import datetime
import streamlit as st
import pandas as pd

from lib import db

st.set_page_config(page_title="Dispatch", page_icon="🚚", layout="wide")
st.title("🚚 Dispatch tracker")

st.caption(
    "Three stages of movement. Mark in bulk per zone, or override per order in the Orders page. "
    "Stage 3 only matters for orders set to **Door (Porter)**."
)

db.init_db()
orders = db.fetch_all()
zones = db.list_zones()

if not orders:
    st.info("No orders yet.")
    st.stop()

now_iso = lambda: datetime.now().isoformat(timespec='minutes')

df = pd.DataFrame(orders)

# ---- KPIs ----
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total active orders", int((df['status'] != 'Delivered').sum()))
c2.metric("Stage 1 done (Farm→Hub)", int(df['dispatch_stage1_at'].notna().sum() if 'dispatch_stage1_at' in df.columns else 0))
c3.metric("Stage 2 done (Hub→Zone)", int(df['dispatch_stage2_at'].notna().sum() if 'dispatch_stage2_at' in df.columns else 0))
c4.metric("Stage 3 done (Landmark→Door)", int(df['dispatch_stage3_at'].notna().sum() if 'dispatch_stage3_at' in df.columns else 0))

st.divider()

# ---- Stage 1: Farm -> Hub (global / batch) ----
st.subheader("🚜 Stage 1 — Farm → Bangalore hub")
st.caption("Mark when boxes leave the farm. Typically one batch/truck.")

s1_pending = [o for o in orders if not o.get('dispatch_stage1_at') and o['status'] != 'Cancelled']
s1_done = [o for o in orders if o.get('dispatch_stage1_at')]

cb1, cb2, cb3 = st.columns(3)
cb1.metric("Pending Stage 1", len(s1_pending))
cb2.metric("Already left farm", len(s1_done))

with st.expander(f"📋 {len(s1_pending)} order(s) waiting to leave the farm", expanded=False):
    if s1_pending:
        rows = [{
            'id': o['id'], 'name': o['name'], 'phone': o['phone'],
            'zone': o['zone'], 'kg': o['total_kg'], 'amount': o['total_amount'],
            'status': o['status'],
        } for o in s1_pending]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        if st.button("🚜 Mark ALL these as 'Left farm'", type='primary'):
            ts = now_iso()
            for o in s1_pending:
                db.update_field(o['id'], 'dispatch_stage1_at', ts)
            st.success(f"Stamped {len(s1_pending)} order(s).")
            st.rerun()

st.divider()

# ---- Stage 2: Hub -> Zone landmark (per-zone bulk) ----
st.subheader("🛵 Stage 2 — Hub → Zone landmark")
st.caption("After boxes arrive at the central hub and are sorted by zone, mark each zone as it heads out to its landmark.")

# Group orders by zone_id (custom) and fall back to pincode-zone label
custom_zone_lookup = {z['id']: z for z in zones}

groups = {}
for o in orders:
    if o['status'] == 'Cancelled':
        continue
    if not o.get('dispatch_stage1_at'):
        continue  # not yet at hub
    if o.get('dispatch_stage2_at'):
        continue  # already shipped to zone
    if o.get('zone_id') and o['zone_id'] in custom_zone_lookup:
        z = custom_zone_lookup[o['zone_id']]
        key = (z['code'], z['name'])
    else:
        key = ('—', o.get('zone') or 'Unknown')
    groups.setdefault(key, []).append(o)

if not groups:
    st.success("No orders waiting at the hub.")
else:
    for (code, name), olist in sorted(groups.items()):
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            with c1:
                st.markdown(f"**{code} · {name}** — {len(olist)} order(s) · {sum(o['total_kg'] for o in olist):.1f} KG")
                with st.expander("Show orders"):
                    st.dataframe(pd.DataFrame([{
                        'id': o['id'], 'box': o.get('box_code') or '—',
                        'name': o['name'], 'phone': o['phone'],
                        'kg': o['total_kg'], 'mode': o['delivery_mode'],
                    } for o in olist]), hide_index=True, use_container_width=True)
            with c2:
                if st.button(f"🛵 Mark dispatched", key=f"s2_{code}_{name}", type='primary'):
                    ts = now_iso()
                    for o in olist:
                        db.update_field(o['id'], 'dispatch_stage2_at', ts)
                    st.success(f"Stamped {len(olist)} orders for {code or name}.")
                    st.rerun()

st.divider()

# ---- Stage 3: Landmark -> Door (Porter, per-order) ----
st.subheader("🏠 Stage 3 — Landmark → Door (Porter)")
st.caption("Only orders set to Door (Porter). Mark each as it leaves with Porter.")

s3_candidates = [
    o for o in orders
    if o.get('delivery_mode') == 'Door (Porter)'
    and o.get('dispatch_stage2_at')
    and not o.get('dispatch_stage3_at')
    and o['status'] != 'Cancelled'
]
if not s3_candidates:
    st.info("No Porter-mode orders ready at landmarks right now.")
else:
    for o in s3_candidates:
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 2, 1])
            with c1:
                st.markdown(f"**#{o['id']} {o['name']}** — `{o['phone']}` · box `{o.get('box_code') or '—'}`")
                st.caption((o['address'] or '')[:120])
            with c2:
                st.caption(f"{o['total_kg']:g} KG · ₹{o['total_amount']:.0f}")
                if o['gmap_link']:
                    st.markdown(f"[🗺️ Map]({o['gmap_link']})")
            with c3:
                if st.button("🛵 Out for Porter", key=f"s3_{o['id']}", type='primary'):
                    ts = now_iso()
                    db.update_fields(o['id'], {
                        'dispatch_stage3_at': ts,
                        'status': 'Out for Delivery',
                    })
                    st.rerun()

st.divider()

# ---- Mark delivered ----
st.subheader("✅ Mark delivered")
ready = [o for o in orders if o['status'] == 'Out for Delivery']
pickup_ready = [o for o in orders if o.get('delivery_mode') == 'Pickup' and o.get('dispatch_stage2_at') and o['status'] not in ('Delivered', 'Cancelled')]
all_ready = list({o['id']: o for o in (ready + pickup_ready)}.values())
if not all_ready:
    st.info("Nothing pending delivery confirmation.")
else:
    for o in all_ready:
        c1, c2 = st.columns([4, 1])
        with c1:
            st.markdown(f"**#{o['id']} {o['name']}** · {o['delivery_mode']} · box `{o.get('box_code') or '—'}` · {o['zone']}")
        with c2:
            if st.button("✅ Delivered", key=f"deliv_{o['id']}"):
                db.update_field(o['id'], 'status', 'Delivered')
                st.rerun()
