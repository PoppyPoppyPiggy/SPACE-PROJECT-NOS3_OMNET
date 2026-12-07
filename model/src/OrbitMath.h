#ifndef DTWIN_ORBITMATH_H
#define DTWIN_ORBITMATH_H

// Computes the position of a circular-orbit satellite in east-north-up (ENU) coordinates from the ground station.
// live_ot/services/ot_sim.py (orbit_ecef, orbit_azel) uses the same equations. tests/space compares the two implementations.
//
// Assumptions (simplified for the scenario, not a measured orbit):
// - Spherical Earth (radius 6,378,137 m), circular orbit, no perturbations (no J2, no atmospheric drag)
// - Earth rotation: the inertial and Earth-fixed frames coincide at t=0
// - Satellite position is a function of time t (s). The base of t (epoch) is set by the scenario

#include <cmath>

namespace dtwin {
namespace orbit {

constexpr double EARTH_RADIUS = 6378137.0;       // m
constexpr double EARTH_MU = 3.986004418e14;      // m^3/s^2
constexpr double EARTH_ROTATION = 7.2921159e-5;  // rad/s

struct Elements {
    double altitude = 550e3;   // m
    double inclination = 0;    // rad
    double raan = 0;           // rad, right ascension of the ascending node
    double argLatitude0 = 0;   // rad, argument of latitude at t=0 (circular orbit, so argument of perigee + true anomaly)
};

struct Site {
    double latitude = 0;   // rad
    double longitude = 0;  // rad
};

struct Enu { double e = 0, n = 0, u = 0; };

inline double meanMotion(const Elements& el)
{
    double a = EARTH_RADIUS + el.altitude;
    return std::sqrt(EARTH_MU / (a * a * a));
}

// Satellite position at time t (ENU from the ground station, m)
inline Enu enuAt(const Elements& el, const Site& site, double t)
{
    double a = EARTH_RADIUS + el.altitude;
    double u = el.argLatitude0 + meanMotion(el) * t;
    double ci = std::cos(el.inclination), si = std::sin(el.inclination);
    double cO = std::cos(el.raan), sO = std::sin(el.raan);
    double x = a * (cO * std::cos(u) - sO * std::sin(u) * ci);
    double y = a * (sO * std::cos(u) + cO * std::sin(u) * ci);
    double z = a * std::sin(u) * si;
    double th = EARTH_ROTATION * t;   // inertial frame → Earth-fixed frame
    double xe = x * std::cos(th) + y * std::sin(th);
    double ye = -x * std::sin(th) + y * std::cos(th);
    double cl = std::cos(site.latitude), sl = std::sin(site.latitude);
    double cL = std::cos(site.longitude), sL = std::sin(site.longitude);
    double dx = xe - EARTH_RADIUS * cl * cL;   // Vector from the ground station to the satellite (Earth-fixed frame)
    double dy = ye - EARTH_RADIUS * cl * sL;
    double dz = z - EARTH_RADIUS * sl;
    Enu r;
    r.e = -sL * dx + cL * dy;
    r.n = -sl * cL * dx - sl * sL * dy + cl * dz;
    r.u = cl * cL * dx + cl * sL * dy + sl * dz;
    return r;
}

inline double azimuthDeg(const Enu& p)   // Clockwise from north, 0–360
{
    double a = std::atan2(p.e, p.n) * 180 / M_PI;
    return a < 0 ? a + 360 : a;
}

inline double elevationDeg(const Enu& p)
{
    return std::atan2(p.u, std::hypot(p.e, p.n)) * 180 / M_PI;
}

inline double range(const Enu& p) { return std::sqrt(p.e * p.e + p.n * p.n + p.u * p.u); }

} // namespace orbit
} // namespace dtwin

#endif
