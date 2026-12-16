"""Seed data for the demo village. Everything here is synthetic and labelled as such in the UI."""
import random

SKUS = [
    {
        "id": "rice", "unit": "5 kg bag", "retail": 290, "cap": 6, "supplier": "sup1",
        "ref_price": 286, "tiers": [(40, 278), (120, 265), (250, 252)],
        "names": {"en": "Sona Masoori Rice", "kn": "ಅಕ್ಕಿ", "hi": "चावल"},
        "aliases": ["ಅಕ್ಕಿ", "चावल", "rice", "akki", "chawal", "chaaval"],
    },
    {
        "id": "dal", "unit": "1 kg pack", "retail": 165, "cap": 6, "supplier": "sup1",
        "ref_price": 160, "tiers": [(40, 155), (120, 146), (240, 139)],
        "names": {"en": "Toor Dal", "kn": "ತೊಗರಿ ಬೇಳೆ", "hi": "तूर दाल"},
        "aliases": ["ತೊಗರಿ", "ಬೇಳೆ", "दाल", "dal", "daal", "bele", "toor", "tuvar", "thogari", "bele"],
    },
    {
        "id": "oil", "unit": "1 L pouch", "retail": 145, "cap": 6, "supplier": "sup1",
        "ref_price": 141, "tiers": [(40, 136), (100, 128), (200, 121)],
        "names": {"en": "Sunflower Oil", "kn": "ಎಣ್ಣೆ", "hi": "तेल"},
        "aliases": ["ಎಣ್ಣೆ", "तेल", "तैल", "oil", "enne", "tel", "tail", "sunflower"],
    },
    {
        "id": "detergent", "unit": "1 kg pack", "retail": 110, "cap": 4, "supplier": "sup2",
        "ref_price": 106, "tiers": [(30, 102), (80, 95)],
        "names": {"en": "Washing Powder", "kn": "ಸೋಪಿನ ಪುಡಿ", "hi": "कपड़े धोने का पाउडर"},
        "aliases": ["ಸೋಪು", "ಸೋಪಿನ", "washing", "ಡಿಟರ್ಜೆಂಟ್", "ಪುಡಿ", "सर्फ", "डिटर्जेंट", "पाउडर", "detergent", "surf", "powder", "soap"],
    },
    {
        "id": "compost", "unit": "5 kg bag", "retail": 190, "cap": 10, "supplier": "sup3",
        "ref_price": 184, "tiers": [(25, 176), (70, 162)],
        "names": {"en": "Vermicompost", "kn": "ಗೊಬ್ಬರ", "hi": "खाद"},
        "aliases": ["ಗೊಬ್ಬರ", "ಕಾಂಪೋಸ್ಟ್", "खाद", "कम्पोस्ट", "compost", "vermicompost", "fertiliser", "fertilizer", "gobbara"],
    },
    {
        "id": "bulb", "unit": "9 W LED", "retail": 120, "cap": 4, "supplier": "sup2",
        "ref_price": 115, "tiers": [(20, 106), (60, 94)],
        "names": {"en": "LED Bulb", "kn": "ಎಲ್‌ಇಡಿ ಬಲ್ಬ್", "hi": "एलईडी बल्ब"},
        "aliases": ["ಬಲ್ಬ್", "ಬಲ್ಬು", "बल्ब", "bulb", "led", "light"],
    },
]
SKU_BY_ID = {s["id"]: s for s in SKUS}

SUPPLIERS = {
    "sup1": {"id": "sup1", "name": "Kaveri Wholesale Foods", "kind": "Distributor", "city": "Mandya"},
    "sup2": {"id": "sup2", "name": "Namma FMCG Distributors", "kind": "Distributor", "city": "Mysuru"},
    "sup3": {"id": "sup3", "name": "Hasiru Organics", "kind": "Brand / producer", "city": "Hassan"},
}

# (id, name, type, shg, verified, device, weeks_in_system, name_kn)
_H = [
    ("HH-01", "Savitramma", "household", True, True, 40, "ಸಾವಿತ್ರಮ್ಮ"),
    ("HH-02", "Lakshmi", "household", True, True, 30, None),
    ("HH-03", "Manjunath", "household", False, True, 22, None),
    ("HH-04", "Rekha", "household", True, True, 28, None),
    ("HH-05", "Basavaraj", "household", False, True, 18, None),
    ("HH-06", "Geetha", "household", True, True, 26, None),
    ("HH-07", "Nagesh", "household", False, True, 15, None),
    ("HH-08", "Shobha", "household", True, True, 33, None),
    ("HH-09", "Venkatesh", "household", False, True, 12, None),
    ("HH-10", "Pushpa", "household", True, True, 31, None),
    ("HH-11", "Ramesh", "household", False, True, 9, None),
    ("HH-12", "Kavitha", "household", True, True, 27, None),
    ("HH-13", "Mahesh", "household", False, True, 14, None),
    ("HH-14", "Sunitha", "household", True, True, 24, None),
    ("HH-15", "Prakash", "household", False, True, 11, None),
    ("HH-16", "Anitha", "household", True, True, 29, None),
    ("HH-17", "Girish", "household", False, True, 8, None),
    ("HH-18", "Meena", "household", True, True, 25, None),
    ("HH-19", "Suresh", "household", False, True, 10, None),
    ("HH-20", "Jayamma", "household", True, True, 36, None),
    ("HH-21", "Shivu", "household", False, True, 7, None),
    ("HH-22", "Roopa", "household", True, True, 21, None),
    ("HH-23", "Harish", "household", False, True, 6, None),
    ("HH-24", "Bhagya", "household", True, True, 19, None),
    ("HH-25", "Dinesh", "household", False, True, 5, None),
    ("HH-26", "Chaitra", "household", True, True, 17, None),
    ("HH-27", "Mohan", "household", False, True, 13, None),
    ("HH-28", "Vasantha", "household", True, True, 23, None),
    ("HH-29", "Sri Krishna Hotel", "business", False, True, 20, None),
    ("HH-30", "Amma Tiffin Centre", "business", True, True, 16, None),
]


def _households():
    out = []
    for i, (hid, name, typ, shg, ver, weeks, kn) in enumerate(_H):
        out.append({
            "id": hid, "name": name, "name_kn": kn, "type": typ, "shg": shg,
            "verified": ver, "weeks": weeks, "device": f"DEV-{i + 1:02d}",
            "phone": f"+91 98•••{(i * 37 + 11) % 90 + 10:02d}{(i * 13) % 10}",
        })
    return out


HOUSEHOLDS = _households()
SHG_NAME = "Sri Sharada Self-Help Group"
SHOPKEEPER = {"name": "Lakshmi Stores", "owner": "Nanjunda Shetty", "commission_pct": 3}

# How full each SKU's pool is when the demo opens (units already committed by neighbours)
SEED_TARGETS = {"rice": 31, "dal": 27, "oil": 34, "detergent": 22, "compost": 17, "bulb": 11}


def seed_commits(sku_id, target, rng):
    """Spread `target` units across households (never HH-01, the demo user) within fair-share caps."""
    sku = SKU_BY_ID[sku_id]
    pool = [h for h in HOUSEHOLDS if h["id"] != "HH-01"]
    got, out = 0, {}
    while got < target:
        h = rng.choice(pool)
        cap = sku["cap"] * (3 if h["type"] == "business" else 1)
        have = out.get(h["id"], 0)
        add = min(rng.choice([1, 1, 2, 2, 3]), cap - have, target - got)
        if add <= 0:
            continue
        out[h["id"]] = have + add
        got += add
    return out


def make_rng():
    return random.Random(2026)


# Weekly village volumes for the last 8 pooled cycles (synthetic baseline for the demo)
BASE_WEEKLY = {"rice": 58, "dal": 49, "oil": 62, "detergent": 31, "compost": 24, "bulb": 15}
GROWTH = {"rice": 1.04, "dal": 1.05, "oil": 1.07, "detergent": 1.03, "compost": 1.06, "bulb": 1.05}

VILLAGES = [
    {"name": "Hosahalli", "scale": 1.0, "households": 214},
    {"name": "Kyathanahalli", "scale": 1.35, "households": 288},
    {"name": "Bidarahalli", "scale": 0.8, "households": 171},
    {"name": "Gollarahatti", "scale": 1.15, "households": 246},
    {"name": "Hunasanahalli", "scale": 0.7, "households": 152},
    {"name": "Maradihalli", "scale": 0.95, "households": 203},
]


def history_for(sku_id, scale=1.0, seed=0):
    rng = random.Random(f"{sku_id}-{seed}")
    base = BASE_WEEKLY[sku_id] * scale
    g = GROWTH[sku_id]
    vals = []
    for w in range(8):
        v = base * (g ** (w / 2)) * rng.uniform(0.9, 1.1)
        vals.append(max(1, round(v)))
    return vals
