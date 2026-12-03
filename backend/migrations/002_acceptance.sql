CREATE TABLE repair_events (
    id uuid PRIMARY KEY,
    stand_id text NOT NULL,
    repaired_at timestamptz NOT NULL,
    note text,
    recorded_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT repair_events_stand_time_key UNIQUE (stand_id, repaired_at)
);
CREATE INDEX repair_events_stand ON repair_events (stand_id, repaired_at);

CREATE TABLE acceptance_cases (
    id uuid PRIMARY KEY,
    stand_id text NOT NULL,
    repair_id uuid NOT NULL REFERENCES repair_events(id),
    state text NOT NULL DEFAULT 'assessing' CHECK (state IN ('assessing','returnable','returned','paused','recalled','reacceptance')),
    resume_state text CHECK (resume_state IN ('returnable','returned')),
    reduction double precision,
    reference_stands jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(reference_stands) = 'array'),
    tainted_stands jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(tainted_stands) = 'array'),
    evaluated_at timestamptz,
    returned_section text,
    returned_at timestamptz,
    signed_by text,
    recalled_at timestamptz,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((state = 'paused') = (resume_state IS NOT NULL)),
    CHECK ((state = 'recalled') = (recalled_at IS NOT NULL)),
    CHECK (state <> 'returned' OR (returned_at IS NOT NULL AND signed_by IS NOT NULL))
);
CREATE INDEX acceptance_cases_stand ON acceptance_cases (stand_id, created_at DESC);

CREATE TABLE comparison_tickets (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES acceptance_cases(id),
    phase text NOT NULL CHECK (phase IN ('pre','post')),
    reference_stand text NOT NULL,
    stand_first integer NOT NULL CHECK (stand_first IN (0,1)),
    voter text NOT NULL,
    compared_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tickets_natural_key UNIQUE (case_id, phase, reference_stand, voter, compared_at)
);
CREATE INDEX tickets_case ON comparison_tickets (case_id, phase);

CREATE TABLE acceptance_evaluations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES acceptance_cases(id),
    kind text NOT NULL CHECK (kind IN ('initial','recalc','revoke','reacceptance')),
    reference_stands jsonb NOT NULL CHECK (jsonb_typeof(reference_stands) = 'array'),
    excluded_stands jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(excluded_stands) = 'array'),
    pre_probability double precision,
    post_probability double precision,
    reduction double precision,
    passed boolean NOT NULL,
    reason text,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX evaluations_case ON acceptance_evaluations (case_id, id DESC);
