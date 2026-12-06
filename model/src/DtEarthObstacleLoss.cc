#include "DtEarthObstacleLoss.h"

#include <cmath>

namespace dtwin {

using namespace omnetpp;
using inet::Coord;

Define_Module(DtEarthObstacleLoss);

void DtEarthObstacleLoss::initialize()
{
    radius = par("earthRadius");
    groundBand = par("groundBand");
    horizonMask = par("horizonMask");
    localRange = par("localRange");
}

bool DtEarthObstacleLoss::isNearGround(const Coord& p) const
{
    return (p - earthCenter()).length() < radius + groundBand;
}

double DtEarthObstacleLoss::elevationFrom(const Coord& p, const Coord& q) const
{
    Coord up = p - earthCenter();
    up.normalize();
    Coord d = q - p;
    double len = d.length();
    if (len == 0)
        return 90;
    double sinElevation = std::max(-1.0, std::min(1.0, (up * d) / len));
    return inet::math::rad2deg(std::asin(sinElevation));
}

double DtEarthObstacleLoss::computeObstacleLoss(inet::Hz frequency, const Coord& tx, const Coord& rx) const
{
    if (localRange > 0 && isNearGround(tx) && isNearGround(rx) && (tx - rx).length() < localRange) {
        numClear++;                               // 지상국 근처의 지상 송신원: 지구에 가리지 않는다
        return 1;
    }
    bool txBlocked = isNearGround(tx) && elevationFrom(tx, rx) < horizonMask;
    bool rxBlocked = isNearGround(rx) && elevationFrom(rx, tx) < horizonMask;
    if (txBlocked || rxBlocked) {
        numBlocked++;
        return 0;
    }
    numClear++;
    return 1;
}

std::ostream& DtEarthObstacleLoss::printToStream(std::ostream& stream, int level, int evFlags) const
{
    return stream << "DtEarthObstacleLoss, horizonMask = " << horizonMask << " deg";
}

void DtEarthObstacleLoss::finish()
{
    recordScalar("blockedSignals", numBlocked);
    recordScalar("clearSignals", numClear);
}

} // namespace dtwin
