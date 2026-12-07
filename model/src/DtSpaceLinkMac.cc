#include "DtSpaceLinkMac.h"

namespace dtwin {

using namespace omnetpp;
using inet::physicallayer::IRadio;

Define_Module(DtSpaceLinkMac);

DtSpaceLinkMac::~DtSpaceLinkMac()
{
    cancelAndDelete(gapTimer);
}

void DtSpaceLinkMac::initialize(int stage)
{
    inet::AckingMac::initialize(stage);
    if (stage == inet::INITSTAGE_LOCAL) {
        interFrameGap = par("interFrameGap");
        gapTimer = new cMessage("interFrameGap");
        WATCH(gapsInserted);
    }
}

void DtSpaceLinkMac::receiveSignal(cComponent *source, simsignal_t signalID, intval_t value, cObject *details)
{
    // Note when sending ended. If the base class calls processUpperPacket() right away, it is deferred below
    bool transmissionEnded = signalID == IRadio::transmissionStateChangedSignal
            && transmissionState == IRadio::TRANSMISSION_STATE_TRANSMITTING
            && value == IRadio::TRANSMISSION_STATE_IDLE;
    if (transmissionEnded)
        lastTxEnd = simTime();
    inet::AckingMac::receiveSignal(source, signalID, value, details);
}

void DtSpaceLinkMac::processUpperPacket()
{
    if (gapTimer->isScheduled())
        return;   // Sent from handleSelfMessage when the gap ends
    if (lastTxEnd >= 0 && simTime() < lastTxEnd + interFrameGap) {
        gapsInserted++;
        scheduleAt(lastTxEnd + interFrameGap, gapTimer);
        return;
    }
    inet::AckingMac::processUpperPacket();
}

void DtSpaceLinkMac::handleSelfMessage(cMessage *message)
{
    if (message == gapTimer) {
        // The gap is over. If no other frame started meanwhile and a packet is waiting, send it
        bool idle = currentTxFrame == nullptr && transmissionState != IRadio::TRANSMISSION_STATE_TRANSMITTING;
        if (idle && canDequeuePacket())
            inet::AckingMac::processUpperPacket();
    }
    else {
        inet::AckingMac::handleSelfMessage(message);
    }
}

void DtSpaceLinkMac::handleStopOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(gapTimer);
    inet::AckingMac::handleStopOperation(operation);
}

void DtSpaceLinkMac::handleCrashOperation(inet::LifecycleOperation *operation)
{
    cancelEvent(gapTimer);
    inet::AckingMac::handleCrashOperation(operation);
}

void DtSpaceLinkMac::finish()
{
    cSimpleModule::finish();   // Writing AckingMac::finish() is ambiguous with cListener::finish
    recordScalar("interFrameGapsInserted", gapsInserted);
}

} // namespace dtwin
