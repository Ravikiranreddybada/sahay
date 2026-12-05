-- Account holder's acceptance of the disclaimer, versioned by wording hash (S-17).
CREATE TABLE IF NOT EXISTS disclaimer_acceptances (
    user_id TEXT NOT NULL,
    wording_version TEXT NOT NULL,
    accepted_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (user_id, wording_version)
);
