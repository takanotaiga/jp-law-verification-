PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS revision (
    id TEXT PRIMARY KEY, law TEXT NOT NULL, label_date TEXT NOT NULL, amendment TEXT NOT NULL,
    kind TEXT NOT NULL, number TEXT NOT NULL, title TEXT NOT NULL, abbrev TEXT NOT NULL,
    source TEXT NOT NULL, locator TEXT NOT NULL, sha256 TEXT NOT NULL,
    metadata TEXT NOT NULL, tags TEXT NOT NULL, elements INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS revisions_law ON revision(law, label_date);
CREATE TABLE IF NOT EXISTS node (
    revision TEXT REFERENCES revision(id) ON DELETE CASCADE, path TEXT,
    parent TEXT, scope TEXT NOT NULL, kind TEXT NOT NULL, num TEXT NOT NULL,
    title TEXT NOT NULL, deleted INTEGER NOT NULL, hidden INTEGER NOT NULL,
    quoted INTEGER NOT NULL, article TEXT NOT NULL, paragraph TEXT NOT NULL,
    PRIMARY KEY(revision, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS provision_index ON node(revision, scope, kind, article, paragraph, num);
CREATE TABLE IF NOT EXISTS sentence (
    revision TEXT REFERENCES revision(id) ON DELETE CASCADE, path TEXT,
    owner TEXT NOT NULL, scope TEXT NOT NULL, article TEXT NOT NULL, paragraph TEXT NOT NULL,
    item TEXT NOT NULL, active INTEGER NOT NULL, quoted INTEGER NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY(revision, path)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inventory (
    law TEXT PRIMARY KEY, revision TEXT NOT NULL, asof TEXT NOT NULL,
    status TEXT NOT NULL, repeal TEXT NOT NULL, metadata TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ingestion_error (id TEXT PRIMARY KEY, error TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS run_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reference (
    revision TEXT, path TEXT, start INTEGER, end INTEGER NOT NULL, quote TEXT NOT NULL,
    kind TEXT NOT NULL, status TEXT NOT NULL, target_revision TEXT NOT NULL,
    target_scope TEXT NOT NULL, article TEXT NOT NULL, paragraph TEXT NOT NULL,
    item TEXT NOT NULL, target_paths TEXT NOT NULL, assumptions TEXT NOT NULL,
    PRIMARY KEY(revision, path, start)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ref_status ON reference(status, kind);
CREATE TABLE IF NOT EXISTS finding (
    id TEXT PRIMARY KEY, class TEXT NOT NULL, grade TEXT NOT NULL,
    revision TEXT NOT NULL, path TEXT NOT NULL, evidence TEXT NOT NULL,
    certificate TEXT NOT NULL DEFAULT ''
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS finding_class ON finding(class, grade);
CREATE INDEX IF NOT EXISTS finding_revision ON finding(revision);
CREATE TABLE IF NOT EXISTS signal (
    revision TEXT, path TEXT, class TEXT, details TEXT NOT NULL,
    PRIMARY KEY(revision, path, class)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS analysis_done (
    revision TEXT PRIMARY KEY, context_hash TEXT NOT NULL
) WITHOUT ROWID;
