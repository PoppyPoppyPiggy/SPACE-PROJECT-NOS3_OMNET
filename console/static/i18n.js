// 서버(콘솔 서버·판정 엔진·DB)가 한국어로 돌려주는 값 낱말의 영문 표시.
// 화면 코드는 비교와 열쇠에 원래 한국어 낱말을 그대로 쓰고, 화면에 적을 때만 tr()을 거친다.
// 여기 없는 값(이미 영문이거나 모르는 값)은 그대로 표시한다.
export const VALUE_EN = {
  // 사이트 이름: 이 브랜치의 DB 예시 데이터와 SoT는 영문 이름을 쓴다. 한국어 예시 데이터로 채운 옛 DB의 이름을 영문으로 보여 준다
  "DT&E 클러스터": "DT&E cluster",
  "OT&E 클러스터": "OT&E cluster",
  "임무 운용": "Mission operations",

  // 판정 낱말 (ivv/judge.py, ivv/mission.py, console/ivv_view.py)
  "일치": "Match",
  "불일치": "Mismatch",
  "확인 안 됨": "Not checked",
  "관측 범위 내 차이 없음": "No difference in observed range",
  "영향 확인": "Impact confirmed",
  "판정 유보": "Verdict withheld",
  "기다리는 중": "Waiting",
  "요구조건 충족": "Requirement met",
  "요구조건 미충족": "Requirement not met",

  // 임무 과업과 지표 (ivv/mission.py TASKS, METRICS)
  "자세 제어": "Attitude control",
  "데이터 전달": "Data delivery",
  "자세오차": "Attitude error",
  "파일 수신율": "File reception",

  // 연결 결과와 '확인 안 됨'의 사유 (console/result.py, console/conns.py)
  "통과": "Pass",
  "차단": "Blocked",
  "차단 실패": "Block failed",
  "응답 없음": "No response",
  "응답 대기": "Awaiting response",
  "도달 불가": "Unreachable",
  "경유 장비가 응답함": "An intermediate hop replied",

  // 컨테이너 상태 (console/server.py: docker에 없는 컨테이너)
  "없음": "None",

  // 측정 조건 (console/results_import.py)
  "정상": "Normal",
  "공격": "Attack",
  "공격·대응": "Attack with response",

  // 업무 단계 (DB의 단계 이름, sot/ot_target/explain.yaml workflow_steps)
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

  // SPARTA 전술 (sot/ot_target/explain.yaml sparta.tactics, 위키 시나리오 문서의 경로 줄 → console/wiki.py 문서 묶음)
  "정찰": "Reconnaissance",
  "자원 개발": "Resource development",
  "초기 접근": "Initial access",
  "실행": "Execution",
  "지속": "Persistence",
  "측면 이동": "Lateral movement",
  "유출": "Exfiltration",
  "방어 회피": "Defense evasion",
  "영향": "Impact",

  // 위키 문서 묶음 (console/wiki.py GUIDE · OTHER, 경로 줄의 링크 글, _Sidebar.md)
  "안내": "Guide",
  "기타": "Other",
  "영향성 평가": "Impact assessment",
  "참고": "References",
};

// VALUE_EN[v] ?? v와 같다. 물려받은 속성 이름("toString" 등)은 값으로 보지 않는다
export const tr = (v) => (Object.hasOwn(VALUE_EN, v) ? VALUE_EN[v] : v);
