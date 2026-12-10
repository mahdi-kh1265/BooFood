CREATE TABLE restaurant_profiles (
 restaurant_id TEXT PRIMARY KEY,
 household_id TEXT NOT NULL,
 official_name TEXT NOT NULL DEFAULT '',
 description TEXT NOT NULL DEFAULT '',
 website_url TEXT,
 menu_url TEXT,
 source_url TEXT,
 verified_at TEXT,
 operating_status TEXT NOT NULL DEFAULT 'unknown' CHECK(operating_status IN ('operating','temporarily_closed','permanently_closed','not_yet_open','unknown')),
 price_basis TEXT NOT NULL DEFAULT '',
 uncertainty TEXT NOT NULL DEFAULT '',
 version INTEGER NOT NULL DEFAULT 1,
 FOREIGN KEY(household_id,restaurant_id) REFERENCES restaurants(household_id,id)
);
CREATE TABLE location_details (
 location_id TEXT PRIMARY KEY,
 household_id TEXT NOT NULL,
 phone TEXT NOT NULL DEFAULT '',
 hours_source_url TEXT,
 source_kind TEXT NOT NULL DEFAULT 'unknown' CHECK(source_kind IN ('official','secondary','unknown')),
 verified_at TEXT,
 uncertainty TEXT NOT NULL DEFAULT '',
 version INTEGER NOT NULL DEFAULT 1,
 FOREIGN KEY(household_id,location_id) REFERENCES locations(household_id,id)
);
CREATE TABLE menu_items (
 id TEXT PRIMARY KEY,
 household_id TEXT NOT NULL,
 restaurant_id TEXT NOT NULL,
 location_id TEXT,
 vendor TEXT NOT NULL DEFAULT '',
 name TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT '',
 description TEXT NOT NULL DEFAULT '',
 price_cents INTEGER CHECK(price_cents>=0),
 portion TEXT NOT NULL DEFAULT '',
 availability TEXT NOT NULL DEFAULT '',
 suitability TEXT NOT NULL DEFAULT 'unknown' CHECK(suitability IN ('suitable','confirm','unsuitable','unknown')),
 dietary_notes TEXT NOT NULL DEFAULT '',
 source_url TEXT,
 verified_at TEXT,
 version INTEGER NOT NULL DEFAULT 1,
 deleted_at TEXT,
 UNIQUE(household_id,id),
 FOREIGN KEY(household_id,restaurant_id) REFERENCES restaurants(household_id,id),
 FOREIGN KEY(household_id,location_id) REFERENCES locations(household_id,id)
);
CREATE INDEX menu_items_place ON menu_items(household_id,restaurant_id,deleted_at);
