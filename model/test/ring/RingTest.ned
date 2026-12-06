// L1 링 재현망: 방화벽(라우터) 아래 RSTP 스위치 3대 링, 링 위 장비 2대, 위쪽 감시 단말 1대.
// live_ot 임무 운용 제어망(jn-fw-ctl, jn-ctl-sw1..3, jn-fep, jn-acu)과 같은 배선이다.
import dtwin.node.DtRouter;
import dtwin.node.DtSwitch;
import inet.node.inet.StandardHost;
import inet.node.ethernet.Eth1G;
import inet.node.ethernet.Eth100M;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;

network RingTest
{
    submodules:
        configurator: Ipv4NetworkConfigurator;
        fw: DtRouter { gates: ethg[2]; }
        sup: StandardHost { gates: ethg[1]; }
        sw1: DtSwitch { gates: ethg[3]; }
        sw2: DtSwitch { gates: ethg[3]; }
        sw3: DtSwitch { gates: ethg[3]; }
        fep: StandardHost { gates: ethg[1]; }
        acu: StandardHost { gates: ethg[1]; }
    connections:
        sup.ethg[0] <--> Eth1G <--> fw.ethg[0];
        fw.ethg[1] <--> Eth1G <--> sw1.ethg[0];
        sw1.ethg[1] <--> Eth1G <--> sw2.ethg[0];
        sw2.ethg[1] <--> Eth1G <--> sw3.ethg[1];
        sw3.ethg[0] <--> Eth1G <--> sw1.ethg[2];
        sw2.ethg[2] <--> Eth1G <--> fep.ethg[0];
        sw3.ethg[2] <--> Eth100M <--> acu.ethg[0];
}
