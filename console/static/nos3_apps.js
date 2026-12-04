// NOS3 프로그램(앱)·장치 → 표시 이름·묶음. 키 = 텔레메트리 이름 앞부분(COSMOS 대상 또는 패킷 이름의 접두부).
// explain.js의 telemetryPlain이 NOS3 탭·시나리오 탭에서 쓴다. 콘솔 전용 표시 데이터다 —
// Qtenv와 공유하는 explain.yaml에는 넣지 않는다(Qtenv 생성기는 이걸 읽지 않는다).
export const NOS3_APPS = {
  // cFE 핵심 서비스
  CFE_ES: { name: "Executive Services(ES)", group: "cFE 핵심 서비스" },
  CFE_SB: { name: "Software Bus(SB)", group: "cFE 핵심 서비스" },
  CFE_TBL: { name: "Table Services(TBL)", group: "cFE 핵심 서비스" },
  CFE_TIME: { name: "Time Services(TIME)", group: "cFE 핵심 서비스" },
  CFE_EVS: { name: "Event Services(EVS)", group: "cFE 핵심 서비스" },

  // 통신
  CI: { name: "Command Ingest(CI)", group: "통신" },
  TO: { name: "Telemetry Output(TO)", group: "통신" },
  GENERIC_RADIO: { name: "무선 송수신기", group: "통신" },

  // 데이터 관리
  CF: { name: "CFDP(CF)", group: "데이터 관리" },
  DS: { name: "Data Storage(DS)", group: "데이터 관리" },
  FM: { name: "File Manager(FM)", group: "데이터 관리" },

  // 운용
  LC: { name: "Limit Checker(LC)", group: "운용" },
  SC: { name: "Stored Command(SC)", group: "운용" },
  SCH: { name: "Scheduler(SCH)", group: "운용" },
  HK: { name: "Housekeeping(HK)", group: "운용" },
  HS: { name: "Health and Safety(HS)", group: "운용" },
  MGR: { name: "운용 모드 관리(MGR)", group: "운용" },

  // 전력
  GENERIC_EPS: { name: "전력계(EPS)", group: "전력" },

  // 위치
  NOVATEL_OEM615: { name: "GPS 수신기", group: "위치" },

  // 자세(ADCS)
  GENERIC_IMU: { name: "관성측정장치(IMU)", group: "자세" },
  GENERIC_MAG: { name: "자력계", group: "자세" },
  GENERIC_CSS: { name: "저정밀 태양 센서(CSS)", group: "자세" },
  GENERIC_FSS: { name: "고정밀 태양 센서(FSS)", group: "자세" },
  GENERIC_STAR_TRACKER: { name: "별 추적기", group: "자세" },
  GENERIC_REACTION_WHEEL: { name: "반작용 휠", group: "자세" },
  GENRW: { name: "반작용 휠", group: "자세" },
  GENERIC_TORQUER: { name: "자기 토커(MTQ)", group: "자세" },
  GENERIC_ADCS: { name: "자세 결정·제어(ADCS)", group: "자세" },
  GENERIC_THRUSTER: { name: "추력기", group: "자세" },

  // 탑재체
  ARDUCAM: { name: "카메라", group: "탑재체" },
  SAMPLE: { name: "예제 장치(Sample)", group: "탑재체" },
};
