// console-only plain-word dictionaries. Used by viewBadge, commandPlain and dbValue in explain.js.
// not put into explain.yaml, which is shared with Qtenv (the Qtenv generator does not read this).

// view: who can know the value on the screen in reality (viewBadge)
export const VIEWS = {
  sim: { name: "Simulator", plain: "A value only the simulator knows (true value). A real ground station cannot observe it directly (true satellite position, on-board observation point)" },
  ground: { name: "Ground station", plain: "A value the ground station and ground observation points can observe or calculate (azimuth, elevation, next pass, ground packets)" },
  sat: { name: "Satellite report", plain: "A value the satellite reported in telemetry, as of the time the ground station received it" },
};

// plain names of NOS3 commands. key = end of the command name (commandPlain)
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

// plain words for DB values (state column of the Data tab) (dbValue)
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
