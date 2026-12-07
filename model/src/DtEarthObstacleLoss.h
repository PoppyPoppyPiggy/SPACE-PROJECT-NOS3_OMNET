#ifndef DTWIN_DTEARTHOBSTACLELOSS_H
#define DTWIN_DTEARTHOBSTACLELOSS_H

#include "inet/common/INETDefs.h"
#include "inet/common/Units.h"

// INET 4.5.4 IObstacleLoss.h uses Hz without the units header. Make the unit names visible inside inet before it
namespace inet { using namespace inet::units::values; }

#include "inet/physicallayer/wireless/common/contract/packetlevel/IObstacleLoss.h"

namespace dtwin {

/**
 * Earth occlusion. In ENU coordinates from the ground station (ground station = origin, z = up) the Earth centre is (0, 0, −R).
 * Of the two ends, if the other end, seen from the one near the surface (within R + groundBand of the centre), is below
 * horizonMask in elevation, the signal is blocked (loss factor 0). Otherwise 1. Terrain and building masks are lumped into horizonMask.
 */
class DtEarthObstacleLoss : public omnetpp::cModule, public inet::physicallayer::IObstacleLoss
{
  protected:
    double radius = 6378137.0;   // m
    double groundBand = 50e3;    // m
    double horizonMask = 0;      // deg
    mutable long numBlocked = 0;
    mutable long numClear = 0;

    virtual void initialize() override;
    virtual void finish() override;
    inet::Coord earthCenter() const { return inet::Coord(0, 0, -radius); }
    /** Is the point near the surface (within radius + groundBand of the Earth centre) */
    bool isNearGround(const inet::Coord& p) const;

  public:
    virtual double computeObstacleLoss(inet::Hz frequency, const inet::Coord& transmissionPosition, const inet::Coord& receptionPosition) const override;
    virtual std::ostream& printToStream(std::ostream& stream, int level, int evFlags = 0) const override;
    /** Elevation of q seen from p (deg). Up at p = direction from the Earth centre to p */
    double elevationFrom(const inet::Coord& p, const inet::Coord& q) const;
};

} // namespace dtwin

#endif
