"""Missing-info follow-up: WhatsApp wa.me links, mark sent, downloadable CSV."""
from datetime import datetime
import streamlit as st
import pandas as pd

from lib import db
from lib.utils import whatsapp_link, missing_info_fields, normalize_phone

st.set_page_config(page_title="Missing Info", page_icon="📞", layout="wide")
st.title("📞 Follow up on incomplete orders")

db.init_db()
orders = db.fetch_all()
if not orders:
    st.info("No orders yet.")
    st.stop()

st.subheader("WhatsApp message template")
default_template = (
    "Hi {name}! 🥭 Thanks for pre-ordering mangoes with us. "
    "We need a couple of details to plan your delivery: {missing}. "
    "Could you please share these whenever convenient? Thank you!"
)
template = st.text_area("Edit message ({name} and {missing})", default_template, height=110)

incomplete = []
for o in orders:
    miss = missing_info_fields(o)
    if not miss:
        continue
    o = dict(o)
    o['missing'] = ', '.join(miss)
    o['phone_norm'] = normalize_phone(o.get('phone', ''))
    msg = template.format(name=(o.get('name') or 'there'), missing=o['missing'])
    o['wa_link'] = whatsapp_link(o.get('phone', ''), msg)
    incomplete.append(o)

if not incomplete:
    st.success("🎉 All orders have full delivery info.")
    st.stop()

st.write(f"Found **{len(incomplete)}** order(s) needing follow-up.")

choice = st.radio(
    "Filter",
    ["Any missing field", "Pincode missing", "Gmap missing", "Address too short", "Phone missing", "Not yet contacted"],
    horizontal=True,
)
if choice == "Pincode missing":
    incomplete = [o for o in incomplete if 'pincode' in o['missing']]
elif choice == "Gmap missing":
    incomplete = [o for o in incomplete if 'Google Maps link' in o['missing']]
elif choice == "Address too short":
    incomplete = [o for o in incomplete if 'detailed address' in o['missing']]
elif choice == "Phone missing":
    incomplete = [o for o in incomplete if 'phone number' in o['missing']]
elif choice == "Not yet contacted":
    incomplete = [o for o in incomplete if not o.get('wa_missing_info_sent_at')]

st.divider()

c_bulk1, c_bulk2 = st.columns([1, 5])
with c_bulk1:
    if st.button("✅ Mark ALL above as sent", help="Stamp 'sent now' on all visible rows"):
        ts = datetime.now().isoformat(timespec='minutes')
        for o in incomplete:
            db.update_field(o['id'], 'wa_missing_info_sent_at', ts)
        st.rerun()

st.subheader("📱 WhatsApp links")
for o in incomplete:
    sent = o.get('wa_missing_info_sent_at')
    with st.container(border=True):
        c1, c2, c3 = st.columns([3, 2, 1])
        with c1:
            st.markdown(f"**#{o['id']} {o['name']}** &nbsp;·&nbsp; `{o['phone']}`")
            st.caption(f"Missing: **{o['missing']}**")
            if o.get('address'):
                st.caption((o['address'] or '')[:140])
            if sent:
                st.caption(f"📤 Sent: {sent}")
            else:
                st.caption("📭 Not yet sent")
        with c2:
            if o['wa_link']:
                st.markdown(f"[📱 Open WhatsApp]({o['wa_link']})")
            else:
                st.caption("⚠️ No phone number")
        with c3:
            label = "✅ Mark sent" if not sent else "↻ Re-stamp"
            if st.button(label, key=f"sent_{o['id']}"):
                db.update_field(o['id'], 'wa_missing_info_sent_at', datetime.now().isoformat(timespec='minutes'))
                st.rerun()

st.divider()

# CSV export
st.subheader("⬇️ Export CSV")
export_rows = []
for o in incomplete:
    pn = o['phone_norm']
    e164 = ('91' + pn) if len(pn) == 10 else pn
    export_rows.append({
        'order_id': o['id'],
        'name': o['name'], 'phone': o['phone'], 'phone_e164': e164,
        'missing': o['missing'],
        'whatsapp_link': o['wa_link'],
        'last_contacted': o.get('wa_missing_info_sent_at') or '',
        'email': o.get('email', ''),
        'address': o.get('address', ''),
    })
exp_df = pd.DataFrame(export_rows)
csv_bytes = exp_df.to_csv(index=False).encode('utf-8')
st.download_button("Download missing_info_followups.csv", csv_bytes, "missing_info_followups.csv", "text/csv")
st.dataframe(exp_df, hide_index=True, use_container_width=True)
