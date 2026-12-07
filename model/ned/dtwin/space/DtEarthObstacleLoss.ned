package dtwin.space;

import inet.physicallayer.wireless.common.contract.packetlevel.IObstacleLoss;

// Earth occlusion: blocks the signal when the other end, seen from a point near the surface, is below horizonMask in elevation.
module DtEarthObstacleLoss like IObstacleLoss
{
    parameters:
        @class(dtwin::DtEarthObstacleLoss);
        @display("i=block/control");
        double earthRadius @unit(m) = default(6378137m);
        double groundBand @unit(m) = default(50km);
        double horizonMask @unit(deg) = default(5deg);   // Assumed terrain and building mask
}
