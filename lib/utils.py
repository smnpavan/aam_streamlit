"""Pricing, pincode/zone helpers, phone/KG parsers, WhatsApp link builder."""
import re
from urllib.parse import quote

PRICES = {
    'imampasand': 250,
    'karnataka_alphonso': 250,
    'classic_alphonso': 250,
    'mallika': 230,
    'banganapalli': 200,
    'rajapuri': 200,
}

VARIETY_DISPLAY = {
    'imampasand': 'Imampasand (The King)',
    'karnataka_alphonso': 'Karnataka Alphonso (Badami)',
    'classic_alphonso': 'Badami (Classic Alphonso-style)',
    'mallika': 'Mallika',
    'banganapalli': 'Banganapalli',
    'rajapuri': 'Rajapuri',
}

# Short labels for compact UI
VARIETY_SHORT = {
    'imampasand': 'Imampasand',
    'karnataka_alphonso': 'KA Alphonso',
    'classic_alphonso': 'Classic Alphonso',
    'mallika': 'Mallika',
    'banganapalli': 'Banganapalli',
    'rajapuri': 'Rajapuri',
}

VARIETY_KEYS = list(PRICES.keys())
RAW_KEY = lambda k: f'{k}_raw'

BLR_PINCODE_AREAS = {
    '560001': 'MG Road / Bangalore GPO',
    '560002': 'Chickpet',
    '560003': 'Sheshadripuram',
    '560004': 'Basavanagudi',
    '560005': 'Frazer Town',
    '560008': 'Indiranagar',
    '560011': 'Banashankari',
    '560016': 'Ramamurthy Nagar',
    '560017': 'HAL / Domlur',
    '560020': 'Rajajinagar',
    '560024': 'Yeshwantpur',
    '560027': 'Lakkasandra',
    '560029': 'Ejipura / Forum',
    '560032': 'RT Nagar',
    '560034': 'Koramangala',
    '560037': 'Marathahalli / Bellandur',
    '560038': 'Old Indiranagar',
    '560040': 'Kamakshipalya',
    '560043': 'Banaswadi',
    '560047': 'Adugodi',
    '560048': 'Hoodi',
    '560050': 'Kengeri',
    '560066': 'Whitefield',
    '560068': 'BTM Layout',
    '560070': 'Banashankari 2nd Stage',
    '560075': 'New Thippasandra',
    '560076': 'JP Nagar',
    '560078': 'Banashankari 6th Stage',
    '560085': 'Banashankari 3rd Stage',
    '560092': 'Sahakarnagar',
    '560093': 'Kaggadasapura',
    '560094': 'Nandidurga Rd',
    '560095': 'Madiwala',
    '560097': 'Thanisandra',
    '560100': 'Electronic City',
    '560102': 'HSR Layout',
    '560103': 'Bellandur',
    '560104': 'JP Nagar 7th Phase',
}


def is_six_plus(value) -> bool:
    """True if the form value is the special '6 KG or More' choice."""
    if value is None:
        return False
    s = str(value).strip().lower()
    return ('6' in s and ('more' in s or 'or' in s)) or '6+' in s


def parse_kg(value) -> float:
    if value is None:
        return 0.0
    if isinstance(value, float) and value != value:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s.lower() in ('nan', 'none'):
        return 0.0
    m = re.search(r'(\d+(?:\.\d+)?)', s)
    return float(m.group(1)) if m else 0.0


def normalize_phone(value) -> str:
    if value is None:
        return ''
    if isinstance(value, float):
        if value != value:
            return ''
        s = f'{int(value)}' if value.is_integer() else f'{value}'
    elif isinstance(value, int):
        s = str(value)
    else:
        s = str(value).strip()
    digits = re.sub(r'\D', '', s)
    if len(digits) == 12 and digits.startswith('91'):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith('0'):
        digits = digits[1:]
    return digits


def parse_pincode(value, address: str = '') -> str:
    if value is not None:
        if isinstance(value, float):
            if value != value:
                value = ''
            elif value.is_integer():
                value = str(int(value))
            else:
                value = str(value)
        s = str(value).strip()
        if s.endswith('.0'):
            s = s[:-2]
        digits = re.sub(r'\D', '', s)
        if len(digits) == 6:
            return digits
    if address:
        m = re.search(r'\b(\d{6})\b', str(address))
        if m:
            return m.group(1)
    return ''


def is_bangalore(pincode: str) -> bool:
    return bool(pincode) and pincode.startswith('560')


def get_zone(pincode: str) -> str:
    """Auto pincode-based zone label (used as fallback when no custom zone is set)."""
    if not pincode:
        return 'Unknown (no pincode)'
    if is_bangalore(pincode):
        area = BLR_PINCODE_AREAS.get(pincode)
        return f'{pincode} - {area}' if area else f'{pincode} - Bangalore'
    return f'{pincode} - Outside Bangalore'


def calculate_total(row: dict) -> float:
    return sum(parse_kg(row.get(k)) * p for k, p in PRICES.items())


def whatsapp_link(phone, message: str) -> str:
    digits = normalize_phone(phone)
    if not digits:
        return ''
    if len(digits) == 10:
        digits = '91' + digits
    return f'https://wa.me/{digits}?text={quote(message)}'


def missing_info_fields(order: dict) -> list:
    missing = []
    if not order.get('pincode'):
        missing.append('pincode')
    if not order.get('gmap_link'):
        missing.append('Google Maps link')
    addr = str(order.get('address') or '').strip()
    if len(addr) < 15:
        missing.append('detailed address')
    if not normalize_phone(order.get('phone')):
        missing.append('phone number')
    return missing


def six_plus_varieties(order: dict) -> list:
    """Return list of variety keys that were ordered as '6 KG or More' and still need confirmation."""
    out = []
    for k in VARIETY_KEYS:
        if is_six_plus(order.get(RAW_KEY(k))):
            out.append(k)
    return out


def variety_summary(order: dict, short: bool = True) -> str:
    """Compact text like 'Imampasand 3KG, KA Alphonso 2KG'."""
    labels = VARIETY_SHORT if short else VARIETY_DISPLAY
    parts = []
    for k in VARIETY_KEYS:
        kg = order.get(k) or 0
        raw = order.get(RAW_KEY(k)) or ''
        if kg > 0 or is_six_plus(raw):
            display = '6KG+' if is_six_plus(raw) else f'{kg:g}KG'
            parts.append(f'{labels[k]} {display}')
    return ', '.join(parts) if parts else '—'
