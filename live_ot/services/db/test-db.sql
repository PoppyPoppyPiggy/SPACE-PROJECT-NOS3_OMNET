-- Example data for the test DB (test-db, OT&E cluster). Design: docs/design/reviews/data-workflow-review.md section 7 (test-db tables).
-- Uses the same work numbers as the development DB (WF-2026-0101, 0117, 0123). Running it again gives the same result (also on a DB loaded with an earlier version with other wording; see the dev-db.sql header).
-- To remove: drop table workflow_events, test_samples, test_results, test_jobs, test_requests cascade;
set client_min_messages = warning;
begin;

create or replace function dt_digest(t text) returns text language sql immutable
  as $$ select encode(sha256(convert_to(t, 'UTF8')), 'hex') $$;
comment on function dt_digest(text) is 'Computes the hash (SHA-256) for the sample data. The same input string gives the same hash in all three DBs';

create table if not exists test_requests (
  test_request_id text primary key, producer_id text not null, idempotency_key text not null, workflow_id text not null,
  input_digest text not null, test_plan text not null, target_config text, requested_at timestamptz not null,
  unique (producer_id, idempotency_key));
comment on table test_requests is 'Test requests received from the development organisation. A request received twice is recorded only once';
comment on column test_requests.test_request_id is 'Test request number';
comment on column test_requests.producer_id is 'System that sent the request';
comment on column test_requests.idempotency_key is 'Deduplication key (a request with the same key is processed only once)';
comment on column test_requests.workflow_id is 'Workflow number of the development organisation';
comment on column test_requests.input_digest is 'Hash of the file under test';
comment on column test_requests.test_plan is 'Test plan';
comment on column test_requests.target_config is 'Configuration under test';
comment on column test_requests.requested_at is 'Reception time';

create table if not exists test_jobs (
  test_run_id text primary key, test_request_id text not null unique references test_requests, input_digest text not null,
  local_object_digest text not null, facility text not null, state text not null, execution_attempt int not null,
  started_at timestamptz, finished_at timestamptz);
comment on table test_jobs is 'Test run records. A run starts only when the hash of the received file matches the hash in the request';
comment on column test_jobs.test_run_id is 'Test run number';
comment on column test_jobs.test_request_id is 'Test request number';
comment on column test_jobs.input_digest is 'File hash stated in the request';
comment on column test_jobs.local_object_digest is 'Hash of the file received and stored by the manufacturing and test organisation (the test starts if it matches the hash in the request)';
comment on column test_jobs.facility is 'Test facility';
comment on column test_jobs.state is 'State';
comment on column test_jobs.execution_attempt is 'Attempt number (increases when rerun after a fault)';
comment on column test_jobs.started_at is 'Start time';
comment on column test_jobs.finished_at is 'End time';

create table if not exists test_results (
  result_id text primary key, test_run_id text not null unique references test_jobs,
  verdict text not null check (verdict in ('PASS', 'FAIL')), report_digest text not null, runner_version text not null,
  summary text, completed_at timestamptz not null);
comment on table test_results is 'Test verdicts and reports';
comment on column test_results.result_id is 'Result number';
comment on column test_results.test_run_id is 'Test run number';
comment on column test_results.verdict is 'Verdict';
comment on column test_results.report_digest is 'Report hash';
comment on column test_results.runner_version is 'Test program version';
comment on column test_results.summary is 'Summary';
comment on column test_results.completed_at is 'Verdict time';

create table if not exists test_samples (
  test_run_id text not null references test_jobs, channel text not null, sequence int not null,
  sampled_at timestamptz not null, value double precision not null, unit text not null, quality text not null,
  primary key (test_run_id, channel, sequence));
comment on table test_samples is 'Values measured during the test (time series). Example: pressure and temperature of the thermal vacuum chamber';
comment on column test_samples.test_run_id is 'Test run number';
comment on column test_samples.channel is 'Measured item';
comment on column test_samples.sequence is 'Sequence number';
comment on column test_samples.sampled_at is 'Measurement time';
comment on column test_samples.value is 'Value';
comment on column test_samples.unit is 'Unit';
comment on column test_samples.quality is 'Quality of the value';

create table if not exists workflow_events (
  workflow_id text not null, at timestamptz not null, site text not null, step text not null, detail text,
  primary key (workflow_id, step));
comment on table workflow_events is 'Chronological record of workflow steps (manufacturing and test organisation)';
comment on column workflow_events.workflow_id is 'Workflow number';
comment on column workflow_events.at is 'Time';
comment on column workflow_events.site is 'Performed by';
comment on column workflow_events.step is 'Step';
comment on column workflow_events.detail is 'Details';

insert into test_requests values
  ('TR-0101', 'dev-api', 'WF-2026-0101/test', 'WF-2026-0101', dt_digest('KSAT-1|Flight software|1.3.2'), 'Thermal vacuum test TVAC-07', 'KSAT-1 flight configuration B', '2026-11-02 09:21+09'),
  ('TR-0117', 'dev-api', 'WF-2026-0117/test', 'WF-2026-0117', dt_digest('KSAT-1|Flight software|1.4.0'), 'Thermal vacuum test TVAC-07', 'KSAT-1 flight configuration B', '2026-11-10 10:16+09'),
  ('TR-0123', 'dev-api', 'WF-2026-0123/test', 'WF-2026-0123', dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), 'Interface compatibility test IF-03', 'Ground station S-band', '2026-11-12 15:51+09')
  on conflict do nothing;

insert into test_jobs values
  ('RUN-0101', 'TR-0101', dt_digest('KSAT-1|Flight software|1.3.2'), dt_digest('KSAT-1|Flight software|1.3.2'), 'Thermal vacuum chamber 1', 'COMPLETED', 1, '2026-11-03 10:00+09', '2026-11-04 17:30+09'),
  ('RUN-0117', 'TR-0117', dt_digest('KSAT-1|Flight software|1.4.0'), dt_digest('KSAT-1|Flight software|1.4.0'), 'Thermal vacuum chamber 1', 'COMPLETED', 1, '2026-11-11 10:00+09', '2026-11-12 15:40+09'),
  ('RUN-0123', 'TR-0123', dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), 'Ground station simulator bench', 'COMPLETED', 2, '2026-11-13 09:00+09', '2026-11-13 10:40+09')
  on conflict do nothing;

insert into test_results values
  ('RES-0101', 'RUN-0101', 'PASS', dt_digest('report|RUN-0101'), 'tvac-runner 3.1', 'All functions normal during the cold and hot holds', '2026-11-04 17:55+09'),
  ('RES-0117', 'RUN-0117', 'PASS', dt_digest('report|RUN-0117'), 'tvac-runner 3.2', 'All functions normal during the −40 °C cold and 60 °C hot holds', '2026-11-12 16:00+09'),
  ('RES-0123', 'RUN-0123', 'FAIL', dt_digest('report|RUN-0123'), 'if-runner 1.4', 'Command response time exceeded in 2 cases (limit 500 ms)', '2026-11-13 10:50+09')
  on conflict do nothing;

-- Thermal vacuum test (RUN-0117): after the chamber reaches vacuum, it cycles between −40 °C (cold) and 60 °C (hot)
insert into test_samples values
  ('RUN-0117', 'Chamber pressure', 1, '2026-11-11 10:00+09', 1013, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber pressure', 2, '2026-11-11 10:30+09', 0.21, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber pressure', 3, '2026-11-11 11:00+09', 0.00005, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber pressure', 4, '2026-11-11 14:00+09', 0.0000039, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber pressure', 5, '2026-11-12 09:00+09', 0.0000040, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber pressure', 6, '2026-11-12 15:30+09', 1013, 'mbar', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 1, '2026-11-11 10:00+09', 23.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 2, '2026-11-11 12:00+09', -10.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 3, '2026-11-11 14:00+09', -40.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 4, '2026-11-11 22:00+09', -40.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 5, '2026-11-12 04:00+09', 60.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 6, '2026-11-12 12:00+09', 60.0, '°C', 'GOOD'),
  ('RUN-0117', 'Chamber temperature', 7, '2026-11-12 15:30+09', 24.0, '°C', 'GOOD'),
  ('RUN-0117', 'Satellite payload temperature', 1, '2026-11-11 10:00+09', 23.5, '°C', 'GOOD'),
  ('RUN-0117', 'Satellite payload temperature', 2, '2026-11-11 14:00+09', -31.0, '°C', 'GOOD'),
  ('RUN-0117', 'Satellite payload temperature', 3, '2026-11-11 22:00+09', -38.5, '°C', 'GOOD'),
  ('RUN-0117', 'Satellite payload temperature', 4, '2026-11-12 04:00+09', 41.0, '°C', 'SUSPECT'),
  ('RUN-0117', 'Satellite payload temperature', 5, '2026-11-12 12:00+09', 57.5, '°C', 'GOOD'),
  ('RUN-0123', 'Command response time', 1, '2026-11-13 09:10+09', 180, 'ms', 'GOOD'),
  ('RUN-0123', 'Command response time', 2, '2026-11-13 09:20+09', 210, 'ms', 'GOOD'),
  ('RUN-0123', 'Command response time', 3, '2026-11-13 09:30+09', 640, 'ms', 'GOOD'),
  ('RUN-0123', 'Command response time', 4, '2026-11-13 09:40+09', 195, 'ms', 'GOOD'),
  ('RUN-0123', 'Command response time', 5, '2026-11-13 09:50+09', 720, 'ms', 'GOOD'),
  ('RUN-0123', 'Command response time', 6, '2026-11-13 10:00+09', 205, 'ms', 'GOOD')
  on conflict do nothing;

-- The step name is part of the primary key, so rows of an earlier version with other names do not clash with the new rows and remain. Only the rows of the three example work items are deleted and inserted again
delete from workflow_events where workflow_id in ('WF-2026-0101', 'WF-2026-0117', 'WF-2026-0123');

insert into workflow_events values
  ('WF-2026-0101', '2026-11-02 09:21+09', 'OT&E cluster', 'Test request received', 'Received by the test DMZ relay and fetched by the test business server'),
  ('WF-2026-0101', '2026-11-03 09:40+09', 'OT&E cluster', 'Input file verification', 'Hash of the received file matches the hash in the request'),
  ('WF-2026-0101', '2026-11-03 10:00+09', 'OT&E cluster', 'Test start', 'Thermal vacuum chamber 1'),
  ('WF-2026-0101', '2026-11-04 17:55+09', 'OT&E cluster', 'Test verdict', 'Pass'),
  ('WF-2026-0101', '2026-11-04 18:00+09', 'OT&E cluster', 'Result notice', 'Result delivered to the development organisation through the test DMZ relay'),
  ('WF-2026-0117', '2026-11-10 10:16+09', 'OT&E cluster', 'Test request received', 'Received by the test DMZ relay and fetched by the test business server'),
  ('WF-2026-0117', '2026-11-11 09:40+09', 'OT&E cluster', 'Input file verification', 'Hash of the received file matches the hash in the request'),
  ('WF-2026-0117', '2026-11-11 10:00+09', 'OT&E cluster', 'Test start', 'Thermal vacuum chamber 1. Held at −40 °C and 60 °C after reaching vacuum'),
  ('WF-2026-0117', '2026-11-12 16:00+09', 'OT&E cluster', 'Test verdict', 'Pass'),
  ('WF-2026-0117', '2026-11-12 16:05+09', 'OT&E cluster', 'Result notice', 'Result delivered to the development organisation through the test DMZ relay'),
  ('WF-2026-0123', '2026-11-12 15:51+09', 'OT&E cluster', 'Test request received', 'Received by the test DMZ relay and fetched by the test business server'),
  ('WF-2026-0123', '2026-11-13 08:50+09', 'OT&E cluster', 'Input file verification', 'Hash of the received file matches the hash in the request'),
  ('WF-2026-0123', '2026-11-13 09:00+09', 'OT&E cluster', 'Test start', 'Ground station simulator bench (attempt 2)'),
  ('WF-2026-0123', '2026-11-13 10:50+09', 'OT&E cluster', 'Test verdict', 'Fail. Response time exceeded in 2 cases'),
  ('WF-2026-0123', '2026-11-13 10:52+09', 'OT&E cluster', 'Result notice', 'Result delivered to the development organisation through the test DMZ relay')
  on conflict (workflow_id, step) do update set at = excluded.at, site = excluded.site, detail = excluded.detail;

commit;
