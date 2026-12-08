#include "DtAntennaMount.h"

#include <cmath>
#include <cstdio>

#include "inet/common/ModuleAccess.h"

#include "DisplayColors.h"
#include "PlainWords.h"
#include "OrbitMath.h"

namespace dtwin {

using namespace omnetpp;
using inet::Coord;
using inet::math::deg2rad;
using inet::math::rad2deg;

Define_Module(DtAntennaMount);

// Elevation range of the mount (deg). Kept at file scope: as static class members, std::min/max take them by reference
// and they become undefined symbols in a C++14 debug build
static constexpr double MIN_ELEVATION = -5.0;
static constexpr double MAX_ELEVATION = 90.0;

static Coord direction(double azimuthDeg, double elevationDeg)   // ENU unit vector
{
    double az = deg2rad(azimuthDeg);
    double el = deg2rad(elevationDeg);
    return Coord(std::sin(az) * std::cos(el), std::cos(az) * std::cos(el), std::sin(el));
}

static orbit::Enu toEnu(const Coord& v)   // INET coordinates (x = east, y = north, z = up) → ENU
{
    return orbit::Enu{v.x, v.y, v.z};
}

DtAntennaMount::~DtAntennaMount()
{
    cancelAndDelete(trackTimer);
}

void DtAntennaMount::initialize(int stage)
{
    inet::StationaryMobility::initialize(stage);
    if (stage == inet::INITSTAGE_LOCAL) {
        azimuth = par("initialAzimuth");
        elevation = par("initialElevationAngle");
        autoTrack = par("autoTrack");
        trackingBias = par("trackingBias");
        pointingTolerance = par("pointingTolerance");
        trackInterval = par("trackInterval");
        pointingErrorSignal = registerSignal("pointingError");
    }
    else if (stage == inet::INITSTAGE_SINGLE_MOBILITY) {
        apply();   // The base class sets the direction from initialHeading etc. in this stage, so the pointing angles override it afterwards
    }
    else if (stage == inet::INITSTAGE_LAST) {
        if (!par("targetMobilityModule").stdstringValue().empty())
            target = inet::getModuleFromPar<inet::IMobility>(par("targetMobilityModule"), this);
        if (autoTrack) {
            trackTimer = new cMessage("track");
            scheduleAt(simTime(), trackTimer);
        }
    }
}

void DtAntennaMount::apply()
{
    lastOrientation = inet::Quaternion::rotationFromTo(Coord::X_AXIS, direction(azimuth, elevation));
    emitMobilityStateChangedSignal();
}

void DtAntennaMount::point(double azimuthDeg, double elevationDeg)
{
    Enter_Method("point");
    azimuth = std::fmod(std::fmod(azimuthDeg, 360) + 360, 360);   // to 0–360
    elevation = std::max(MIN_ELEVATION, std::min(MAX_ELEVATION, elevationDeg));
    apply();
    if (target)
        emit(pointingErrorSignal, pointingError());
}

double DtAntennaMount::pointingError() const
{
    if (!target)
        return NAN;
    Coord to = target->getCurrentPosition() - lastPosition;
    if (to.length() == 0)
        return NAN;
    to.normalize();
    double cosAngle = std::max(-1.0, std::min(1.0, to * direction(azimuth, elevation)));
    return rad2deg(std::acos(cosAngle));
}

void DtAntennaMount::handleSelfMessage(cMessage *msg)
{
    if (msg != trackTimer)
        throw cRuntimeError("Unknown self message");
    if (target) {
        orbit::Enu to = toEnu(target->getCurrentPosition() - lastPosition);
        // A satellite below the horizon is followed only down to the horizon (0°)
        point(orbit::azimuthDeg(to) + trackingBias, std::max(0.0, orbit::elevationDeg(to)));
    }
    scheduleAfter(trackInterval, trackTimer);
}

std::string DtAntennaMount::statusText() const
{
    // Plain words: which direction and height the antenna points at, how far it is off the satellite (above tolerance = out of beam = contact lost)
    double err = pointingError();
    char buf[200];
    if (std::isnan(err))
        std::snprintf(buf, sizeof(buf), "Antenna: %s %.0f° · elevation %.0f°", compassKo(azimuth), azimuth, elevation);
    else
        std::snprintf(buf, sizeof(buf), "Antenna: %s %.0f° · elevation %.0f° · %.1f° off the satellite%s", compassKo(azimuth), azimuth,
                      elevation, err, err > pointingTolerance ? " (out of beam)" : "");
    return buf;
}

std::string DtAntennaMount::statusColor() const
{
    double err = pointingError();
    if (!std::isnan(err) && err > pointingTolerance)
        return COLOR_WARNING;
    return "";
}

void DtAntennaMount::refreshDisplay() const
{
    inet::StationaryMobility::refreshDisplay();
    // If the ground station is also a firewall, DtFirewallAcl appends this text. Otherwise write it directly
    if (getParentModule()->getSubmodule("acl"))
        return;
    auto& ds = getParentModule()->getDisplayString();
    ds.setTagArg("t", 0, statusText().c_str());
    std::string color = statusColor();
    if (color.empty())
        color = COLOR_OK;
    ds.setTagArg("t", 2, color.c_str());
}

} // namespace dtwin
