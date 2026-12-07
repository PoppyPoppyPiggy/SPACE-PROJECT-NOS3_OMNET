#ifndef DTWIN_DTFIREWALLACL_H
#define DTWIN_DTFIREWALLACL_H

#include <fstream>
#include <map>
#include <string>
#include <tuple>
#include <vector>

#include "inet/common/INETDefs.h"
#include "inet/common/ModuleRefByPar.h"
#include "inet/networklayer/contract/IInterfaceTable.h"
#include "inet/networklayer/contract/INetfilter.h"

namespace dtwin {

/**
 * Access control between zones + connection tracking (design 03 §7). Hooks into the IPv4 forwarding hook of the INET Router.
 *
 * Rule format (rules parameter, separated by ';'):
 *   <ingress zone> <egress zone> <source CIDR list|*> <destination CIDR list|*> <tcp|udp|icmp|*> <destination port list|*>
 *   e.g. "gn-ent gn-dmz 10.10.41.10/32 10.20.35.10/32 tcp 443; ..."
 *
 * - Traffic within the same zone passes (when the firewall routes segments of the same zone).
 * - Only TCP SYN, UDP and ICMP Echo request open a new connection. Packets of an allowed connection in the same or reverse direction
 *   pass by connection tracking (stateful firewall).
 * - IP fragments: judged by the first fragment (which has ports); the remaining fragments of the same datagram (source, destination, protocol, ID)
 *   follow that verdict. Remaining fragments with no record of an allowed first fragment are dropped without logging and only counted in orphanFragmentsDropped.
 */
class DtFirewallAcl : public omnetpp::cSimpleModule, public inet::NetfilterBase::HookBase
{
  protected:
    static constexpr int ANY_PROTOCOL = -1;

    struct Net {
        uint32_t addr = 0;
        uint32_t mask = 0;
    };
    struct Rule {
        std::string in, out;            // Zones (start direction of the conduit)
        std::vector<Net> src, dst;      // Empty means all
        int proto = ANY_PROTOCOL;       // IP protocol number (1 ICMP, 6 TCP, 17 UDP)
        std::vector<int> ports;         // Empty means all (destination port)
    };
    /** Connection tracking key */
    struct Key {
        uint32_t src, dst;
        int proto, sport, dport;
        Key reversed() const { return Key{dst, src, proto, dport, sport}; }
        bool operator<(const Key& o) const {
            return std::tie(src, dst, proto, sport, dport) < std::tie(o.src, o.dst, o.proto, o.sport, o.dport);
        }
    };
    /** IP fragment key. From the second fragment on there are no ports, so group by datagram (source, destination, protocol, ID) */
    struct FragKey {
        uint32_t src, dst;
        int proto;
        uint16_t id;
        bool operator<(const FragKey& o) const {
            return std::tie(src, dst, proto, id) < std::tie(o.src, o.dst, o.proto, o.id);
        }
    };

    // Settings
    inet::ModuleRefByPar<inet::INetfilter> networkProtocol;
    inet::ModuleRefByPar<inet::IInterfaceTable> interfaceTable;
    std::vector<Rule> rules;
    std::map<std::string, std::string> zoneOfIf;   // Interface name → zone
    omnetpp::simtime_t idleTimeout;
    std::ofstream dropLog;
    std::string baseText;                          // Original content of the node text (display string t)

    // State
    std::map<Key, omnetpp::simtime_t> conns;       // Allowed connections and the time last seen
    std::map<FragKey, omnetpp::simtime_t> frags;   // Datagrams whose first fragment was allowed and the time a fragment was last seen
    omnetpp::simtime_t lastExpire = -1;            // Time of the last expiry sweep

    // Counters
    long numAccepted = 0, numDropped = 0, numIntraZone = 0, numNewConns = 0;
    long numFragmentsAccepted = 0, numOrphanFragments = 0;

    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleMessage(omnetpp::cMessage *msg) override;
    virtual void refreshDisplay() const override;
    virtual void finish() override;

    virtual Result datagramPreRoutingHook(inet::Packet *) override { return ACCEPT; }
    virtual Result datagramForwardHook(inet::Packet *datagram) override;
    virtual Result datagramPostRoutingHook(inet::Packet *) override { return ACCEPT; }
    virtual Result datagramLocalInHook(inet::Packet *) override { return ACCEPT; }
    virtual Result datagramLocalOutHook(inet::Packet *) override { return ACCEPT; }

    void parseZones(const char *spec);
    void parseRules(const char *spec);
    static std::vector<Net> parseNets(const std::string& spec);
    static int parseProtocol(const std::string& name);
    static bool inNets(const std::vector<Net>& nets, uint32_t addr);
    /** Fills the ports in key from the transport header of the first fragment (or an unfragmented packet) and returns whether the packet opens a new connection */
    static bool readTransportHeader(const inet::Packet *packet, inet::b offset, Key& key);
    const Rule *findRule(const std::string& zin, const std::string& zout, const Key& key) const;
    std::string zoneOf(const inet::NetworkInterface *ie) const;
    Result checkLaterFragment(const FragKey& fragKey);
    Result acceptPacket(const FragKey& fragKey, bool isFirstFragment);
    void expire();
    void drop(inet::Packet *packet, const std::string& zin, const std::string& zout, const Key& key, const char *reason);
};

} // namespace dtwin

#endif
