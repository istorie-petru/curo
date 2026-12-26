BEGIN TRANSACTION;
CREATE TABLE bridge (kind TEXT NOT NULL, uid TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY (kind, uid));
CREATE TABLE items (kind TEXT NOT NULL, uid TEXT NOT NULL, data TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT '',
                                  PRIMARY KEY (kind, uid));
INSERT INTO "items" VALUES('events','e1','{"uid": "e1", "title": "Dentist", "start_at": "2026-12-27T09:00:00", "end_at": "2026-12-27T10:00:00", "updated_at": "2026-12-24T10:00:00+00:00"}','2026-12-24T10:00:00+00:00');
INSERT INTO "items" VALUES('tasks','t1','{"uid": "t1", "title": "Water plants", "level": "in_progress", "updated_at": "2026-12-24T10:00:00+00:00"}','2026-12-24T10:00:00+00:00');
INSERT INTO "items" VALUES('tasks','local-57ca71a7a15b','{"uid": "local-57ca71a7a15b", "updated_at": "", "title": "Call the bank today"}','');
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "meta" VALUES('last_sync','2026-12-24T10:00:00');
CREATE TABLE outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, op TEXT NOT NULL, uid TEXT NOT NULL,
                                   body TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '');
INSERT INTO "outbox" VALUES(1,'tasks','change','t1','{"level": "in_progress"}','2026-12-25T10:26:57+00:00',0,'');
INSERT INTO "outbox" VALUES(2,'tasks','create','local-57ca71a7a15b','{"title": "Call the bank"}','2026-12-25T10:26:57+00:00',0,'');
INSERT INTO "outbox" VALUES(3,'tasks','change','local-57ca71a7a15b','{"title": "Call the bank today"}','2026-12-25T10:26:57+00:00',0,'');
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('outbox',3);
COMMIT;
