"""
Fix zone_key for all listings that have wrong or empty zone_key.
Runs _infer_zone_key on each listing's public_area and title.

Run: python -m scripts.fix_zone_keys
"""
import sys, os
sys.path.insert(0, r"c:\auction-website")

from server.db import get_conn, init_db
from server.routes.listings import _infer_zone_key

# Extended locality → zone mapping for ForeclosureIndia localities
# that don't appear in our 5 Bengaluru zones (outer Karnataka areas
# still appear on the Bengaluru page)
EXTRA_MAPPINGS = {
    # These show up in ForeclosureIndia Bengaluru page but are Karnataka districts
    # Map them to nearest zone or leave empty
    "udupi":          "",
    "ballari":        "",
    "kalaburagi":     "",
    "tumkur":         "",
    "ramanagara":     "",
    "mandya":         "",
    "haveri":         "",
    "bidar":          "",
    "yadgir":         "",
    "shorapur":       "",
    "mysore":         "",
    "mysuru":         "",
    "mangalore":      "",
    "davanagere":     "",
    "belgaum":        "",
    "belagavi":       "",
    "dharwad":        "",
    "shimoga":        "",
    "hassan":         "",
    "chikkamagaluru": "",
    "bagalkot":       "",
    # These ARE in Bengaluru zones
    "kr puram":          "ZONE4_WHITEFIELD",
    "kr puram hobli":    "ZONE4_WHITEFIELD",
    "mahadevapura":      "ZONE4_WHITEFIELD",
    "hsr layout":        "ZONE3_SARJAPUR",
    "koramangala":       "ZONE3_SARJAPUR",
    "bellandur":         "ZONE3_SARJAPUR",
    "sarjapur":          "ZONE3_SARJAPUR",
    "electronic city":   "ZONE2_ELECTRONIC_CITY",
    "bommasandra":       "ZONE2_ELECTRONIC_CITY",
    "hosur road":        "ZONE2_ELECTRONIC_CITY",
    "jigani":            "ZONE2_ELECTRONIC_CITY",
    "hulimavu":          "ZONE2_ELECTRONIC_CITY",
    "begur":             "ZONE2_ELECTRONIC_CITY",
    "chandapura":        "ZONE2_ELECTRONIC_CITY",
    "attibele":          "ZONE2_ELECTRONIC_CITY",
    "hebbagodi":         "ZONE2_ELECTRONIC_CITY",
    "whitefield":        "ZONE4_WHITEFIELD",
    "varthur":           "ZONE4_WHITEFIELD",
    "kadugodi":          "ZONE4_WHITEFIELD",
    "hoskote":           "ZONE4_WHITEFIELD",
    "itpl":              "ZONE4_WHITEFIELD",
    "devanahalli":       "ZONE5_DEVANAHALLI",
    "yelahanka":         "ZONE5_DEVANAHALLI",
    "jakkur":            "ZONE5_DEVANAHALLI",
    "bagalur":           "ZONE5_DEVANAHALLI",
    "chikkajala":        "ZONE5_DEVANAHALLI",
    "vidyaranyapura":    "ZONE5_DEVANAHALLI",
    "sadahalli":         "ZONE5_DEVANAHALLI",
    "mg road":           "ZONE1_MG_ROAD",
    "m g road":          "ZONE1_MG_ROAD",
    "m.g.road":          "ZONE1_MG_ROAD",
    "brigade road":      "ZONE1_MG_ROAD",
    "indiranagar":       "ZONE1_MG_ROAD",
    "koramangala 1":     "ZONE1_MG_ROAD",
    "richmond town":     "ZONE1_MG_ROAD",
    "shivajinagar":      "ZONE1_MG_ROAD",
    "vasanth nagar":     "ZONE1_MG_ROAD",
    "j p nagar":         "ZONE1_MG_ROAD",
    "jp nagar":          "ZONE1_MG_ROAD",
    "jayanagar":         "ZONE1_MG_ROAD",
    "banashankari":      "ZONE1_MG_ROAD",
    "basavanagudi":      "ZONE1_MG_ROAD",
    "bengaluru":         "",   # generic — no specific zone
    "bangalore":         "",
}


def infer_zone_extended(area: str, title: str = "") -> str:
    """Try _infer_zone_key first, then EXTRA_MAPPINGS."""
    combined = (area + " " + title).lower()

    # Try built-in zone matching first
    zk = _infer_zone_key(area)
    if zk:
        return zk

    # Try extra mappings
    for keyword, zone_key in EXTRA_MAPPINGS.items():
        if keyword in combined:
            return zone_key  # may be "" for non-Bengaluru areas — that's correct

    return ""  # truly unknown


def main():
    init_db()

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, public_area, title, zone_key FROM listings"
        ).fetchall()

    updated = 0
    cleared = 0

    with get_conn() as conn:
        for row in rows:
            old_zk = row["zone_key"] or ""
            new_zk = infer_zone_extended(row["public_area"] or "", row["title"] or "")

            if new_zk != old_zk:
                conn.execute(
                    "UPDATE listings SET zone_key = ? WHERE id = ?",
                    (new_zk, row["id"])
                )
                if new_zk:
                    updated += 1
                    print(f"  SET  #{row['id']} {row['public_area'][:30]:<30} → {new_zk}")
                else:
                    cleared += 1
                    print(f"  CLR  #{row['id']} {row['public_area'][:30]:<30} → (non-Bengaluru, hidden from zone filters)")

    print(f"\n✅ Done: {updated} listings assigned to zones, {cleared} cleared (non-Bengaluru)")

    # Print zone distribution
    with get_conn() as conn:
        dist = conn.execute(
            "SELECT zone_key, COUNT(*) AS cnt FROM listings GROUP BY zone_key ORDER BY cnt DESC"
        ).fetchall()
    print("\nZone distribution:")
    for d in dist:
        label = d["zone_key"] or "(no zone — non-Bengaluru or unmatched)"
        print(f"  {label:<40} {d['cnt']} listings")


if __name__ == "__main__":
    main()
