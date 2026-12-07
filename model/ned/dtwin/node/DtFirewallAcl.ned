package dtwin.node;

//
// Access control between zones and connection tracking. Runs inside DtFirewall as an IPv4 forwarding hook (design 03 §7).
// Rules and zones are made by the generator (tools/gen/sot_to_omnet.py) from sot/<name>/policy.yaml.
//
simple DtFirewallAcl
{
    parameters:
        string networkProtocolModule = default("^.ipv4.ip");
        string interfaceTableModule = default("^.interfaceTable");
        string zones;                  // "eth0=gn-ent eth1=gn-dmz ..."
        string rules = default("");    // "<in> <out> <src> <dst> <proto> <dport>; ..."
        string dropLog = default("");  // CSV path of the drop log (empty: no log)
        double idleTimeout @unit(s) = default(300s);
        @class(dtwin::DtFirewallAcl);
        @display("i=block/filter;is=s");
        @signal[packetDropped](type=inet::Packet);
}
