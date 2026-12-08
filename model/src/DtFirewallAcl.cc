#include "DtFirewallAcl.h"

#include <algorithm>
#include <sstream>

#include "inet/common/Simsignals.h"
#include "inet/linklayer/common/InterfaceTag_m.h"
#include "inet/networklayer/ipv4/IcmpHeader_m.h"
#include "inet/networklayer/ipv4/Ipv4Header_m.h"
#include "inet/transportlayer/tcp_common/TcpHeader.h"
#include "inet/transportlayer/udp/UdpHeader_m.h"

#include "DisplayColors.h"
#include "DtStatusSource.h"

namespace dtwin {

using namespace inet;

Define_Module(DtFirewallAcl);

// Expiry sweep at most once per simulated second (not for every packet when fragments come in bursts)
static constexpr double EXPIRE_MIN_INTERVAL = 1;   // s
// Time limit for removing records of datagrams whose last fragment was not seen (30 s, same as the Linux reassembly timeout)
static constexpr double FRAGMENT_TIMEOUT = 30;     // s. A fragment record is removed this long after the last fragment seen (same as the Linux reassembly timeout)
// When the expiry sweep is called: every time this many new connections are opened, and when fragment records exceed this many
static constexpr long EXPIRE_EVERY_NEW_CONNS = 200;
static constexpr size_t EXPIRE_ABOVE_FRAGS = 1000;

/** Split by sep and trim each piece. Empty pieces are dropped */
static std::vector<std::string> splitTrimmed(const std::string& s, char sep)
{
    std::vector<std::string> parts;
    std::istringstream in(s);
    std::string part;
    while (std::getline(in, part, sep)) {
        auto first = part.find_first_not_of(" \t\n");
        if (first == std::string::npos)
            continue;
        auto last = part.find_last_not_of(" \t\n");
        parts.push_back(part.substr(first, last - first + 1));
    }
    return parts;
}

static uint32_t prefixMask(int prefixLength)
{
    if (prefixLength == 0)
        return 0;   // Shifting a 32-bit value by 32 is undefined behaviour, so handle it separately
    return 0xFFFFFFFFu << (32 - prefixLength);
}

void DtFirewallAcl::initialize(int stage)
{
    cSimpleModule::initialize(stage);
    if (stage == INITSTAGE_LOCAL) {
        networkProtocol.reference(this, "networkProtocolModule", true);
        interfaceTable.reference(this, "interfaceTableModule", true);
        idleTimeout = par("idleTimeout");
        parseZones(par("zones"));
        parseRules(par("rules"));
        std::string logPath = par("dropLog").stdstringValue();
        if (!logPath.empty()) {
            dropLog.open(logPath, std::ios::out | std::ios::trunc);
            if (!dropLog)
                throw omnetpp::cRuntimeError("cannot open drop log: %s", logPath.c_str());
            dropLog << "simtime,firewall,in_zone,out_zone,src,dst,proto,sport,dport,reason\n";
            dropLog.flush();
        }
        baseText = getParentModule()->getDisplayString().getTagArg("t", 0);
        WATCH(numAccepted);
        WATCH(numDropped);
        WATCH(numIntraZone);
        WATCH(numNewConns);
        WATCH(numOrphanFragments);
    }
    else if (stage == INITSTAGE_NETWORK_LAYER) {
        networkProtocol->registerHook(0, this);
    }
}

void DtFirewallAcl::handleMessage(omnetpp::cMessage *msg)
{
    throw omnetpp::cRuntimeError("DtFirewallAcl does not accept messages");
}

void DtFirewallAcl::parseZones(const char *spec)
{
    for (auto& item : splitTrimmed(spec, ' ')) {
        auto eq = item.find('=');
        if (eq == std::string::npos)
            throw omnetpp::cRuntimeError("zones format error: %s", item.c_str());
        zoneOfIf[item.substr(0, eq)] = item.substr(eq + 1);
    }
}

std::vector<DtFirewallAcl::Net> DtFirewallAcl::parseNets(const std::string& spec)
{
    std::vector<Net> nets;
    if (spec == "*")
        return nets;   // Empty means all
    for (auto& cidr : splitTrimmed(spec, ',')) {
        auto slash = cidr.find('/');
        int prefixLength = 32;
        if (slash != std::string::npos)
            prefixLength = std::stoi(cidr.substr(slash + 1));
        Ipv4Address address(cidr.substr(0, slash).c_str());
        Net net;
        net.mask = prefixMask(prefixLength);
        net.addr = address.getInt() & net.mask;
        nets.push_back(net);
    }
    return nets;
}

int DtFirewallAcl::parseProtocol(const std::string& name)
{
    if (name == "tcp")
        return IP_PROT_TCP;
    if (name == "udp")
        return IP_PROT_UDP;
    if (name == "icmp")
        return IP_PROT_ICMP;
    return ANY_PROTOCOL;   // "*"
}

bool DtFirewallAcl::inNets(const std::vector<Net>& nets, uint32_t addr)
{
    if (nets.empty())
        return true;
    for (auto& net : nets) {
        if ((addr & net.mask) == net.addr)
            return true;
    }
    return false;
}

void DtFirewallAcl::parseRules(const char *spec)
{
    for (auto& line : splitTrimmed(spec, ';')) {
        auto fields = splitTrimmed(line, ' ');
        if (fields.size() != 6)
            throw omnetpp::cRuntimeError("rule format error (6 fields): %s", line.c_str());
        Rule rule;
        rule.in = fields[0];
        rule.out = fields[1];
        rule.src = parseNets(fields[2]);
        rule.dst = parseNets(fields[3]);
        rule.proto = parseProtocol(fields[4]);
        if (fields[5] != "*") {
            for (auto& port : splitTrimmed(fields[5], ','))
                rule.ports.push_back(std::stoi(port));
        }
        rules.push_back(rule);
    }
}

std::string DtFirewallAcl::zoneOf(const NetworkInterface *ie) const
{
    auto it = zoneOfIf.find(ie->getInterfaceName());
    if (it == zoneOfIf.end())
        return std::string("?") + ie->getInterfaceName();   // Interface with no zone
    return it->second;
}

const DtFirewallAcl::Rule *DtFirewallAcl::findRule(const std::string& zin, const std::string& zout, const Key& key) const
{
    for (auto& rule : rules) {
        if (rule.in != zin || rule.out != zout)
            continue;
        if (rule.proto != ANY_PROTOCOL && rule.proto != key.proto)
            continue;
        if (!rule.ports.empty() && std::find(rule.ports.begin(), rule.ports.end(), key.dport) == rule.ports.end())
            continue;
        if (inNets(rule.src, key.src) && inNets(rule.dst, key.dst))
            return &rule;
    }
    return nullptr;
}

void DtFirewallAcl::expire()
{
    auto now = omnetpp::simTime();
    if (lastExpire >= 0 && now - lastExpire < EXPIRE_MIN_INTERVAL)
        return;
    lastExpire = now;
    for (auto it = conns.begin(); it != conns.end();) {
        if (now - it->second > idleTimeout)
            it = conns.erase(it);
        else
            ++it;
    }
    for (auto it = frags.begin(); it != frags.end();) {
        if (now - it->second > FRAGMENT_TIMEOUT)
            it = frags.erase(it);
        else
            ++it;
    }
}

bool DtFirewallAcl::readTransportHeader(const Packet *packet, b offset, Key& key)
{
    if (key.proto == IP_PROT_TCP) {
        const auto& tcpHeader = packet->peekDataAt<tcp::TcpHeader>(offset);
        key.sport = tcpHeader->getSrcPort();
        key.dport = tcpHeader->getDestPort();
        return tcpHeader->getSynBit() && !tcpHeader->getAckBit();
    }
    if (key.proto == IP_PROT_UDP) {
        const auto& udpHeader = packet->peekDataAt<UdpHeader>(offset);
        key.sport = udpHeader->getSrcPort();
        key.dport = udpHeader->getDestPort();
        return true;
    }
    if (key.proto == IP_PROT_ICMP) {
        const auto& icmpHeader = packet->peekDataAt<IcmpHeader>(offset);
        return icmpHeader->getType() == ICMP_ECHO_REQUEST;
    }
    return false;
}

INetfilter::IHook::Result DtFirewallAcl::datagramForwardHook(Packet *packet)
{
    const auto& ip = packet->peekAtFront<Ipv4Header>();
    auto inIe = interfaceTable->getInterfaceById(packet->getTag<InterfaceInd>()->getInterfaceId());
    auto outIe = interfaceTable->getInterfaceById(packet->getTag<InterfaceReq>()->getInterfaceId());
    std::string zin = zoneOf(inIe);
    std::string zout = zoneOf(outIe);
    if (zin == zout) {
        numIntraZone++;
        return ACCEPT;
    }

    Key key{ip->getSrcAddress().getInt(), ip->getDestAddress().getInt(), ip->getProtocolId(), 0, 0};
    FragKey fragKey{key.src, key.dst, key.proto, ip->getIdentification()};
    if (ip->getFragmentOffset() != 0)
        return checkLaterFragment(fragKey);

    bool opensConnection = readTransportHeader(packet, ip->getChunkLength(), key);
    bool isFirstFragment = ip->getMoreFragments();
    auto now = omnetpp::simTime();
    auto conn = conns.find(key);
    if (conn == conns.end())
        conn = conns.find(key.reversed());
    if (conn != conns.end()) {
        // A TCP SYN sent by the reply side of an existing connection is a new connection attempt. It is not passed by connection tracking but judged by the rules below
        bool synFromReplySide = opensConnection && key.proto == IP_PROT_TCP && conn->first.src != key.src;
        if (!synFromReplySide) {
            conn->second = now;
            return acceptPacket(fragKey, isFirstFragment);
        }
    }
    if (opensConnection && findRule(zin, zout, key)) {
        conns[key] = now;
        numNewConns++;
        if (numNewConns % EXPIRE_EVERY_NEW_CONNS == 0)
            expire();
        return acceptPacket(fragKey, isFirstFragment);
    }
    drop(packet, zin, zout, key, opensConnection ? "no allow rule" : "no connection state");
    return DROP;
}

INetfilter::IHook::Result DtFirewallAcl::checkLaterFragment(const FragKey& fragKey)
{
    // From the second fragment on: no transport header, so follow the verdict of the first fragment
    auto frag = frags.find(fragKey);
    if (frag == frags.end()) {
        // The rest of a datagram whose first fragment was lost earlier (radio bit error, queue overflow) or blocked by policy. The policy drop
        // of the first fragment is already logged, so drop silently and only count (Linux conntrack also drops silently after the reassembly timeout).
        // Logging them made the drop log and the Qtenv drop marks grow to thousands at low elevation and in bursts, and the screen fell behind real time (2026-11-11)
        numOrphanFragments++;
        return DROP;
    }
    // Do not remove the record at the last fragment either. Reordered or overlapping fragments still pass; records are removed by FRAGMENT_TIMEOUT
    frag->second = omnetpp::simTime();
    numAccepted++;
    numFragmentsAccepted++;
    return ACCEPT;
}

INetfilter::IHook::Result DtFirewallAcl::acceptPacket(const FragKey& fragKey, bool isFirstFragment)
{
    numAccepted++;
    if (isFirstFragment) {   // Note it so that the remaining fragments pass
        frags[fragKey] = omnetpp::simTime();
        if (frags.size() > EXPIRE_ABOVE_FRAGS)
            expire();
    }
    return ACCEPT;
}

void DtFirewallAcl::drop(Packet *packet, const std::string& zin, const std::string& zout, const Key& key, const char *reason)
{
    numDropped++;
    EV_WARN << "Drop " << zin << "→" << zout << " " << Ipv4Address(key.src) << ":" << key.sport << " → "
            << Ipv4Address(key.dst) << ":" << key.dport << " proto=" << key.proto << " (" << reason << ")\n";
    if (dropLog.is_open()) {
        dropLog << omnetpp::simTime() << "," << getParentModule()->getName() << "," << zin << "," << zout << ","
                << Ipv4Address(key.src) << "," << Ipv4Address(key.dst) << "," << key.proto << "," << key.sport << ","
                << key.dport << "," << reason << "\n";
        dropLog.flush();
    }
    PacketDropDetails details;
    details.setReason(OTHER_PACKET_DROP);
    emit(packetDroppedSignal, packet, &details);
}

void DtFirewallAcl::refreshDisplay() const
{
    std::ostringstream text;
    if (!baseText.empty())
        text << baseText << "\n";
    text << "accepted " << numAccepted << " · dropped " << numDropped << " · connections " << conns.size();

    // Append the other status text of the same node (antenna pointing, etc.). The colour follows the last status that set one
    std::string statusColor;
    for (cModule::SubmoduleIterator it(getParentModule()); !it.end(); ++it) {
        auto source = dynamic_cast<const DtStatusSource *>(*it);
        if (source == nullptr)
            continue;
        text << "\n" << source->statusText();
        std::string color = source->statusColor();
        if (!color.empty())
            statusColor = color;
    }

    auto& ds = getParentModule()->getDisplayString();
    ds.setTagArg("t", 0, text.str().c_str());
    // If a status colour is set, put the text on the right in that colour. Text with a colour already set (3 t arguments) goes back to the default colour when the warning clears
    bool textColorSet = ds.getNumArgs("t") > 2;
    if (!statusColor.empty() || textColorSet) {
        ds.setTagArg("t", 1, "r");
        ds.setTagArg("t", 2, statusColor.empty() ? COLOR_FIREWALL : statusColor.c_str());
    }
}

void DtFirewallAcl::finish()
{
    recordScalar("accepted", numAccepted);
    recordScalar("dropped", numDropped);
    recordScalar("intraZone", numIntraZone);
    recordScalar("connections", numNewConns);
    recordScalar("fragmentsAccepted", numFragmentsAccepted);
    recordScalar("orphanFragmentsDropped", numOrphanFragments);
    if (dropLog.is_open())
        dropLog.close();
}

} // namespace dtwin
