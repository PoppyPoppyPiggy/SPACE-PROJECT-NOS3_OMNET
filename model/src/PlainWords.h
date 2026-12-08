#ifndef DTWIN_PLAINWORDS_H
#define DTWIN_PLAINWORDS_H

// Plain words for Qtenv text. Same words as the web console (console/space.py compass, console/static/sat.js).

#include <cmath>

namespace dtwin {

// Azimuth (clockwise from north, deg) → one of eight direction words
inline const char *compassKo(double azimuthDeg)
{
    static const char *names[] = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};
    double a = std::fmod(std::fmod(azimuthDeg, 360.0) + 360.0, 360.0);
    return names[static_cast<int>((a + 22.5) / 45.0) % 8];
}

} // namespace dtwin

#endif
