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
    std::cerr << "DtOrbitMobility: 경고: scenarioFile " << problem << ": " << path << " (컨테이너는 옛 epoch를 쓴다)" << std::endl;
}

static const std::regex& epochRe()
{
    static const std::regex re("\"epoch\"\\s*:\\s*([-+0-9.eE]+)");
    return re;
}

/** 파일의 수정 시각(ns). 읽을 수 없으면 -1 */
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
            epoch = wallNow() - runStartTime;   // 실행 전 표시용. 실행을 시작하면 startClock()이 다시 정한다
        else if (useWallClock && epoch <= 0)
            epoch = wallNow();
        elevationSignal = registerSignal("satElevation");
        azimuthSignal = registerSignal("satAzimuth");
        rangeSignal = registerSignal("satRange");
    }
    inet::MovingMobilityBase::initialize(stage);  // INITSTAGE_SINGLE_MOBILITY에서 setInitialPosition을 부른다
    if (stage == inet::INITSTAGE_LAST && waitsForRunStart()) {
        runStartMsg = new cMessage("runStart");
        scheduleAt(simTime(), runStartMsg);   // Qtenv는 ▶/▶▶를 누르기 전에는 이벤트를 처리하지 않는다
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
    clockZero = now - simTime().dbl();   // 시뮬레이션 시각 0의 벽시계. 실행 중 epoch를 옮겨도 바뀌지 않는다
    // 지금 파일에 든 epoch는 실행 전 값이다. 이것을 본 것으로 두어 실행 중에 바뀐 것만 따라간다.
    // 안 그러면 아래 move()가 그 옛 epoch를 '옮긴 값'으로 읽어, 방금 정한 epoch를 되돌린다(▶▶ 뒤 패스가 안 온다)
    scenarioStamp = modifiedNs(scenarioFile);
    lastScenarioCheck = now;
    move();
    emitMobilityStateChangedSignal();
    std::cout << "DtOrbitMobility: 실행 시작 — 궤도 시각 " << runStartTime << " s부터(epoch " << isoUtc(epoch) << ")"
              << std::endl;
    if (!scenarioFile.empty())
        writeScenarioEpoch();
}

void DtOrbitMobility::writeScenarioEpoch()
{
    // 나머지 내용(지상국·궤도)은 그대로 두고 epoch·epoch_utc·clock0_unix만 바꾼다. 임시 파일에 쓰고 이름을 바꿔,
    // 컨테이너가 읽는 도중에 반쯤 쓴 파일을 보지 않게 한다(space_scenario.py runtime과 같은 방식)
    // 이 파일은 컨테이너용이다. 못 읽거나 못 쓰면 경고만 하고 시뮬레이션은 계속한다
    std::ifstream in(scenarioFile);
    if (!in) {
        warnScenarioFile(scenarioFile, "을 읽을 수 없다");
        return;
    }
    std::stringstream ss;
    ss << in.rdbuf();
    std::string text = ss.str();

    static const std::regex epochUtcRe("\"epoch_utc\"\\s*:\\s*\"[^\"]*\"");
    static const std::regex clockZeroRe("\"clock0_unix\"\\s*:\\s*[-+0-9.eE]+");
    if (!std::regex_search(text, epochRe())) {
        warnScenarioFile(scenarioFile, "에 \"epoch\"가 없다");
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
    else {   // 처음 쓸 때: 여는 괄호 바로 뒤에 넣는다
        size_t brace = text.find('{');
        if (brace != std::string::npos)
            text.insert(brace + 1, std::string("\n  \"clock0_unix\": ") + clockZeroText + ",");
    }

    std::string tmpFile = scenarioFile + ".tmp";
    {
        std::ofstream out(tmpFile, std::ios::trunc);
        out << text;
        if (!out) {
            warnScenarioFile(scenarioFile, "임시 파일을 쓸 수 없다");
            return;
        }
    }
    if (std::rename(tmpFile.c_str(), scenarioFile.c_str()) != 0)
        warnScenarioFile(scenarioFile, "을 바꿀 수 없다");
    scenarioStamp = modifiedNs(scenarioFile);   // 방금 쓴 것을 실행 중 바뀐 것으로 다시 읽지 않는다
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
    double skipped = epoch - fileEpoch;   // 앞으로 옮긴 궤도 시간(s)
    epoch = fileEpoch;
    std::printf("DtOrbitMobility: 궤도 시각을 %.0f s 옮김(epoch %s). 시뮬레이션 시각은 그대로다\n", skipped, isoUtc(epoch).c_str());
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
    auto q = orbit::enuAt(elements, site, t + 1);   // 1초 뒤 위치와의 차로 속도를 낸다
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
    if (runStartMsg != nullptr)   // 아직 실행을 시작하지 않았다
        std::snprintf(text, sizeof(text), "궤도 시계 대기 중\n실행하면 %.0f s부터 돈다", runStartTime);
    else {
        // 쉬운 말: 어느 쪽 하늘에 몇 도 높이로 떠 있는지, 지금 교신할 수 있는지. 숫자(앙각·방위·거리)도 남긴다
        double azimuth = orbit::azimuthDeg(p);
        const char *where = compassKo(azimuth);
        double km = orbit::range(p) / 1000;
        if (visible)
            std::snprintf(text, sizeof(text), "위성 보임 · 교신 가능\n%s쪽 하늘 %.1f° 높이 · %.0f km", where, elevation, km);
        else if (elevation >= 0)
            std::snprintf(text, sizeof(text), "위성 낮음 · 교신 안 함\n%s쪽 지평선 %.1f° · %.0f km", where, elevation, km);
        else
            std::snprintf(text, sizeof(text), "위성 지평선 아래 · 교신 불가\n%s쪽 %.0f° 아래 · %.0f km", where, -elevation, km);
    }
    auto& ds = getParentModule()->getDisplayString();
    ds.setTagArg("t", 0, text);
    ds.setTagArg("t", 1, "r");
    ds.setTagArg("t", 2, visible ? COLOR_OK : COLOR_INACTIVE);
}

} // namespace dtwin
