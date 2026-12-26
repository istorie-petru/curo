BEGIN TRANSACTION;
CREATE TABLE tracks (
  key TEXT PRIMARY KEY,          -- 'file:<absolute path>' or 'server:<id>'
  path TEXT NOT NULL DEFAULT '',  -- the local file, when there is one
  server_id INTEGER,              -- the Sound track id, when the server has it
  server_path TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '', album TEXT NOT NULL DEFAULT '', albumartist TEXT NOT NULL DEFAULT '',
  track INTEGER NOT NULL DEFAULT 0, disc INTEGER NOT NULL DEFAULT 0, year TEXT NOT NULL DEFAULT '', genre TEXT NOT NULL DEFAULT '',
  duration REAL NOT NULL DEFAULT 0, mtime REAL NOT NULL DEFAULT 0, favourite INTEGER NOT NULL DEFAULT 0
, plays INTEGER NOT NULL DEFAULT 0, gain REAL, added TEXT NOT NULL DEFAULT '', o_title TEXT, o_artist TEXT, o_album TEXT, o_albumartist TEXT);
INSERT INTO "tracks" VALUES('file:/m/a.ogg','/m/a.ogg',NULL,'','Song A','Artist','Album','Artist',1,0,'','',200.0,1.0,0,0,NULL,'',NULL,NULL,NULL,NULL);
CREATE INDEX tracks_album ON tracks (albumartist, album, disc, track);
COMMIT;
