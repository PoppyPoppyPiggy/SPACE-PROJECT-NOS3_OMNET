package spaceeco;

import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.node.ethernet.Eth1G;
import inet.node.inet.Router;

// Phase 1: synthetic industry collaboration over a real simulated IP network.
// WAN distances are scenario assumptions, not measured Korean carrier paths.
network SpaceEcoNetwork
{
    parameters:
        int companyCount = default(1);
        @display("bgb=1280,760,#f4f7fb");
        @figure[title](type=text; pos=38,28; text="SPACE INDUSTRY NETWORK"; font="DejaVu Sans",28,bold; color=#152b46);
        @figure[subtitle](type=text; pos=38,78; text="PHASE 1  /  IPv4 + Ethernet + UDP  /  WSL local simulation"; font="DejaVu Sans",13; color=#51677e);
        @figure[flows](type=text; pos=38,638; text="Artifact: Daejeon work -> Gyeongnam test     Result: Gyeongnam test -> Daejeon work"; font="DejaVu Sans",12; color=#244e78);
        @figure[operations](type=text; pos=38,670; text="Telemetry: Jeonnam work -> Daejeon office     All flows pass through routed network links."; font="DejaVu Sans",12; color=#244e78);
        @figure[hint](type=text; pos=38,716; text="Double-click a region, then a company, then a LAN to inspect the complete hierarchy."; font="DejaVu Sans",12; color=#51677e);
    submodules:
        configurator: Ipv4NetworkConfigurator {
            @display("p=1120,156;i=block/cogwheel;is=s;t=IPv4 + routes");
        }
        recorder: PacketPathRecorder {
            @display("p=1120,244;i=block/table;is=s;t=Packet path log");
        }
        wanCore: Router {
            @display("p=640,225;i=abstract/router;is=l;t=WAN CORE");
        }
        daejeon: SpaceRegion {
            companyCount = parent.companyCount;
            regionLabel = "DAEJEON / development";
            companyRole = "Development company";
            @display("p=235,460;i=misc/cloud;is=l;t=DAEJEON\nDevelopment");
        }
        gyeongnam: SpaceRegion {
            companyCount = parent.companyCount;
            regionLabel = "GYEONGNAM / manufacturing and test";
            companyRole = "Manufacturing and test company";
            @display("p=640,460;i=misc/cloud;is=l;t=GYEONGNAM\nManufacturing + test");
        }
        jeonnam: SpaceRegion {
            companyCount = parent.companyCount;
            regionLabel = "JEONNAM / operations";
            companyRole = "Operations company";
            @display("p=1045,460;i=misc/cloud;is=l;t=JEONNAM\nOperations");
        }
    connections:
        wanCore.ethg++ <--> Eth1G { length = 100km; @display("ls=#4776a8,2"); } <--> daejeon.uplink;
        wanCore.ethg++ <--> Eth1G { length = 200km; @display("ls=#4776a8,2"); } <--> gyeongnam.uplink;
        wanCore.ethg++ <--> Eth1G { length = 250km; @display("ls=#4776a8,2"); } <--> jeonnam.uplink;
}

