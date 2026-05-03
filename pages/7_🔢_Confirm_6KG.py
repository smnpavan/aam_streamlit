"""6 KG or More — confirm exact KG with the customer, update the order."""
import streamlit as st
from datetime import datetime
import pandas as pd

from lib import db
from lib.utils import (
    whatsapp_link, six_plus_varieties, VARIETY_DISPLAY, calculate_total, RAW_KEY,
)

st.set_page_config(page_title="Confirm 6 KG+", page_icon="🔢", layout="wide")
st.title("🔢 Confirm exact KG (6 KG or More)")

st.caption(
    "Customers who selected '6 KG or More' need to tell us the exact KG. "
    "Send them a WhatsApp message, then enter the number they reply with — "
    "the order's total KG and ₹ recompute automatically."
)

db.init_db()
orders = db.fetch_all()

pending = [o for o in orders if o['has_six_plus']]
if not pending:
    st.success("🎉 No 6KG+ orders pending confirmation.")
    st.stop()

st.subheader("✉️ WhatsApp message template")
default_msg = (
    "Hi {name}! 🥭 Thanks for your pre-order. You selected '6 KG or More' for "
    "{varieties}. Could you please share the exact KG you'd like for each? "
    "Thank you!"
)
template = st.text_area(
    "Edit template (uses {name} and {varieties})",
    default_msg,
    height=110,
)

st.divider()

for o in pending:
    sp = six_plus_varieties(o)
    var_display = ', '.join(VARIETY_DISPLAY[k] for k in sp)
    msg = template.format(name=o.get('name') or 'there', varieties=var_display)
    wa = whatsapp_link(o['phone'], msg)
    sent_at = o.get('wa_six_plus_sent_at') or ''

    with st.container(border=True):
        c1, c2 = st.columns([3, 2])
        with c1:
            st.markdown(f"**#{o['id']} · {o['name']}** &nbsp;·&nbsp; `{o['phone']}` &nbsp;·&nbsp; {o['zone']}")
            st.caption(f"6KG+ varieties: **{var_display}**")
            if sent_at:
                st.caption(f"📤 Last asked: {sent_at}")
            else:
                st.caption("📭 Not yet asked")
        with c2:
            cb1, cb2 = st.columns(2)
            with cb1:
                if wa:
                    st.markdown(f"[📱 Send via WhatsApp]({wa})")
                else:
                    st.caption("⚠️ no phone")
            with cb2:
                if st.button("✅ Mark sent", key=f"sent_{o['id']}"):
                    db.update_field(o['id'], 'wa_six_plus_sent_at', datetime.now().isoformat(timespec='minutes'))
                    st.rerun()

        # Per-variety exact-KG entry
        with st.form(f"confirm_{o['id']}"):
            st.markdown("**Enter the exact KG they replied with:**")
            new_vals = {}
            cols = st.columns(min(len(sp), 4) or 1)
            for i, k in enumerate(sp):
                with cols[i % len(cols)]:
                    new_vals[k] = st.number_input(
                        VARIETY_DISPLAY[k],
                        min_value=0.0, max_value=100.0, step=0.5,
                        value=max(6.0, float(o.get(k) or 0)),
                        key=f"nv_{o['id']}_{k}",
                    )
            if st.form_submit_button("💾 Save exact KG and clear flag", type='primary'):
                updates = {}
                for k, v in new_vals.items():
                    updates[k] = float(v)
                    # Clear the raw '6 KG or More' marker
                    updates[RAW_KEY(k)] = f'{v:g} KG (confirmed)'
                # Recompute totals
                merged = dict(o)
                merged.update(updates)
                total_kg = sum(merged.get(k) or 0 for k in VARIETY_DISPLAY.keys())
                updates['total_kg'] = total_kg
                updates['total_amount'] = calculate_total(merged)
                # Clear has_six_plus only if no other variety still flagged
                still = [k for k in VARIETY_DISPLAY if k not in sp and any(c in str(o.get(RAW_KEY(k), '')).lower() for c in ['6 kg or more', '6+'])]
                updates['has_six_plus'] = 1 if still else 0
                updates['kg_locked'] = 1  # protect from re-import overwrite
                db.update_fields(o['id'], updates)
                st.success(f"Updated #{o['id']}: total {total_kg:g} KG · ₹{updates['total_amount']:.0f}")
                st.rerun()
