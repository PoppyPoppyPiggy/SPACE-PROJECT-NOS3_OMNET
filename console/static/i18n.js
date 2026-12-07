// English display of the value words the servers (console server, verdict engine, DB) return in Korean.
// Screen code uses the original Korean words for comparisons and keys, and passes them through tr() only when writing to the screen.
// Values not listed here (already English or unknown) are shown as they are.
export const VALUE_EN = {
  // site names: this branch's DB sample data and SoT use English names. Names in an old DB filled with Korean sample data are shown in English
  "DT&E 클러스터": "DT&E cluster",
  "OT&E 클러스터": "OT&E cluster",
  "임무 운용": "Mission operations",

  // verdict words (ivv/judge.py, ivv/mission.py, console/ivv_view.py)
  "일치": "Match",
  "불일치": "Mismatch",
  "확인 안 됨": "Not checked",
  "관측 범위 내 차이 없음": "No difference in observed range",
  "영향 확인": "Impact confirmed",
  "판정 유보": "Verdict withheld",
  "기다리는 중": "Waiting",
  "요구조건 충족": "Requirement met",
  "요구조건 미충족": "Requirement not met",

  // mission tasks and indicators (ivv/mission.py TASKS, METRICS)
  "자세 제어": "Attitude control",
  "데이터 전달": "Data delivery",
  "자세오차": "Attitude error",
  "파일 수신율": "File reception",

  // connection results and reasons for 'not checked' (console/result.py, console/conns.py)
  "통과": "Pass",
  "차단": "Blocked",
  "차단 실패": "Block failed",
  "응답 없음": "No response",
  "응답 대기": "Awaiting response",
  "도달 불가": "Unreachable",
  "경유 장비가 응답함": "An intermediate hop replied",

  // container state (console/server.py: container not in docker)
  "없음": "None",

  // measurement conditions (console/results_import.py)
  "정상": "Normal",
  "공격": "Attack",
  "공격·대응": "Attack with response",

  // business steps (step names in the DB, sot/ot_target/explain.yaml workflow_steps)
  "패키지 등록": "Package registration",
  "시험 요청 송신": "Test request sent",
  "시험 요청 수신": "Test request received",
  "입력 파일 검증": "Input file verification",
  "시험 시작": "Test start",
  "시험 판정": "Test verdict",
  "결과 통지": "Result notice",
  "시험 결과 수신": "Test result received",
  "승인": "Approval",
  "반려": "Rejection",
  "릴리스": "Release",
  "운용기관에 인계": "Handover to operations organisation",
  "배포본 수신": "Release received",
  "배포본 검증": "Release verification",
  "인수 완료": "Acceptance complete",
  "인수 확인 수신": "Acceptance confirmation received",
  "운용 형상 등록": "Operational configuration registration",

  // SPARTA tactics (sot/ot_target/explain.yaml sparta.tactics, path rows of wiki scenario pages → page groups in console/wiki.py)
  "정찰": "Reconnaissance",
  "자원 개발": "Resource development",
  "초기 접근": "Initial access",
  "실행": "Execution",
  "지속": "Persistence",
  "측면 이동": "Lateral movement",
  "유출": "Exfiltration",
  "방어 회피": "Defense evasion",
  "영향": "Impact",

  // wiki page groups (console/wiki.py GUIDE · OTHER, link text of path rows, _Sidebar.md)
  "안내": "Guide",
  "기타": "Other",
  "영향성 평가": "Impact assessment",
  "참고": "References",
};

// same as VALUE_EN[v] ?? v. Inherited property names ("toString" etc.) are not treated as values
export const tr = (v) => (Object.hasOwn(VALUE_EN, v) ? VALUE_EN[v] : v);
