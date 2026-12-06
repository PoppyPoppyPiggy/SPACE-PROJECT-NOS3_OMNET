// NOS3 프로그램(앱)·장치 → 표시 이름·묶음. 키 = 텔레메트리 이름 앞부분(COSMOS 대상 또는 패킷 이름의 접두부).
// explain.js의 telemetryPlain이 NOS3 탭·시나리오 탭에서 쓴다. 콘솔 전용 표시 데이터다 —
// Qtenv와 공유하는 explain.yaml에는 넣지 않는다(Qtenv 생성기는 이걸 읽지 않는다).
export const NOS3_APPS = {
  // cFE 핵심 서비스
  CFE_ES: { name: "Executive Services (ES)", group: "cFE core services" },
  CFE_SB: { name: "Software Bus (SB)", group: "cFE core services" },
  CFE_TBL: { name: "Table Services (TBL)", group: "cFE core services" },
  CFE_TIME: { name: "Time Services (TIME)", group: "cFE core services" },
  CFE_EVS: { name: "Event Services (EVS)", group: "cFE core services" },

  // 통신
  CI: { name: "Command Ingest (CI)", group: "Communications" },
  TO: { name: "Telemetry Output (TO)", group: "Communications" },
  GENERIC_RADIO: { name: "Radio transceiver", group: "Communications" },

  // 데이터 관리
  CF: { name: "CFDP (CF)", group: "Data management" },
  DS: { name: "Data Storage (DS)", group: "Data management" },
  FM: { name: "File Manager (FM)", group: "Data management" },

  // 운용
  LC: { name: "Limit Checker (LC)", group: "Operations" },
  SC: { name: "Stored Command (SC)", group: "Operations" },
  SCH: { name: "Scheduler (SCH)", group: "Operations" },
  HK: { name: "Housekeeping (HK)", group: "Operations" },
  HS: { name: "Health and Safety (HS)", group: "Operations" },
  MGR: { name: "Operating mode manager (MGR)", group: "Operations" },

  // 전력
  GENERIC_EPS: { name: "Electrical power system (EPS)", group: "Power" },

  // 위치
  NOVATEL_OEM615: { name: "GPS receiver", group: "Position" },

  // 자세(ADCS)
  GENERIC_IMU: { name: "Inertial measurement unit (IMU)", group: "Attitude" },
  GENERIC_MAG: { name: "Magnetometer", group: "Attitude" },
  GENERIC_CSS: { name: "Coarse sun sensor (CSS)", group: "Attitude" },
  GENERIC_FSS: { name: "Fine sun sensor (FSS)", group: "Attitude" },
  GENERIC_STAR_TRACKER: { name: "Star tracker", group: "Attitude" },
  GENERIC_REACTION_WHEEL: { name: "Reaction wheel", group: "Attitude" },
  GENRW: { name: "Reaction wheel", group: "Attitude" },
  GENERIC_TORQUER: { name: "Magnetic torquer (MTQ)", group: "Attitude" },
  GENERIC_ADCS: { name: "Attitude determination and control (ADCS)", group: "Attitude" },
  GENERIC_THRUSTER: { name: "Thruster", group: "Attitude" },

  // 탑재체
  ARDUCAM: { name: "Camera", group: "Payload" },
  SAMPLE: { name: "Sample device (Sample)", group: "Payload" },
};
