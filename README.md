# Mango Orders — Streamlit dashboard

A local web app to manage your mango pre-orders end-to-end:
import Google-Forms responses, follow up with customers who left fields blank,
plan zonal pickup runs, generate packing labels with box codes, track each
order through three dispatch stages, and confirm exact KG for the
"6 KG or More" responses.

## Quick start (Windows)

1. Install Python 3.10+ from https://python.org if you don't have it.
2. Double-click **`run.bat`** — it installs deps on first run and opens the app
   at http://localhost:8501.

If you prefer the terminal:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Pages

| Page | What it does |
|------|--------------|
| 🥭 **Home** | KPIs (orders / KG / ₹), action-required counts (6KG+ to confirm, missing pincode/gmap, unassigned pincodes), status chart, dispatch progress, KG by variety, zonal split |
| 📋 **Orders** | Filterable table; **per-order variety breakdown** column ("Imampasand 3KG, KA Alphonso 2KG"); inline status & delivery-mode edit; per-order detail editor including per-variety KG editing |
| 📞 **Missing Info** | Customers missing pincode / gmap / address / phone — pre-filled WhatsApp links; **Mark sent** per order or in bulk; "not yet contacted" filter; CSV export with last-contacted timestamp |
| 📦 **Packing** | Total KG to source per variety; per-order printable labels with **box code** in the corner |
| 🛵 **Zonal Delivery** | Orders grouped by your custom zones (with landmarks); landmark picker per order if zone has multiple; pickup-announcement WhatsApp links with `Mark sent`; **bulk Stage-1 / Stage-2 / pickup-WA buttons** per zone |
| 📥 **Import** | Upload / re-upload Google Forms `.xlsx`; auto re-links zones and generates new box codes |
| 🗺️ **Zones Setup** | Create zones (auto codes Z01, Z02…); add pincodes (multi-select from your orders, or free-form); add multiple landmarks per zone; one-click Re-link to apply changes |
| 🔢 **Confirm 6 KG+** | Lists customers who chose "6 KG or More" per variety; pre-filled WhatsApp message asking exact KG; **Mark sent**; numeric inputs to record their reply — recomputes total KG and ₹, locks the order from being overwritten on re-import |
| 🚚 **Dispatch** | Three stages: **Farm → Hub** (bulk for all pending), **Hub → Zone landmark** (bulk per zone), **Landmark → Door** (per-Porter order). Plus a "mark delivered" section. |

## Re-import safety

When you re-import the same `.xlsx` (e.g. the Google Forms export grew):

- **Always preserved**: status, delivery_mode, notes, all WhatsApp-sent
  timestamps, all dispatch stage timestamps, zone/landmark assignment, box code.
- **Variety KG protected after 6KG+ confirm**: once you save an exact KG on
  the 🔢 Confirm 6 KG+ page, that order is `kg_locked=1` and the form's
  "6 KG or More" no longer overwrites it.
- **Form-edited fields update**: address, phone, gmap, pincode, special
  instructions all refresh from the latest export.

## Zones & box codes

- Zones get auto codes (`Z01`, `Z02`, …) — you can override the code when
  creating one.
- Each pincode belongs to at most one zone (assigning to a new zone moves it).
- Landmarks: as many as you want per zone (e.g. "HAL Metro", "Hoodi
  Junction" both for `East Bangalore`). Pick one per order, or default to
  the zone's first landmark.
- Box codes are auto-assigned per zone: `Z01-001`, `Z01-002`… in order of
  creation. They show on packing labels and dispatch lists for sortation.

## Dispatch stages

1. **Farm → Bangalore hub** — when boxes leave your farm. Marked in bulk on
   the Dispatch page (one click stamps all pending).
2. **Hub → Zone landmark** — once boxes are sorted by zone code at the hub.
   Marked in bulk per zone.
3. **Landmark → Door (Porter)** — only for orders set to **Door (Porter)**.
   Marked per order on the Dispatch page; auto-sets status to *Out for
   Delivery*.

You can override any stage per order from the Orders page or do bulk
operations from the 🛵 Zonal Delivery page or the 🚚 Dispatch page.

## Pricing

Edit `lib/utils.py` → `PRICES` to change prices per KG. Order totals are
recomputed on import.

## DB location

Data lives at `~/.mango_orders/orders.db` (i.e. `C:\Users\smnpa\.mango_orders\orders.db`).
**Not** inside OneDrive — OneDrive's sync corrupts SQLite. Override with
`MANGO_DB_PATH=C:\path\to\file.db` if you want it elsewhere.

To back up: copy that one file.

## Files

```
mango_orders/
├── app.py                          # Home / Dashboard
├── pages/
│   ├── 1_📋_Orders.py
│   ├── 2_📞_Missing_Info.py
│   ├── 3_📦_Packing.py
│   ├── 4_🛵_Zonal_Delivery.py
│   ├── 5_📥_Import.py
│   ├── 6_🗺️_Zones_Setup.py        # NEW: create zones with pincodes & landmarks
│   ├── 7_🔢_Confirm_6KG.py         # NEW: confirm exact KG for "6 KG or More"
│   └── 8_🚚_Dispatch.py            # NEW: 3-stage dispatch tracker
├── lib/
│   ├── utils.py                    # pricing, zones, parsers, WA links, 6KG+ helpers
│   ├── db.py                       # SQLite + zones tables + idempotent migrations
│   └── data_loader.py              # Excel column mapper (+ raw form strings)
├── requirements.txt
├── run.bat                         # Windows launcher
└── README.md
```
