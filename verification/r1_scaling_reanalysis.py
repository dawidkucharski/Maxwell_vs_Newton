#!/usr/bin/env python3
"""Revision audit E: what the cross-modality RMSE ratio depends on.

Part 1 decomposes the scaling relation of the original submission
(pipeline/outputs/sweep/sweep_results.json, 180 combinations, N = 256):
nested log-linear regressions of RMSE_stylus / RMSE_optical on the cutoff
ratio, and on tip radius, numerical aperture, roughness amplitude and Hurst
exponent separately; it also counts the sweep points whose stylus RMSE equals
the additive noise floor (tip cap not resolved by the 391 nm grid) and compares
the optical RMSE with the unwrapping-error level sqrt(p_u) * lambda / 2.

Part 2 repeats the 180 combinations on the baseline grid (N = 512) with a
resolved tip dilation (grid refined until the cap radius spans >= 4 grid
spacings and the rms lateral contact shift r_tip * rms slope spans >= 1.8
spacings; combinations that stay below 0.9 spacings at the maximum refinement
of 8 are omitted as unresolved), sampling at exact positions, independent noise
streams and levelled (mean-removed) RMSE, for three surface realisations per
combination, and fits the same regressions to the stylus error, the optical
error (with the modelled unwrapping errors and with error-free unwrapping) and
their ratio. Because dilation by a paraboloid is scale-covariant, the stylus
error is also regressed in the form RMSE / sigma = g(r_tip * sigma).

Writes reports/r1_scaling_reanalysis.json.
"""
import itertools
import json
import os
from dataclasses import replace

import numpy as np

import r1_common as rc

TIPS = [0.5e-6, 1e-6, 2e-6, 5e-6, 10e-6]
NAS = [0.2, 0.3, 0.4, 0.55]
HURST = [0.3, 0.5, 0.7]
SIGMAS = [10e-9, 25e-9, 50e-9]
SEEDS = [42, 43, 44]


def ols(y, cols, names):
    X = np.column_stack([np.ones(len(y))] + cols)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b
    dof = len(y) - X.shape[1]
    cov = res @ res / dof * np.linalg.inv(X.T @ X)
    return dict(r2=float(1 - res.var() / y.var()),
                coef={n: float(v) for n, v in zip(['const'] + names, b)},
                se={n: float(v) for n, v in zip(['const'] + names, np.sqrt(np.diag(cov)))},
                residual_sd_log10=float(res.std(ddof=X.shape[1])))


def nested(y, r, na, s, H, cutoff_ratio=None):
    out = {}
    if cutoff_ratio is not None:
        out['cutoff_ratio_only'] = ols(y, [np.log10(cutoff_ratio)], ['log_cutoff_ratio'])
    out['tip_and_NA'] = ols(y, [np.log10(r), np.log10(na)], ['log_r_tip', 'log_NA'])
    out['tip_NA_sigma'] = ols(y, [np.log10(r), np.log10(na), np.log10(s)],
                              ['log_r_tip', 'log_NA', 'log_sigma'])
    out['tip_NA_sigma_H'] = ols(y, [np.log10(r), np.log10(na), np.log10(s), H],
                                ['log_r_tip', 'log_NA', 'log_sigma', 'H'])
    return out


def part1():
    rows = json.load(open(os.path.join(rc.ROOT, 'pipeline', 'outputs', 'sweep', 'sweep_results.json')))
    g = lambda k: np.array([q[k] for q in rows], float)  # noqa: E731
    r, na, H, s = g('tip_radius'), g('na'), g('hurst_exponent'), g('rms_roughness')
    es, eo = g('rmse_stylus'), g('rmse_optical')
    floor = 1e-3 * s
    at_floor = np.abs(es / floor - 1) < 0.05
    p = rc.baseline_params()
    spike = np.sqrt(p.unwrapping_error_prob) * p.wavelength / 2
    return dict(
        n_points=len(rows), grid=256, dx_nm=100e-6 / 256 * 1e9,
        regressions_log10_ratio=nested(np.log10(es / eo), r, na, s, H, g('cutoff_ratio')),
        stylus_points_at_additive_noise_floor=int(at_floor.sum()),
        stylus_points_at_floor_by_tip_um={f'{t * 1e6:g}': int(at_floor[r == t].sum()) for t in TIPS},
        points_per_tip=int((r == TIPS[0]).sum()),
        optical_rmse_nm_min=float(eo.min() * 1e9), optical_rmse_nm_max=float(eo.max() * 1e9),
        optical_rmse_nm_median=float(np.median(eo) * 1e9),
        unwrapping_error_level_nm=float(spike * 1e9),
        optical_rmse_regression_log10=ols(np.log10(eo), [np.log10(na), np.log10(s), H],
                                          ['log_NA', 'log_sigma', 'H']))


def refine_for(tip, p, rms_slope):
    """Refinement at which the tip cap spans >= 4 grid spacings and the rms lateral
    contact shift r_tip * rms slope spans >= 1.8 grid spacings (at most 8)."""
    cap = tip * rc.TAN_HALF_CONE
    r = 1
    while r < 8 and (cap / (p.dx / r) < 4.0 or tip * rms_slope / (p.dx / r) < 1.8):
        r *= 2
    return r


def part2():
    rec = []
    n_unresolved = 0
    for H, s, sd in itertools.product(HURST, SIGMAS, SEEDS):
        p0 = rc.baseline_params(hurst_exponent=H, rms_roughness=s)
        h = rc.generate_self_affine_surface(p0, seed=sd)
        slope, _ = rc.spectral_derivatives(h, p0.dx)
        lev = lambda y: float(np.sqrt(np.mean(((y - y.mean()) - (h - h.mean())) ** 2)))  # noqa: E731
        opt, opt_ideal = {}, {}
        for na in NAS:
            q = replace(p0, na=na)
            kw = dict(spike_seed=1000 + sd, noise_seed=2000 + sd)
            opt[na] = lev(rc.optical_channel(h, q, **kw))
            opt_ideal[na] = lev(rc.optical_channel(h, q, unwrap='ideal', **kw))
        rms_slope = float(np.sqrt(np.mean(slope ** 2)))
        for tip in TIPS:
            q = replace(p0, tip_radius=tip)
            ref = refine_for(tip, q, rms_slope)
            shift_px = tip * rms_slope / (q.dx / ref)
            if shift_px < 0.9:      # contact shift below the grid spacing: dilation not resolved
                n_unresolved += len(NAS)
                continue
            hd = rc.dilate_resolved(h, q, ref)
            y = rc.raster_exact(hd, q) + np.random.RandomState(3000 + sd).randn(*h.shape) * s * 1e-3
            es = lev(y)
            for na in NAS:
                rec.append(dict(tip_radius=tip, na=na, hurst_exponent=H, rms_roughness=s, seed=sd,
                                rmse_stylus_levelled=es, piston_offset=float((hd - h).mean()),
                                rmse_optical_levelled=opt[na], rmse_optical_ideal_unwrap=opt_ideal[na],
                                rms_slope=rms_slope,
                                frac_slope_above_cap_limit=float(np.mean(slope > rc.TAN_HALF_CONE)),
                                dilation_refinement=ref, contact_shift_grid_spacings=float(shift_px)))
        print(f'  H={H} sigma={s * 1e9:.0f} nm seed={sd} done', flush=True)
    g = lambda k: np.array([q[k] for q in rec], float)  # noqa: E731
    r, na, H, s = g('tip_radius'), g('na'), g('hurst_exponent'), g('rms_roughness')
    es, eo, ei = g('rmse_stylus_levelled'), g('rmse_optical_levelled'), g('rmse_optical_ideal_unwrap')
    one = na == NAS[-1]   # stylus error does not depend on NA: use each (tip, H, sigma, seed) once
    table = {}
    for t in TIPS:
        table[f'{t * 1e6:g}'] = {f'{sg * 1e9:g}': float(np.mean(es[one & (r == t) & (s == sg)]) * 1e9)
                                 for sg in SIGMAS}
    return dict(
        n_points=len(rec), n_combinations_omitted_unresolved=n_unresolved, grid=512, seeds=SEEDS,
        stylus_levelled_rmse_nm_by_tip_um_and_sigma_nm=table,
        stylus_regression_log10=ols(np.log10(es[one]), [np.log10(r[one]), np.log10(s[one]), H[one]],
                                    ['log_r_tip', 'log_sigma', 'H']),
        stylus_covariant_regression_log10=ols(np.log10(es[one] / s[one]), [np.log10(r[one] * s[one]), H[one]],
                                              ['log_r_tip_sigma', 'H']),
        optical_rmse_nm_range=[float(eo.min() * 1e9), float(eo.max() * 1e9)],
        optical_regression_log10=ols(np.log10(eo), [np.log10(na), np.log10(s), H], ['log_NA', 'log_sigma', 'H']),
        optical_ideal_unwrap_rmse_nm_range=[float(ei.min() * 1e9), float(ei.max() * 1e9)],
        optical_ideal_unwrap_regression_log10=ols(np.log10(ei), [np.log10(na), np.log10(s), H],
                                                  ['log_NA', 'log_sigma', 'H']),
        ratio_regressions_log10=nested(np.log10(es / eo), r, na, s, H, na / p_lambda() * np.pi * r),
        ratio_ideal_unwrap_regressions_log10=nested(np.log10(es / ei), r, na, s, H, na / p_lambda() * np.pi * r),
        fraction_points_stylus_better=float(np.mean(es < eo)),
        fraction_points_stylus_better_ideal_unwrap=float(np.mean(es < ei)),
        max_fraction_of_slopes_above_cap_limit=float(g('frac_slope_above_cap_limit').max()),
        rms_slope_range=[float(g('rms_slope').min()), float(g('rms_slope').max())],
        records=rec)


def p_lambda():
    return rc.baseline_params().wavelength


def main():
    out = dict(submitted_sweep=part1())
    print(json.dumps({k: v for k, v in out['submitted_sweep'].items() if k != 'regressions_log10_ratio'}, indent=1))
    for k, v in out['submitted_sweep']['regressions_log10_ratio'].items():
        print(f"  submitted  {k:18s} R2={v['r2']:.3f}  " + '  '.join(f'{n}={c:+.2f}' for n, c in v['coef'].items() if n != 'const'))
    out['resolved_sweep'] = part2()
    rs = out['resolved_sweep']
    with open(os.path.join(rc.REP, 'r1_scaling_reanalysis.json'), 'w') as fh:
        json.dump(out, fh, indent=1)
    print('stylus levelled RMSE [nm] by tip (rows) and sigma (cols):', json.dumps(rs['stylus_levelled_rmse_nm_by_tip_um_and_sigma_nm']))
    for key in ('stylus_regression_log10', 'optical_regression_log10', 'optical_ideal_unwrap_regression_log10'):
        v = rs[key]
        print(f"  {key:40s} R2={v['r2']:.3f}  " + '  '.join(f"{n}={c:+.2f}+-{v['se'][n]:.2f}" for n, c in v['coef'].items() if n != 'const'))
    for grp in ('ratio_regressions_log10', 'ratio_ideal_unwrap_regressions_log10'):
        for k, v in rs[grp].items():
            print(f"  {grp[:22]:22s} {k:18s} R2={v['r2']:.3f}  " + '  '.join(f'{n}={c:+.2f}' for n, c in v['coef'].items() if n != 'const'))
    print('optical RMSE range [nm]:', np.round(rs['optical_rmse_nm_range'], 1), ' ideal unwrap:', np.round(rs['optical_ideal_unwrap_rmse_nm_range'], 2))
    print('stylus better than optical in', rs['fraction_points_stylus_better'], '; with ideal unwrapping', rs['fraction_points_stylus_better_ideal_unwrap'])
    print('rms slope range', np.round(rs['rms_slope_range'], 4), ' max fraction of slopes above cap limit', rs['max_fraction_of_slopes_above_cap_limit'])


if __name__ == '__main__':
    main()
