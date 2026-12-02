#!/usr/bin/env python3
"""Revision audit B: where the linear (transfer-function) description of the
stylus tip dilation holds.

Morphological dilation is nonlinear. Its linear part is the coherent transfer
H_1 = S_ty / S_tt; the magnitude-squared coherence g2(f) is the fraction of
measured power that a linear filter of the true surface accounts for, and
1 - g2 is the nonlinear-distortion fraction. The audit sweeps roughness
amplitude, Hurst exponent and tip radius (tip dilation only, three
realisations per case) and reports, per case: rms slope,
fraction of surface slopes above the tip-cap limit tan(22.5 deg) (beyond which
the modelled paraboloid cap, which has no flank, cannot make contact), the
dimensionless curvature r_tip * kappa_rms, the piston offset, the levelled
RMSE, the variance-weighted coherence rho and the frequencies at which the
coherence falls to 0.9 and 0.5.

Grid resolution. The dilation is evaluated on a grid refined until (a) the tip
cap spans at least four grid spacings and (b) the rms lateral shift of the
contact point, r_tip * rms slope, is at least 1.8 grid spacings (refinement
limited to 8). A discrete dilation cannot register contact shifts below one
grid spacing, so low-roughness cases that stay below 0.9 spacings (the
resolution at which the convergence audit shows agreement within a few per
cent) are flagged as unresolved and excluded from the fit.

Writes reports/r1_stylus_linearity.json.
"""
import itertools
import os
from dataclasses import replace

import numpy as np

import r1_common as rc

TIPS = [0.5e-6, 2e-6, 5e-6, 10e-6]
SIGMAS = [10e-9, 25e-9, 50e-9, 100e-9, 200e-9]
HURST = [0.3, 0.7]
SEEDS = [100, 101, 102]
MAX_REFINE = 8


def refine_for(tip, p, rms_slope):
    r = 1
    while r < MAX_REFINE and (tip * rc.TAN_HALF_CONE / (p.dx / r) < 4.0 or tip * rms_slope / (p.dx / r) < 1.8):
        r *= 2
    return r


def main():
    rows = []
    for H, s in itertools.product(HURST, SIGMAS):
        p0 = rc.baseline_params(hurst_exponent=H, rms_roughness=s)
        an = rc.Annuli(p0.grid_size, p0.dx)
        hs = [rc.generate_self_affine_surface(p0, seed=sd) for sd in SEEDS]
        Ft = [an.fft(h) for h in hs]
        Stt = sum(an.sum(np.abs(F) ** 2) for F in Ft)
        slope2, lap2, above = [], [], []
        for h in hs:
            sl, lap = rc.spectral_derivatives(h, p0.dx)
            slope2.append(np.mean(sl ** 2))
            above.append(np.mean(sl > rc.TAN_HALF_CONE))
            lap2.append(np.mean(lap ** 2))
        rms_slope, kappa_rms = float(np.sqrt(np.mean(slope2))), float(0.5 * np.sqrt(np.mean(lap2)))
        for tip in TIPS:
            p = replace(p0, tip_radius=tip)
            ref = refine_for(tip, p, rms_slope)
            shift_px = tip * rms_slope / (p.dx / ref)
            if shift_px < 0.9:
                print(f"H={H} sigma={s * 1e9:5.0f} nm r={tip * 1e6:4.1f} um | contact shift {shift_px:.2f} grid spacings "
                      f"at refinement {ref}: not resolved, omitted", flush=True)
                rows.append(dict(tip_radius_um=tip * 1e6, sigma_nm=s * 1e9, hurst=H, rms_slope=rms_slope,
                                 tip_radius_times_rms_curvature=tip * kappa_rms, dilation_refinement=ref,
                                 contact_shift_grid_spacings=float(shift_px), resolved=False))
                continue
            Syy, Sty, rm, off = 0.0, 0.0, [], []
            for h, F in zip(hs, Ft):
                d = rc.dilate_resolved(h, p, ref)
                off.append((d - h).mean())
                rm.append(np.sqrt(np.mean(((d - d.mean()) - (h - h.mean())) ** 2)))
                G = an.fft(d)
                Syy = Syy + an.sum(np.abs(G) ** 2)
                Sty = Sty + an.sum(np.conj(F) * G)
            m = rc.summary_metrics(an.f, an.count, Stt, Syy, Sty)
            rows.append(dict(
                tip_radius_um=tip * 1e6, sigma_nm=s * 1e9, hurst=H, rms_slope=rms_slope,
                rms_slope_deg=float(np.degrees(np.arctan(rms_slope))),
                fraction_slopes_above_cap_limit=float(np.mean(above)),
                tip_radius_times_rms_curvature=tip * kappa_rms,
                piston_offset_nm=float(np.mean(off) * 1e9),
                second_order_piston_nm=float(tip / 2 * np.mean(slope2) * 1e9),
                levelled_rmse_nm=float(np.mean(rm) * 1e9),
                levelled_rmse_over_sigma=float(np.mean(rm) / s),
                rho_lmmse=m['rho_lmmse'], nonlinear_variance_fraction=1 - m['rho_lmmse'],
                f_coh90_mm=m['f_coh90'] / 1e3, f_coh50_mm=m['f_coh50'] / 1e3,
                lambda_coh90_over_tip_radius=(1.0 / m['f_coh90']) / tip if np.isfinite(m['f_coh90']) else None,
                dilation_refinement=ref, contact_shift_grid_spacings=float(shift_px), resolved=True))
            q = rows[-1]
            print(f"H={H} sigma={s * 1e9:5.0f} nm r={tip * 1e6:4.1f} um ref {ref} shift {shift_px:5.2f} | slope {rms_slope:.3f} "
                  f"above-cap {q['fraction_slopes_above_cap_limit']:.4f} r*kappa {q['tip_radius_times_rms_curvature']:.2f} | "
                  f"piston {q['piston_offset_nm']:7.2f} RMSE/sigma {q['levelled_rmse_over_sigma']:.3f} 1-rho {q['nonlinear_variance_fraction']:.4f} "
                  f"f90 {q['f_coh90_mm']:6.0f} f50 {q['f_coh50_mm']:6.0f}", flush=True)

    def fit(sel):
        x = np.log10([q['tip_radius_times_rms_curvature'] for q in sel])
        y = np.log10([q['nonlinear_variance_fraction'] for q in sel])
        b = np.polyfit(x, y, 1)
        return dict(slope=float(b[0]), intercept=float(b[1]), r2=float(1 - np.var(y - np.polyval(b, x)) / np.var(y)),
                    n=len(sel), r_kappa_range=[float(10 ** x.min()), float(10 ** x.max())])

    valid = [q for q in rows if q['resolved'] and q['fraction_slopes_above_cap_limit'] <= 0.01]
    fits = dict(all=fit(valid), **{f'H{H:g}': fit([q for q in valid if q['hurst'] == H]) for H in HURST})
    out = dict(design=dict(grid=512, seeds=SEEDS, tips_um=[t * 1e6 for t in TIPS], sigmas_nm=[s * 1e9 for s in SIGMAS],
                           hurst=HURST, cap_slope_limit=float(rc.TAN_HALF_CONE), channel='tip dilation only',
                           max_refinement=MAX_REFINE, fit_selection='resolved cases with <= 1 % of slopes above the cap limit'),
               collapse_nonlinear_fraction_vs_r_kappa=fits['all'], collapse_by_hurst={k: v for k, v in fits.items() if k != 'all'},
               n_resolved=sum(q['resolved'] for q in rows), n_valid=len(valid), cases=rows)
    rc.dump_json(out, os.path.join(rc.REP, 'r1_stylus_linearity.json'))
    b = fits['all']
    print('log10(1-rho) = %.2f + %.2f log10(r_tip*kappa_rms), R2 = %.3f (n = %d)' % (b['intercept'], b['slope'], b['r2'], b['n']))
    print(fits)


if __name__ == '__main__':
    main()
