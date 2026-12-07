package dtwin.node;

//
// Firewall (conduit device). INET 4.5.4 has no firewall module, so DtFirewallAcl is attached to a Router (design 03 §7).
// Segments in the same zone are only routed. Forwarding across zones is filtered by allow rules and connection tracking.
//
module DtFirewall extends DtRouter
{
    parameters:
        @display("i=device/firewall");
    submodules:
        acl: DtFirewallAcl {
            @display("p=125,75");
        }
}
