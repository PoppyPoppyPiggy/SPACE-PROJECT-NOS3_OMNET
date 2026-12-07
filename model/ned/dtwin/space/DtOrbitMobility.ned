package dtwin.space;

import inet.mobility.base.MovingMobilityBase;

// Circular-orbit satellite motion (ENU from the ground station, m). Equations in model/src/OrbitMath.h; the OT&E simulator (ot_sim.py) uses the same equations.
// Defaults are the live_ot scenario: 550 km sun-synchronous orbit, ground station (assumed position, 34.43°N, 127.53°E).
// Rises at 5° elevation 90 s after t=0 (azimuth 159°), peaks at 64° at 370 s, sets at 670 s.
simple DtOrbitMobility extends MovingMobilityBase
{
    parameters:
        @class(dtwin::DtOrbitMobility);
        subjectModule = "";             // The icon on the canvas does not move (layout kept)
        updateDisplayString = false;
        displayStringTextFormat = "";   // Base class text (p:/v:) is not shown, but it recomputes the position on each draw and records the signal
        updateInterval = default(1s);
        faceForward = false;
        double altitude @unit(m) = default(550km);
        double inclination @unit(deg) = default(97.6deg);
        double raan @unit(deg) = default(137deg);
        double argLatitude0 @unit(deg) = default(12deg);
        double siteLatitude @unit(deg) = default(34.43deg);
        double siteLongitude @unit(deg) = default(127.53deg);
        bool useWallClock = default(false);   // true: t = wall clock − epoch (same clock as the container FDS)
        double epoch = default(0);            // UNIX seconds. 0: initialisation time
        // If ≥ 0, the orbit clock stays stopped until the run starts (Qtenv ▶/▶▶) and then runs from this scenario time (epoch is ignored and set again then)
        double runStartTime @unit(s) = default(-1s);
        string scenarioFile = default("");    // scenario.json whose epoch and epoch_utc are rewritten at run start (same clock as the containers)
        double timeOffset @unit(s) = default(0s);
        double horizonMask @unit(deg) = default(5deg);   // For the text colour only (actual occlusion is DtEarthObstacleLoss)
        @signal[satElevation](type=double);
        @signal[satAzimuth](type=double);
        @signal[satRange](type=double);
        @statistic[satElevation](title="satellite elevation"; unit=deg; record=vector,max);
        @statistic[satAzimuth](title="satellite azimuth"; unit=deg; record=vector);
        @statistic[satRange](title="satellite range"; unit=m; record=vector,min);
}
