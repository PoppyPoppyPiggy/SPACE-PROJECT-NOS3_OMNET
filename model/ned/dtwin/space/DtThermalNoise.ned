package dtwin.space;

import inet.physicallayer.wireless.common.contract.packetlevel.IBackgroundNoise;

// Thermal noise: power density × receiver bandwidth + noise figure. Allows receivers with different bandwidths (uplink 1 MHz, downlink 4 MHz) on one medium.
module DtThermalNoise like IBackgroundNoise
{
    parameters:
        @class(dtwin::DtThermalNoise);
        @display("i=block/mac");
        double powerDensity = default(-174);   // dBm/Hz (290 K)
        double noiseFigure = default(2);       // dB
}
