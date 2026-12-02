-- RaceSignal historical database. Built from data/history/*.json by scripts/build_db.py.
-- JSON files are the source of truth (reviewable in git); this database is a query copy.
-- Every fact row carries its source URL, publisher, publication date and evidence tier:
--   1 = primary (organiser, broadcaster, distributor, measurement body, met service)
--   2 = credible secondary (trade and racing press, established newspapers)
--   3 = unverified signal (social posts, low-quality sites): prompts checking, never a fact
-- A figure that cannot be found is recorded as a gap, never estimated.

CREATE TABLE editions (
  id TEXT PRIMARY KEY, race_id TEXT NOT NULL, year INTEGER NOT NULL, date TEXT, date_checked INTEGER NOT NULL,
  date_source TEXT, feature TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('ran','cancelled')),
  winner TEXT, jockey TEXT, trainer TEXT, sp TEXT, favourite_won INTEGER, result_source TEXT NOT NULL, result_tier INTEGER, note TEXT);

CREATE TABLE audiences (
  id INTEGER PRIMARY KEY, edition_id TEXT NOT NULL REFERENCES editions(id), market TEXT, metric TEXT NOT NULL,
  value REAL NOT NULL, unit TEXT NOT NULL, platform TEXT, publisher TEXT, published TEXT, source TEXT NOT NULL,
  tier INTEGER NOT NULL CHECK (tier IN (1,2,3)), status TEXT NOT NULL CHECK (status IN ('reported','revised','unverified','conflicting')),
  revision_of INTEGER REFERENCES audiences(id), note TEXT);

CREATE TABLE broadcasts (
  id INTEGER PRIMARY KEY, edition_id TEXT NOT NULL REFERENCES editions(id), broadcasters INTEGER, territories TEXT,
  publisher TEXT, published TEXT, source TEXT NOT NULL, tier INTEGER NOT NULL, note TEXT);

CREATE TABLE broadcast_partners (
  broadcast_id INTEGER NOT NULL REFERENCES broadcasts(id), edition_id TEXT NOT NULL, name TEXT NOT NULL, market TEXT);

CREATE TABLE clashes (
  id INTEGER PRIMARY KEY, edition_id TEXT NOT NULL REFERENCES editions(id), kind TEXT NOT NULL, event TEXT NOT NULL,
  sport TEXT, date TEXT, local_time TEXT, territories TEXT, note TEXT, source TEXT NOT NULL, tier INTEGER);

CREATE TABLE disruptions (
  id INTEGER PRIMARY KEY, edition_id TEXT NOT NULL REFERENCES editions(id), type TEXT NOT NULL, summary TEXT NOT NULL,
  source TEXT NOT NULL, tier INTEGER NOT NULL);

CREATE TABLE indicators (
  id INTEGER PRIMARY KEY, edition_id TEXT NOT NULL REFERENCES editions(id), metric TEXT NOT NULL, value REAL NOT NULL,
  unit TEXT, publisher TEXT, published TEXT, source TEXT NOT NULL, tier INTEGER NOT NULL, note TEXT);

CREATE TABLE weather (
  edition_id TEXT PRIMARY KEY REFERENCES editions(id), date TEXT, temp_max REAL, temp_min REAL, rain_mm REAL,
  rain_prior_7d_mm REAL, gust_kmh REAL, weather_code INTEGER, source TEXT, method TEXT, collected TEXT);

CREATE TABLE assessments (
  id INTEGER PRIMARY KEY, race_id TEXT NOT NULL, logged TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL,
  outcome INTEGER, source TEXT);

CREATE TABLE gaps (edition_id TEXT NOT NULL REFERENCES editions(id), dataset TEXT NOT NULL, note TEXT);

CREATE VIEW edition_summary AS
SELECT e.id, e.race_id, e.year, e.date, e.status, e.winner,
  (SELECT COUNT(*) FROM audiences a WHERE a.edition_id = e.id AND a.tier < 3) AS audience_figures,
  (SELECT MAX(broadcasters) FROM broadcasts b WHERE b.edition_id = e.id) AS broadcasters,
  (SELECT COUNT(*) FROM clashes c WHERE c.edition_id = e.id) AS clashes,
  (SELECT COUNT(*) FROM disruptions d WHERE d.edition_id = e.id) AS disruptions,
  (SELECT rain_mm FROM weather w WHERE w.edition_id = e.id) AS rain_mm
FROM editions e;
