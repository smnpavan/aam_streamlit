"""SQLite layer: schema, migrations, CRUD for orders + zones."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

# Default DB lives outside any cloud-sync folder (OneDrive/Dropbox/Drive
# corrupt SQLite files mid-write). Override via MANGO_DB_PATH env.
_default_db = Path.home() / '.mango_orders' / 'orders.db'
DB_PATH = Path(os.environ.get('MANGO_DB_PATH', _default_db))


ORDERS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_key TEXT UNIQUE,
    timestamp TEXT,
    email TEXT,
    name TEXT,
    phone TEXT,
    imampasand REAL DEFAULT 0,
    karnataka_alphonso REAL DEFAULT 0,
    classic_alphonso REAL DEFAULT 0,
    mallika REAL DEFAULT 0,
    banganapalli REAL DEFAULT 0,
    rajapuri REAL DEFAULT 0,
    imampasand_raw TEXT DEFAULT '',
    karnataka_alphonso_raw TEXT DEFAULT '',
    classic_alphonso_raw TEXT DEFAULT '',
    mallika_raw TEXT DEFAULT '',
    banganapalli_raw TEXT DEFAULT '',
    rajapuri_raw TEXT DEFAULT '',
    has_six_plus INTEGER DEFAULT 0,
    total_kg REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    address TEXT,
    gmap_link TEXT,
    special_instructions TEXT,
    pincode TEXT,
    region TEXT,
    zone TEXT,
    zone_id INTEGER,
    landmark_id INTEGER,
    box_code TEXT DEFAULT '',
    status TEXT DEFAULT 'Pending',
    delivery_mode TEXT DEFAULT 'Pickup',
    notes TEXT DEFAULT '',
    wa_missing_info_sent_at TEXT,
    wa_six_plus_sent_at TEXT,
    wa_pickup_sent_at TEXT,
    dispatch_stage1_at TEXT,
    dispatch_stage2_at TEXT,
    dispatch_stage3_at TEXT,
    kg_locked INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

ORDERS_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_zone ON orders(zone);
CREATE INDEX IF NOT EXISTS idx_orders_region ON orders(region);
CREATE INDEX IF NOT EXISTS idx_orders_zone_id ON orders(zone_id);
"""

ZONES_SCHEMA = """
CREATE TABLE IF NOT EXISTS zones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    name TEXT NOT NULL,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS zone_pincodes (
    zone_id INTEGER NOT NULL,
    pincode TEXT NOT NULL,
    PRIMARY KEY (pincode),
    FOREIGN KEY (zone_id) REFERENCES zones(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS zone_landmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    address TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    FOREIGN KEY (zone_id) REFERENCES zones(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_zone_pin ON zone_pincodes(zone_id);
CREATE INDEX IF NOT EXISTS idx_landmark_zone ON zone_landmarks(zone_id);
"""

V2_COLUMNS = {
    'imampasand_raw': "TEXT DEFAULT ''",
    'karnataka_alphonso_raw': "TEXT DEFAULT ''",
    'classic_alphonso_raw': "TEXT DEFAULT ''",
    'mallika_raw': "TEXT DEFAULT ''",
    'banganapalli_raw': "TEXT DEFAULT ''",
    'rajapuri_raw': "TEXT DEFAULT ''",
    'has_six_plus': 'INTEGER DEFAULT 0',
    'zone_id': 'INTEGER',
    'landmark_id': 'INTEGER',
    'box_code': "TEXT DEFAULT ''",
    'wa_missing_info_sent_at': 'TEXT',
    'wa_six_plus_sent_at': 'TEXT',
    'wa_pickup_sent_at': 'TEXT',
    'dispatch_stage1_at': 'TEXT',
    'dispatch_stage2_at': 'TEXT',
    'dispatch_stage3_at': 'TEXT',
    'kg_locked': 'INTEGER DEFAULT 0',
}

IMPORT_FIELDS = {
    'timestamp', 'email', 'name', 'phone',
    'imampasand', 'karnataka_alphonso', 'classic_alphonso',
    'mallika', 'banganapalli', 'rajapuri',
    'imampasand_raw', 'karnataka_alphonso_raw', 'classic_alphonso_raw',
    'mallika_raw', 'banganapalli_raw', 'rajapuri_raw',
    'has_six_plus',
    'total_kg', 'total_amount',
    'address', 'gmap_link', 'special_instructions',
    'pincode', 'region', 'zone',
}

EDITABLE_FIELDS = {
    'status', 'notes', 'delivery_mode',
    'pincode', 'gmap_link', 'address', 'phone', 'name',
    'region', 'zone', 'zone_id', 'landmark_id', 'box_code',
    'imampasand', 'karnataka_alphonso', 'classic_alphonso',
    'mallika', 'banganapalli', 'rajapuri',
    'imampasand_raw', 'karnataka_alphonso_raw', 'classic_alphonso_raw',
    'mallika_raw', 'banganapalli_raw', 'rajapuri_raw',
    'has_six_plus', 'total_kg', 'total_amount',
    'wa_missing_info_sent_at', 'wa_six_plus_sent_at', 'wa_pickup_sent_at',
    'dispatch_stage1_at', 'dispatch_stage2_at', 'dispatch_stage3_at',
    'kg_locked',
}


@contextmanager
def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA journal_mode=MEMORY')
        conn.execute('PRAGMA foreign_keys=ON')
    except sqlite3.OperationalError:
        pass
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _existing_columns(conn, table):
    return {r['name'] for r in conn.execute(f'PRAGMA table_info({table})')}


def init_db():
    """Create / migrate schema. Order matters: create table, ALTER for v2 columns,
    THEN create indexes (so the zone_id index doesn't fire before its column exists)."""
    with get_conn() as conn:
        conn.executescript(ORDERS_TABLE_DDL)
        conn.executescript(ZONES_SCHEMA)
        cols = _existing_columns(conn, 'orders')
        for col, ddl in V2_COLUMNS.items():
            if col not in cols:
                conn.execute(f'ALTER TABLE orders ADD COLUMN {col} {ddl}')
        conn.executescript(ORDERS_INDEXES)


# ---------------- Orders ----------------

def upsert_order(row):
    with get_conn() as conn:
        existing = conn.execute(
            'SELECT id FROM orders WHERE order_key = ?', (row['order_key'],)
        ).fetchone()
        if existing:
            # If user has locked KG (confirmed exact KG after a 6KG+ ask), don't let
            # the form import overwrite any variety / total / six-plus fields.
            cur_full = conn.execute('SELECT * FROM orders WHERE order_key = ?', (row['order_key'],)).fetchone()
            locked = cur_full and cur_full['kg_locked']
            skip = set()
            if locked:
                skip = {
                    'imampasand', 'karnataka_alphonso', 'classic_alphonso',
                    'mallika', 'banganapalli', 'rajapuri',
                    'imampasand_raw', 'karnataka_alphonso_raw', 'classic_alphonso_raw',
                    'mallika_raw', 'banganapalli_raw', 'rajapuri_raw',
                    'has_six_plus', 'total_kg', 'total_amount',
                }
            cols = [c for c in row.keys() if c in IMPORT_FIELDS and c not in skip]
            sets = ', '.join(f'{c} = ?' for c in cols) + ', updated_at = CURRENT_TIMESTAMP'
            vals = [row[c] for c in cols] + [row['order_key']]
            conn.execute(f'UPDATE orders SET {sets} WHERE order_key = ?', vals)
            return 'updated'
        cols = [c for c in row.keys() if c in IMPORT_FIELDS or c == 'order_key']
        placeholders = ', '.join('?' for _ in cols)
        conn.execute(
            f'INSERT INTO orders ({", ".join(cols)}) VALUES ({placeholders})',
            [row[c] for c in cols],
        )
        return 'inserted'


def fetch_all():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM orders ORDER BY created_at DESC')]


def fetch_one(order_id):
    with get_conn() as conn:
        r = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
        return dict(r) if r else None


def update_field(order_id, field, value):
    if field not in EDITABLE_FIELDS:
        raise ValueError(f'field {field!r} is not editable')
    with get_conn() as conn:
        conn.execute(
            f'UPDATE orders SET {field} = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
            (value, order_id),
        )


def update_fields(order_id, updates):
    bad = [k for k in updates if k not in EDITABLE_FIELDS]
    if bad:
        raise ValueError(f'fields not editable: {bad}')
    if not updates:
        return
    sets = ', '.join(f'{k} = ?' for k in updates) + ', updated_at = CURRENT_TIMESTAMP'
    vals = list(updates.values()) + [order_id]
    with get_conn() as conn:
        conn.execute(f'UPDATE orders SET {sets} WHERE id = ?', vals)


def delete_order(order_id):
    with get_conn() as conn:
        conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))


# ---------------- Zones ----------------

def list_zones():
    with get_conn() as conn:
        zones = [dict(r) for r in conn.execute('SELECT * FROM zones ORDER BY code')]
        for z in zones:
            z['pincodes'] = [r['pincode'] for r in conn.execute(
                'SELECT pincode FROM zone_pincodes WHERE zone_id = ? ORDER BY pincode', (z['id'],)
            )]
            z['landmarks'] = [dict(r) for r in conn.execute(
                'SELECT * FROM zone_landmarks WHERE zone_id = ? ORDER BY id', (z['id'],)
            )]
        return zones


def create_zone(name, code=None, notes=''):
    with get_conn() as conn:
        if not code:
            rows = list(conn.execute("SELECT code FROM zones WHERE code LIKE 'Z%'"))
            max_n = 0
            for r in rows:
                try:
                    n = int(r['code'][1:])
                    max_n = max(max_n, n)
                except (ValueError, TypeError):
                    pass
            code = f'Z{max_n + 1:02d}'
        cur = conn.execute(
            'INSERT INTO zones (code, name, notes) VALUES (?, ?, ?)',
            (code, name, notes),
        )
        return cur.lastrowid


def update_zone(zone_id, name=None, notes=None):
    with get_conn() as conn:
        if name is not None:
            conn.execute('UPDATE zones SET name = ? WHERE id = ?', (name, zone_id))
        if notes is not None:
            conn.execute('UPDATE zones SET notes = ? WHERE id = ?', (notes, zone_id))


def delete_zone(zone_id):
    with get_conn() as conn:
        conn.execute('UPDATE orders SET zone_id = NULL, landmark_id = NULL, box_code = "" WHERE zone_id = ?', (zone_id,))
        conn.execute('DELETE FROM zone_landmarks WHERE zone_id = ?', (zone_id,))
        conn.execute('DELETE FROM zone_pincodes WHERE zone_id = ?', (zone_id,))
        conn.execute('DELETE FROM zones WHERE id = ?', (zone_id,))


def add_pincode_to_zone(zone_id, pincode):
    with get_conn() as conn:
        conn.execute('DELETE FROM zone_pincodes WHERE pincode = ?', (pincode,))
        conn.execute(
            'INSERT INTO zone_pincodes (zone_id, pincode) VALUES (?, ?)',
            (zone_id, pincode),
        )


def remove_pincode_from_zone(zone_id, pincode):
    with get_conn() as conn:
        conn.execute(
            'DELETE FROM zone_pincodes WHERE zone_id = ? AND pincode = ?',
            (zone_id, pincode),
        )


def add_landmark(zone_id, name, address='', notes=''):
    with get_conn() as conn:
        cur = conn.execute(
            'INSERT INTO zone_landmarks (zone_id, name, address, notes) VALUES (?, ?, ?, ?)',
            (zone_id, name, address, notes),
        )
        return cur.lastrowid


def update_landmark(landmark_id, name=None, address=None, notes=None):
    with get_conn() as conn:
        if name is not None:
            conn.execute('UPDATE zone_landmarks SET name = ? WHERE id = ?', (name, landmark_id))
        if address is not None:
            conn.execute('UPDATE zone_landmarks SET address = ? WHERE id = ?', (address, landmark_id))
        if notes is not None:
            conn.execute('UPDATE zone_landmarks SET notes = ? WHERE id = ?', (notes, landmark_id))


def delete_landmark(landmark_id):
    with get_conn() as conn:
        conn.execute('UPDATE orders SET landmark_id = NULL WHERE landmark_id = ?', (landmark_id,))
        conn.execute('DELETE FROM zone_landmarks WHERE id = ?', (landmark_id,))


def reassign_orders_by_pincode():
    """Re-link every order to a zone based on pincode->zone mapping. Assigns the
    zone's first landmark as default. Generates box codes (Z01-001, ...) for
    orders that don't yet have one in their current zone."""
    with get_conn() as conn:
        pin_map = {r['pincode']: r['zone_id'] for r in conn.execute('SELECT * FROM zone_pincodes')}
        default_lm = {}
        for r in conn.execute('SELECT zone_id, MIN(id) AS lid FROM zone_landmarks GROUP BY zone_id'):
            default_lm[r['zone_id']] = r['lid']

        orders = list(conn.execute('SELECT id, pincode, zone_id, landmark_id FROM orders'))
        for o in orders:
            new_zone = pin_map.get(o['pincode'])
            updates = []
            params = []
            if new_zone != o['zone_id']:
                updates.append('zone_id = ?'); params.append(new_zone)
                updates.append('landmark_id = ?'); params.append(default_lm.get(new_zone))
                updates.append('box_code = ?'); params.append('')
            elif o['landmark_id'] is None and new_zone in default_lm:
                updates.append('landmark_id = ?'); params.append(default_lm[new_zone])
            if updates:
                params.append(o['id'])
                conn.execute(
                    f'UPDATE orders SET {", ".join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
                    params,
                )

        zones = list(conn.execute('SELECT id, code FROM zones'))
        for z in zones:
            assigned = list(conn.execute(
                "SELECT id FROM orders WHERE zone_id = ? AND (box_code IS NULL OR box_code = '') ORDER BY created_at",
                (z['id'],),
            ))
            existing = list(conn.execute(
                "SELECT box_code FROM orders WHERE zone_id = ? AND box_code LIKE ?",
                (z['id'], f"{z['code']}-%"),
            ))
            max_n = 0
            for e in existing:
                try:
                    n = int(e['box_code'].rsplit('-', 1)[1])
                    max_n = max(max_n, n)
                except (ValueError, IndexError):
                    pass
            for o in assigned:
                max_n += 1
                conn.execute(
                    'UPDATE orders SET box_code = ? WHERE id = ?',
                    (f"{z['code']}-{max_n:03d}", o['id']),
                )
