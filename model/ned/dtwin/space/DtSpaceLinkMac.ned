package dtwin.space;

import inet.linklayer.acking.AckingMac;

// Space link MAC: AckingMac + gap between back-to-back frames (interFrameGap).
// The INET propagation model has no Doppler time compression, so back-to-back frames to and from an approaching satellite overlap by tens of ns at the receiver
// and both are lost (this does not happen on a real link). The gap prevents this. Details in model/src/DtSpaceLinkMac.h
module DtSpaceLinkMac extends AckingMac
{
    parameters:
        @class(dtwin::DtSpaceLinkMac);
        double interFrameGap @unit(s) = default(10us);   // Well above the overlap (at most about 2.5 µs)
}
