#!/usr/bin/env python3
"""Revision audit C: numerical convergence of the stylus tip dilation.

The dilation is the only grid-sensitive operator of the simulation (the
optical filtering of a band-limited surface is exact on the grid). The same
band-limited surfaces are Fourier-interpolated to grids refined by factors
1, 2, 4 (and 8), dilated there with the same physical tip cap, and returned
to the 512 analysis grid, so that only the numerical resolution of the tip
changes; the surface, its band limit and the analysis grid are fixed.

Reported per refinement level: piston offset of the dilated surface,
levelled RMSE, rms change with respect to the previous level, coherent power
gain and coherence at four frequencies, coherence limits and rho.

Writes reports/r1_convergence_audit.json.
"""
import argparse
import json
import os
import time

import numpy as np

import r1_common as rc

F_REF = (410e3, 610e3, 910e3, 1210e3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max-refine', type=int, default=4)
    ap.add_argument('--seeds', type=int, nargs=2, default=(100, 104))
    args = ap.parse_args()
    p = rc.baseline_params()
    an = rc.Annuli(p.grid_size, p.dx)
    seeds = list(range(args.seeds[0], args.seeds[1] + 1))
    hs = [rc.generate_self_affine_surface(p, seed=s) for s in seeds]
    Ft = [an.fft(h) for h in hs]
    Stt = sum(an.sum(np.abs(F) ** 2) for F in Ft)
    idx = [int(np.argmin(np.abs(an.f - x))) for x in F_REF]
    levels, prev, r = [], None, 1
    while r <= args.max_refine:
        t0 = time.time()
        Syy, Sty, rmse, off, cur = 0.0, 0.0, [], [], []
        for h, F in zip(hs, Ft):
            d = rc.dilate(h, p, refine=r)
            cur.append(d)
            off.append((d - h).mean())
            rmse.append(np.sqrt(np.mean(((d - d.mean()) - (h - h.mean())) ** 2)))
            G = an.fft(d)
            Syy = Syy + an.sum(np.abs(G) ** 2)
            Sty = Sty + an.sum(np.conj(F) * G)
        _, H1, coh = rc.channel_spectra(Stt, Syy, Sty)
        m = rc.summary_metrics(an.f, an.count, Stt, Syy, Sty)
        levels.append(dict(
            refinement=r, dilation_grid=p.grid_size * r, dilation_dx_nm=p.dx / r * 1e9,
            tip_cap_radius_px=int(p.tip_radius * rc.TAN_HALF_CONE / (p.dx / r)),
            piston_offset_nm=float(np.mean(off) * 1e9), levelled_rmse_nm=float(np.mean(rmse) * 1e9),
            rms_change_vs_previous_level_nm=None if prev is None else float(
                np.mean([np.sqrt(np.mean((a - b) ** 2)) for a, b in zip(cur, prev)]) * 1e9),
            coherent_power_gain={f'{int(x / 1e3)}': float(abs(H1[i]) ** 2) for x, i in zip(F_REF, idx)},
            coherence={f'{int(x / 1e3)}': float(coh[i]) for x, i in zip(F_REF, idx)},
            f_coh90_mm=m['f_coh90'] / 1e3, f_coh50_mm=m['f_coh50'] / 1e3, rho_lmmse=m['rho_lmmse'],
            seconds=round(time.time() - t0, 1)))
        print(json.dumps(levels[-1]), flush=True)
        prev, r = cur, r * 2
    out = dict(design=dict(seeds=seeds, analysis_grid=p.grid_size, dx_nm=p.dx * 1e9,
                           tip_radius_um=p.tip_radius * 1e6, channel='tip dilation only (no raster, no noise)',
                           frequencies_mm=[x / 1e3 for x in F_REF]),
               levels=levels)
    with open(os.path.join(rc.REP, 'r1_convergence_audit.json'), 'w') as fh:
        json.dump(out, fh, indent=1)


if __name__ == '__main__':
    main()
