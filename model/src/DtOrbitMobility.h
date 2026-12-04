#ifndef DTWIN_DTORBITMOBILITY_H
#define DTWIN_DTORBITMOBILITY_H

#include "inet/mobility/base/MovingMobilityBase.h"

#include "OrbitMath.h"

namespace dtwin {

/**
 * 원궤도 위성의 이동(지상국 기준 ENU 좌표, m). x = 동, y = 북, z = 위. 지상국은 원점에 있다.
 *
 * 시각 기준:
 * - useWallClock = false: t = simTime() + timeOffset (결정론적 시험용)
 * - useWallClock = true:  t = 벽시계(UTC) − epoch. 컨테이너의 비행역학(FDS)이 같은 epoch로 지향각을 계산하므로,
 *   시뮬레이션을 멈췄다 다시 돌려도 INET의 위성 위치와 FDS 예측이 어긋나지 않는다. epoch ≤ 0이면 초기화 시각.
 * - useWallClock = true, runStartTime ≥ 0: 궤도 시계가 실행 시작(처음 이벤트, Qtenv면 ▶▶를 누를 때)까지 멈춰 있다.
 *   그때 epoch = 벽시계 − runStartTime으로 다시 정하고, scenarioFile(컨테이너가 읽는 scenario.json)의 epoch도 고쳐 쓴다.
 *   Qtenv를 띄워 두고 한참 뒤에 실행해도 패스가 지나가 버리지 않는다(2026-11-11: 띄운 지 10시간 뒤 실행 → 다음 패스 74분 뒤).
 *   이때 시뮬레이션 시각 0의 벽시계(clock0_unix)도 함께 쓴다. 실험이 벽시계를 시뮬레이션 시각으로 바꿀 때 쓰는 기준이다.
 * - 실행 중에는 scenarioFile의 epoch가 바뀌면(다음 교신으로 건너뛰기, tools/space/pass_skip.py) 1 s 안에 받아들인다.
 *   궤도 시각만 옮기고 시뮬레이션 시각과 clock0_unix는 그대로다.
 *
 * Qtenv 캔버스의 위성 아이콘 위치는 바꾸지 않는다(이 모듈 이름이 mobility가 아니어서 시각화기가 쓰지 않는다).
 * 대신 노드 글자로 앙각·방위·거리를 보인다.
 */
class DtOrbitMobility : public inet::MovingMobilityBase
{
  protected:
    orbit::Elements elements;
    orbit::Site site;
    bool useWallClock = false;
    double epoch = 0;           // UNIX 초
    double timeOffset = 0;      // s
    double horizonMask = 0;     // deg, 글자 색 판단용
    double runStartTime = -1;   // s. ≥ 0이면 실행 시작 때 이 시나리오 시각에서 시계를 시작한다
    std::string scenarioFile;   // 실행 시작 때 epoch를 고쳐 쓸 scenario.json(비우면 쓰지 않는다)
    omnetpp::cMessage *runStartMsg = nullptr;   // 실행 시작을 알리는 첫 이벤트. 처리한 뒤에는 nullptr
    double clockZero = 0;           // 시뮬레이션 시각 0의 벽시계(UNIX 초). 실행 시작 때 정한다
    double lastScenarioCheck = 0;   // scenarioFile을 마지막으로 확인한 벽시계
    long long scenarioStamp = -1;   // 그때 본 scenarioFile의 수정 시각(ns). 같으면 다시 읽지 않는다

    omnetpp::simsignal_t elevationSignal;
    omnetpp::simsignal_t azimuthSignal;
    omnetpp::simsignal_t rangeSignal;

    /** 궤도 시계가 실행 시작(첫 이벤트)까지 멈춰 있는 설정인가 */
    bool waitsForRunStart() const { return useWallClock && runStartTime >= 0; }
    double scenarioTime() const;
    void startClock();
    void writeScenarioEpoch();
    /** 실행 중 다른 쪽(실험 관리 영역)이 scenarioFile에서 바꾼 epoch를 받아들인다. 1 s에 한 번만 확인한다 */
    void followScenarioEpoch();

    virtual void initialize(int stage) override;
    virtual void handleSelfMessage(omnetpp::cMessage *msg) override;
    virtual void setInitialPosition() override;
    virtual void move() override;
    virtual void orient() override {}
    virtual void refreshDisplay() const override;

  public:
    virtual ~DtOrbitMobility();
};

} // namespace dtwin

#endif
