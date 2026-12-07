#ifndef DTWIN_DTREALTIMESCHEDULER_H
#define DTWIN_DTREALTIMESCHEDULER_H

#include "inet/common/scheduler/RealTimeScheduler.h"

namespace dtwin {

/**
 * Scheduler that adds "read external input even when behind" to the INET RealTimeScheduler.
 *
 * The INET 4.5.4 original reads TAP and sockets with select only while waiting for the next event time.
 * When the simulation is behind the wall clock (animation in Qtenv normal Run mode, load bursts) there is no waiting time, so
 * it reads no external frames at all. Frames pile up in the kernel TAP queue, and to the containers it looks as if
 * there were no ARP replies (seen in live_ot on 2026-11-10: only 10 of about 200 frames sent by a container were read).
 *
 * While behind, this scheduler fetches readable frames with a 0 s select every POLL_INTERVAL_NS (1 ms).
 * At most MAX_ROUNDS per device at a time. Frames read enter at the same time as the event being processed now, so
 * time order (causality) is kept. While not behind, behaviour is the same as the original.
 *
 * Use: scheduler-class = "dtwin::DtRealTimeScheduler"
 */
class DtRealTimeScheduler : public inet::RealTimeScheduler
{
  protected:
    static constexpr int64_t POLL_INTERVAL_NS = 1000000;   // 1 ms
    static constexpr int MAX_ROUNDS = 64;

    int64_t base = 0;           // Wall clock (ns) − simulation time (ns). Computed the same way as INET baseTime
    int64_t lastPollNs = 0;     // Wall clock time of the last read attempt while behind
    uint64_t behindPolls = 0;   // Number of read attempts while behind (drain calls)
    uint64_t behindReads = 0;   // Number of rounds that read at least one frame (at most MAX_ROUNDS per drain)

    void drain();

  public:
    virtual void startRun() override;
    virtual void executionResumed() override;
    virtual omnetpp::cEvent *takeNextEvent() override;
    virtual void endRun() override;
};

} // namespace dtwin

#endif
