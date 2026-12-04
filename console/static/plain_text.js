// 콘솔 전용 쉬운-말 사전들. explain.js의 viewBadge·commandPlain·dbValue가 쓴다.
// Qtenv와 공유하는 explain.yaml에는 넣지 않는다(Qtenv 생성기는 이걸 읽지 않는다).

// 시점: 화면의 값을 현실에서 누가 알 수 있는지 (viewBadge)
export const VIEWS = {
  sim: { name: "시뮬레이터", plain: "시뮬레이터만 아는 값(실제값)이다. 현실의 지상국은 직접 관측할 수 없다(위성의 실제 위치, 위성 탑재 관측점)" },
  ground: { name: "지상국", plain: "지상국과 지상 관측점에서 관측하거나 계산할 수 있는 값이다(방위·앙각·다음 교신·지상 패킷)" },
  sat: { name: "위성 보고", plain: "위성이 텔레메트리로 보고한 값이다. 지상국이 수신한 시점의 값이다" },
};

// NOS3 명령 쉬운 이름. 키 = 명령 이름 끝부분 (commandPlain)
export const NOS3_COMMANDS = {
  NOOP: "NOOP(동작 없이 수신 기록만 남긴다)",
  NOOP_CC: "NOOP(동작 없이 수신 기록만 남긴다)",
  RESET_COUNTERS: "카운터 초기화",
  ENABLE_OUTPUT: "텔레메트리 송신 켜기",
  RESUME_OUTPUT: "텔레메트리 송신 재개",
  PAUSE_OUTPUT: "텔레메트리 송신 일시 중지",
  DISABLE_OUTPUT: "텔레메트리 송신 끄기",
  ENABLE: "장치 켜기",
  DISABLE: "장치 끄기",
  ENABLE_CC: "장치 사용 시작",
  DISABLE_CC: "장치 사용 중지",
  SWITCH_CC: "전원 스위치 조작",
  INERTIAL_QUATERNION_CC: "자세 목표 설정(관성 기준 쿼터니언)",
  SET_MODE_CC: "지향 모드 전환",
  TX_FILE: "파일 하향 전송",
};

// DB 값 쉬운 말(데이터 탭의 상태 칸) (dbValue)
export const DB_VALUES = {
  PASS: "합격",
  FAIL: "불합격",
  APPROVED: "승인",
  REJECTED: "반려",
  REGISTERED: "등록됨",
  REQUESTED: "요청함",
  ACCEPTED: "수락함",
  RUNNING: "시험 중",
  COMPLETED: "완료",
  RESULT_REGISTERED: "결과 등록됨",
  RELEASED: "릴리스됨",
  HANDED_OFF: "인계함",
  HANDOFF_ACCEPTED: "인수 완료",
  RECEIVED: "수신",
  VERIFIED: "검증됨",
  STAGED: "운용 대기",
  ACTIVE: "운용 중",
  RETIRED: "운용 종료",
  GOOD: "정상",
  SUSPECT: "의심",
};
