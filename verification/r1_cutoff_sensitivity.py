#!/usr/bin/env python3
"""Revision audit F: sensitivity of the derived metrics to the optical cut-off.

The public-data benchmark (r1_optical_passband_validation.py) constrains the
cut-off of the optical transfer function to within a few per cent of the
nominal 2 NA / lambda. This script propagates a cut-off scale c of 0.85, 0.97,
1.00, 1.03 and 1.15 through the simulation and reports, for the optical channel
as modelled (row-wise unwrapping, 1 % unwrapping errors) and with error-free
unwrapping: levelled RMSE, coherence limit, variance-weighted coherence rho,
the equivalence band limit and crossover with the stylus channel, and the
band-averaged spectral information loss log10(PSD_true / PSD_measured) in the
low, mid and high bands of the main text (0-0.1, 0.1-0.5, 0.5-1 of the grid
Nyquist frequency; annuli with coherence >= 0.5 only).

Ensemble, noise seeds and bootstrap replicates are those of
r1_cross_spectral_audit.py, so c = 1 reproduces the principal result.
Writes reports/r1_cutoff_sensitivity.json.
"""
import os

import numpy as np

import r1_common as rc

SEEDS = list(range(100, 130))
N_BOOT = 2000
REFINE = 4
SCALES = [0.85, 0.97, 1.0, 1.03, 1.15]
BANDS = {'low': (0.0, 0.1), 'mid': (0.1, 0.5), 'high': (0.5, 1.0)}


def band_loss(f, cnt, Stt, Syy, coh):
    fmax = f[-1] + 0.5 * (f[1] - f[0])
    out = {}
    for name, (a, b) in BANDS.items():
        m = (f >= a * fmax) & (f < b * fmax) & (coh >= 0.5)
        out[name] = float(np.sum(cnt[m] * np.log10(Stt[m] / Syy[m])) / np.sum(cnt[m])) if m.any() else float('nan')
    return out


def main():
    p = rc.baseline_params()
    an = rc.Annuli(p.grid_size, p.dx)
    V = {f'c{c:g}_{u}': dict(c=c, unwrap=u) for c in SCALES for u in ('1d', 'ideal')}
    n, nb = len(SEEDS), len(an.f)
    Stt, Sss, Sts = np.zeros((n, nb)), np.zeros((n, nb)), np.zeros((n, nb), complex)
    acc = {k: dict(Syy=np.zeros((n, nb)), Sty=np.zeros((n, nb), complex), rmse=[]) for k in V}
    for i, sd in enumerate(SEEDS):
        h = rc.generate_self_affine_surface(p, seed=sd)
        Ft = an.fft(h)
        Stt[i] = an.sum(np.abs(Ft) ** 2)
        s = rc.raster_exact(rc.dilate(h, p, REFINE), p) + np.random.RandomState(3000 + sd).randn(*h.shape) * p.rms_roughness * 1e-3
        Fs = an.fft(s)
        Sss[i], Sts[i] = an.sum(np.abs(Fs) ** 2), an.sum(np.conj(Ft) * Fs)
        for k, v in V.items():
            y = rc.optical_channel(h, p, unwrap=v['unwrap'], cutoff_scale=v['c'], spike_seed=1000 + sd, noise_seed=2000 + sd)
            F = an.fft(y)
            a = acc[k]
            a['Syy'][i], a['Sty'][i] = an.sum(np.abs(F) ** 2), an.sum(np.conj(Ft) * F)
            a['rmse'].append(np.sqrt(np.mean(((y - y.mean()) - (h - h.mean())) ** 2)))
        print(f'  seed {sd} done', flush=True)
    boot = np.random.RandomState(20261201).randint(0, n, size=(N_BOOT, n))
    f, cnt = an.f, an.count
    out = dict(design=dict(seeds=[SEEDS[0], SEEDS[-1]], n=n, bootstrap=N_BOOT, cutoff_scales=SCALES,
                           stylus=f'dilation refined x{REFINE}, exact sampling positions',
                           information_loss='count-weighted mean of log10(S_tt / S_yy) over annuli with coherence >= 0.5'),
               variants={})
    for k, a in acc.items():
        St, Sy, Sx = Stt.sum(0), a['Syy'].sum(0), a['Sty'].sum(0)
        m = rc.summary_metrics(f, cnt, St, Sy, Sx)
        coh = rc.channel_spectra(St, Sy, Sx)[2]
        rdb = 10 * np.log10(Sss.sum(0) / Sy)
        bo, b3, bc = [], [], []
        for b in boot:
            bo.append(rc.summary_metrics(f, cnt, Stt[b].sum(0), a['Syy'][b].sum(0), a['Sty'][b].sum(0))['f_coh50'])
            rb = 10 * np.log10(Sss[b].sum(0) / a['Syy'][b].sum(0))
            b3.append(rc.first_outside(f, rb, 3.0))
            bc.append(rc.crossover(f, rb))
        r = np.array(a['rmse']) * 1e9
        out['variants'][k] = dict(
            cutoff_scale=V[k]['c'], unwrap=V[k]['unwrap'], cutoff_mm=2 * p.optical_cutoff * V[k]['c'] / 1e3,
            rmse_nm_mean=float(r.mean()), rmse_nm_sd=float(r.std(ddof=1)),
            f_coh50=m['f_coh50'] / 1e3, f_coh50_ci95=[c / 1e3 for c in rc.percentile_ci(bo)],
            rho_lmmse=m['rho_lmmse'],
            f_psd_3dB=rc.first_outside(f, rdb, 3.0) / 1e3, f_psd_3dB_ci95=[c / 1e3 for c in rc.percentile_ci(b3)],
            f_cross=rc.crossover(f, rdb) / 1e3, f_cross_ci95=[c / 1e3 for c in rc.percentile_ci(bc)],
            information_loss_decades=band_loss(f, cnt, St, Sy, coh))
        v = out['variants'][k]
        print(f"{k:14s} RMSE {v['rmse_nm_mean']:6.2f}+-{v['rmse_nm_sd']:4.2f} | f_coh50 {v['f_coh50']:6.0f} | rho {v['rho_lmmse']:.4f} | "
              f"f_3dB {v['f_psd_3dB']:6.0f} | f_cross {v['f_cross']:6.0f} | loss {v['information_loss_decades']}", flush=True)
    rc.dump_json(out, os.path.join(rc.REP, 'r1_cutoff_sensitivity.json'))


if __name__ == '__main__':
    main()
