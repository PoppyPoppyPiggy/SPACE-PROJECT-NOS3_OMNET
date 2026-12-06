#ifndef DTWIN_DTJAMAPP_H
#define DTWIN_DTJAMAPP_H

#include "inet/transportlayer/contract/udp/UdpSocket.h"

namespace dtwin {

/**
 * 링크 부문 시작 지점의 간섭 송신기(비인가 송신국). 공격자 컨테이너(atk-link)가 유선으로 보내는 줄 명령을 받는다.
 *
 *   "JAM <비율 %> <초>"  → 무선 비트율 대비 그 비율로 의미 없는 프레임을 무선 인터페이스로 내보낸다(제한 브로드캐스트).
 *                         받는 쪽은 없다. 같은 주파수·대역으로 수신하는 지상국에는 송신 자체가 간섭이다.
 *   "STOP"              → 멈춘다.
 * 답: "JAM OK duty=… s=…" / "JAM STOPPED sent=…" / "JAM ERR …"
 */
class DtJamApp : public omnetpp::cSimpleModule, public inet::UdpSocket::ICallback
{
  protected:
    inet::UdpSocket ctl;                 // 유선 쪽 명령 수신
    inet::UdpSocket out;                 // 무선 쪽 간섭 송신
    omnetpp::cMessage *tick = nullptr;
    int wlanId = -1;
    double interval = 0;                 // s, 프레임 사이
    omnetpp::simtime_t until;
    long sent = 0, commands = 0;

    virtual int numInitStages() const override { return inet::NUM_INIT_STAGES; }
    virtual void initialize(int stage) override;
    virtual void handleMessage(omnetpp::cMessage *msg) override;
    virtual void finish() override;
    virtual ~DtJamApp();

    void reply(inet::Packet *request, const std::string& text);
    void sendOne();

    virtual void socketDataArrived(inet::UdpSocket *socket, inet::Packet *packet) override;
    virtual void socketErrorArrived(inet::UdpSocket *socket, inet::Indication *indication) override;
    virtual void socketClosed(inet::UdpSocket *socket) override {}
};

} // namespace dtwin

#endif
