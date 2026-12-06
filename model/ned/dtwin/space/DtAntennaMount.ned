package dtwin.space;

import inet.mobility.static.StationaryMobility;

// 지상국 안테나 받침. 위치는 원점(지상국) 고정, 방향은 지향 명령으로 바뀐다. 이 방향이 파라볼라 안테나의 보어사이트다.
simple DtAntennaMount extends StationaryMobility
{
    parameters:
        @class(dtwin::DtAntennaMount);
        subjectModule = "";
        updateDisplayString = false;
        initFromDisplayString = false;
        updateFromDisplayString = false;
        initialX = default(0m);   // 지상국은 원점. 링크 부문 시작 지점(비인가 송신국)만 옮긴다
        initialY = default(0m);
        initialZ = default(0m);
        double initialAzimuth @unit(deg) = default(0deg);
        double initialElevationAngle @unit(deg) = default(90deg);   // 천정(STOW)
        bool autoTrack = default(false);                  // 시험용: 목표 위성을 스스로 추적
        double trackingBias @unit(deg) = default(0deg);   // 시험용: 추적 방위 오차
        double trackInterval @unit(s) = default(1s);
        double pointingTolerance @unit(deg) = default(3.2deg);   // 반전력 빔폭의 절반. 넘으면 글자가 빨개진다
        string targetMobilityModule = default("");       // 위성 궤도 모듈(오차 표시·자동 추적)
        @signal[pointingError](type=double);
        @statistic[pointingError](title="antenna pointing error"; unit=deg; record=vector,mean,max);
}
