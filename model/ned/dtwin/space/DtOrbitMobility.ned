package dtwin.space;

import inet.mobility.base.MovingMobilityBase;

// 원궤도 위성 이동(지상국 기준 ENU, m). 식은 model/src/OrbitMath.h, 같은 식을 OT 모의기(ot_sim.py)가 쓴다.
// 기본값은 live_ot 시나리오: 고도 550 km 태양동기궤도, 지상국(가정 위치, 34.43°N, 127.53°E).
// t=0 뒤 90 s에 고도 5°로 뜨고(방위 159°), 370 s에 최고 64°, 670 s에 진다.
simple DtOrbitMobility extends MovingMobilityBase
{
    parameters:
        @class(dtwin::DtOrbitMobility);
        subjectModule = "";             // 캔버스 위 아이콘은 움직이지 않는다(배치도 유지)
        updateDisplayString = false;
        displayStringTextFormat = "";   // 기반 클래스 글자(p:/v:)는 안 보이는데, 만들 때마다 위치를 다시 계산해 신호를 기록한다
        updateInterval = default(1s);
        faceForward = false;
        double altitude @unit(m) = default(550km);
        double inclination @unit(deg) = default(97.6deg);
        double raan @unit(deg) = default(137deg);
        double argLatitude0 @unit(deg) = default(12deg);
        double siteLatitude @unit(deg) = default(34.43deg);
        double siteLongitude @unit(deg) = default(127.53deg);
        bool useWallClock = default(false);   // true: t = 벽시계 − epoch (컨테이너 FDS와 같은 시계)
        double epoch = default(0);            // UNIX 초. 0이면 초기화 시각
        // ≥ 0이면 궤도 시계가 실행 시작(Qtenv ▶/▶▶)까지 멈춰 있다가 이 시나리오 시각부터 돈다(epoch는 무시하고 그때 다시 정한다)
        double runStartTime @unit(s) = default(-1s);
        string scenarioFile = default("");    // 실행 시작 때 epoch·epoch_utc를 고쳐 쓸 scenario.json(컨테이너와 같은 시계)
        double timeOffset @unit(s) = default(0s);
        double horizonMask @unit(deg) = default(5deg);   // 글자 색 판단용(실제 가림은 DtEarthObstacleLoss)
        @signal[satElevation](type=double);
        @signal[satAzimuth](type=double);
        @signal[satRange](type=double);
        @statistic[satElevation](title="satellite elevation"; unit=deg; record=vector,max);
        @statistic[satAzimuth](title="satellite azimuth"; unit=deg; record=vector);
        @statistic[satRange](title="satellite range"; unit=m; record=vector,min);
}
