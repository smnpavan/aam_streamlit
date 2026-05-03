"""Excel -> SQLite import. Maps Google Forms column headers to schema fields."""
import pandas as pd
from .utils import (
    parse_kg, normalize_phone, parse_pincode, is_bangalore, get_zone, calculate_total,
    is_six_plus, VARIETY_KEYS, RAW_KEY,
)
from .db import upsert_order, init_db


def _match_column(col: str) -> str:
    c = col.strip().lower()
    if 'imampasand' in c:
        return 'imampasand'
    if 'karnataka alphonso' in c or ('karnataka' in c and 'alphonso' in c):
        return 'karnataka_alphonso'
    if 'classic alphonso' in c or 'badami (classic' in c or ('classic' in c and 'alphonso' in c):
        return 'classic_alphonso'
    if 'mallika' in c:
        return 'mallika'
    if 'banganapalli' in c:
        return 'banganapalli'
    if 'rajapuri' in c:
        return 'rajapuri'
    if 'pincode' in c or 'pin code' in c or c == 'pin':
        return 'pincode'
    if 'google map' in c or 'gmap' in c or 'maps link' in c:
        return 'gmap_link'
    if 'special instructions' in c or 'comments' in c or 'instructions' in c:
        return 'special_instructions'
    if 'address' in c:
        return 'address'
    if 'phone' in c or 'whatsapp' in c or 'mobile' in c:
        return 'phone'
    if 'email' in c:
        return 'email'
    if c == 'name' or c.startswith('name '):
        return 'name'
    if 'timestamp' in c or 'time stamp' in c:
        return 'timestamp'
    return ''


def load_excel(path) -> dict:
    init_db()
    df = pd.read_excel(path)
    rename = {}
    for col in df.columns:
        target = _match_column(str(col))
        if target:
            rename[col] = target
    df = df.rename(columns=rename)

    inserted = updated = skipped = 0
    for _, raw in df.iterrows():
        record = build_record(raw.to_dict())
        if record is None:
            skipped += 1
            continue
        result = upsert_order(record)
        if result == 'inserted':
            inserted += 1
        else:
            updated += 1
    return {
        'inserted': inserted,
        'updated': updated,
        'total': inserted + updated,
        'skipped': skipped,
    }


def build_record(raw: dict) -> dict:
    timestamp_v = raw.get('timestamp', '')
    timestamp = '' if pd.isna(timestamp_v) else str(timestamp_v)
    email_v = raw.get('email', '')
    email = '' if pd.isna(email_v) else str(email_v).strip()
    if not email and not timestamp:
        return None
    order_key = f'{timestamp}|{email}'

    address_v = raw.get('address', '')
    address = '' if pd.isna(address_v) else str(address_v).strip()
    pincode = parse_pincode(raw.get('pincode'), address)

    name_v = raw.get('name', '')
    gmap_v = raw.get('gmap_link', '')
    inst_v = raw.get('special_instructions', '')

    record = {
        'order_key': order_key,
        'timestamp': timestamp,
        'email': email,
        'name': '' if pd.isna(name_v) else str(name_v).strip(),
        'phone': normalize_phone(raw.get('phone')),
        'address': address,
        'gmap_link': '' if pd.isna(gmap_v) else str(gmap_v).strip(),
        'special_instructions': '' if pd.isna(inst_v) else str(inst_v).strip(),
        'pincode': pincode,
        'region': 'bangalore' if is_bangalore(pincode) else ('outside' if pincode else 'unknown'),
        'zone': get_zone(pincode),
    }

    has_six_plus = 0
    for k in VARIETY_KEYS:
        v = raw.get(k)
        raw_str = '' if (v is None or (isinstance(v, float) and v != v)) else str(v).strip()
        record[k] = parse_kg(v)
        record[RAW_KEY(k)] = raw_str
        if is_six_plus(raw_str):
            has_six_plus = 1
    record['has_six_plus'] = has_six_plus

    record['total_kg'] = sum(record[k] for k in VARIETY_KEYS)
    record['total_amount'] = calculate_total(record)
    return record
