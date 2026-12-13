-- x-ring state. One row per scheduled action.
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS accounts (
  handle      TEXT PRIMARY KEY,
  weight      REAL DEFAULT 1.0,   -- relative posting share
  daily_cap   INTEGER DEFAULT 4,  -- max originals per day
  ring_max    INTEGER DEFAULT 8,  -- max reposts per day
  state       TEXT DEFAULT 'new', -- new | warming | active | paused
  last_post_at TEXT
);

CREATE TABLE IF NOT EXISTS posts (
  id          TEXT PRIMARY KEY,
  account     TEXT NOT NULL,
  text        TEXT NOT NULL,
  media       TEXT,               -- local path or NULL
  due_at      TEXT NOT NULL,
  state       TEXT DEFAULT 'queued', -- queued | posting | done | failed | skipped
  x_id        TEXT,
  error       TEXT,
  tries       INTEGER DEFAULT 0,
  seeded      INTEGER DEFAULT 0,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_due ON posts(state, due_at);

CREATE TABLE IF NOT EXISTS ring (
  id          TEXT PRIMARY KEY,
  account     TEXT NOT NULL,      -- account doing the repost/quote
  target_id   TEXT NOT NULL,      -- x post id
  kind        TEXT NOT NULL,      -- repost | quote | like
  comment     TEXT,               -- quote text
  due_at      TEXT NOT NULL,
  state       TEXT DEFAULT 'queued',
  error       TEXT,
  tries       INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ring_due ON ring(state, due_at);

CREATE TABLE IF NOT EXISTS runlog (
  ts          TEXT NOT NULL,
  level       TEXT NOT NULL,
  account     TEXT,
  msg         TEXT NOT NULL
);
