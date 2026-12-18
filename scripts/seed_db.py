"""
Seed script — populates the DB with realistic Bengaluru auction listings.
Run: python -m scripts.seed_db
"""
from datetime import datetime, timezone
from server.db import get_conn, init_db


def seed():
    init_db()
    now = datetime.now(timezone.utc).isoformat()

    columns = [
        "notice_code","bank_name","authorized_officer","title","zone",
        "public_area","exact_address","latitude","longitude","pincode",
        "move_type","asset_group","item_kind","power_type","fuel_type",
        "specs_summary","possession_type","encumbrance_notes","tax_dues_status",
        "eauction_provider","base_price","emd_amount","min_increment","highest_bid",
        "apply_by","auction_date","closing_at","status","img1","img2","video","created_at",
    ]

    listings = [
        ("BLR-PROP-101","Canara Bank","Authorized Officer, North Branch",
         "G+2 Individual House — Swaghat Layout, Vidyaranyapura","NORTH",
         "Vidyaranyapura","Site 14, Swaghat Layout, Vidyaranyapura, Bengaluru – 560097",
         13.0785,77.5592,"560097","non_moveable","residential","individual_house","na","na",
         "G+2 House · 1,200 Sq. Ft. · North Facing · Physical Possession · 3 BHK",
         "Physical","Subject to SARFAESI Sec.13(2) verification","Verify BBMP tax dues before bidding",
         "e-BKray / Canara Bank Portal",16200000,1620000,100000,16200000,
         "31 Dec 2026","02 Jan 2027","2027-01-02T10:00:00Z","Live Bidding",
         "/media/swaghat-1.jpeg","/media/swaghat-2.jpeg","/media/swaghat-video.mp4",now),

        ("BLR-PROP-102","State Bank of India","Recovery Officer, East Zone",
         "3 BHK Flat — Whitefield Main Road, Bengaluru","EAST",
         "Whitefield","Tower B, Flat 402, Whitefield Main Road, Bengaluru – 560066",
         12.9698,77.7499,"560066","non_moveable","residential","flat_apartment","na","na",
         "3 BHK Flat · 1,650 Sq. Ft. · East Facing · Symbolic Possession · Society Amenities",
         "Symbolic","Verify society NOC and encumbrance certificate","Maintenance dues pending — verify",
         "SBI e-Auction",11500000,1150000,100000,11500000,
         "16 Jan 2027","18 Jan 2027","2027-01-18T11:00:00Z","Upcoming",
         "","","",now),

        ("BLR-PROP-103","Punjab National Bank","Authorized Officer, South Zone",
         "Residential Plot — Jayanagar 9th Block, Bengaluru","SOUTH",
         "Jayanagar","No. 23, 9th Block, Jayanagar, Bengaluru – 560069",
         12.9253,77.5939,"560069","non_moveable","residential","residential_plot","na","na",
         "Residential Site · 1,200 Sq. Ft. BDA approved layout · Corner site · Physical Possession",
         "Physical","Clear title as per bank records","BBMP dues verified — nil outstanding",
         "PNB e-Auction Portal",8500000,850000,50000,8500000,
         "10 Jan 2027","12 Jan 2027","2027-01-12T10:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-PROP-104","HDFC Bank","Recovery Desk, West Branch",
         "Commercial Shop / Showroom — Rajajinagar Main Road","WEST",
         "Rajajinagar","Ground Floor, Shop No. 7, Rajajinagar Main Road, Bengaluru – 560010",
         12.9908,77.5553,"560010","non_moveable","commercial_land","retail_shop","na","na",
         "Commercial Shop · 450 Sq. Ft. · Ground Floor · High Footfall Area · Physical Possession",
         "Physical","Encumbrance certificate available on request","Property tax clear as of March 2026",
         "HDFC Bank e-Auction",6800000,680000,50000,6800000,
         "20 Jan 2027","22 Jan 2027","2027-01-22T10:00:00Z","Upcoming",
         "","","",now),

        ("BLR-2W-201","ICICI Bank","Recovery Desk, North Bengaluru",
         "Gearless Scooty (Petrol) — Hebbal Stockyard, Bengaluru","NORTH",
         "Hebbal","Hebbal Two-Wheeler Recovery Yard, Bellary Road, Bengaluru – 560024",
         13.0358,77.5970,"560024","moveable","2_wheeler","scooty","non_electric","petrol",
         "Scooty · 110cc–125cc · Petrol · KA Registration · 2019–2021 Model · As-Is-Where-Is",
         "Physical","Yard auction — as-is-where-is condition","RTO hypothecation NOC required from bank",
         "ICICI Bank Yard Auction",48000,4800,2000,48000,
         "22 Dec 2026","24 Dec 2026","2026-12-24T10:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-2W-202","Axis Bank","Asset Recovery, West Zone",
         "Commuter Bike (Petrol) — Rajajinagar Stockyard","WEST",
         "Rajajinagar","Rajajinagar Vehicle Stockyard, Bengaluru – 560010",
         12.9908,77.5553,"560010","moveable","2_wheeler","commuter_bike","non_electric","petrol",
         "Commuter Bike · 100cc–150cc · Petrol · KA Registration · Yard Pickup",
         "Physical","As-is-where-is condition","Hypothecation clearance required",
         "Axis Bank Yard Auction",65000,6500,2000,65000,
         "22 Dec 2026","24 Dec 2026","2026-12-24T11:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-2W-203","HDFC Bank","Recovery Desk, East Zone",
         "Electric Two-Wheeler — Whitefield EV Recovery Yard","EAST",
         "Whitefield","Whitefield EV Recovery Center, ITPL Road, Bengaluru – 560066",
         12.9816,77.7499,"560066","moveable","2_wheeler","electric_2w","electric","electric",
         "Electric Scooter · Battery 2.5kWh · KA Registration · 2022 Model · Battery + Motor check at yard",
         "Physical","As-is-where-is — battery health to be verified independently","RTO transfer documentation required",
         "HDFC Bank EV Yard Auction",56000,5600,2000,56000,
         "25 Dec 2026","27 Dec 2026","2026-12-27T10:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-4W-301","Bank of Baroda","Recovery Officer, North Zone",
         "Diesel SUV / MUV — Yelahanka Vehicle Yard, Bengaluru","NORTH",
         "Yelahanka","Yelahanka Vehicle Impound Yard, NH-44, Bengaluru – 560064",
         13.1007,77.5963,"560064","moveable","4_wheeler","suv_muv","non_electric","diesel",
         "SUV / MUV · 1500cc–2000cc Diesel · KA Registration · 2018–2020 Model · Yard Inspection Available",
         "Physical","As-is-where-is — odometer & service history at yard","RTO transfer + NOC required",
         "Bank of Baroda Yard Auction",780000,78000,25000,780000,
         "27 Dec 2026","29 Dec 2026","2026-12-29T10:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-4W-302","Union Bank of India","Recovery Desk, South Zone",
         "Petrol Hatchback — Koramangala Stockyard, Bengaluru","SOUTH",
         "Koramangala","South Bengaluru Vehicle Recovery Yard, Koramangala – 560034",
         12.9279,77.6271,"560034","moveable","4_wheeler","hatchback","non_electric","petrol",
         "Hatchback · 1000cc–1200cc Petrol · KA Registration · 2017–2019 Model",
         "Physical","Condition as-is — buyer to inspect before bidding","Hypothecation clearance from bank",
         "Union Bank Yard Auction",320000,32000,10000,320000,
         "28 Dec 2026","30 Dec 2026","2026-12-30T11:00:00Z","Live Bidding",
         "","","",now),

        ("BLR-COM-401","Union Bank of India","Commercial Recovery Desk",
         "Diesel Truck / Lorry — South Bengaluru Commercial Yard","SOUTH",
         "Koramangala","South Bengaluru Commercial Vehicle Yard, Bommanahalli – 560068",
         12.8958,77.6181,"560068","moveable","commercial_heavy","lorry_truck","non_electric","diesel",
         "Truck / Lorry · 10–15 Ton Capacity · Diesel · KA Registration · Commercial Yard",
         "Physical","As-is-where-is commercial yard sale","Commercial vehicle transfer norms apply",
         "Union Bank Commercial Auction",950000,95000,25000,950000,
         "28 Dec 2026","30 Dec 2026","2026-12-30T10:00:00Z","Live Bidding",
         "","","",now),
    ]

    col_sql = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))
    sql = f"INSERT OR IGNORE INTO listings ({col_sql}) VALUES ({placeholders})"

    with get_conn() as conn:
        inserted = 0
        for row in listings:
            assert len(row) == len(columns), f"Row mismatch: {len(row)} vs {len(columns)}"
            conn.execute(sql, row)
            inserted += 1

    print(f"✅ Seeded {inserted} listings into database.")
    print("   Run: uvicorn server.main:app --reload")


if __name__ == "__main__":
    seed()
