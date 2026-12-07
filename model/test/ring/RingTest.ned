// L1 ring reproduction network: a ring of 3 RSTP switches under a firewall (router), 2 devices on the ring, 1 monitoring terminal above.
// Same wiring as the live_ot mission operations control network (jn-fw-ctl, jn-ctl-sw1..3, jn-fep, jn-acu).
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
