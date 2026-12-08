-- Example data for the operations DB (ops-db, mission operations). Design: docs/design/reviews/data-workflow-review.md section 7 (ops-db tables).
-- Uses the same work numbers as the development DB. Running it again gives the same result (also on a DB loaded with an earlier version with other wording; see the dev-db.sql header).
-- To remove: drop table mission_profiles, workflow_events, configurations, handoffs cascade;
set client_min_messages = warning;
begin;

create or replace function dt_digest(t text) returns text language sql immutable
  as $$ select encode(sha256(convert_to(t, 'UTF8')), 'hex') $$;
comment on function dt_digest(text) is 'Computes the hash (SHA-256) for the sample data. The same input string gives the same hash in all three DBs';

create table if not exists handoffs (
  handoff_id text primary key, producer_id text not null, idempotency_key text not null, release_id text not null,
  manifest_digest text not null, target_config text, state text not null, receipt_id text, accepted_at timestamptz,
  unique (producer_id, idempotency_key));
comment on table handoffs is 'Approved releases accepted from the development organisation';
comment on column handoffs.handoff_id is 'Handover number (same number as in the development organisation)';
comment on column handoffs.producer_id is 'Sending system';
comment on column handoffs.idempotency_key is 'Deduplication key';
comment on column handoffs.release_id is 'Release number of the development organisation';
comment on column handoffs.manifest_digest is 'Hash of the received release manifest (accepted if it matches the value sent by the development organisation)';
comment on column handoffs.target_config is 'Target configuration';
comment on column handoffs.state is 'State';
comment on column handoffs.receipt_id is 'Acceptance confirmation number sent to the development organisation';
comment on column handoffs.accepted_at is 'Acceptance completion time';

create table if not exists configurations (
  configuration_id text primary key, handoff_id text not null references handoffs, name text not null, version text not null,
  state text not null check (state in ('STAGED', 'ACTIVE', 'RETIRED')), previous_configuration_id text,
  registered_at timestamptz not null);
comment on table configurations is 'Operational configuration: software versions applied to the satellite and ground station. A version that is only accepted is "Staged", one applied to operations is "In operation"';
comment on column configurations.configuration_id is 'Configuration number';
comment on column configurations.handoff_id is 'Underlying acceptance';
comment on column configurations.name is 'Name';
comment on column configurations.version is 'Version';
comment on column configurations.state is 'State';
comment on column configurations.previous_configuration_id is 'Configuration number used before the replacement';
comment on column configurations.registered_at is 'Registration time';

create table if not exists mission_profiles (
  profile_id text not null, configuration_id text not null references configurations, item text not null,
  approved_value text not null, approved_at timestamptz not null,
  primary key (profile_id, item));
comment on table mission_profiles is 'Approved mission profile: setting values approved for use in passes with the operational configuration';
comment on column mission_profiles.profile_id is 'Profile number';
comment on column mission_profiles.configuration_id is 'Target operational configuration';
comment on column mission_profiles.item is 'Setting item';
comment on column mission_profiles.approved_value is 'Approved value';
comment on column mission_profiles.approved_at is 'Approval time';

create table if not exists workflow_events (
  workflow_id text not null, at timestamptz not null, site text not null, step text not null, detail text,
  primary key (workflow_id, step));
comment on table workflow_events is 'Chronological record of workflow steps (operations organisation)';
comment on column workflow_events.workflow_id is 'Workflow number';
comment on column workflow_events.at is 'Time';
comment on column workflow_events.site is 'Performed by';
comment on column workflow_events.step is 'Step';
comment on column workflow_events.detail is 'Details';

insert into handoffs values
  ('HO-0101', 'dev-api', 'WF-2026-0101/handoff', 'REL-0101', dt_digest('manifest|REL-0101'), 'KSAT-1 flight configuration B', 'HANDOFF_ACCEPTED', 'JN-ACC-0101', '2026-11-06 16:15+09'),
  ('HO-0117', 'dev-api', 'WF-2026-0117/handoff', 'REL-0117', dt_digest('manifest|REL-0117'), 'KSAT-1 flight configuration B', 'HANDOFF_ACCEPTED', 'JN-ACC-0117', '2026-11-14 17:40+09')
  on conflict do nothing;

insert into configurations values
  ('CFG-0101', 'HO-0101', 'KSAT-1 flight software', '1.3.2', 'ACTIVE', null, '2026-11-06 16:30+09'),
  ('CFG-0117', 'HO-0117', 'KSAT-1 flight software', '1.4.0', 'STAGED', 'CFG-0101', '2026-11-14 17:50+09')
  on conflict do nothing;

-- Approved mission profile of CFG-0117: antenna pointing azimuth error 0° (as the orbit prediction), elevation 8° for enabling telemetry sending
insert into mission_profiles values
  ('PRF-0117', 'CFG-0117', 'pointing_bias_deg', '0', '2026-11-14 18:00+09'),
  ('PRF-0117', 'CFG-0117', 'tm_enable_el_deg', '8', '2026-11-14 18:00+09')
  on conflict do nothing;

-- The step name is part of the primary key, so rows of an earlier version with other names do not clash with the new rows and remain. Only the rows of the three example work items are deleted and inserted again
delete from workflow_events where workflow_id in ('WF-2026-0101', 'WF-2026-0117', 'WF-2026-0123');

insert into workflow_events values
  ('WF-2026-0101', '2026-11-05 14:06+09', 'Mission operations', 'Release received', 'Received by the release DMZ relay and fetched by the operations business server'),
  ('WF-2026-0101', '2026-11-06 16:10+09', 'Mission operations', 'Release verification', 'Release manifest hash matches the value of the development organisation'),
  ('WF-2026-0101', '2026-11-06 16:15+09', 'Mission operations', 'Acceptance complete', 'Acceptance confirmation sent to the development organisation'),
  ('WF-2026-0101', '2026-11-06 16:30+09', 'Mission operations', 'Operational configuration registration', '1.3.2 registered as in operation (ACTIVE)'),
  ('WF-2026-0117', '2026-11-13 14:26+09', 'Mission operations', 'Release received', 'Received by the release DMZ relay and fetched by the operations business server'),
  ('WF-2026-0117', '2026-11-14 17:35+09', 'Mission operations', 'Release verification', 'Release manifest hash matches the value of the development organisation'),
  ('WF-2026-0117', '2026-11-14 17:40+09', 'Mission operations', 'Acceptance complete', 'Acceptance confirmation sent to the development organisation'),
  ('WF-2026-0117', '2026-11-14 17:50+09', 'Mission operations', 'Operational configuration registration', '1.4.0 registered as staged (STAGED). 1.3.2 is still in operation')
  on conflict (workflow_id, step) do update set at = excluded.at, site = excluded.site, detail = excluded.detail;

commit;
