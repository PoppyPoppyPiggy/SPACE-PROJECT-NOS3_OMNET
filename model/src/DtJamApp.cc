#include "DtJamApp.h"

#include <cstdio>
#include <sstream>

#include "inet/common/ModuleAccess.h"
#include "inet/common/packet/chunk/ByteCountChunk.h"
#include "inet/common/packet/chunk/BytesChunk.h"
#include "inet/networklayer/common/InterfaceTag_m.h"
#include "inet/networklayer/common/L3AddressTag_m.h"
#include "inet/networklayer/contract/IInterfaceTable.h"
#include "inet/transportlayer/common/L4PortTag_m.h"

namespace dtwin {

using namespace omnetpp;

Define_Module(DtJamApp);

DtJamApp::~DtJamApp()
{
    cancelAndDelete(tick);
}

void DtJamApp::initialize(int stage)
{
    if (stage == inet::INITSTAGE_LOCAL) {
        tick = new cMessage("jamTick");
        WATCH(sent);
        WATCH(commands);
    }
    else if (stage == inet::INITSTAGE_APPLICATION_LAYER) {
        ctl.setOutputGate(gate("socketOut"));
        ctl.setCallback(this);
        ctl.bind(par("localPort").intValue());
        out.setOutputGate(gate("socketOut"));
        out.setCallback(this);
        out.bind(-1);
        out.setBroadcast(true);
        auto ift = inet::getModuleFromPar<inet::IInterfaceTable>(par("interfaceTableModule"), this);
        auto ie = ift->findInterfaceByName(par("outputInterface").stringValue());
        if (ie == nullptr)
            throw cRuntimeError("무선 인터페이스 %s가 없다", par("outputInterface").stringValue());
        wlanId = ie->getInterfaceId();
    }
}

void DtJamApp::handleMessage(cMessage *msg)
{
    if (msg == tick) {
        if (simTime() >= until)
            return;
        sendOne();
        scheduleAt(simTime() + interval, tick);
    }
    else if (ctl.belongsToSocket(msg))
        ctl.processMessage(msg);
    else if (out.belongsToSocket(msg))
        out.processMessage(msg);
    else
        throw cRuntimeError("Unexpected message %s", msg->getName());
}

void DtJamApp::sendOne()
{
    auto packet = new inet::Packet("jam", inet::makeShared<inet::ByteCountChunk>(inet::B(par("frameBytes").intValue())));
    packet->addTagIfAbsent<inet::InterfaceReq>()->setInterfaceId(wlanId);
    out.sendTo(packet, inet::Ipv4Address::ALLONES_ADDRESS, par("destPort").intValue());
    sent++;
}

void DtJamApp::reply(inet::Packet *request, const std::string& text)
{
    auto src = request->getTag<inet::L3AddressInd>()->getSrcAddress();
    int port = request->getTag<inet::L4PortInd>()->getSrcPort();
    auto bytes = inet::makeShared<inet::BytesChunk>(std::vector<uint8_t>(text.begin(), text.end()));
    ctl.sendTo(new inet::Packet("jamReply", bytes), src, port);
}

void DtJamApp::socketDataArrived(inet::UdpSocket *s, inet::Packet *packet)
{
    if (s != &ctl) {                          // 간섭 송신 소켓으로 들어온 것(없어야 한다)
        delete packet;
        return;
    }
    auto bytes = packet->peekDataAsBytes()->getBytes();
    std::istringstream in(std::string(bytes.begin(), bytes.end()));
    std::string cmd;
    in >> cmd;
    char text[128];
    double duty = 0, seconds = 0;
    if (cmd == "JAM" && (in >> duty >> seconds) && duty > 0 && duty <= 100 && seconds > 0) {
        double bits = par("frameBytes").intValue() * 8.0;
        interval = bits / (par("bitrate").doubleValue() * duty / 100.0);
        until = simTime() + seconds;
        cancelEvent(tick);
        scheduleAt(simTime(), tick);
        commands++;
        std::snprintf(text, sizeof(text), "JAM OK duty=%.1f s=%.1f\n", duty, seconds);
    }
    else if (cmd == "STOP") {
        cancelEvent(tick);
        until = simTime();
        std::snprintf(text, sizeof(text), "JAM STOPPED sent=%ld\n", sent);
    }
    else
        std::snprintf(text, sizeof(text), "JAM ERR usage: JAM <duty%%> <seconds> | STOP\n");
    EV_INFO << "간섭 명령: " << cmd << " → " << text;
    reply(packet, text);
    delete packet;
}

void DtJamApp::socketErrorArrived(inet::UdpSocket *s, inet::Indication *indication)
{
    delete indication;
}

void DtJamApp::finish()
{
    recordScalar("jamFramesSent", sent);
    recordScalar("jamCommands", commands);
}

} // namespace dtwin
