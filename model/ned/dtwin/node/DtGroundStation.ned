package dtwin.node;

import dtwin.space.DtAntennaMount;

//
// Ground station antenna and RF terminal. A firewall (DtFirewall) with an S-band radio interface and a steerable antenna added.
// - Wired side (eth): L1 ground station ring. Radio side (wlan0): space link (L0). Forwarding across zones is filtered by conduit rules (space link ports only).
// - Antenna direction = mount (DtAntennaMount). It turns when the antenna control unit (ACU) container sends "POINT azimuth elevation" to UDP 5201.
// - Frequency division (FDD): uplink (TC) sent at 2.05 GHz, downlink (TM) received at 2.25 GHz. The satellite payload is set the other way round.
// Link budget (2,270 km near the horizon, free-space loss 166 dB, thermal noise DtThermalNoise): downlink (4 Mbps, satellite 10 W, noise −106 dBm)
// SNR about 8.6 dB, uplink (1 Mbps, 10 W, noise −112 dBm) about 14.6 dB. +2 dB at 10° elevation, +5 dB at 20°.
// The values are assumptions (1.5 m class dish 29 dBi, omnidirectional satellite antenna).
//
module DtGroundStation extends DtFirewall
{
    parameters:
        @display("i=device/receiverdish");
        numWlanInterfaces = 1;
        mobility.typename = "";                       // No module named mobility, to keep the canvas layout
        wlan[*].typename = "WirelessInterface";
        wlan[*].queue.typename = "DropTailQueue";
        wlan[*].queue.packetCapacity = default(200);
        wlan[*].mac.typename = default("dtwin.space.DtSpaceLinkMac");   // AckingMac + gap between back-to-back frames (prevents Doppler overlap)
        wlan[*].mac.useAck = false;
        wlan[*].mac.fullDuplex = true;
        wlan[*].mac.bitrate = default(1Mbps);
        wlan[*].radio.typename = "ApskScalarRadio";
        wlan[*].radio.centerFrequency = default(2.15GHz);    // Common radio value (transmitter and receiver override it below)
        wlan[*].radio.bandwidth = default(1MHz);
        wlan[*].radio.antenna.mobilityModule = "^.^.^.mount";
        wlan[*].radio.antenna.typename = default("ParabolicAntenna");
        wlan[*].radio.antenna.maxGain = default(29dB);
        wlan[*].radio.antenna.minGain = default(-10dB);
        wlan[*].radio.antenna.beamWidth = default(6.4deg);
        wlan[*].radio.transmitter.centerFrequency = default(2.05GHz);
        wlan[*].radio.receiver.centerFrequency = default(2.25GHz);
        wlan[*].radio.transmitter.power = default(10W);
        wlan[*].radio.transmitter.bitrate = default(1Mbps);
        wlan[*].radio.transmitter.bandwidth = default(1MHz);
        wlan[*].radio.receiver.bandwidth = default(4MHz);    // Downlink TM 4 Mbps receive
        wlan[*].radio.transmitter.preambleDuration = default(0s);
        wlan[*].radio.transmitter.headerLength = default(64b);
        wlan[*].radio.receiver.sensitivity = default(-104dBm);       // Must be above the noise (−106 dBm/4 MHz)
        wlan[*].radio.receiver.energyDetection = default(-104dBm);
        wlan[*].radio.receiver.snirThreshold = default(4dB);
        hasUdp = true;                                // Receives antenna pointing commands (UDP 5201)
        numApps = 1;
        app[0].typename = "DtAntennaControlApp";
        mount.targetMobilityModule = default("");
    submodules:
        mount: DtAntennaMount {
            @display("p=125,150");
        }
}
