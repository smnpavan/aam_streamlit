"""Zonal delivery — group orders by custom zone with landmarks; bulk dispatch + WA links."""
from datetime import datetime
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import whatsapp_link

st.set_page_config(page_title="Zonal Delivery", page_icon="🛵", layout="wide")
st.title("🛵 Zonal pickup / delivery planner")

db.init_db()
orders = db.fetch_all()
zones = db.list_zones()
if not orders:
    st.info("No orders yet.")
    st.stop()

now_iso = lambda: datetime.now().isoformat(timespec='minutes')
zone_lookup = {z['id']: z for z in zones}
landmark_lookup = {lm['id']: lm for z in zones for lm in z['landmarks']}

df = pd.DataFrame(orders)

c1, c2 = st.columns(2)
region_filter = c1.radio("Region", ["Bangalore only", "Outside Bangalore", "Both"])
status_filter = c2.multiselect(
    "Status",
    sorted(df['status'].unique()),
    default=[s for s in ['Pending', 'Packed', 'Out for Delivery'] if s in df['status'].unique()],
)
if region_filter == "Bangalore only":
    df = df[df['region'] == 'bangalore']
elif region_filter == "Outside Bangalore":
    df = df[df['region'] == 'outside']
df = df[df['status'].isin(status_filter)]

if df.empty:
    st.info("No orders match the filters.")
    st.stop()

# Group: prefer custom zone_id, else fall back to pincode-zone label
def group_key(o):
    if o.get('zone_id') and o['zone_id'] in zone_lookup:
        z = zone_lookup[o['zone_id']]
        return ('custom', z['id'], f"{z['code']} · {z['name']}")
    return ('auto', None, o.get('zone') or 'Unknown')

st.success(f"**{len(df)}** orders in scope")

st.subheader("📣 Pickup announcement template")
ann_template = (
    "Hi {name}! 🥭 Your mango order ({varieties}, total {kg} KG · ₹{amount:.0f}) is ready. "
    "I'll be at {landmark} today around _[time]_. Please pick up your order, or reply 'PORTER' "
    "if you'd like door delivery via Porter. Thanks!"
)
template = st.text_area(
    "Use {name}, {varieties}, {kg}, {amount}, {landmark}, {zone}",
    ann_template, height=110,
)

st.divider()

groups = {}
for _, o in df.iterrows():
    key = group_key(o)
    groups.setdefault(key, []).append(o)

from lib.utils import variety_summary

for key, olist in sorted(groups.items(), key=lambda kv: kv[0][2]):
    kind, zid, label = key
    z = zone_lookup.get(zid)
    pickup = sum(1 for o in olist if o['delivery_mode'] == 'Pickup')
    porter = sum(1 for o in olist if o['delivery_mode'] == 'Door (Porter)')
    total_kg = sum(o['total_kg'] for o in olist)
    total_amt = sum(o['total_amount'] for o in olist)
    header = f"📍 {label} — {len(olist)} order(s) · {total_kg:.1f} KG · ₹ {total_amt:,.0f} · 🚶 {pickup} pickup / 🛵 {porter} porter"

    with st.expander(header, expanded=False):
        if z:
            if z['landmarks']:
                lm_txt = ' · '.join(f"**{lm['name']}** ({lm['address']})" if lm['address'] else f"**{lm['name']}**" for lm in z['landmarks'])
                st.caption(f"Landmarks: {lm_txt}")
            else:
                st.caption("⚠️ No landmarks set for this zone — add one in 🗺️ Zones Setup.")

        # Bulk dispatch buttons
        cb1, cb2, cb3 = st.columns(3)
        with cb1:
            if st.button(f"🚜 Mark Stage 1 (Farm→Hub) for {len(olist)} orders", key=f"s1_{label}"):
                ts = now_iso()
                for o in olist:
                    db.update_field(o['id'], 'dispatch_stage1_at', ts)
                st.rerun()
        with cb2:
            if st.button(f"🛵 Mark Stage 2 (Hub→Landmark)", key=f"s2_{label}"):
                ts = now_iso()
                for o in olist:
                    db.update_field(o['id'], 'dispatch_stage2_at', ts)
                st.rerun()
        with cb3:
            if st.button(f"📣 Mark all 'pickup announcement sent'", key=f"wa_{label}"):
                ts = now_iso()
                for o in olist:
                    db.update_field(o['id'], 'wa_pickup_sent_at', ts)
                st.rerun()

        for o in olist:
            o = dict(o)  # row series -> dict-like
            lm_id = o.get('landmark_id')
            lm = landmark_lookup.get(lm_id)
            lm_name = lm['name'] if lm else (z['landmarks'][0]['name'] if z and z['landmarks'] else 'pickup point')
            wa_msg = template.format(
                name=o['name'] or 'there',
                varieties=variety_summary(o),
                kg=o['total_kg'],
                amount=o['total_amount'],
                landmark=lm_name,
                zone=label,
            )
            wa = whatsapp_link(o['phone'], wa_msg)
            with st.container(border=True):
                cc1, cc2, cc3, cc4 = st.columns([3, 2, 2, 1])
                with cc1:
                    st.markdown(f"**#{o['id']} {o['name']}** · box `{o.get('box_code') or '—'}` · `{o['status']}` · {o['delivery_mode']}")
                    st.caption(variety_summary(o))
                    st.caption((o['address'] or '')[:120])
                    if o.get('special_instructions'):
                        st.caption(f"📌 {o['special_instructions']}")
                with cc2:
                    st.caption(f"{o['phone']} · {o['total_kg']:g} KG · ₹{o['total_amount']:.0f}")
                    if o['gmap_link']:
                        st.markdown(f"[🗺️ Map]({o['gmap_link']})")
                    if z and len(z['landmarks']) > 1:
                        opts = {l['id']: l['name'] for l in z['landmarks']}
                        cur = lm_id if lm_id in opts else list(opts)[0]
                        new_lm = st.selectbox(
                            "Landmark", list(opts.keys()),
                            format_func=lambda i: opts[i],
                            index=list(opts.keys()).index(cur) if cur in opts else 0,
                            key=f"lm_pick_{o['id']}",
                            label_visibility='collapsed',
                        )
                        if new_lm != lm_id:
                            db.update_field(o['id'], 'landmark_id', new_lm)
                with cc3:
                    if wa:
                        st.markdown(f"[📱 WhatsApp pickup msg]({wa})")
                    if o.get('wa_pickup_sent_at'):
                        st.caption(f"📤 Sent: {o['wa_pickup_sent_at']}")
                with cc4:
                    sent_label = "✅ Sent" if not o.get('wa_pickup_sent_at') else "↻"
                    if st.button(sent_label, key=f"wapk_{o['id']}"):
                        db.update_field(o['id'], 'wa_pickup_sent_at', now_iso())
                        st.rerun()

        # Per-zone CSV
        zcsv = pd.DataFrame([{
            'id': o['id'], 'box': o.get('box_code'), 'name': o['name'], 'phone': o['phone'],
            'address': o['address'], 'gmap': o['gmap_link'],
            'kg': o['total_kg'], 'amount': o['total_amount'],
            'mode': o['delivery_mode'], 'status': o['status'],
            'instructions': o['special_instructions'],
        } for o in olist])
        safe = label.replace(' ', '_').replace('/', '_').replace('·', '').replace('-', '_')
        st.download_button(
            f"⬇️ CSV for this zone",
            zcsv.to_csv(index=False).encode('utf-8'),
            f"zone_{safe}.csv",
            "text/csv",
            key=f"csv_{label}",
        )
