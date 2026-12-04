package spaceeco;

import inet.node.ethernet.Eth1G;
import inet.node.inet.Router;

module SpaceRegion
{
    parameters:
        int companyCount = default(1);
        string regionLabel = default("Regional network");
        string companyRole = default("Satellite company");
        @display("bgb=1100,560,#f4f7fb;i=misc/cloud;t=$regionLabel");
        @figure[title](type=text; pos=34,24; text="REGIONAL NETWORK"; font="DejaVu Sans",24,bold; color=#152b46);
        @figure[subtitle](type=text; pos=34,68; text="Regional router  |  one or more connected companies"; font="DejaVu Sans",12; color=#51677e);
        @figure[hint](type=text; pos=34,510; text="Double-click a company to inspect its edge router and three LANs."; font="DejaVu Sans",12; color=#51677e);
    gates:
        inout uplink;
    submodules:
        regionalRouter: Router {
            @display("p=550,170;i=abstract/router;t=Regional router");
        }
        company[companyCount]: SpaceCompany {
            companyRole = parent.companyRole;
            @display("p=350,365,row,400;i=block/network;t=$companyRole");
        }
    connections:
        uplink <--> regionalRouter.ethg++;
        for i=0..companyCount-1 {
            regionalRouter.ethg++ <--> Eth1G { length = 10km; } <--> company[i].uplink;
        }
}

