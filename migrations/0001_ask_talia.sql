CREATE TABLE questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    name TEXT,
    topic TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'answered', 'declined')),
    answer TEXT,
    answered_at TEXT,
    approved_at TEXT,
    approved_by TEXT,
    skit_flag INTEGER NOT NULL DEFAULT 0 CHECK (skit_flag IN (0, 1)),
    ip_hash TEXT,
    CHECK (status <> 'answered' OR (length(trim(coalesce(answer, ''))) > 0 AND answered_at IS NOT NULL)),
    CHECK (
        (approved_at IS NULL AND approved_by IS NULL)
        OR (approved_at IS NOT NULL AND length(trim(coalesce(approved_by, ''))) > 0 AND status = 'answered')
    )
);

CREATE INDEX questions_daily_limit ON questions (ip_hash) WHERE ip_hash IS NOT NULL;
CREATE INDEX questions_review_queue ON questions (status, created_at);
