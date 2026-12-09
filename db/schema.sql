-- PA Housing Votes review tracker: human-generated state only.
-- Bills, memos, votes and drafts stay as files in git; rows here point at them
-- by bill id (e.g. "HB2186", "house-memo-47776") or draft path (e.g. "drafts/adu-2027.md").

create table if not exists reviewers (
  id          serial primary key,
  name        text not null,
  email       text not null unique,          -- stored lowercase; only these emails can sign in
  is_admin    boolean not null default false, -- admins manage reviewers, items, rounds, decisions
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);
-- Upgrades from the personal-link version:
alter table reviewers add column if not exists is_admin boolean not null default false;
alter table reviewers drop column if exists token_hash;

-- One-time email codes (stored hashed) and browser sessions (token stored hashed).
create table if not exists login_codes (
  id          serial primary key,
  email       text not null,
  code_hash   text not null,
  attempts    smallint not null default 0,
  used_at     timestamptz,
  expires_at  timestamptz not null,
  created_at  timestamptz not null default now()
);
create index if not exists login_codes_email_idx on login_codes (email, created_at);

create table if not exists sessions (
  token_hash  text primary key,
  reviewer_id integer not null references reviewers (id) on delete cascade,
  expires_at  timestamptz not null,
  created_at  timestamptz not null default now()
);

create table if not exists tracked_items (
  id          serial primary key,
  kind        text not null check (kind in ('bill', 'memo', 'draft', 'concept')),
  ref         text not null unique,          -- bill id or draft path
  topic       text not null,                 -- lane/theme, e.g. adu, missing_middle
  title       text not null,
  doc_url     text,                          -- Google Doc used for line comments
  compare_ref text references tracked_items (ref), -- our draft this bill is compared against
  status      text not null default 'tracking' check (status in ('tracking', 'in_review', 'decided', 'dropped')),
  created_by  integer references reviewers (id),
  created_at  timestamptz not null default now()
);

create table if not exists rounds (
  id          serial primary key,
  item_id     integer not null references tracked_items (id) on delete cascade,
  status      text not null default 'open' check (status in ('open', 'closed', 'decided')),
  question    text,                           -- what we need decided this round
  opens_at    timestamptz not null default now(),
  closes_at   timestamptz not null
);
create index if not exists rounds_item_idx on rounds (item_id);

create table if not exists votes (
  round_id    integer not null references rounds (id) on delete cascade,
  reviewer_id integer not null references reviewers (id),
  position    text not null check (position in ('endorse', 'amend', 'oppose', 'watch', 'not_sure')),
  note        text,
  updated_at  timestamptz not null default now(),
  primary key (round_id, reviewer_id)
);

create table if not exists decisions (
  round_id    integer primary key references rounds (id) on delete cascade,
  outcome     text not null check (outcome in ('endorse', 'amend', 'oppose', 'watch')),
  rationale   text,
  amendments  text,
  decided_at  timestamptz not null default now()
);
