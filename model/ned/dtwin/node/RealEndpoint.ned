package dtwin.node;

import inet.node.inet.StandardHost;

//
// INET attachment point of a real Docker container (design 02 §4).
//
// eth[0] is an ExtUpperEthernetInterface. Frames read from the host TAP go out through the INET MAC,
// and frames received from the link go back to the TAP. The INET IP stack of this node is not connected to that interface,
// so it makes no packets. The container's real TCP/IP is the only working stack.
// The interface IPv4 address is a shadow address for the INET configurator's static route calculation and for display.
// The MAC must equal the container MAC so that the INET MAC accepts frames for the container (set by the generator).
//
module RealEndpoint extends StandardHost
{
    parameters:
        numApps = 0;
        hasTcp = false;
        hasUdp = false;
        eth[*].typename = "ExtUpperEthernetInterface";
        eth[*].copyConfiguration = "";
        eth[*].mtu = default(1500B);
        eth[*].mac.duplexMode = true;  // ExtUpperEthernetInterface has no default. The link is full-duplex point-to-point
        @display("i=device/server2");
}
