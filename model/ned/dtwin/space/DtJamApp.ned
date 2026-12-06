package dtwin.space;

import inet.applications.contract.IApp;

// 링크 부문 시작 지점의 간섭 송신(UDP 명령 "JAM 비율 초" / "STOP"). 공격자 컨테이너(atk-link)가 보낸다.
simple DtJamApp like IApp
{
    parameters:
        @class(dtwin::DtJamApp);
        @display("i=block/broadcast");
        int localPort = default(5301);
        int destPort = default(9999);
        int frameBytes @unit(B) = default(1400B);
        double bitrate @unit(bps) = default(4Mbps);      // 무선 송신 비트율(하향 TM과 같다)
        string outputInterface = default("wlan0");
        string interfaceTableModule = default("^.interfaceTable");
    gates:
        input socketIn;
        output socketOut;
}
