// 시나리오 탭 '임무 영향 평가(측정 기록)' 칸과 위키 탭 관측 칸이 쓰는 데이터: 비행 소프트웨어 시나리오의 측정 기록과 운용 경로 시나리오의 관측 항목.
// 콘솔 전용 표시 데이터다 — Qtenv와 공유하는 explain.yaml에는 넣지 않는다.
// 전체 절차·코드·근거는 docs/wiki의 시나리오 문서(색인: Attack-Scenarios.md)에 있다.
// 측정값(runs)은 결과 문서(record)의 표에 있는 1회차·2회차 값이다. 표를 고치면 여기도 고친다(tests/pcap/test_console_scenarios.py가 대조한다).

// 올려진 GitHub 위키 주소. 저장소를 옮기면 이 줄만 고친다.
// 위키를 아직 올리지 않았으면 '위키 문서 보기' 링크는 그 문서가 생긴 뒤에 열린다(본문 수치는 항상 표시한다).
export const WIKI_BASE = "https://github.com/PoppyPoppyPiggy/SPACE-PROJECT-NOS3_OMNET/wiki";
export const SCENARIO_INDEX = "Attack-Scenarios";

// 한 항목 = 시나리오 하나의 영향성 지표(임무 성능 지표 하나). conditions는 조건별 측정값이다(그림: console/static/impact.js).
//   plot: 시나리오 탭의 원형 계기. target = 각도(가운데가 목표, 반지름이 값), ring = 비율(한 바퀴가 scale).
//   scenario: 시나리오의 이름, flow: 그 시나리오의 Attack Flow 파일 이름(docs/wiki/attack-flow/<flow>.afb). 시나리오 탭이 흐름과 지표를 잇는다.
//   limit: 운용 요구조건으로 쓴 허용 기준(없으면 정상 조건과 비교한다), scale: 막대의 오른쪽 끝 값.
//   망 트윈과 분리한 NOS3 시험의 기록이다. 이 실행의 관측이 아니다.
export const SCENARIOS = [
  {
    scenario: "Scenario 1",
    flow: "scenario-1-attitude-control",
    title: "Modify on-board values",
    page: "Attitude-Spoofing",
    record: "Data-Manipulation",
    dimension: "attitude control",
    metric: "Attitude error",
    stat: "last-60 s mean",
    unit: "°",
    plot: "target",
    scale: 35,
    limit: 5,
    basis: "Requirement 5° or less",
    basisNote: "5° is a research indicator. It is not an acceptance criterion of a real satellite mission.",
    sparta: ["EX-0012.08", "IMP-0010"],
    chip: "Above requirement",
    conditions: [
      { name: "정상", tone: "ok", runs: [0.206, 1.892] },
      { name: "공격", tone: "bad", runs: [30.777, 30.043] },
      { name: "공격·대응", tone: "ok", runs: [0.218, 0.249] },
    ],
    impact: "Under the condition where an ADCS module that differs from the approved baseline added a 30° bias to the attitude value used for control, the attitude error stayed above the requirement. Under the condition where a monitoring app reloaded the normal module, the time above 5° was 34.2 s and 29.7 s.",
  },
  {
    scenario: "Scenario 2",
    flow: "scenario-2-data-delivery",
    title: "Telemetry flooding",
    page: "Telemetry-Flooding",
    record: "Resource-Contention",
    dimension: "data delivery",
    metric: "File reception",
    stat: "bytes, duplicates excluded",
    unit: "%",
    plot: "ring",
    scale: 100,
    limit: null,
    basis: "Compared with the normal condition",
    basisNote: "The measured record has no requirement for file reception. It is compared with the value under the normal condition.",
    sparta: ["EX-0013.01", "IMP-0013"],
    chip: "Reception drop",
    conditions: [
      { name: "정상", tone: "ok", runs: [100, 100] },
      { name: "공격", tone: "bad", runs: [26.711, 5.712] },
      { name: "공격·대응", tone: "warn", runs: [92.44, 90.76] },
    ],
    impact: "Under the condition where a module not in the approved baseline generated about 995 HK telemetry messages per second, the file reception dropped from 100 % under the normal condition to 16.2 % on average. Unreceived bytes remained even under the condition with the TO output limit applied.",
  },
];

// 위키 탭 '이 실행에서의 관측' 칸: 운용 경로 시나리오 문서가 이 실행에서 표시할 관측 항목과 그래프에 표시할 경로(출발 노드, 도착 노드).
// 항목의 문장은 wiki.js가 콘솔 상태(교신 구간, NOS3 구간 집계, 대조 지점 B)로 짓는다. 문서의 '운용에서 관측되는 값' 표와 같은 값을 가리킨다.
// seat는 수행 위치다(문서 '자원' 절의 수행 위치와 같은 셸). 도청은 셸이 아니라 패킷 탭의 관측점에서 수행하므로 seat가 없다.
export const OPS_SCENARIOS = {
  "Command-Telemetry-Eavesdropping": { rows: ["pass", "capture"], path: ["jn-mcs", "jn-nos3"] },
  "Unplanned-Commanding": { rows: ["pass", "command", "unplanned"], path: ["jn-mcs", "jn-nos3"], seat: "jn-mcs" },
  "Telemetry-Output-Stop": { rows: ["pass", "antenna", "sat_tx", "downlink", "command"], path: ["jn-nos3", "jn-gsw"], seat: "jn-mcs" },
  "Pointing-Setting-Change": { rows: ["settings", "pass", "antenna", "sat_tx", "downlink"], path: ["jn-fds", "jn-acu"], seat: "jn-fds" },
};

// 침해 가정: 공격자가 이미 확보했다고 가정하는 영역 네 가지. 셸 탭이 가정마다 전제 · 목표 · 자리 · 시나리오 문서 · 식별 지점을 표시한다.
//   site: 그 영역의 기관(그래프의 사이트 ID). zone: 구역 하나만 가리킬 때(우주 구간). 임무 운용은 우주 구간을 뺀다(skip).
//   seat: 가정을 선택했을 때 여는 자리. pages: 그 가정에서 수행하는 위키 시나리오 문서(전제는 각 문서와 Technique-Mapping.md에 있다).
//   points: 그 영역의 변경을 식별하는 대조 지점(dt = A, ot = B). impact: 임무 영향 평가(OT&E)가 영향을 측정하는 가정.
//   flows: 그 가정에서 출발하는 시나리오의 Attack Flow 파일 이름(docs/wiki/attack-flow/<flow>.afb). 그 자리 화면이 시나리오별로 흐름 · 판정 · 측정 기록을 싣는다.
//   DT&E 침해의 전제와 목표는 논문 3.6절의 공격자(개발·릴리스 권한, 승인 기준선과 대조되지 않은 변경 모듈)와 같다.
//   망 정책이 차단하는 연결(막아야 할 경로)은 가정에 싣지 않고 수만 표시한다(목록은 시나리오 탭의 망 정책 표).
export const COMPROMISES = [
  { key: "dte", name: "DT&E compromise", where: "DT&E cluster (development organisation)", site: "dj", seat: "atk-it",
    premise: "The attacker is assumed to hold development and release authority (the starting point of scenarios 1 and 2).",
    goal: "Get a modified module into the release without comparison with the approved baseline, so that it is loaded on the satellite.",
    pages: ["Source-Design-Analysis", "Data-Bus-Analysis", "Commanding-Details", "ADCS-Candidate-Preparation", "Telemetry-Candidate-Preparation", "Software-Supply-Chain"],
    flows: ["scenario-1-attitude-control", "scenario-2-data-delivery"],
    points: ["dt"], impact: true },
  { key: "ote", name: "OT&E compromise", where: "OT&E cluster (manufacturing and test organisation)", site: "gn", seat: "test-api",
    premise: "The attacker is assumed to hold a business server or the test DMZ relay of the manufacturing and test organisation.",
    goal: "Run tests with test input that differs from the approved baseline, or reach the test equipment.",
    pages: [], points: ["dt"], impact: false },
  { key: "ops", name: "Mission operations compromise", where: "Mission operations (operations organisation, ground station)", site: "jn", skip: ["jn-space"], seat: "jn-mcs",
    premise: "The attacker is assumed to hold an operator seat in mission operations.",
    goal: "Use unplanned commands or unapproved settings in a pass.",
    pages: ["Command-Telemetry-Eavesdropping", "Unplanned-Commanding", "Telemetry-Output-Stop", "Pointing-Setting-Change"],
    points: ["ot"], impact: true },
  { key: "sat", name: "Satellite compromise", where: "Space segment (on-board software of the satellite)", site: "jn", zone: "jn-space", seat: "jn-nos3",
    premise: "A module that differs from the approved baseline is assumed to be loaded in the flight software.",
    goal: "Disrupt attitude control and data delivery.",
    pages: ["Malicious-Code", "PNT-Geofencing", "Attitude-Spoofing", "Telemetry-Flooding", "Data-Manipulation", "Resource-Contention"],
    points: ["dt"], impact: true },
];

// 위키 문서 주소. WIKI_BASE가 없으면 null(링크 대신 문서 이름만 표시한다).
export const scenarioUrl = (page) => (WIKI_BASE && page ? `${WIKI_BASE}/${page}` : null);
