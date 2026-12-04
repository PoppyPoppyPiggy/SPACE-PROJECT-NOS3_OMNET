package spaceeco;

import inet.node.ethernet.Eth1G;
import inet.node.ethernet.EthernetSwitch;
import inet.node.inet.StandardHost;

// A distinct routed Ethernet LAN; this is not a VLAN or a security boundary.
module CompanyLan
{
    parameters:
        string role = default("Office");
        @display("bgb=720,450,#f4f7fb;i=block/network2;t=$role");
        @figure[title](type=text; pos=32,24; text="COMPANY LAN"; font="DejaVu Sans",22,bold; color=#152b46);
        @figure[subtitle](type=text; pos=32,64; text="1 Gb/s Ethernet  |  workstation + service endpoint"; font="DejaVu Sans",12; color=#51677e);
        @figure[hint](type=text; pos=32,408; text="Packets traverse the switch and the company edge router."; font="DejaVu Sans",11; color=#51677e);
    gates:
        inout uplink;
    submodules:
        lanSwitch: EthernetSwitch {
            @display("p=360,160;i=device/switch;t=LAN switch");
        }
        workstation: StandardHost {
            @display("p=200,305;i=device/pc;t=Workstation");
        }
        server: StandardHost {
            @display("p=520,305;i=device/server;t=Server");
        }
    connections:
        uplink <--> lanSwitch.ethg++;
        lanSwitch.ethg++ <--> Eth1G { length = 30m; } <--> workstation.ethg++;
        lanSwitch.ethg++ <--> Eth1G { length = 30m; } <--> server.ethg++;
}

