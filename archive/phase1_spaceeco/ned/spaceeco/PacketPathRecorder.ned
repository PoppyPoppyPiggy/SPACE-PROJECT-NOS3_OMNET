package spaceeco;

// Passive proof of actual named UDP packet traversal and destination delivery.
// Captures IPv4 origin/ingress events and UdpSink delivery; does not generate,
// route, delay, or modify traffic. Layer-2 switches are absent from this trace.
simple PacketPathRecorder
{
    parameters:
        // The containing directory must exist. Use a unique path for each run.
        string outputFile = default("packet_paths.csv");
        @class(spaceeco::PacketPathRecorder);
        @display("i=block/table");
}
