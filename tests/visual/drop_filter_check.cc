// Matches the Qtenv drop display filter (packetDropVisualizer.detailsFilter) directly against INET classes.
// The visualiser runs only in Qtenv, so a Cmdenv test cannot catch it. A wrong pattern either draws nothing without an error (the value
// has the form "-1 (OTHER_PACKET_DROP)", so "reason =~ OTHER_PACKET_DROP" does not match) or stops at network initialisation.
// Usage: drop_filter_check '<pattern>' → "acl=<0|1> queue=<0|1>" or "PARSE ERROR"
#include <omnetpp.h>
#include "inet/common/Simsignals_m.h"
#include "inet/common/MatchableObject.h"

using namespace omnetpp;

int main(int argc, char **argv)
{
    cStaticFlag dummy;
    CodeFragments::executeAll(CodeFragments::STARTUP);
    SimTime::setScaleExp(-12);
    inet::PacketDropDetails acl, queue;
    acl.setReason(inet::OTHER_PACKET_DROP);       // DtFirewallAcl::drop()
    queue.setReason(inet::QUEUE_OVERFLOW);        // queue overflow (must not be drawn)
    inet::MatchableObject ma(inet::MatchableObject::ATTRIBUTE_FULLNAME, &acl);
    inet::MatchableObject mq(inet::MatchableObject::ATTRIBUTE_FULLNAME, &queue);
    for (int i = 1; i < argc; i++) {
        try {
            cMatchExpression e;
            e.setPattern(argv[i], true, true, true);   // same settings as PacketDropVisualizerBase::DetailsFilter
            printf("acl=%d queue=%d\n", e.matches(&ma), e.matches(&mq));
        }
        catch (std::exception&) {
            printf("PARSE ERROR\n");
        }
    }
    return 0;
}
