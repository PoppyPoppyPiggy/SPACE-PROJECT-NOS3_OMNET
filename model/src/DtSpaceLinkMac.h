#ifndef DTWIN_DTSPACELINKMAC_H
#define DTWIN_DTSPACELINKMAC_H

#include "inet/linklayer/acking/AckingMac.h"

namespace dtwin {

/**
 * Space link MAC: same as AckingMac, pausing interFrameGap between back-to-back frames.
 *
 * Why (fills a gap in the INET model):
 * The INET propagation model sets the arrival time from the position at the start of sending and sets receive length = send length (no Doppler
 * compression of the signal in time). While the satellite approaches, if the next frame is sent right after the previous one ends,
 * the satellite has come v·D closer and the next frame arrives v·D/c before the end of the previous one (7 km/s, 3 ms frame: about 70 ns).
 * The receiver sees the two signals as overlapping, drops the first frame with bit errors, and is too busy to receive the second.
 * This does not happen on a real link. Frames that leave the queue back to back, such as IP fragments (NOS3 telemetry about 1,800 B → 1,500 B + 338 B),
 * did not get through at all from satellite rise to peak elevation (2026-11-11).
 *
 * The gap is well above the overlap (about 2.5 µs even at the 100 ms maximum transmission time) and has almost no effect on throughput;
 * the default is 10 µs (40 bits at 4 Mbps).
 */
class DtSpaceLinkMac : public inet::AckingMac
{
  protected:
    omnetpp::simtime_t interFrameGap;
    omnetpp::simtime_t lastTxEnd = -1;
    omnetpp::cMessage *gapTimer = nullptr;
    long gapsInserted = 0;

    virtual void initialize(int stage) override;
    virtual void receiveSignal(omnetpp::cComponent *source, omnetpp::simsignal_t signalID, omnetpp::intval_t value,
                               omnetpp::cObject *details) override;
    virtual void processUpperPacket() override;
    virtual void handleSelfMessage(omnetpp::cMessage *message) override;
    virtual void finish() override;
    virtual void handleStopOperation(inet::LifecycleOperation *operation) override;
    virtual void handleCrashOperation(inet::LifecycleOperation *operation) override;

  public:
    virtual ~DtSpaceLinkMac();
};

} // namespace dtwin

#endif
