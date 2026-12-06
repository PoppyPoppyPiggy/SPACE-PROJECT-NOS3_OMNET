#ifndef DTWIN_DTEARTHOBSTACLELOSS_H
#define DTWIN_DTEARTHOBSTACLELOSS_H

#include "inet/common/INETDefs.h"
#include "inet/common/Units.h"

// INET 4.5.4 IObstacleLoss.h는 단위 헤더 없이 Hz를 쓴다. 그 앞에서 inet 안에 단위 이름을 보이게 해 둔다
namespace inet { using namespace inet::units::values; }

#include "inet/physicallayer/wireless/common/contract/packetlevel/IObstacleLoss.h"

namespace dtwin {

/**
 * 지구 가림. 지상국 기준 ENU 좌표(지상국 = 원점, z = 위)에서 지구 중심은 (0, 0, −R)이다.
 * 송수신 두 점 가운데 지표 근처(중심에서 R + groundBand 이내)에 있는 점에서 본 상대의 앙각이
 * horizonMask보다 낮으면 신호가 가려진다(손실 계수 0). 그 밖에는 1. 지형·건물 차폐는 horizonMask로 뭉뚱그린다.
 */
class DtEarthObstacleLoss : public omnetpp::cModule, public inet::physicallayer::IObstacleLoss
{
  protected:
    double radius = 6378137.0;   // m
    double groundBand = 50e3;    // m
    double horizonMask = 0;      // deg
    double localRange = 0;       // m. 지표 근처 두 점이 이보다 가까우면 가시선으로 본다(지상 간섭원). 0이면 끈다
    mutable long numBlocked = 0;
    mutable long numClear = 0;

    virtual void initialize() override;
    virtual void finish() override;
    inet::Coord earthCenter() const { return inet::Coord(0, 0, -radius); }
    /** 지표 근처(지구 중심에서 radius + groundBand 이내)에 있는 점인가 */
    bool isNearGround(const inet::Coord& p) const;

  public:
    virtual double computeObstacleLoss(inet::Hz frequency, const inet::Coord& transmissionPosition, const inet::Coord& receptionPosition) const override;
    virtual std::ostream& printToStream(std::ostream& stream, int level, int evFlags = 0) const override;
    /** p에서 본 q의 앙각(deg). p의 위쪽 = 지구 중심에서 p로 가는 방향 */
    double elevationFrom(const inet::Coord& p, const inet::Coord& q) const;
};

} // namespace dtwin

#endif
