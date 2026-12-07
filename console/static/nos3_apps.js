// NOS3 programs (apps) and devices → display name and group. key = leading part of the telemetry name (COSMOS target or packet name prefix).
// used by telemetryPlain in explain.js in the NOS3 and Scenario tabs. Console-only display data —
// not put into explain.yaml, which is shared with Qtenv (the Qtenv generator does not read this).
export const NOS3_APPS = {
  // cFE core services
  CFE_ES: { name: "Executive Services (ES)", group: "cFE core services" },
  CFE_SB: { name: "Software Bus (SB)", group: "cFE core services" },
  CFE_TBL: { name: "Table Services (TBL)", group: "cFE core services" },
  CFE_TIME: { name: "Time Services (TIME)", group: "cFE core services" },
  CFE_EVS: { name: "Event Services (EVS)", group: "cFE core services" },

  // communication
  CI: { name: "Command Ingest (CI)", group: "Communications" },
  TO: { name: "Telemetry Output (TO)", group: "Communications" },
  GENERIC_RADIO: { name: "Radio transceiver", group: "Communications" },

  // data management
  CF: { name: "CFDP (CF)", group: "Data management" },
  DS: { name: "Data Storage (DS)", group: "Data management" },
  FM: { name: "File Manager (FM)", group: "Data management" },

  // operations
  LC: { name: "Limit Checker (LC)", group: "Operations" },
  SC: { name: "Stored Command (SC)", group: "Operations" },
  SCH: { name: "Scheduler (SCH)", group: "Operations" },
  HK: { name: "Housekeeping (HK)", group: "Operations" },
  HS: { name: "Health and Safety (HS)", group: "Operations" },
  MGR: { name: "Operating mode manager (MGR)", group: "Operations" },

  // power
  GENERIC_EPS: { name: "Electrical power system (EPS)", group: "Power" },

  // position
  NOVATEL_OEM615: { name: "GPS receiver", group: "Position" },

  // attitude (ADCS)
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

  // payload
  ARDUCAM: { name: "Camera", group: "Payload" },
  SAMPLE: { name: "Sample device (Sample)", group: "Payload" },
};
