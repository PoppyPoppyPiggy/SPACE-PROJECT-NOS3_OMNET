package dtwin.space;

import inet.applications.contract.IApp;

// Receives antenna pointing commands (UDP). "POINT azimuth elevation" / "STOW". Sent by the antenna control unit (ACU) container.
simple DtAntennaControlApp like IApp
{
    parameters:
        @class(dtwin::DtAntennaControlApp);
        @display("i=block/control");
        int localPort = default(5201);
        string mountModule = default("^.mount");
    gates:
        input socketIn;
        output socketOut;
}
