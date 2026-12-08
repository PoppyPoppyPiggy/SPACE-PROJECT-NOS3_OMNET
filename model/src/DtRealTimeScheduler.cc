#include "DtRealTimeScheduler.h"

#include <iostream>

namespace dtwin {

using namespace omnetpp;

Register_Class(DtRealTimeScheduler);

void DtRealTimeScheduler::startRun()
{
    inet::RealTimeScheduler::startRun();
    base = opp_get_monotonic_clock_nsecs();
    lastPollNs = 0;
    behindPolls = 0;
    behindReads = 0;
}

void DtRealTimeScheduler::executionResumed()
{
    inet::RealTimeScheduler::executionResumed();
    base = opp_get_monotonic_clock_nsecs() - sim->getSimTime().inUnit(SIMTIME_NS);
}

void DtRealTimeScheduler::drain()
{
    behindPolls++;
    for (int i = 0; i < MAX_ROUNDS; i++) {
        // 0 s select: notify only devices that can be read (device fds block, so reading without select would hang)
        if (!receiveWithTimeout(0))
            break;
        behindReads++;
    }
}

cEvent *DtRealTimeScheduler::takeNextEvent()
{
    cEvent *first = sim->getFES()->peekFirst();
    if (first != nullptr) {
        int64_t now = opp_get_monotonic_clock_nsecs();
        int64_t target = base + first->getArrivalTime().inUnit(SIMTIME_NS);
        // The next event time has already passed = behind. The original does not read external input then
        bool behind = now >= target;
        if (behind && now - lastPollNs >= POLL_INTERVAL_NS) {
            lastPollNs = now;
            drain();
        }
    }
    return inet::RealTimeScheduler::takeNextEvent();
}

void DtRealTimeScheduler::endRun()
{
    if (behindPolls > 0)
        std::cout << "DtRealTimeScheduler: tried reading external input " << behindPolls << " times while behind, read "
                  << behindReads << " frames" << std::endl;
    inet::RealTimeScheduler::endRun();
}

} // namespace dtwin
