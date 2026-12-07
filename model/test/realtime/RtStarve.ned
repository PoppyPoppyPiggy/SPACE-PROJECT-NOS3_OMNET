// Real-time scheduler test network: one real terminal attachment point (ep, TAP) and a UDP flood (h1→h2) that makes the simulation fall behind the wall clock.
// tests/realtime/test_realtime_scheduler.py runs it inside user and network namespaces.
import dtwin.node.RealEndpoint;
import inet.node.inet.StandardHost;
import inet.node.ethernet.Eth1G;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;

network RtStarve
{
    submodules:
        configurator: Ipv4NetworkConfigurator;
        ep: RealEndpoint { gates: ethg[1]; }
        peer: StandardHost { gates: ethg[1]; }
        h1: StandardHost { gates: ethg[1]; }
        h2: StandardHost { gates: ethg[1]; }
    connections:
        ep.ethg[0] <--> Eth1G <--> peer.ethg[0];
        h1.ethg[0] <--> Eth1G <--> h2.ethg[0];
}
