#!/usr/bin/env python3
"""Revision audit G: surface classes and directionality.

Part 1 applies the ensemble cross-spectral analysis to the six surface classes
of the stress test (Gaussian self-affine, ground, turned, laser-textured,
periodic grating, biological-like; generators of pipeline/block11_stress_test)
for the stylus channel, the optical channel as modelled and the optical channel
with error-free unwrapping. Besides the direction-averaged metrics it reports
the coherence limits in two angular sectors (within 15 degrees of the f_x and
f_y axes), so that directional behaviour hidden by azimuthal averaging is
visible, and the height-distribution moments of each class.

Part 2 examines instrument anisotropy on the isotropic baseline surface: the
stylus with scan-line spacings of 0.2, 1 and 2 um (sampling 0.2 um along the
scan), and the optical channel with row-wise and with error-free unwrapping.
The anisotropy degree alpha is the normalised eigenvalue difference of the
second-moment tensor of the coherent power gain |H_1(fx, fy)|^2.

Writes reports/r1_surface_class_audit.json.
"""
import json
import os

import numpy as np
from scipy.ndimage import uniform_filter

import r1_common as rc
from block11_stress_test import (generate_biological_surface, generate_gaussian_self_affine,  # noqa: E402
                                 generate_ground_surface, generate_laser_textured_surface,
                                 generate_periodic_grating, generate_turned_surface)

SEEDS = list(range(100, 110))
CLASSES = {
    'gaussian_self_affine': generate_gaussian_self_affine, 'ground': generate_ground_surface,
    'turned': generate_turned_surface, 'laser_textured': generate_laser_textured_surface,
    'periodic_grating': generate_periodic_grating, 'biological_like': generate_biological_surface,
}


def stylus(h, p, sd, line_spacing=None):
    hd = rc.dilate(h, p, 2)
    hs = rc.raster_exact(hd, p) if line_spacing is None else rc.raster_lines(hd, p, line_spacing)
    return hs + np.random.RandomState(3000 + sd).randn(*h.shape) * p.rms_roughness * 1e-3


def optical(h, p, sd, unwrap='1d'):
    return rc.optical_channel(h, p, unwrap=unwrap, spike_seed=1000 + sd, noise_seed=2000 + sd)


def alpha_from_gain(S_tt, S_ty, an):
    """Anisotropy degree of the second-moment tensor of the coherent power gain."""
    sm = lambda a: uniform_filter(a, size=5, mode='wrap')  # noqa: E731
    tt = sm(S_tt)
    ty = sm(S_ty.real) + 1j * sm(S_ty.imag)
    fr = np.sqrt(an.fx ** 2 + an.fy ** 2)
    m = (fr <= an.edges[-1]) & (tt > 1e-9 * tt.max())
    W = np.zeros_like(tt)
    W[m] = np.abs(ty[m]) ** 2 / tt[m] ** 2
    A = np.array([[np.sum(an.fx * an.fx * W), np.sum(an.fx * an.fy * W)],
                  [np.sum(an.fx * an.fy * W), np.sum(an.fy * an.fy * W)]]) / np.sum(W)
    lam = np.linalg.eigvalsh(A)
    return float((lam[1] - lam[0]) / (lam[1] + lam[0]))


def evaluate(surfaces, seeds, p, channels):
    ans = {'all': rc.Annuli(p.grid_size, p.dx), 'x': rc.Annuli(p.grid_size, p.dx, sector='x'),
           'y': rc.Annuli(p.grid_size, p.dx, sector='y')}
    nb = len(ans['all'].f)
    Stt = {s: np.zeros(nb) for s in ans}
    Stt2 = 0.0
    acc = {k: dict(Syy={s: np.zeros(nb) for s in ans}, Sty={s: np.zeros(nb, complex) for s in ans},
                   Sty2=0.0, rmse=[]) for k in channels}
    for h, sd in zip(surfaces, seeds):
        Ft = ans['all'].fft(h)
        Stt2 = Stt2 + np.abs(Ft) ** 2
        for s, an in ans.items():
            Stt[s] += an.sum(np.abs(Ft) ** 2)
        for k, fn in channels.items():
            y = fn(h, p, sd)
            F = ans['all'].fft(y)
            a = acc[k]
            a['Sty2'] = a['Sty2'] + np.conj(Ft) * F
            for s, an in ans.items():
                a['Syy'][s] += an.sum(np.abs(F) ** 2)
                a['Sty'][s] += an.sum(np.conj(Ft) * F)
            a['rmse'].append(np.sqrt(np.mean(((y - y.mean()) - (h - h.mean())) ** 2)))
    sig = float(np.mean([np.std(h) for h in surfaces]))
    out = {}
    for k, a in acc.items():
        res = dict(rmse_nm=float(np.mean(a['rmse']) * 1e9), rmse_over_sigma=float(np.mean(a['rmse']) / sig),
                   alpha=alpha_from_gain(Stt2, a['Sty2'], ans['all']))
        for s, an in ans.items():
            ok = Stt[s] > 1e-6 * Stt[s].max()   # annuli that carry surface power (line spectra)
            coh = np.where(ok, np.abs(a['Sty'][s]) ** 2 / np.maximum(Stt[s] * a['Syy'][s], 1e-300), np.nan)
            coh = np.clip(coh, 0, 1)
            res[f'rho_{s}'] = float(np.nansum(Stt[s] * coh) / np.sum(Stt[s][ok]))
            c = np.where(np.isnan(coh), 1.0, coh)
            res[f'f_coh90_{s}'] = rc.first_below(an.f, c, 0.9) / 1e3
            res[f'f_coh50_{s}'] = rc.first_below(an.f, c, 0.5) / 1e3
        out[k] = res
    return out, sig


def moments(surfaces, p):
    v = np.concatenate([(h - h.mean()).ravel() for h in surfaces])
    s = v.std()
    sl, lap = [], []
    m = p.grid_size // 10    # statistics on the central region: some classes are not periodic at the field edges
    for h in surfaces:
        s_, l_ = rc.spectral_derivatives(h, p.dx)
        sl.append(s_[m:-m, m:-m])
        lap.append(l_[m:-m, m:-m])
    sl, lap = np.array(sl), np.array(lap)
    return dict(sigma_nm=float(s * 1e9), skewness=float(np.mean(v ** 3) / s ** 3),
                excess_kurtosis=float(np.mean(v ** 4) / s ** 4 - 3), rms_slope=float(np.sqrt(np.mean(sl ** 2))),
                fraction_slopes_above_cap_limit=float(np.mean(sl > rc.TAN_HALF_CONE)),
                tip_radius_times_rms_curvature=float(p.tip_radius * 0.5 * np.sqrt(np.mean(lap ** 2))))


def main():
    p = rc.baseline_params()
    chans = {'stylus': stylus, 'optical': optical,
             'optical_ideal_unwrap': lambda h, q, sd: optical(h, q, sd, 'ideal')}
    out = dict(design=dict(seeds=[SEEDS[0], SEEDS[-1]], n=len(SEEDS), sector_half_angle_deg=15.0), classes={})
    for name, gen in CLASSES.items():
        surfs = [gen(p, seed=sd) for sd in SEEDS]
        res, _ = evaluate(surfs, SEEDS, p, chans)
        out['classes'][name] = dict(surface=moments(surfs, p), channels=res)
        m = out['classes'][name]['surface']
        print(f"{name:22s} sigma {m['sigma_nm']:6.1f} nm skew {m['skewness']:+.2f} kurt {m['excess_kurtosis']:+.2f} "
              f"slope {m['rms_slope']:.3f} above-cap {m['fraction_slopes_above_cap_limit']:.3f} r*kappa {m['tip_radius_times_rms_curvature']:.2f}")
        for k, v in res.items():
            print(f"    {k:22s} RMSE/sigma {v['rmse_over_sigma']:.3f} rho {v['rho_all']:.4f} f50 all/x/y "
                  f"{v['f_coh50_all']:6.0f}/{v['f_coh50_x']:6.0f}/{v['f_coh50_y']:6.0f} alpha {v['alpha']:.4f}", flush=True)
    seeds = list(range(100, 120))
    surfs = [rc.generate_self_affine_surface(p, seed=sd) for sd in seeds]
    inst = {'stylus_lines_0.2um': stylus,
            'stylus_lines_1um': lambda h, q, sd: stylus(h, q, sd, 1e-6),
            'stylus_lines_2um': lambda h, q, sd: stylus(h, q, sd, 2e-6),
            'optical_row_unwrap': optical,
            'optical_ideal_unwrap': lambda h, q, sd: optical(h, q, sd, 'ideal')}
    res, _ = evaluate(surfs, seeds, p, inst)
    out['instrument_anisotropy'] = dict(seeds=[seeds[0], seeds[-1]], channels=res)
    print('instrument anisotropy on the isotropic baseline surface:')
    for k, v in res.items():
        print(f"    {k:22s} rho {v['rho_all']:.4f} f50 all/x/y {v['f_coh50_all']:6.0f}/{v['f_coh50_x']:6.0f}/{v['f_coh50_y']:6.0f} "
              f"f90 x/y {v['f_coh90_x']:6.0f}/{v['f_coh90_y']:6.0f} alpha {v['alpha']:.4f}", flush=True)
    directional_ground(out, chans)
    rc.dump_json(out, os.path.join(rc.REP, 'r1_surface_class_audit.json'))


def directional_ground(out, chans):
    """Ground-type anisotropic surface at half the baseline amplitude, where the
    slope condition of the tip model holds, for the direction-resolved comparison."""
    from dataclasses import replace
    q = replace(rc.baseline_params(), rms_roughness=25e-9)
    surfs = [generate_ground_surface(q, seed=sd) for sd in SEEDS]
    res, _ = evaluate(surfs, SEEDS, q, chans)
    out['directional_ground'] = dict(sigma_nm=25.0, seeds=[SEEDS[0], SEEDS[-1]], surface=moments(surfs, q), channels=res)
    m = out['directional_ground']['surface']
    print(f"ground, sigma 25 nm: slope {m['rms_slope']:.3f} above-cap {m['fraction_slopes_above_cap_limit']:.4f} r*kappa {m['tip_radius_times_rms_curvature']:.2f}")
    for k, v in res.items():
        print(f"    {k:22s} rho {v['rho_all']:.4f} f50 all/x/y {v['f_coh50_all']:6.0f}/{v['f_coh50_x']:6.0f}/{v['f_coh50_y']:6.0f}", flush=True)


if __name__ == '__main__':
    main()
