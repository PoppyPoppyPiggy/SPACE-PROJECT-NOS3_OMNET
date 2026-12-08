#include "DtOrbitMobility.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <ctime>
#include <fstream>
#include <iostream>
#include <regex>
#include <sstream>
#include <sys/stat.h>

#include "DisplayColors.h"
#include "PlainWords.h"

namespace dtwin {

using namespace omnetpp;
using inet::math::deg2rad;

Define_Module(DtOrbitMobility);

static double wallNow()
{
    using namespace std::chrono;
    return duration<double>(system_clock::now().time_since_epoch()).count();
}

static std::string isoUtc(double unixSeconds)
{
    std::time_t t = (std::time_t)unixSeconds;
    std::tm tm{};
    gmtime_r(&t, &tm);
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &tm);
    return buf;
}

static void warnScenarioFile(const std::string& path, const char *problem)
{
    std::cerr << "DtOrbitMobility: warning: scenarioFile " << problem << ": " << path << " (the containers use the old epoch)" << std::endl;
}

static const std::regex& epochRe()
{
    static const std::regex re("\"epoch\"\\s*:\\s*([-+0-9.eE]+)");
    return re;
}

/** Modification time of the file (ns). -1 if unreadable */
static long long modifiedNs(const std::string& path)
{
    struct stat st;
    if (stat(path.c_str(), &st) != 0)
        return -1;
    return (long long)st.st_mtim.tv_sec * 1000000000LL + st.st_mtim.tv_nsec;
}

DtOrbitMobility::~DtOrbitMobility()
{
    cancelAndDelete(runStartMsg);
}

void DtOrbitMobility::initialize(int stage)
{
    if (stage == inet::INITSTAGE_LOCAL) {
        elements.altitude = par("altitude").doubleValue();
        elements.inclination = deg2rad(par("inclination").doubleValue());
        elements.raan = deg2rad(par("raan").doubleValue());
        elements.argLatitude0 = deg2rad(par("argLatitude0").doubleValue());
        site.latitude = deg2rad(par("siteLatitude").doubleValue());
        site.longitude = deg2rad(par("siteLongitude").doubleValue());
        useWallClock = par("useWallClock");
        epoch = par("epoch");
        timeOffset = par("timeOffset");
        horizonMask = par("horizonMask");
        runStartTime = par("runStartTime").doubleValue();
        scenarioFile = par("scenarioFile").stdstringValue();
        if (waitsForRunStart())
            epoch = wallNow() - runStartTime;   // For display before the run. startClock() sets it again when the run starts
        else if (useWallClock && epoch <= 0)
            epoch = wallNow();
        elevationSignal = registerSignal("satElevation");
        azimuthSignal = registerSignal("satAzimuth");
        rangeSignal = registerSignal("satRange");
    }
    inet::MovingMobilityBase::initialize(stage);  // Calls setInitialPosition in INITSTAGE_SINGLE_MOBILITY
    if (stage == inet::INITSTAGE_LAST && waitsForRunStart()) {
        runStartMsg = new cMessage("runStart");
        scheduleAt(simTime(), runStartMsg);   // Qtenv processes no events before ▶/▶▶ is pressed
    }
}

void DtOrbitMobility::handleSelfMessage(cMessage *msg)
{
    if (msg == runStartMsg) {
        delete runStartMsg;
        runStartMsg = nullptr;
        startClock();
    }
    else {
        inet::MovingMobilityBase::handleSelfMessage(msg);
    }
}

void DtOrbitMobility::startClock()
{
    double now = wallNow();
    epoch = now - runStartTime;
    clockZero = now - simTime().dbl();   // Wall clock at simulation time 0. Does not change when epoch is moved during the run
    // The epoch now in the file is the pre-run value. Mark it as seen so that only changes made during the run are followed.
    // Otherwise move() below reads that old epoch as a 'moved value' and undoes the epoch just set (no pass comes after ▶▶)
    scenarioStamp = modifiedNs(scenarioFile);
    lastScenarioCheck = now;
    move();
    emitMobilityStateChangedSignal();
    std::cout << "DtOrbitMobility: run started at orbit time " << runStartTime << " s (epoch " << isoUtc(epoch) << ")"
              << std::endl;
    if (!scenarioFile.empty())
        writeScenarioEpoch();
}

void DtOrbitMobility::writeScenarioEpoch()
{
    // Leave the rest (ground station, orbit) as is and change only epoch, epoch_utc and clock0_unix. Write a temporary file and rename it,
    // so that a container reading it never sees a half-written file (same method as space_scenario.py runtime)
    // This file is for the containers. If it cannot be read or written, only warn and keep the simulation running
    std::ifstream in(scenarioFile);
    if (!in) {
        warnScenarioFile(scenarioFile, "cannot be read");
        return;
    }
    std::stringstream ss;
    ss << in.rdbuf();
    std::string text = ss.str();

    static const std::regex epochUtcRe("\"epoch_utc\"\\s*:\\s*\"[^\"]*\"");
    static const std::regex clockZeroRe("\"clock0_unix\"\\s*:\\s*[-+0-9.eE]+");
    if (!std::regex_search(text, epochRe())) {
        warnScenarioFile(scenarioFile, "has no \"epoch\"");
        return;
    }
    char epochText[64], clockZeroText[64];
    std::snprintf(epochText, sizeof(epochText), "%.7f", epoch);
    std::snprintf(clockZeroText, sizeof(clockZeroText), "%.7f", clockZero);
    text = std::regex_replace(text, epochRe(), std::string("\"epoch\": ") + epochText);
    text = std::regex_replace(text, epochUtcRe, "\"epoch_utc\": \"" + isoUtc(epoch) + "\"");
    if (std::regex_search(text, clockZeroRe)) {
        text = std::regex_replace(text, clockZeroRe, std::string("\"clock0_unix\": ") + clockZeroText);
    }
    else {   // First write: insert right after the opening brace
        size_t brace = text.find('{');
        if (brace != std::string::npos)
            text.insert(brace + 1, std::string("\n  \"clock0_unix\": ") + clockZeroText + ",");
    }

    std::string tmpFile = scenarioFile + ".tmp";
    {
        std::ofstream out(tmpFile, std::ios::trunc);
        out << text;
        if (!out) {
            warnScenarioFile(scenarioFile, "cannot write the temporary file");
            return;
        }
    }
    if (std::rename(tmpFile.c_str(), scenarioFile.c_str()) != 0)
        warnScenarioFile(scenarioFile, "cannot be replaced");
    scenarioStamp = modifiedNs(scenarioFile);   // Do not read what was just written back as a change during the run
}

void DtOrbitMobility::followScenarioEpoch()
{
    double now = wallNow();
    if (now - lastScenarioCheck < 1.0)
        return;
    lastScenarioCheck = now;
    long long stamp = modifiedNs(scenarioFile);
    if (stamp < 0 || stamp == scenarioStamp)
        return;
    scenarioStamp = stamp;
    std::ifstream in(scenarioFile);
    std::stringstream ss;
    ss << in.rdbuf();
    std::smatch m;
    std::string text = ss.str();
    if (!std::regex_search(text, m, epochRe()))
        return;
    double fileEpoch = std::strtod(m[1].str().c_str(), nullptr);
    if (std::fabs(fileEpoch - epoch) < 1e-3)
        return;
    double skipped = epoch - fileEpoch;   // Orbit time moved forward (s)
    epoch = fileEpoch;
    std::printf("DtOrbitMobility: orbit time moved by %.0f s (epoch %s). Simulation time is unchanged\n", skipped, isoUtc(epoch).c_str());
    std::fflush(stdout);
}

double DtOrbitMobility::scenarioTime() const
{
    if (useWallClock)
        return wallNow() - epoch;
    return simTime().dbl() + timeOffset;
}

void DtOrbitMobility::setInitialPosition()
{
    auto p = orbit::enuAt(elements, site, scenarioTime());
    lastPosition = inet::Coord(p.e, p.n, p.u);
}

void DtOrbitMobility::move()
{
    if (waitsForRunStart() && runStartMsg == nullptr && !scenarioFile.empty())
        followScenarioEpoch();
    double t = scenarioTime();
    auto p = orbit::enuAt(elements, site, t);
    auto q = orbit::enuAt(elements, site, t + 1);   // Velocity from the difference to the position 1 s later
    lastPosition = inet::Coord(p.e, p.n, p.u);
    lastVelocity = inet::Coord(q.e - p.e, q.n - p.n, q.u - p.u);
    lastUpdate = simTime();
    nextChange = -1;
    emit(elevationSignal, orbit::elevationDeg(p));
    emit(azimuthSignal, orbit::azimuthDeg(p));
    emit(rangeSignal, orbit::range(p));
}

void DtOrbitMobility::refreshDisplay() const
{
    inet::MovingMobilityBase::refreshDisplay();
    orbit::Enu p{lastPosition.x, lastPosition.y, lastPosition.z};
    double elevation = orbit::elevationDeg(p);
    bool visible = elevation >= horizonMask;
    char text[160];
    if (runStartMsg != nullptr)   // Run not started yet
        std::snprintf(text, sizeof(text), "Orbit clock waiting\nStarts from %.0f s when run", runStartTime);
    else {
        // Plain words: in which part of the sky and how high it is, whether contact is possible now. Numbers (elevation, azimuth, range) are kept too
        double azimuth = orbit::azimuthDeg(p);
        const char *where = compassKo(azimuth);
        double km = orbit::range(p) / 1000;
        if (visible)
            std::snprintf(text, sizeof(text), "Satellite visible · contact possible\n%s sky, elevation %.1f° · %.0f km", where, elevation, km);
        else if (elevation >= 0)
            std::snprintf(text, sizeof(text), "Satellite low · no contact\n%s horizon %.1f° · %.0f km", where, elevation, km);
        else
            std::snprintf(text, sizeof(text), "Satellite below horizon · contact not possible\n%s, %.0f° below · %.0f km", where, -elevation, km);
    }
    auto& ds = getParentModule()->getDisplayString();
    ds.setTagArg("t", 0, text);
    ds.setTagArg("t", 1, "r");
    ds.setTagArg("t", 2, visible ? COLOR_OK : COLOR_INACTIVE);
}

} // namespace dtwin
