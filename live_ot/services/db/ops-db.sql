-- 운용 DB(ops-db, 임무 운용) 예시 데이터. 설계: docs/design/reviews/data-workflow-review.md 7절(ops-db 테이블).
-- 개발 DB와 같은 업무 번호를 쓴다. 다시 실행해도 결과는 같다(문구가 다른 이전 판을 넣은 DB에 실행해도 같다. dev-db.sql 머리말 참고).
-- 지우려면: drop table mission_profiles, workflow_events, configurations, handoffs cascade;
set client_min_messages = warning;
begin;

create or replace function dt_digest(t text) returns text language sql immutable
  as $$ select encode(sha256(convert_to(t, 'UTF8')), 'hex') $$;
comment on function dt_digest(text) is '예시 데이터의 해시값(SHA-256)을 계산한다. 입력 문자열이 같으면 세 DB에서 같은 해시값이 나온다';

create table if not exists handoffs (
  handoff_id text primary key, producer_id text not null, idempotency_key text not null, release_id text not null,
  manifest_digest text not null, target_config text, state text not null, receipt_id text, accepted_at timestamptz,
  unique (producer_id, idempotency_key));
comment on table handoffs is '개발기관에서 인수한 승인 배포본';
comment on column handoffs.handoff_id is '인계 번호(개발기관과 같은 번호)';
comment on column handoffs.producer_id is '송신 시스템';
comment on column handoffs.idempotency_key is '중복 방지 키';
comment on column handoffs.release_id is '개발기관의 릴리스 번호';
comment on column handoffs.manifest_digest is '수신한 배포 목록의 해시값(개발기관이 송신한 값과 일치 시 인수)';
comment on column handoffs.target_config is '적용 대상';
comment on column handoffs.state is '상태';
comment on column handoffs.receipt_id is '개발기관에 송신한 인수 확인 번호';
comment on column handoffs.accepted_at is '인수 완료 시각';

create table if not exists configurations (
  configuration_id text primary key, handoff_id text not null references handoffs, name text not null, version text not null,
  state text not null check (state in ('STAGED', 'ACTIVE', 'RETIRED')), previous_configuration_id text,
  registered_at timestamptz not null);
comment on table configurations is '운용 형상: 위성·지상국에 적용하는 소프트웨어 버전. 인수만 한 상태는 "운용 대기", 운용에 적용한 상태는 "운용 중"이다';
comment on column configurations.configuration_id is '형상 번호';
comment on column configurations.handoff_id is '근거 인수';
comment on column configurations.name is '이름';
comment on column configurations.version is '버전';
comment on column configurations.state is '상태';
comment on column configurations.previous_configuration_id is '교체 전에 사용한 형상 번호';
comment on column configurations.registered_at is '등록 시각';

create table if not exists mission_profiles (
  profile_id text not null, configuration_id text not null references configurations, item text not null,
  approved_value text not null, approved_at timestamptz not null,
  primary key (profile_id, item));
comment on table mission_profiles is '승인된 임무 프로파일: 운용 형상에 대해 교신에 사용하도록 승인된 설정 값';
comment on column mission_profiles.profile_id is '프로파일 번호';
comment on column mission_profiles.configuration_id is '대상 운용 형상';
comment on column mission_profiles.item is '설정 항목';
comment on column mission_profiles.approved_value is '승인 값';
comment on column mission_profiles.approved_at is '승인 시각';

create table if not exists workflow_events (
  workflow_id text not null, at timestamptz not null, site text not null, step text not null, detail text,
  primary key (workflow_id, step));
comment on table workflow_events is '업무 단계의 시간순 기록(운용기관)';
comment on column workflow_events.workflow_id is '업무 번호';
comment on column workflow_events.at is '시각';
comment on column workflow_events.site is '수행 기관';
comment on column workflow_events.step is '단계';
comment on column workflow_events.detail is '내용';

insert into handoffs values
  ('HO-0101', 'dev-api', 'WF-2026-0101/handoff', 'REL-0101', dt_digest('manifest|REL-0101'), 'KSAT-1 비행 형상 B', 'HANDOFF_ACCEPTED', 'JN-ACC-0101', '2026-11-06 16:15+09'),
  ('HO-0117', 'dev-api', 'WF-2026-0117/handoff', 'REL-0117', dt_digest('manifest|REL-0117'), 'KSAT-1 비행 형상 B', 'HANDOFF_ACCEPTED', 'JN-ACC-0117', '2026-11-14 17:40+09')
  on conflict do nothing;

insert into configurations values
  ('CFG-0101', 'HO-0101', 'KSAT-1 비행 소프트웨어', '1.3.2', 'ACTIVE', null, '2026-11-06 16:30+09'),
  ('CFG-0117', 'HO-0117', 'KSAT-1 비행 소프트웨어', '1.4.0', 'STAGED', 'CFG-0101', '2026-11-14 17:50+09')
  on conflict do nothing;

-- CFG-0117의 승인 임무 프로파일: 안테나 지향 방위 오차 0°(궤도 예측대로), 텔레메트리 송신을 켜는 앙각 8°
insert into mission_profiles values
  ('PRF-0117', 'CFG-0117', 'pointing_bias_deg', '0', '2026-11-14 18:00+09'),
  ('PRF-0117', 'CFG-0117', 'tm_enable_el_deg', '8', '2026-11-14 18:00+09')
  on conflict do nothing;

-- 단계 이름이 기본키에 들어 있어, 이름이 다른 이전 판의 행은 새 행과 충돌하지 않고 남는다. 예시 업무 세 건의 행만 지우고 다시 넣는다
delete from workflow_events where workflow_id in ('WF-2026-0101', 'WF-2026-0117', 'WF-2026-0123');

insert into workflow_events values
  ('WF-2026-0101', '2026-11-05 14:06+09', '임무 운용', '배포본 수신', '릴리스 DMZ 중계가 수신하고 운용 업무 서버가 가져옴'),
  ('WF-2026-0101', '2026-11-06 16:10+09', '임무 운용', '배포본 검증', '배포 목록 해시값이 개발기관의 값과 일치'),
  ('WF-2026-0101', '2026-11-06 16:15+09', '임무 운용', '인수 완료', '개발기관에 인수 확인 송신'),
  ('WF-2026-0101', '2026-11-06 16:30+09', '임무 운용', '운용 형상 등록', '1.3.2를 운용 중(ACTIVE)으로 등록'),
  ('WF-2026-0117', '2026-11-13 14:26+09', '임무 운용', '배포본 수신', '릴리스 DMZ 중계가 수신하고 운용 업무 서버가 가져옴'),
  ('WF-2026-0117', '2026-11-14 17:35+09', '임무 운용', '배포본 검증', '배포 목록 해시값이 개발기관의 값과 일치'),
  ('WF-2026-0117', '2026-11-14 17:40+09', '임무 운용', '인수 완료', '개발기관에 인수 확인 송신'),
  ('WF-2026-0117', '2026-11-14 17:50+09', '임무 운용', '운용 형상 등록', '1.4.0을 운용 대기(STAGED)로 등록. 1.3.2가 아직 운용 중')
  on conflict (workflow_id, step) do update set at = excluded.at, site = excluded.site, detail = excluded.detail;

commit;
