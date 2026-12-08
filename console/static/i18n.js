// English display of the Korean value words still present in the scenario definitions (scenarios/, scenarios.js)
// and in older databases or workbooks. Servers and screen code on this branch use English values.
// Values not listed here (already English or unknown) are shown as they are.
export const VALUE_EN = {
  // site names: this branch's DB sample data and SoT use English names. Names in an old DB filled with Korean sample data are shown in English
  "DT&E 클러스터": "DT&E cluster",
  "임무 운용": "Mission operations",

  // verdict words (ivv/judge.py, ivv/mission.py, console/ivv_view.py)
  "일치": "Match",
  "불일치": "Mismatch",

  // mission tasks and indicators (ivv/mission.py TASKS, METRICS)
  "자세 제어": "Attitude control",
  "데이터 전달": "Data delivery",
  "자세오차": "Attitude error",
  "파일 수신율": "File reception",

  // connection results and reasons for 'not checked' (console/result.py, console/conns.py)
  "통과": "Pass",
  "차단": "Blocked",
  "차단 실패": "Block failed",

  // container state (console/server.py: container not in docker)
  "없음": "None",

  // measurement conditions (console/results_import.py)
  "정상": "Normal",
  "공격": "Attack",
  "공격·대응": "Attack with response",

  // business steps (step names in the DB, sot/ot_target/explain.yaml workflow_steps)
  "승인": "Approval",
  "릴리스": "Release",

  // SPARTA tactics (sot/ot_target/explain.yaml sparta.tactics, path rows of wiki scenario pages → page groups in console/wiki.py)
  "정찰": "Reconnaissance",
  "자원 개발": "Resource development",
  "초기 접근": "Initial access",
  "실행": "Execution",
  "영향": "Impact",

  // wiki page groups (console/wiki.py GUIDE · OTHER, link text of path rows, _Sidebar.md)
};

// same as VALUE_EN[v] ?? v. Inherited property names ("toString" etc.) are not treated as values
export const tr = (v) => (Object.hasOwn(VALUE_EN, v) ? VALUE_EN[v] : v);
