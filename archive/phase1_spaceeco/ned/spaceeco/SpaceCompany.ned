package spaceeco;

import inet.node.ethernet.Eth1G;
import inet.node.inet.Router;

// Reusable company: one uplink and three independent Ethernet subnets.
module SpaceCompany
{
    parameters:
        string companyRole = default("Satellite company");
        @display("bgb=1000,580,#f4f7fb;i=block/network;t=$companyRole");
        @figure[title](type=text; pos=34,24; text="SATELLITE COMPANY"; font="DejaVu Sans",24,bold; color=#152b46);
        @figure[subtitle](type=text; pos=34,68; text="Expandable company template  |  three routed LANs"; font="DejaVu Sans",12; color=#51677e);
        @figure[hint](type=text; pos=34,530; text="Double-click a LAN to inspect its switch, workstation and server."; font="DejaVu Sans",12; color=#51677e);
    gates:
        inout uplink;
    submodules:
        edgeRouter: Router {
            @display("p=500,170;i=abstract/router;t=Company edge router");
        }
        office: CompanyLan {
            role = "Office / administration";
            @display("p=180,370;i=block/network2;t=OFFICE LAN");
        }
        work: CompanyLan {
            role = "Development / operations";
            @display("p=500,370;i=block/network2;t=WORK LAN");
        }
        test: CompanyLan {
            role = "Test / verification";
            @display("p=820,370;i=block/network2;t=TEST LAN");
        }
    connections:
        // The external connection owns the only datarate channel on this path.
        uplink <--> edgeRouter.ethg++;
        edgeRouter.ethg++ <--> Eth1G { length = 100m; } <--> office.uplink;
        edgeRouter.ethg++ <--> Eth1G { length = 100m; } <--> work.uplink;
        edgeRouter.ethg++ <--> Eth1G { length = 100m; } <--> test.uplink;
}

