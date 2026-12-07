package dtwin.node;

import dtwin.space.DtOrbitMobility;

//
// Satellite communication payload (transponder + on-board router). Connects a radio interface (wlan0) that moves along the orbit
// to a wired port (eth) to the satellite bus container. Omnidirectional antenna, downlink 2.25 GHz 4 Mbps 10 W send, uplink 2.05 GHz 1 Mbps receive.
// Why the downlink is 4 Mbps: NOS3 cFS radio telemetry is about 1.5 Mbps, so at 1 Mbps the queue overflowed and even ARP was blocked (2026-11-10).
//
module DtSatelliteRf extends DtRouter
{
    parameters:
        @display("i=device/satellite");
        numWlanInterfaces = 1;
        mobility.typename = "";
        wlan[*].typename = "WirelessInterface";
        wlan[*].queue.typename = "DropTailQueue";
        wlan[*].queue.packetCapacity = default(200);
        wlan[*].mac.typename = default("dtwin.space.DtSpaceLinkMac");   // AckingMac + gap between back-to-back frames (prevents Doppler overlap)
        wlan[*].mac.useAck = false;
        wlan[*].mac.fullDuplex = true;
        wlan[*].mac.bitrate = default(4Mbps);          // Downlink TM 4 Mbps
        wlan[*].radio.typename = "ApskScalarRadio";
        wlan[*].radio.centerFrequency = default(2.15GHz);    // Common radio value (transmitter and receiver override it below)
        wlan[*].radio.bandwidth = default(1MHz);
        wlan[*].radio.antenna.mobilityModule = "^.^.^.orbit";
        wlan[*].radio.transmitter.centerFrequency = default(2.25GHz);
        wlan[*].radio.receiver.centerFrequency = default(2.05GHz);
        wlan[*].radio.transmitter.power = default(10W);
        wlan[*].radio.transmitter.bitrate = default(4Mbps);
        wlan[*].radio.transmitter.bandwidth = default(4MHz);
        wlan[*].radio.receiver.bandwidth = default(1MHz);
        wlan[*].radio.transmitter.preambleDuration = default(0s);
        wlan[*].radio.transmitter.headerLength = default(64b);
        wlan[*].radio.receiver.sensitivity = default(-104dBm);       // Must be above the noise (−106 dBm/4 MHz)
        wlan[*].radio.receiver.energyDetection = default(-104dBm);
        wlan[*].radio.receiver.snirThreshold = default(4dB);
    submodules:
        orbit: DtOrbitMobility {
            @display("p=125,150");
        }
}
