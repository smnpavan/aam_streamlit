"""Import page: upload Google Forms .xlsx; safe to re-run (preserves status / WA / dispatch fields)."""
import tempfile
import streamlit as st

from lib import data_loader, db

st.set_page_config(page_title="Import", page_icon="📥", layout="wide")
st.title("📥 Import orders from Excel")

st.markdown(
    """
Upload the Google Forms response export (`.xlsx`).

**Re-importing is safe.** Existing orders are matched by **timestamp + email**:

- New responses are added.
- Edited responses overwrite address / phone / quantities.
- Your **status, delivery mode, notes, WhatsApp-sent timestamps, dispatch stages, zone & landmark assignment, box code** are preserved.

After importing new orders, click **Re-link orders to zones** below to drop them into their zone.
"""
)

f = st.file_uploader("Choose .xlsx", type=['xlsx', 'xls'])

col1, col2 = st.columns(2)
with col1:
    if f:
        if st.button("🚀 Import now", type='primary'):
            with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
                tmp.write(f.read())
                tmp_path = tmp.name
            try:
                result = data_loader.load_excel(tmp_path)
                st.success(
                    f"✅ Imported! Inserted: {result['inserted']} · "
                    f"Updated: {result['updated']} · Skipped: {result['skipped']}"
                )
                # Auto-reassign zones for new orders
                db.reassign_orders_by_pincode()
                st.info("Re-linked all orders to zones (and generated box codes for new ones).")
            except Exception as e:
                st.error(f"Import failed: {e}")
                st.exception(e)

with col2:
    db.init_db()
    n = len(db.fetch_all())
    st.metric("Orders currently in DB", n)
    if n > 0:
        if st.button("🔄 Re-link orders to zones"):
            db.reassign_orders_by_pincode()
            st.success("Done.")
            st.rerun()
        with st.expander("⚠️ Danger zone — clear all orders"):
            confirm = st.text_input("Type DELETE to confirm")
            if st.button("Clear database") and confirm == "DELETE":
                with db.get_conn() as conn:
                    conn.execute("DELETE FROM orders")
                st.success("All orders cleared.")
                st.rerun()
