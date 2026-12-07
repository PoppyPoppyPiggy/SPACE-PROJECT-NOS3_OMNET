#ifndef DTWIN_DTTHERMALNOISE_H
#define DTWIN_DTTHERMALNOISE_H

#include "inet/common/INETDefs.h"
#include "inet/physicallayer/wireless/common/contract/packetlevel/IBackgroundNoise.h"

namespace dtwin {

/**
 * Thermal noise: noise power density (dBm/Hz) times receiver bandwidth. Used when receivers with different bandwidths, such as uplink (1 MHz)
 * and downlink (4 MHz) on the space link, share one medium. INET IsotropicScalarBackgroundNoise remembers the bandwidth of the first listening receiver,
 * and stops with "Background noise bandwidth doesn't match listening bandwidth" when a receiver with another bandwidth comes.
 *   noise = powerDensity + 10·log10(bandwidth) + noiseFigure   (e.g. −174 dBm/Hz + 66 dB + 2 dB = −106 dBm @ 4 MHz)
 */
class DtThermalNoise : public omnetpp::cModule, public inet::physicallayer::IBackgroundNoise
{
  protected:
    double densityDbmPerHz = -174;
    double noiseFigure = 2;

    virtual void initialize() override;

  public:
    virtual std::ostream& printToStream(std::ostream& stream, int level, int evFlags = 0) const override;
    virtual const inet::physicallayer::INoise *computeNoise(const inet::physicallayer::IListening *listening) const override;
};

} // namespace dtwin

#endif
