// Stand-alone DtFirewall test network: zone a (hostA, hostA2) and zone b (hostB) joined by one firewall.
import dtwin.node.DtFirewall;
import inet.node.inet.StandardHost;
import inet.node.ethernet.Eth1G;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;

network FirewallTest
{
    submodules:
        configurator: Ipv4NetworkConfigurator;
        fw: DtFirewall { gates: ethg[3]; }
        hostA: StandardHost { gates: ethg[1]; }
        hostA2: StandardHost { gates: ethg[1]; }
        hostB: StandardHost { gates: ethg[1]; }
    connections:
        hostA.ethg[0] <--> Eth1G <--> fw.ethg[0];
        hostB.ethg[0] <--> Eth1G <--> fw.ethg[1];
        hostA2.ethg[0] <--> Eth1G <--> fw.ethg[2];
}
