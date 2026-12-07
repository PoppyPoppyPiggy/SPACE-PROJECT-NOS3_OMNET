package dtwin.space;

import inet.mobility.static.StationaryMobility;

// Ground station antenna mount. Position fixed at the origin (ground station); direction changes with pointing commands. This direction is the boresight of the parabolic antenna.
simple DtAntennaMount extends StationaryMobility
{
    parameters:
        @class(dtwin::DtAntennaMount);
        subjectModule = "";
        updateDisplayString = false;
        initFromDisplayString = false;
        updateFromDisplayString = false;
        initialX = 0m;
        initialY = 0m;
        initialZ = 0m;
        double initialAzimuth @unit(deg) = default(0deg);
        double initialElevationAngle @unit(deg) = default(90deg);   // Zenith (STOW)
        bool autoTrack = default(false);                  // For tests: tracks the target satellite by itself
        double trackingBias @unit(deg) = default(0deg);   // For tests: tracking azimuth error
        double trackInterval @unit(s) = default(1s);
        double pointingTolerance @unit(deg) = default(3.2deg);   // Half of the half-power beamwidth. Above it the text turns red
        string targetMobilityModule = default("");       // Satellite orbit module (error display, auto tracking)
        @signal[pointingError](type=double);
        @statistic[pointingError](title="antenna pointing error"; unit=deg; record=vector,mean,max);
}
