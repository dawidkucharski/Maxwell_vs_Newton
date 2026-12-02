#!/usr/bin/env python3
"""Revision audit H: elastic tip-surface contact for stiff and soft materials.

Hertzian contact of a diamond tip (radius r_tip) under the static measuring
force: contact radius a = (3 F R / (4 E*))^(1/3), elastic indentation
delta = a^2 / R and mean pressure F / (pi a^2), with
1/E* = (1 - nu_tip^2)/E_tip + (1 - nu_s^2)/E_s. The simulations treat the
surface as rigid; this estimate shows for which surface moduli that holds.
Material moduli are representative order-of-magnitude values.

Writes reports/r1_soft_surface_estimate.json.
"""
import os

import numpy as np

import r1_common as rc

E_TIP, NU_TIP = 1141e9, 0.07          # diamond
MATERIALS = [('steel', 200e9, 0.30), ('aluminium alloy', 70e9, 0.33), ('glassy polymer', 3e9, 0.35),
             ('soft polymer', 0.3e9, 0.40), ('elastomer', 2e6, 0.50)]
FORCES = [1e-3, 0.1e-3, 0.01e-3]      # N; 1 mN is the load of the contact analysis in the supplement
R_TIP = 2e-6
SIGMA = 50e-9


def hertz(F, E_s, nu_s, R=R_TIP):
    Es = 1.0 / ((1 - NU_TIP ** 2) / E_TIP + (1 - nu_s ** 2) / E_s)
    a = (3 * F * R / (4 * Es)) ** (1 / 3)
    return Es, a, a ** 2 / R, F / (np.pi * a ** 2)


def main():
    rows = []
    for name, E, nu in MATERIALS:
        for F in FORCES:
            Es, a, d, pm = hertz(F, E, nu)
            rows.append(dict(material=name, E_GPa=E / 1e9, nu=nu, force_mN=F * 1e3, E_star_GPa=Es / 1e9,
                             contact_radius_nm=a * 1e9, indentation_nm=d * 1e9, mean_pressure_GPa=pm / 1e9,
                             indentation_over_sigma=d / SIGMA, small_contact=bool(a < 0.3 * R_TIP)))
            print(f"{name:16s} F={F * 1e3:5.2f} mN  a={a * 1e9:8.1f} nm  delta={d * 1e9:9.1f} nm ({d / SIGMA:8.2f} sigma)  "
                  f"p_mean={pm / 1e9:7.3f} GPa  Hertz small-contact: {a < 0.3 * R_TIP}")
    # force at which the elastic indentation equals one tenth of sigma, per material
    lim = {}
    for name, E, nu in MATERIALS:
        Es = 1.0 / ((1 - NU_TIP ** 2) / E_TIP + (1 - nu ** 2) / E)
        a = np.sqrt(0.1 * SIGMA * R_TIP)
        lim[name] = float(4 * Es * a ** 3 / (3 * R_TIP) * 1e6)   # micronewton
    out = dict(tip=dict(radius_um=R_TIP * 1e6, E_GPa=E_TIP / 1e9, nu=NU_TIP), sigma_nm=SIGMA * 1e9,
               cases=rows, force_uN_for_indentation_of_0p1_sigma=lim)
    rc.dump_json(out, os.path.join(rc.REP, 'r1_soft_surface_estimate.json'))
    print('force [uN] for delta = 0.1 sigma:', {k: round(v, 4) for k, v in lim.items()})


if __name__ == '__main__':
    main()
