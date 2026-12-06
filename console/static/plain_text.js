// 콘솔 전용 쉬운-말 사전들. explain.js의 viewBadge·commandPlain·dbValue가 쓴다.
// Qtenv와 공유하는 explain.yaml에는 넣지 않는다(Qtenv 생성기는 이걸 읽지 않는다).

// 시점: 화면의 값을 현실에서 누가 알 수 있는지 (viewBadge)
export const VIEWS = {
  sim: { name: "Simulator", plain: "A value only the simulator knows (true value). A real ground station cannot observe it directly (true satellite position, on-board observation point)" },
  ground: { name: "Ground station", plain: "A value the ground station and ground observation points can observe or calculate (azimuth, elevation, next pass, ground packets)" },
  sat: { name: "Satellite report", plain: "A value the satellite reported in telemetry, as of the time the ground station received it" },
};

// NOS3 명령 쉬운 이름. 키 = 명령 이름 끝부분 (commandPlain)
export const NOS3_COMMANDS = {
  NOOP: "NOOP (no action, only a receive record)",
  NOOP_CC: "NOOP (no action, only a receive record)",
  RESET_COUNTERS: "Reset counters",
  ENABLE_OUTPUT: "Turn on telemetry output",
  RESUME_OUTPUT: "Resume telemetry output",
  PAUSE_OUTPUT: "Pause telemetry output",
  DISABLE_OUTPUT: "Turn off telemetry output",
  ENABLE: "Turn on device",
  DISABLE: "Turn off device",
  ENABLE_CC: "Enable device",
  DISABLE_CC: "Disable device",
  SWITCH_CC: "Operate power switch",
  INERTIAL_QUATERNION_CC: "Set attitude target (inertial quaternion)",
  SET_MODE_CC: "Change pointing mode",
  TX_FILE: "Downlink file",
};

// DB 값 쉬운 말(데이터 탭의 상태 칸) (dbValue)
export const DB_VALUES = {
  PASS: "Passed",
  FAIL: "Failed",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  REGISTERED: "Registered",
  REQUESTED: "Requested",
  ACCEPTED: "Accepted",
  RUNNING: "Testing",
  COMPLETED: "Completed",
  RESULT_REGISTERED: "Result registered",
  RELEASED: "Released",
  HANDED_OFF: "Handed over",
  HANDOFF_ACCEPTED: "Acceptance complete",
  RECEIVED: "Received",
  VERIFIED: "Verified",
  STAGED: "Staged",
  ACTIVE: "In operation",
  RETIRED: "Retired",
  GOOD: "Normal",
  SUSPECT: "Suspect",
};
