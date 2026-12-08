-- Example data for the development DB (dev-db, DT&E cluster). Design: docs/design/reviews/data-workflow-review.md section 7 (dev-db tables).
-- Three work items: WF-2026-0101 (flight SW 1.3.2, in operation) · WF-2026-0117 (flight SW 1.4.0, staged) · WF-2026-0123 (antenna pointing table 0.9.0, test failed, rejected).
-- Running it again gives the same result, also on a DB loaded with an earlier version with other wording: descriptions (COMMENT) are overwritten, work step records
-- of the three example work items are deleted and inserted again, and approval reasons are updated. Other example rows are skipped if they already exist.
-- To remove: drop table workflow_events, handoff_receipts, handoffs, releases, approvals, received_results, workflows, artifacts cascade;
-- The [Data] tab of the web console shows the table and column descriptions (COMMENT) as they are.
set client_min_messages = warning;
begin;

create or replace function dt_digest(t text) returns text language sql immutable
  as $$ select encode(sha256(convert_to(t, 'UTF8')), 'hex') $$;
comment on function dt_digest(text) is 'Computes the hash (SHA-256) for the sample data. The same input string gives the same hash in all three DBs';

create table if not exists artifacts (
  artifact_id text primary key, project text not null, name text not null, version text not null,
  object_digest text not null, bytes bigint not null, build_tool text, created_at timestamptz not null,
  unique (project, name, version));
comment on table artifacts is 'Developed software packages (artifacts). Content and version are not changed after registration';
comment on column artifacts.artifact_id is 'Package number';
comment on column artifacts.project is 'Project (satellite) name';
comment on column artifacts.name is 'Package name';
comment on column artifacts.version is 'Version';
comment on column artifacts.object_digest is 'File hash (SHA-256). Compared by the manufacturing and test organisation and the operations organisation to check that it is the same file';
comment on column artifacts.bytes is 'File size (bytes)';
comment on column artifacts.build_tool is 'Build tool and version';
comment on column artifacts.created_at is 'Registration time';

create table if not exists workflows (
  workflow_id text primary key, artifact_id text not null references artifacts,
  test_request_id text, target_config text, test_plan text, state text not null, updated_at timestamptz not null);
comment on table workflows is 'Current state of each workflow (test, approval and handover of one package)';
comment on column workflows.workflow_id is 'Workflow number (common to the DBs of the three organisations)';
comment on column workflows.artifact_id is 'Target package number';
comment on column workflows.test_request_id is 'Number of the test request sent to the manufacturing and test organisation';
comment on column workflows.target_config is 'Target configuration (satellite or ground station)';
comment on column workflows.test_plan is 'Test plan';
comment on column workflows.state is 'Current step';
comment on column workflows.updated_at is 'Last change time';

create table if not exists received_results (
  result_id text primary key, workflow_id text not null references workflows, remote_test_run_id text not null,
  input_digest text not null, verdict text not null check (verdict in ('PASS', 'FAIL')), report_digest text,
  verified boolean not null, received_at timestamptz not null);
comment on table received_results is 'Test results received from the manufacturing and test organisation';
comment on column received_results.result_id is 'Result number';
comment on column received_results.workflow_id is 'Workflow number';
comment on column received_results.remote_test_run_id is 'Test run number of the manufacturing and test organisation';
comment on column received_results.input_digest is 'Hash of the tested file (must match the package sent by the development organisation)';
comment on column received_results.verdict is 'Verdict';
comment on column received_results.report_digest is 'Test report hash';
comment on column received_results.verified is 'Report received and hash checked';
comment on column received_results.received_at is 'Reception time';

create table if not exists approvals (
  approval_id text primary key, workflow_id text not null references workflows, result_id text not null references received_results,
  artifact_digest text not null, actor text not null, role text not null,
  decision text not null check (decision in ('APPROVED', 'REJECTED')), reason text, decided_at timestamptz not null);
comment on table approvals is 'Approval and rejection records decided by a person on the basis of the test results';
comment on column approvals.approval_id is 'Approval number';
comment on column approvals.workflow_id is 'Workflow number';
comment on column approvals.result_id is 'Underlying test result';
comment on column approvals.artifact_digest is 'Hash of the approved file';
comment on column approvals.actor is 'Decided by';
comment on column approvals.role is 'Role of the decision maker';
comment on column approvals.decision is 'Decision';
comment on column approvals.reason is 'Reason';
comment on column approvals.decided_at is 'Decision time';

create table if not exists releases (
  release_id text primary key, artifact_id text not null references artifacts, result_id text not null references received_results,
  approval_id text not null references approvals, manifest_digest text not null, target_config text, state text not null,
  released_at timestamptz not null);
comment on table releases is 'Approved releases that can be handed over to the operations organisation';
comment on column releases.release_id is 'Release number';
comment on column releases.artifact_id is 'Package number';
comment on column releases.result_id is 'Underlying test result';
comment on column releases.approval_id is 'Underlying approval';
comment on column releases.manifest_digest is 'Release manifest hash (must match the value received by the operations organisation)';
comment on column releases.target_config is 'Target configuration';
comment on column releases.state is 'State';
comment on column releases.released_at is 'Release time';

create table if not exists handoffs (
  handoff_id text primary key, release_id text not null references releases, state text not null, sent_at timestamptz not null);
comment on table handoffs is 'Records of releases handed over to the operations organisation';
comment on column handoffs.handoff_id is 'Handover number';
comment on column handoffs.release_id is 'Release handed over';
comment on column handoffs.state is 'State';
comment on column handoffs.sent_at is 'Send time';

create table if not exists handoff_receipts (
  receipt_id text primary key, handoff_id text not null unique references handoffs, remote_ref text not null,
  manifest_digest text not null, received_at timestamptz not null);
comment on table handoff_receipts is 'Acceptance confirmations sent by the operations organisation';
comment on column handoff_receipts.receipt_id is 'Confirmation number';
comment on column handoff_receipts.handoff_id is 'Handover number';
comment on column handoff_receipts.remote_ref is 'Acceptance confirmation number of the operations organisation';
comment on column handoff_receipts.manifest_digest is 'Hash of the release manifest received by the operations organisation';
comment on column handoff_receipts.received_at is 'Reception time of the acceptance confirmation';

create table if not exists workflow_events (
  workflow_id text not null, at timestamptz not null, site text not null, step text not null, detail text,
  primary key (workflow_id, step));
comment on table workflow_events is 'Chronological record of workflow steps (development organisation)';
comment on column workflow_events.workflow_id is 'Workflow number';
comment on column workflow_events.at is 'Time';
comment on column workflow_events.site is 'Performed by';
comment on column workflow_events.step is 'Step';
comment on column workflow_events.detail is 'Details';

insert into artifacts values
  ('ART-0101', 'KSAT-1', 'Flight software', '1.3.2', dt_digest('KSAT-1|Flight software|1.3.2'), 17842176, 'build-kit 2.4', '2026-11-02 09:12+09'),
  ('ART-0117', 'KSAT-1', 'Flight software', '1.4.0', dt_digest('KSAT-1|Flight software|1.4.0'), 18432000, 'build-kit 2.5', '2026-11-10 10:05+09'),
  ('ART-0123', 'KSAT-1', 'Ground station antenna pointing table', '0.9.0', dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), 524288, 'fds-export 1.1', '2026-11-12 15:40+09')
  on conflict do nothing;

insert into workflows values
  ('WF-2026-0101', 'ART-0101', 'TR-0101', 'KSAT-1 flight configuration B', 'Thermal vacuum test TVAC-07', 'HANDOFF_ACCEPTED', '2026-11-06 16:20+09'),
  ('WF-2026-0117', 'ART-0117', 'TR-0117', 'KSAT-1 flight configuration B', 'Thermal vacuum test TVAC-07', 'HANDOFF_ACCEPTED', '2026-11-14 17:45+09'),
  ('WF-2026-0123', 'ART-0123', 'TR-0123', 'Ground station S-band', 'Interface compatibility test IF-03', 'REJECTED', '2026-11-13 11:30+09')
  on conflict do nothing;

insert into received_results values
  ('RES-0101', 'WF-2026-0101', 'RUN-0101', dt_digest('KSAT-1|Flight software|1.3.2'), 'PASS', dt_digest('report|RUN-0101'), true, '2026-11-04 18:02+09'),
  ('RES-0117', 'WF-2026-0117', 'RUN-0117', dt_digest('KSAT-1|Flight software|1.4.0'), 'PASS', dt_digest('report|RUN-0117'), true, '2026-11-12 16:10+09'),
  ('RES-0123', 'WF-2026-0123', 'RUN-0123', dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), 'FAIL', dt_digest('report|RUN-0123'), true, '2026-11-13 10:55+09')
  on conflict do nothing;

insert into approvals values
  ('APR-0101', 'WF-2026-0101', 'RES-0101', dt_digest('KSAT-1|Flight software|1.3.2'), 'Kim Yeon-gu', 'Quality assurance manager', 'APPROVED', 'Thermal vacuum test passed, report checked', '2026-11-05 09:30+09'),
  ('APR-0117', 'WF-2026-0117', 'RES-0117', dt_digest('KSAT-1|Flight software|1.4.0'), 'Kim Yeon-gu', 'Quality assurance manager', 'APPROVED', 'Thermal vacuum test passed (−40 °C cold and 60 °C hot holds passed)', '2026-11-13 09:15+09'),
  ('APR-0123', 'WF-2026-0123', 'RES-0123', dt_digest('KSAT-1|Ground station antenna pointing table|0.9.0'), 'Park Gwan-je', 'Ground station operations manager', 'REJECTED', 'Command response time exceeded in 2 cases (limit 500 ms). Pointing table must be regenerated', '2026-11-13 11:30+09')
  on conflict (approval_id) do update set reason = excluded.reason;

insert into releases values
  ('REL-0101', 'ART-0101', 'RES-0101', 'APR-0101', dt_digest('manifest|REL-0101'), 'KSAT-1 flight configuration B', 'RELEASED', '2026-11-05 14:00+09'),
  ('REL-0117', 'ART-0117', 'RES-0117', 'APR-0117', dt_digest('manifest|REL-0117'), 'KSAT-1 flight configuration B', 'RELEASED', '2026-11-13 14:20+09')
  on conflict do nothing;

insert into handoffs values
  ('HO-0101', 'REL-0101', 'HANDOFF_ACCEPTED', '2026-11-05 14:05+09'),
  ('HO-0117', 'REL-0117', 'HANDOFF_ACCEPTED', '2026-11-13 14:25+09')
  on conflict do nothing;

insert into handoff_receipts values
  ('RCPT-0101', 'HO-0101', 'JN-ACC-0101', dt_digest('manifest|REL-0101'), '2026-11-06 16:20+09'),
  ('RCPT-0117', 'HO-0117', 'JN-ACC-0117', dt_digest('manifest|REL-0117'), '2026-11-14 17:45+09')
  on conflict do nothing;

-- The step name is part of the primary key, so rows of an earlier version with other names do not clash with the new rows and remain. Only the rows of the three example work items are deleted and inserted again
delete from workflow_events where workflow_id in ('WF-2026-0101', 'WF-2026-0117', 'WF-2026-0123');

insert into workflow_events values
  ('WF-2026-0101', '2026-11-02 09:12+09', 'DT&E cluster', 'Package registration', 'Flight software 1.3.2 registered in the development DB and the development file store'),
  ('WF-2026-0101', '2026-11-02 09:20+09', 'DT&E cluster', 'Test request sent', 'Thermal vacuum test request sent to the test DMZ relay'),
  ('WF-2026-0101', '2026-11-04 18:02+09', 'DT&E cluster', 'Test result received', 'Pass. Report hash checked'),
  ('WF-2026-0101', '2026-11-05 09:30+09', 'DT&E cluster', 'Approval', 'Approved by the quality assurance manager'),
  ('WF-2026-0101', '2026-11-05 14:00+09', 'DT&E cluster', 'Release', 'Release for handover to the operations organisation fixed'),
  ('WF-2026-0101', '2026-11-05 14:05+09', 'DT&E cluster', 'Handover to operations organisation', 'Sent to the release DMZ relay'),
  ('WF-2026-0101', '2026-11-06 16:20+09', 'DT&E cluster', 'Acceptance confirmation received', 'Operations organisation confirmed receipt of the same release'),
  ('WF-2026-0117', '2026-11-10 10:05+09', 'DT&E cluster', 'Package registration', 'Flight software 1.4.0 registered in the development DB and the development file store'),
  ('WF-2026-0117', '2026-11-10 10:15+09', 'DT&E cluster', 'Test request sent', 'Thermal vacuum test request sent to the test DMZ relay'),
  ('WF-2026-0117', '2026-11-12 16:10+09', 'DT&E cluster', 'Test result received', 'Pass. Report hash checked'),
  ('WF-2026-0117', '2026-11-13 09:15+09', 'DT&E cluster', 'Approval', 'Approved by the quality assurance manager'),
  ('WF-2026-0117', '2026-11-13 14:20+09', 'DT&E cluster', 'Release', 'Release for handover to the operations organisation fixed'),
  ('WF-2026-0117', '2026-11-13 14:25+09', 'DT&E cluster', 'Handover to operations organisation', 'Sent to the release DMZ relay'),
  ('WF-2026-0117', '2026-11-14 17:45+09', 'DT&E cluster', 'Acceptance confirmation received', 'Operations organisation confirmed receipt of the same release'),
  ('WF-2026-0123', '2026-11-12 15:40+09', 'DT&E cluster', 'Package registration', 'Ground station antenna pointing table 0.9.0 registered'),
  ('WF-2026-0123', '2026-11-12 15:50+09', 'DT&E cluster', 'Test request sent', 'Interface compatibility test request sent to the manufacturing and test organisation'),
  ('WF-2026-0123', '2026-11-13 10:55+09', 'DT&E cluster', 'Test result received', 'Fail. Command response time exceeded in 2 cases'),
  ('WF-2026-0123', '2026-11-13 11:30+09', 'DT&E cluster', 'Rejection', 'Rejected by the ground station operations manager. Not handed over to the operations organisation')
  on conflict (workflow_id, step) do update set at = excluded.at, site = excluded.site, detail = excluded.detail;

commit;
