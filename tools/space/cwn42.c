/* Computes the Earth-fixed frame (W) ↔ inertial frame (N, J2000) rotation with exactly the same equations as 42 (orbit and attitude dynamics of NOS3).
 *   CWN = Rz(2π·GMST(UTC Julian date)) · C_TETE_J2000   (42 Source/42ephem.c, Kit/Source/envkit.c HiFiEarthPrecNute)
 * Our orbit model (OrbitMath.h, ot_sim.py) is defined in Earth-fixed coordinates; this is used to make the inertial initial state passed to 42.
 * Without precession and nutation (about 0.36° since 2000) the 42 and our satellite positions differ by about 40 km.
 *
 * Build: compiled with the NOS3 42 Kit sources (live_ot/nos3/nos3.sh builds runtime/nos3/cwn42 on first use).
 * Use: cwn42 <UTC Julian date> [...]  → one line per date: GMST (revolutions) CWN[0][0] … CWN[2][2]
 */
#include <stdio.h>
#include <stdlib.h>

#include "envkit.h"
#include "mathkit.h"
#include "timekit.h"

static const double TWO_PI = 6.28318530717958647692;

int main(int argc, char **argv)
{
    double ZAxis[3] = {0.0, 0.0, 1.0};
    for (int arg = 1; arg < argc; arg++) {
        double JD = atof(argv[arg]);
        double C_TEME_TETE[3][3], C_TETE_J2000[3][3], C_W_TETE[3][3], CWN[3][3];  /* C_TEME_TETE is not used */
        double GMST = JD2GMST(JD);
        HiFiEarthPrecNute(JD, C_TEME_TETE, C_TETE_J2000);
        SimpRot(ZAxis, TWO_PI * GMST, C_W_TETE);
        MxM(C_W_TETE, C_TETE_J2000, CWN);
        printf("%.17g", GMST);
        for (int i = 0; i < 3; i++)
            for (int j = 0; j < 3; j++)
                printf(" %.17g", CWN[i][j]);
        printf("\n");
    }
    return 0;
}
