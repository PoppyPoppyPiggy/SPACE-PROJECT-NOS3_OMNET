#include <omnetpp.h>

#include "inet/common/packet/Packet.h"

#include <cstring>
#include <fstream>
#include <string>

namespace spaceeco {

using namespace omnetpp;

/**
 * Observe existing INET signals without modifying packets or scheduling traffic.
 *
 * INET 4.5.4 Ipv4::sendPacketToNIC() does not emit packetSentToLower.
 * Therefore the trace records a packet entering the origin IPv4 module, entering
 * each subsequent IPv4 module, and finally being accepted by a UdpSink.
 * Ethernet switches do not process IPv4 and are intentionally absent from this
 * logical layer-3 path. A row at an IPv4 module alone is not proof of delivery;
 * appReceived is the explicit destination-delivery event.
 */
class PacketPathRecorder : public cSimpleModule, public cListener
{
  private:
    std::ofstream output;
    simsignal_t originSignalId = SIMSIGNAL_NULL;
    simsignal_t receiveSignalId = SIMSIGNAL_NULL;
    simsignal_t deliverySignalId = SIMSIGNAL_NULL;
    long originEvents = 0;
    long receiveEvents = 0;
    long deliveryEvents = 0;

    static std::string csvString(const std::string& value)
    {
        std::string result = "\"";
        for (char character : value) {
            if (character == '"')
                result += '"';
            result += character;
        }
        result += '"';
        return result;
    }

    static bool isTrackedPacket(const char *name)
    {
        const char *prefixes[] = {
            "Artifact-", "TestResult-", "Telemetry-", "ScaledArtifact-"
        };
        for (const char *prefix : prefixes)
            if (std::strncmp(name, prefix, std::strlen(prefix)) == 0)
                return true;
        return false;
    }

    std::string nodePath(cModule *source) const
    {
        cModule *node = source;
        // This is the same network-node criterion used by INET ModuleAccess.
        while (node && !node->getProperties()->getAsBool("networkNode"))
            node = node->getParentModule();
        if (!node)
            throw cRuntimeError("PacketPathRecorder: no network node contains '%s'",
                    source->getFullPath().c_str());

        std::string path = node->getFullPath();
        const std::string rootPrefix = getSimulation()->getSystemModule()->getFullPath() + ".";
        if (path.compare(0, rootPrefix.size(), rootPrefix) == 0)
            path.erase(0, rootPrefix.size());
        return path;
    }

  protected:
    void initialize() override
    {
        const char *filename = par("outputFile").stringValue();
        output.open(filename, std::ios::out | std::ios::trunc);
        if (!output)
            throw cRuntimeError("PacketPathRecorder: cannot open '%s' (its parent directory must exist)", filename);
        output << "time,event,node,module,packet,bytes,treeId\n";

        originSignalId = registerSignal("packetReceivedFromUpper");
        receiveSignalId = registerSignal("packetReceivedFromLower");
        deliverySignalId = registerSignal("packetReceived");
        cModule *network = getSimulation()->getSystemModule();
        network->subscribe(originSignalId, this);
        network->subscribe(receiveSignalId, this);
        network->subscribe(deliverySignalId, this);
    }

    void handleMessage(cMessage *message) override
    {
        throw cRuntimeError("PacketPathRecorder is passive and cannot receive message '%s'", message->getName());
    }

    void finish() override
    {
        unsubscribeAll();
        recordScalar("ipv4OriginEvents", originEvents);
        recordScalar("ipv4ReceiveEvents", receiveEvents);
        recordScalar("appReceivedEvents", deliveryEvents);
        recordScalar("recordedEvents", originEvents + receiveEvents + deliveryEvents);
        output.flush();
        if (!output)
            throw cRuntimeError("PacketPathRecorder: could not flush packet-path output");
        output.close();
    }

  public:
    ~PacketPathRecorder() override
    {
        // cIListener tracks live subscriptions, so no stale system-module pointer
        // is needed even during model teardown or an unsuccessful initialization.
        unsubscribeAll();
        if (output.is_open()) {
            output.flush();
            output.close();
        }
    }

    void receiveSignal(cComponent *source, simsignal_t signalId,
            cObject *object, cObject *details) override
    {
        auto *packet = dynamic_cast<inet::Packet *>(object);
        auto *module = dynamic_cast<cModule *>(source);
        if (!packet || !module || !isTrackedPacket(packet->getName()))
            return;

        const char *event = nullptr;
        const std::string sourceClass = module->getClassName();
        if (sourceClass == "inet::Ipv4" && signalId == originSignalId) {
            event = "ipv4Origin";
            ++originEvents;
        }
        else if (sourceClass == "inet::Ipv4" && signalId == receiveSignalId) {
            event = "ipv4Receive";
            ++receiveEvents;
        }
        else if (sourceClass == "inet::UdpSink" && signalId == deliverySignalId) {
            event = "appReceived";
            ++deliveryEvents;
        }
        else
            return;

        output << simTime().str() << ',' << event << ','
               << csvString(nodePath(module)) << ','
               << csvString(module->getFullPath()) << ','
               << csvString(packet->getName()) << ','
               << packet->getByteLength() << ',' << packet->getTreeId() << '\n';
        if (!output)
            throw cRuntimeError("PacketPathRecorder: could not write packet-path event");
    }
};

Define_Module(PacketPathRecorder);

} // namespace spaceeco
