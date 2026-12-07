#ifndef DTWIN_DTANTENNACONTROLAPP_H
#define DTWIN_DTANTENNACONTROLAPP_H

#include "inet/transportlayer/contract/udp/UdpSocket.h"

#include "DtAntennaMount.h"

namespace dtwin {

/**
 * Receives ground station antenna pointing commands (UDP). Takes line commands from the antenna control unit (ACU) container and turns DtAntennaMount.
 *
 *   "POINT <azimuth deg> <elevation deg>"  → mount to that direction. Reply: "ANT OK az=… el=… err=…"
 *   "STOW"                        → zenith (azimuth 0°, elevation 90°)
 *
 * Reads the bytes the real container sent as they are. This is management traffic to this node's (the ground station's) own address, so firewall forwarding rules do not apply.
 */
class DtAntennaControlApp : public omnetpp::cSimpleModule, public inet::UdpSocket::ICallback
{
  protected:
    inet::UdpSocket socket;
    DtAntennaMount *mount = nullptr;
    long numCommands = 0, numBad = 0;

    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleMessage(omnetpp::cMessage *msg) override;
    virtual void finish() override;

    virtual void socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet) override;
    virtual void socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication) override;
    virtual void socketClosed(inet::UdpSocket *socket) override {}
};

} // namespace dtwin

#endif
