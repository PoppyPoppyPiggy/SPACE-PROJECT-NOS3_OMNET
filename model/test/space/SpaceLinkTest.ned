// Space link test network: FEP host — ground station (antenna and RF, firewall) ~ S-band ~ satellite communication payload — satellite bus host.
// tests/space/test_space_link.py runs and compares the configurations in omnetpp.ini (exact tracking, 15° azimuth error, fixed zenith, burst sending, large frame,
// IP fragments, wall clock start).
import dtwin.node.DtGroundStation;
import dtwin.node.DtSatelliteRf;
import inet.node.inet.StandardHost;
import inet.node.ethernet.Eth1G;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.physicallayer.wireless.apsk.packetlevel.ApskScalarRadioMedium;

network SpaceLinkTest
{
    submodules:
        configurator: Ipv4NetworkConfigurator;
        radioMedium: ApskScalarRadioMedium;
        gs: DtGroundStation { gates: ethg[1]; }
        sat: DtSatelliteRf { gates: ethg[1]; }
        fep: StandardHost { gates: ethg[1]; }
        obc: StandardHost { gates: ethg[1]; }
    connections:
        fep.ethg[0] <--> Eth1G <--> gs.ethg[0];
        sat.ethg[0] <--> Eth1G <--> obc.ethg[0];
}
