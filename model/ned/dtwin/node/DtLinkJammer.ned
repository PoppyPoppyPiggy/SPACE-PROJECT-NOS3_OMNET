package dtwin.node;

import dtwin.space.DtAntennaMount;

//
// 링크 부문 시작 지점: 하향 간섭 송신국(비인가). 지상국 근처 지표에 두고, 위성 하향(TM)과 같은 주파수·대역으로 무지향 송신한다.
// - 유선 쪽(eth): 공격자 컨테이너(atk-link)가 UDP 5301로 "JAM 비율 초"를 보내면 무선(wlan0)으로 의미 없는 프레임을 낸다.
// - 무선 쪽(wlan0): 송신 2.25 GHz·4 MHz(위성 하향과 같은 대역. 대역이 일부만 겹치면 INET 스칼라 모델이 멈추므로 똑같이 둔다).
// - 위치: mount.initialX·Y·Z(지상국 = 원점). 지상 대 지상 경로는 radioMedium.obstacleLoss.localRange 안에서만 열린다.
// 수치는 가정값이다(출력 0.1 W, 무지향 안테나).
//
module DtLinkJammer extends DtFirewall
{
    parameters:
        @display("i=device/antennatower");
        numWlanInterfaces = 1;
        mobility.typename = "";
        wlan[*].typename = "WirelessInterface";
        wlan[*].queue.typename = "DropTailQueue";
        wlan[*].queue.packetCapacity = default(200);
        wlan[*].mac.typename = default("dtwin.space.DtSpaceLinkMac");
        wlan[*].mac.useAck = false;
        wlan[*].mac.fullDuplex = true;
        wlan[*].mac.bitrate = default(4Mbps);
        wlan[*].radio.typename = "ApskScalarRadio";
        wlan[*].radio.centerFrequency = default(2.25GHz);
        wlan[*].radio.bandwidth = default(4MHz);
        wlan[*].radio.antenna.mobilityModule = "^.^.^.mount";
        wlan[*].radio.antenna.typename = default("IsotropicAntenna");
        wlan[*].radio.transmitter.centerFrequency = default(2.25GHz);
        wlan[*].radio.receiver.centerFrequency = default(2.05GHz);
        wlan[*].radio.transmitter.power = default(0.1W);
        wlan[*].radio.transmitter.bitrate = default(4Mbps);
        wlan[*].radio.transmitter.bandwidth = default(4MHz);
        wlan[*].radio.receiver.bandwidth = default(1MHz);
        wlan[*].radio.transmitter.preambleDuration = default(0s);
        wlan[*].radio.transmitter.headerLength = default(64b);
        wlan[*].radio.receiver.sensitivity = default(-104dBm);
        wlan[*].radio.receiver.energyDetection = default(-104dBm);
        wlan[*].radio.receiver.snirThreshold = default(4dB);
        hasUdp = true;
        numApps = 1;
        app[0].typename = "DtJamApp";
        mount.targetMobilityModule = default("");
    submodules:
        mount: DtAntennaMount {
            @display("p=125,150");
        }
}
