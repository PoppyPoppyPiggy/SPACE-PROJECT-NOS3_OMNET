#ifndef DTWIN_DTORBITMOBILITY_H
#define DTWIN_DTORBITMOBILITY_H

#include "inet/mobility/base/MovingMobilityBase.h"

#include "OrbitMath.h"

namespace dtwin {

/**
 * Motion of a circular-orbit satellite (ENU coordinates from the ground station, m). x = east, y = north, z = up. The ground station is at the origin.
 *
 * Time base:
 * - useWallClock = false: t = simTime() + timeOffset (for deterministic tests)
 * - useWallClock = true:  t = wall clock (UTC) − epoch. The container flight dynamics (FDS) computes pointing angles with the same epoch,
 *   so the INET satellite position and the FDS prediction stay aligned even when the simulation is paused and resumed. epoch ≤ 0: initialisation time.
 * - useWallClock = true, runStartTime ≥ 0: the orbit clock stays stopped until the run starts (first event; in Qtenv when ▶▶ is pressed).
 *   Then epoch = wall clock − runStartTime is set again, and the epoch in scenarioFile (scenario.json read by the containers) is rewritten.
 *   The pass does not go by even if Qtenv is left open long before the run (2026-11-11: run 10 hours after start → next pass 74 min later).
 *   The wall clock at simulation time 0 (clock0_unix) is written too. Experiments use it to convert wall clock to simulation time.
 * - During the run, a change of epoch in scenarioFile (skip to the next contact, tools/space/pass_skip.py) is taken within 1 s.
 *   Only the orbit time moves; simulation time and clock0_unix stay.
 *
 * The satellite icon position on the Qtenv canvas does not change (this module is not named mobility, so the visualiser does not use it).
 * Instead the node text shows elevation, azimuth and range.
 */
class DtOrbitMobility : public inet::MovingMobilityBase
{
  protected:
    orbit::Elements elements;
    orbit::Site site;
    bool useWallClock = false;
    double epoch = 0;           // UNIX seconds
    double timeOffset = 0;      // s
    double horizonMask = 0;     // deg, for the text colour only
    double runStartTime = -1;   // s. If ≥ 0, the clock starts at this scenario time when the run starts
    std::string scenarioFile;   // scenario.json whose epoch is rewritten at run start (empty: not written)
    omnetpp::cMessage *runStartMsg = nullptr;   // First event that signals the run start. nullptr after it is handled
    double clockZero = 0;           // Wall clock at simulation time 0 (UNIX seconds). Set at run start
    double lastScenarioCheck = 0;   // Wall clock of the last scenarioFile check
    long long scenarioStamp = -1;   // Modification time (ns) of scenarioFile seen then. Not read again if equal

    omnetpp::simsignal_t elevationSignal;
    omnetpp::simsignal_t azimuthSignal;
    omnetpp::simsignal_t rangeSignal;

    /** Is the orbit clock set to stay stopped until the run starts (first event) */
    bool waitsForRunStart() const { return useWallClock && runStartTime >= 0; }
    double scenarioTime() const;
    void startClock();
    void writeScenarioEpoch();
    /** Takes an epoch changed in scenarioFile by another party (experiment management) during the run. Checked once per 1 s */
    void followScenarioEpoch();

    virtual void initialize(int stage) override;
    virtual void handleSelfMessage(omnetpp::cMessage *msg) override;
    virtual void setInitialPosition() override;
    virtual void move() override;
    virtual void orient() override {}
    virtual void refreshDisplay() const override;

  public:
    virtual ~DtOrbitMobility();
};

} // namespace dtwin

#endif
