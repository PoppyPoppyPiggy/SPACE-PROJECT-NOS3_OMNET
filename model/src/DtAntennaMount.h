#ifndef DTWIN_DTANTENNAMOUNT_H
#define DTWIN_DTANTENNAMOUNT_H

#include "inet/mobility/static/StationaryMobility.h"

#include "DtStatusSource.h"

namespace dtwin {

/**
 * Ground station antenna mount. Position is fixed; direction (azimuth, elevation) changes by command.
 * The direction of this module is the boresight (+X axis) of the parabolic antenna (INET AntennaBase reads it as mobilityModule).
 *
 * Ways to set the direction
 * - point(az, el): pointing command sent by the antenna control unit (ACU) container (called by DtAntennaControlApp)
 * - autoTrack = true: points by itself every trackInterval from the target satellite position (ideal tracking for tests). trackingBias adds an error
 *
 * Qtenv: node text shows the pointing angles and the error to the satellite direction. Red text when the error is above pointingTolerance.
 */
class DtAntennaMount : public inet::StationaryMobility, public DtStatusSource
{
  protected:

    double azimuth = 0;              // deg, clockwise from north
    double elevation = 90;           // deg
    bool autoTrack = false;
    double trackingBias = 0;         // deg, added to the azimuth
    double pointingTolerance = 3;    // deg
    omnetpp::simtime_t trackInterval;
    omnetpp::cMessage *trackTimer = nullptr;
    inet::IMobility *target = nullptr;
    omnetpp::simsignal_t pointingErrorSignal;

    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleSelfMessage(omnetpp::cMessage *msg) override;
    virtual void refreshDisplay() const override;
    void apply();

  public:
    virtual ~DtAntennaMount();
    void point(double azimuthDeg, double elevationDeg);
    /** Angle between the satellite direction and the boresight (deg). NaN without a target */
    double pointingError() const;
    virtual std::string statusText() const override;
    virtual std::string statusColor() const override;
};

} // namespace dtwin

#endif
