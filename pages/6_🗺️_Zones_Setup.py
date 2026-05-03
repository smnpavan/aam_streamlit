"""Zones setup: create zones, assign pincodes, manage landmarks."""
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import BLR_PINCODE_AREAS

st.set_page_config(page_title="Zones Setup", page_icon="🗺️", layout="wide")
st.title("🗺️ Custom delivery zones")

st.caption(
    "Group multiple pincodes into one zone (e.g. 'East Bangalore' covers 560037, 560038, 560048). "
    "Each zone gets a code (Z01, Z02…) used in box labels. Add one or more landmarks per zone — "
    "the place(s) where you'll be available for pickup."
)

db.init_db()

# ---- All known pincodes (from existing orders + BLR map) ----
orders = db.fetch_all()
order_pins = sorted({o['pincode'] for o in orders if o['pincode']})

# ---- Create new zone ----
st.subheader("➕ Create a new zone")
with st.form("new_zone"):
    c1, c2 = st.columns([1, 3])
    with c1:
        new_code = st.text_input("Code (auto if blank)", placeholder="Z01")
    with c2:
        new_name = st.text_input("Zone name", placeholder="East Bangalore")
    new_notes = st.text_area("Notes (optional)", placeholder="Indiranagar, HAL, Marathahalli, Hoodi", height=70)
    if st.form_submit_button("Create zone", type='primary'):
        if not new_name.strip():
            st.error("Zone name is required.")
        else:
            try:
                zid = db.create_zone(new_name.strip(), code=new_code.strip() or None, notes=new_notes.strip())
                st.success(f"Created zone #{zid}.")
                st.rerun()
            except Exception as e:
                st.error(f"Could not create: {e}")

st.divider()

# ---- Existing zones ----
zones = db.list_zones()
if not zones:
    st.info("No zones created yet. Create one above to get started.")
    st.stop()

# Map pincode -> zone for "unassigned" listing
assigned_pins = {p for z in zones for p in z['pincodes']}
unassigned = [p for p in order_pins if p not in assigned_pins]

with st.expander(f"📍 Pincodes from your orders not yet in any zone ({len(unassigned)})"):
    if unassigned:
        rows = [{
            'Pincode': p,
            'Area': BLR_PINCODE_AREAS.get(p, '—'),
            'Orders': sum(1 for o in orders if o['pincode'] == p),
        } for p in unassigned]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        st.success("All order pincodes are mapped to a zone.")

st.subheader("Manage zones")

for z in zones:
    n_orders = sum(1 for o in orders if o['pincode'] in z['pincodes'])
    with st.expander(
        f"**{z['code']} · {z['name']}** — {len(z['pincodes'])} pincode(s) · {len(z['landmarks'])} landmark(s) · {n_orders} order(s)",
        expanded=False,
    ):
        # Edit name / notes
        with st.form(f"edit_zone_{z['id']}"):
            new_name = st.text_input("Name", z['name'], key=f"name_{z['id']}")
            new_notes = st.text_area("Notes", z['notes'] or '', key=f"notes_{z['id']}", height=60)
            cc1, cc2 = st.columns([1, 4])
            with cc1:
                save = st.form_submit_button("Save")
            with cc2:
                if st.form_submit_button("🗑️ Delete this zone (orders will be unlinked)", type='secondary'):
                    db.delete_zone(z['id'])
                    st.warning(f"Deleted zone {z['code']}.")
                    st.rerun()
            if save:
                db.update_zone(z['id'], name=new_name, notes=new_notes)
                st.success("Saved.")
                st.rerun()

        # ---- Pincodes ----
        st.markdown("**Pincodes in this zone**")
        if z['pincodes']:
            cols = st.columns(min(6, len(z['pincodes'])))
            for i, p in enumerate(z['pincodes']):
                with cols[i % len(cols)]:
                    area = BLR_PINCODE_AREAS.get(p, '')
                    if st.button(f"❌ {p}\n{area}", key=f"rm_{z['id']}_{p}", help="Remove from zone"):
                        db.remove_pincode_from_zone(z['id'], p)
                        st.rerun()
        else:
            st.caption("No pincodes assigned yet.")

        # Add pincodes (multi-select from unassigned + free-form)
        with st.form(f"addpin_{z['id']}"):
            available = [p for p in order_pins if p not in z['pincodes']]
            opts = []
            for p in available:
                area = BLR_PINCODE_AREAS.get(p, '')
                already = ''
                for zo in zones:
                    if p in zo['pincodes']:
                        already = f" (in {zo['code']})"
                opts.append((p, f"{p} · {area or '—'}{already}"))
            picked = st.multiselect(
                "Add pincodes from existing orders",
                options=[v for v, _ in opts],
                format_func=lambda v: dict(opts).get(v, v),
                key=f"pick_{z['id']}",
            )
            free = st.text_input("…or type pincodes (comma/space separated)", key=f"free_{z['id']}")
            if st.form_submit_button("Add to zone"):
                added = 0
                for p in picked:
                    db.add_pincode_to_zone(z['id'], p)
                    added += 1
                for tok in [t.strip() for t in free.replace(',', ' ').split() if t.strip()]:
                    if len(tok) == 6 and tok.isdigit():
                        db.add_pincode_to_zone(z['id'], tok)
                        added += 1
                if added:
                    st.success(f"Added {added} pincode(s).")
                    st.rerun()

        # ---- Landmarks ----
        st.markdown("**Landmarks (pickup spots)**")
        for lm in z['landmarks']:
            with st.form(f"lm_{lm['id']}"):
                cc1, cc2, cc3 = st.columns([2, 4, 1])
                with cc1:
                    lname = st.text_input("Name", lm['name'], key=f"lname_{lm['id']}", label_visibility='collapsed')
                with cc2:
                    laddr = st.text_input("Address", lm['address'] or '', key=f"laddr_{lm['id']}", label_visibility='collapsed', placeholder="Address / corner")
                with cc3:
                    save_lm = st.form_submit_button("💾")
                    del_lm = st.form_submit_button("🗑️")
                if save_lm:
                    db.update_landmark(lm['id'], name=lname, address=laddr)
                    st.success("Saved landmark.")
                    st.rerun()
                if del_lm:
                    db.delete_landmark(lm['id'])
                    st.rerun()

        with st.form(f"new_lm_{z['id']}"):
            cc1, cc2, cc3 = st.columns([2, 4, 1])
            with cc1:
                lname_new = st.text_input("New landmark name", key=f"newlm_n_{z['id']}", placeholder="e.g. HAL Metro")
            with cc2:
                laddr_new = st.text_input("Address / corner", key=f"newlm_a_{z['id']}", placeholder="Where you'll wait")
            with cc3:
                if st.form_submit_button("➕ Add"):
                    if lname_new.strip():
                        db.add_landmark(z['id'], lname_new.strip(), laddr_new.strip())
                        st.rerun()

st.divider()

if st.button("🔄 Re-link all orders to zones (recommended after editing pincodes)", type='primary'):
    db.reassign_orders_by_pincode()
    st.success("Orders reassigned. Box codes generated where missing.")
    st.rerun()
