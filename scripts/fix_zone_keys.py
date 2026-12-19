"""
Fix zone_key for all listings using the full locality list from config.py.
Run: python -m scripts.fix_zone_keys
"""
import sys
sys.path.insert(0, r"c:\auction-website")

from server.db import get_conn, init_db
from server.config import settings

# Build a flat lookup: lowercase locality → zone_key  (from config.py ZONES)
LOCALITY_MAP = {}
for zone_key, zone_data in settings.ZONES.items():
    for loc in zone_data["localities"]:
        LOCALITY_MAP[loc.lower()] = zone_key

# Add every extra spelling / abbreviation that ForeclosureIndia uses
EXTRA = {
    # Zone 1 — MG Road CBD
    "mg road":              "ZONE1_MG_ROAD",
    "m g road":             "ZONE1_MG_ROAD",
    "m.g road":             "ZONE1_MG_ROAD",
    "m.g.road":             "ZONE1_MG_ROAD",
    "mahatma gandhi road":  "ZONE1_MG_ROAD",
    "brigade road":         "ZONE1_MG_ROAD",
    "residency road":       "ZONE1_MG_ROAD",
    "richmond town":        "ZONE1_MG_ROAD",
    "shivajinagar":         "ZONE1_MG_ROAD",
    "vasanth nagar":        "ZONE1_MG_ROAD",
    "cubbon park":          "ZONE1_MG_ROAD",
    "indiranagar":          "ZONE1_MG_ROAD",
    "ulsoor":               "ZONE1_MG_ROAD",
    "halasuru":             "ZONE1_MG_ROAD",
    "trinity circle":       "ZONE1_MG_ROAD",
    "victoria layout":      "ZONE1_MG_ROAD",
    "austin town":          "ZONE1_MG_ROAD",
    "cambridge layout":     "ZONE1_MG_ROAD",
    "lavelle road":         "ZONE1_MG_ROAD",
    "st marks road":        "ZONE1_MG_ROAD",
    "church street":        "ZONE1_MG_ROAD",
    "infantry road":        "ZONE1_MG_ROAD",
    "cunningham road":      "ZONE1_MG_ROAD",
    "tasker town":          "ZONE1_MG_ROAD",
    "commercial street":    "ZONE1_MG_ROAD",
    "ashok nagar":          "ZONE1_MG_ROAD",
    "shanthala nagar":      "ZONE1_MG_ROAD",
    "langford town":        "ZONE1_MG_ROAD",
    "shanthi nagar":        "ZONE1_MG_ROAD",
    "jayanagar":            "ZONE1_MG_ROAD",
    "jp nagar":             "ZONE1_MG_ROAD",
    "j p nagar":            "ZONE1_MG_ROAD",
    "j.p nagar":            "ZONE1_MG_ROAD",
    "banashankari":         "ZONE1_MG_ROAD",
    "basavanagudi":         "ZONE1_MG_ROAD",
    "vidhana soudha":       "ZONE1_MG_ROAD",
    "jaya chamarajendra":   "ZONE1_MG_ROAD",
    "chamarajendra":        "ZONE1_MG_ROAD",
    "sadashivanagar":       "ZONE1_MG_ROAD",
    "malleshwaram":         "ZONE1_MG_ROAD",
    "rajajinagar":          "ZONE1_MG_ROAD",
    "basaveshwara nagar":   "ZONE1_MG_ROAD",
    "vijayanagar":          "ZONE1_MG_ROAD",
    "magadi road":          "ZONE1_MG_ROAD",
    "tumkur road":          "ZONE1_MG_ROAD",
    "peenya":               "ZONE1_MG_ROAD",
    "yeshwanthpur":         "ZONE1_MG_ROAD",
    "yeshwanthpura":        "ZONE1_MG_ROAD",
    "singasandra":          "ZONE2_ELECTRONIC_CITY",
    # Zone 2 — Electronic City
    "electronic city":      "ZONE2_ELECTRONIC_CITY",
    "electronic city phase 1": "ZONE2_ELECTRONIC_CITY",
    "electronic city phase 2": "ZONE2_ELECTRONIC_CITY",
    "bommasandra":          "ZONE2_ELECTRONIC_CITY",
    "hebbagodi":            "ZONE2_ELECTRONIC_CITY",
    "chandapura":           "ZONE2_ELECTRONIC_CITY",
    "attibele":             "ZONE2_ELECTRONIC_CITY",
    "surya city":           "ZONE2_ELECTRONIC_CITY",
    "veerasandra":          "ZONE2_ELECTRONIC_CITY",
    "huskur":               "ZONE2_ELECTRONIC_CITY",
    "rayasandra":           "ZONE2_ELECTRONIC_CITY",
    "anekal":               "ZONE2_ELECTRONIC_CITY",
    "dommasandra":          "ZONE2_ELECTRONIC_CITY",
    "neeladri nagar":       "ZONE2_ELECTRONIC_CITY",
    "bettadasanapura":      "ZONE2_ELECTRONIC_CITY",
    "hulimavu":             "ZONE2_ELECTRONIC_CITY",
    "begur":                "ZONE2_ELECTRONIC_CITY",
    "koppa gate":           "ZONE2_ELECTRONIC_CITY",
    "jigani":               "ZONE2_ELECTRONIC_CITY",
    "konappana agrahara":   "ZONE2_ELECTRONIC_CITY",
    "kudlu gate":           "ZONE2_ELECTRONIC_CITY",
    "kudlu":                "ZONE2_ELECTRONIC_CITY",
    "bommanahalli":         "ZONE2_ELECTRONIC_CITY",
    "hosur road":           "ZONE2_ELECTRONIC_CITY",
    "bannerghatta road":    "ZONE2_ELECTRONIC_CITY",
    "bannerghatta":         "ZONE2_ELECTRONIC_CITY",
    "gottigere":            "ZONE2_ELECTRONIC_CITY",
    "hongasandra":          "ZONE2_ELECTRONIC_CITY",
    # Zone 3 — Sarjapur Road
    "sarjapur":             "ZONE3_SARJAPUR",
    "sarjapur road":        "ZONE3_SARJAPUR",
    "sarjapur town":        "ZONE3_SARJAPUR",
    "haralur":              "ZONE3_SARJAPUR",
    "haralur road":         "ZONE3_SARJAPUR",
    "kasavanahalli":        "ZONE3_SARJAPUR",
    "hadosiddapura":        "ZONE3_SARJAPUR",
    "choodasandra":         "ZONE3_SARJAPUR",
    "gattahalli":           "ZONE3_SARJAPUR",
    "kodathi":              "ZONE3_SARJAPUR",
    "carmelaram":           "ZONE3_SARJAPUR",
    "doddakannelli":        "ZONE3_SARJAPUR",
    "kaikondrahalli":       "ZONE3_SARJAPUR",
    "sulikunte":            "ZONE3_SARJAPUR",
    "chambenahalli":        "ZONE3_SARJAPUR",
    "bellandur":            "ZONE3_SARJAPUR",
    "iblur":                "ZONE3_SARJAPUR",
    "agara":                "ZONE3_SARJAPUR",
    "hsr layout":           "ZONE3_SARJAPUR",
    "hsr":                  "ZONE3_SARJAPUR",
    "jakkasandra":          "ZONE3_SARJAPUR",
    "koramangala":          "ZONE3_SARJAPUR",
    "kadubeesanahalli":     "ZONE3_SARJAPUR",
    "panathur":             "ZONE3_SARJAPUR",
    "devarabeesanahalli":   "ZONE3_SARJAPUR",
    "marathahalli":         "ZONE3_SARJAPUR",
    "orr":                  "ZONE3_SARJAPUR",
    "outer ring road":      "ZONE3_SARJAPUR",
    "btm layout":           "ZONE3_SARJAPUR",
    "btm":                  "ZONE3_SARJAPUR",
    "silk board":           "ZONE3_SARJAPUR",
    "harlur":               "ZONE3_SARJAPUR",
    # Zone 4 — Whitefield
    "whitefield":           "ZONE4_WHITEFIELD",
    "varthur":              "ZONE4_WHITEFIELD",
    "varthur kodi":         "ZONE4_WHITEFIELD",
    "ramagondanahalli":     "ZONE4_WHITEFIELD",
    "siddapura":            "ZONE4_WHITEFIELD",
    "borewell road":        "ZONE4_WHITEFIELD",
    "thubarahalli":         "ZONE4_WHITEFIELD",
    "gunjur":               "ZONE4_WHITEFIELD",
    "kadugodi":             "ZONE4_WHITEFIELD",
    "hopefarm":             "ZONE4_WHITEFIELD",
    "channasandra":         "ZONE4_WHITEFIELD",
    "seegehalli":           "ZONE4_WHITEFIELD",
    "kannamangala":         "ZONE4_WHITEFIELD",
    "soukya road":          "ZONE4_WHITEFIELD",
    "hoskote":              "ZONE4_WHITEFIELD",
    "hoodi":                "ZONE4_WHITEFIELD",
    "mahadevapura":         "ZONE4_WHITEFIELD",
    "brookefield":          "ZONE4_WHITEFIELD",
    "aecs layout":          "ZONE4_WHITEFIELD",
    "kundalahalli":         "ZONE4_WHITEFIELD",
    "doddanekkundi":        "ZONE4_WHITEFIELD",
    "garudacharpalya":      "ZONE4_WHITEFIELD",
    "pattandur agrahara":   "ZONE4_WHITEFIELD",
    "nallurhalli":          "ZONE4_WHITEFIELD",
    "kr puram":             "ZONE4_WHITEFIELD",
    "kr puram hobli":       "ZONE4_WHITEFIELD",
    "k r puram":            "ZONE4_WHITEFIELD",
    "itpl":                 "ZONE4_WHITEFIELD",
    "epip zone":            "ZONE4_WHITEFIELD",
    "epip":                 "ZONE4_WHITEFIELD",
    # Zone 5 — Devanahalli
    "devanahalli":          "ZONE5_DEVANAHALLI",
    "devanahalli town":     "ZONE5_DEVANAHALLI",
    "sadahalli":            "ZONE5_DEVANAHALLI",
    "sadahalli gate":       "ZONE5_DEVANAHALLI",
    "chikkajala":           "ZONE5_DEVANAHALLI",
    "bettahalsoor":         "ZONE5_DEVANAHALLI",
    "vidyanagar cross":     "ZONE5_DEVANAHALLI",
    "bagalur":              "ZONE5_DEVANAHALLI",
    "yelahanka":            "ZONE5_DEVANAHALLI",
    "jakkur":               "ZONE5_DEVANAHALLI",
    "boodihal":             "ZONE5_DEVANAHALLI",
    "budigere":             "ZONE5_DEVANAHALLI",
    "budigere cross":       "ZONE5_DEVANAHALLI",
    "mandur":               "ZONE5_DEVANAHALLI",
    "sulibele":             "ZONE5_DEVANAHALLI",
    "aerospace park":       "ZONE5_DEVANAHALLI",
    "kiadb":                "ZONE5_DEVANAHALLI",
    "rajankunte":           "ZONE5_DEVANAHALLI",
    "doddaballapur":        "ZONE5_DEVANAHALLI",
    "doddaballapur road":   "ZONE5_DEVANAHALLI",
    "ivc road":             "ZONE5_DEVANAHALLI",
    "hegganahalli":         "ZONE5_DEVANAHALLI",
    "meenakunte":           "ZONE5_DEVANAHALLI",
    "avathi":               "ZONE5_DEVANAHALLI",
    "nandi hills":          "ZONE5_DEVANAHALLI",
    "karahalli":            "ZONE5_DEVANAHALLI",
    "vidyaranyapura":       "ZONE5_DEVANAHALLI",
    "hebbal":               "ZONE5_DEVANAHALLI",
    "kogilu":               "ZONE5_DEVANAHALLI",
    "thanisandra":          "ZONE5_DEVANAHALLI",
    "kalyan nagar":         "ZONE5_DEVANAHALLI",
    "rt nagar":             "ZONE5_DEVANAHALLI",
    "banaswadi":            "ZONE5_DEVANAHALLI",
}
LOCALITY_MAP.update(EXTRA)


def infer_zone(area: str, title: str = "") -> str:
    combined = (area + " " + title).lower().strip()
    # Exact match first
    if combined in LOCALITY_MAP:
        return LOCALITY_MAP[combined]
    # Substring match — longest key wins
    best = ("", "")
    for keyword, zone_key in LOCALITY_MAP.items():
        if keyword in combined and len(keyword) > len(best[0]):
            best = (keyword, zone_key)
    return best[1]  # "" if no match


def main():
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT id, public_area, title, zone_key FROM listings").fetchall()

    updated = skipped = 0
    with get_conn() as conn:
        for row in rows:
            new_zk = infer_zone(row["public_area"] or "", row["title"] or "")
            old_zk = row["zone_key"] or ""
            if new_zk != old_zk:
                conn.execute("UPDATE listings SET zone_key=? WHERE id=?", (new_zk, row["id"]))
                action = "SET " + new_zk if new_zk else "CLR"
                print(f"  {action:<35} #{row['id']} {(row['public_area'] or '')[:35]}")
                updated += 1
            else:
                skipped += 1

    print(f"\n✅ {updated} updated, {skipped} unchanged")

    with get_conn() as conn:
        dist = conn.execute(
            "SELECT zone_key, COUNT(*) c FROM listings GROUP BY zone_key ORDER BY c DESC"
        ).fetchall()
    print("\nZone distribution:")
    for d in dist:
        label = d["zone_key"] or "(no zone — non-Bengaluru)"
        print(f"  {label:<40} {d['c']} listings")


if __name__ == "__main__":
    main()
