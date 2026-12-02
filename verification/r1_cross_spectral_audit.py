#!/usr/bin/env python3
"""Revision audit A: ensemble cross-spectral analysis of both channels.

For an ensemble of independent surface realisations (default seeds 100-129,
baseline parameters, N = 512) the true surface t and each measured field y
are mean-removed and Hann-windowed, and three annulus-averaged spectra are
formed: S_tt, S_yy and the cross-spectrum S_ty. From these follow

  power transfer     H_P  = S_yy / S_tt          (signal + noise + distortion)
  coherent transfer  H_1  = S_ty / S_tt          (linear part of the channel)
  coherence          g2   = |S_ty|^2 / (S_tt S_yy), SNR = g2 / (1 - g2)

and the band limits used in the revised manuscript:

  f_coh50   lowest frequency with g2 < 0.5 (SNR = 1): coherent bandwidth
  f_coh90   lowest frequency with g2 < 0.9
  f_3dB     lowest frequency where the two measured PSDs differ by 3 dB
  f_eq      min(f_3dB, f_coh50 stylus, f_coh50 optical): interchangeability

Confidence intervals are percentile bootstrap intervals over realisations.
Noise streams are independent per realisation (the submitted ensemble reused
one unwrapping-error and one camera-noise realisation for all members).

Writes reports/r1_cross_spectral_audit.json and
pipeline/outputs/r1/cross_spectral_spectra.npz.
"""
import argparse
import json
import os
from dataclasses import replace

import numpy as np

import r1_common as rc

N_BOOT = 2000


def stylus_variants(h, p, refine, seed):
    """Stylus fields: as submitted, tip only, tip + exact raster."""
    hd = rc.dilate(h, p, refine)
    noise = np.random.RandomState(3000 + seed).randn(*h.shape) * p.rms_roughness * 0.001
    return {
        'stylus_submitted': rc.stylus_channel(h, p, raster='pipeline', refine=1),
        'stylus_tip': hd + noise,
        'stylus': rc.raster_exact(hd, p) + noise,
    }, hd


def optical_variants(h, p, seed):
    kw = dict(spike_seed=1000 + seed, noise_seed=2000 + seed)
    out = {'optical': rc.optical_channel(h, p, **kw)}
    for tag, mult in (('optical_0.1x', 0.1), ('optical_0.01x', 0.01)):
        q = replace(p, unwrapping_error_prob=p.unwrapping_error_prob * mult,
                    camera_noise_std=p.camera_noise_std * mult)
        out[tag] = rc.optical_channel(h, q, **kw)
    out['optical_ideal_unwrap'] = rc.optical_channel(h, p, unwrap='ideal', **kw)
    return out


def run_ensemble(seeds, refine=4, p=None, verbose=True):
    p = p or rc.baseline_params()
    an = rc.Annuli(p.grid_size, p.dx)
    seeds = list(seeds)
    acc, rmse, offsets, slope = {}, {}, [], []
    Stt = np.zeros((len(seeds), len(an.f)))
    Stt_raw = np.zeros(len(an.f))
    Syy_raw = np.zeros(len(an.f))
    pairs = {}
    shift = None
    for i, sd in enumerate(seeds):
        h = rc.generate_self_affine_surface(p, seed=sd)
        sty, hd = stylus_variants(h, p, refine, sd)
        if shift is None:  # rigid half-pixel offset of the submitted raster step
            shift = rc.estimate_shift([h], [sty['stylus_submitted']], p.dx)
        sty['stylus_submitted_registered'] = rc.apply_shift(sty['stylus_submitted'], p.dx, shift)
        fields = {**sty, **optical_variants(h, p, sd)}
        slope.append(np.sqrt(np.mean(rc.spectral_derivatives(h, p.dx)[0] ** 2)))
        offsets.append(float((hd - h).mean()))
        Ft = an.fft(h)
        Stt[i] = an.sum(np.abs(Ft) ** 2)
        # same estimator without mean removal (as in the submitted pipeline)
        Stt_raw += an.sum(np.abs(np.fft.fft2(h * an.win)) ** 2)
        Syy_raw += an.sum(np.abs(np.fft.fft2(hd * an.win)) ** 2)
        F = {}
        for k, y in fields.items():
            F[k] = an.fft(y)
            a = acc.setdefault(k, dict(Syy=np.zeros((len(seeds), len(an.f))),
                                       Sty=np.zeros((len(seeds), len(an.f)), complex)))
            a['Syy'][i] = an.sum(np.abs(F[k]) ** 2)
            a['Sty'][i] = an.sum(np.conj(Ft) * F[k])
            d = (y - y.mean()) - (h - h.mean())
            rmse.setdefault(k, []).append(float(np.sqrt(np.mean(d ** 2))))
        for ks in ('stylus', 'stylus_tip', 'stylus_submitted', 'stylus_submitted_registered'):
            for ko in ('optical', 'optical_0.1x', 'optical_0.01x', 'optical_ideal_unwrap'):
                pairs.setdefault((ks, ko), np.zeros((len(seeds), len(an.f)), complex))[i] = \
                    an.sum(np.conj(F[ks]) * F[ko])
        if verbose:
            print(f'  seed {sd} done', flush=True)
    return dict(p=p, an=an, seeds=seeds, Stt=Stt, acc=acc, rmse=rmse, pairs=pairs,
                offsets=np.array(offsets), slope=np.array(slope), shift=shift,
                raw_lowf=(Stt_raw, Syy_raw))


def analyse(ens, n_boot=N_BOOT, rng_seed=20261201):
    an, n = ens['an'], len(ens['seeds'])
    f, cnt = an.f, an.count
    rng = np.random.RandomState(rng_seed)
    boot = rng.randint(0, n, size=(n_boot, n))
    out, curves = {'channels': {}, 'pairs': {}}, {'f_mm': f / 1e3}
    Stt = ens['Stt']
    lim = {}
    for k, a in ens['acc'].items():
        St, Sy, Sx = Stt.sum(0), a['Syy'].sum(0), a['Sty'].sum(0)
        Hp, H1, coh = rc.channel_spectra(St, Sy, Sx)
        m = rc.summary_metrics(f, cnt, St, Sy, Sx)
        bs = [rc.summary_metrics(f, cnt, Stt[b].sum(0), a['Syy'][b].sum(0), a['Sty'][b].sum(0))
              for b in boot]
        lim[k] = np.array([x['f_coh50'] for x in bs])
        r = np.array(ens['rmse'][k]) * 1e9
        out['channels'][k] = {
            **{q: v / 1e3 if q.startswith('f_') else v for q, v in m.items()},
            **{q + '_ci95': [c / 1e3 if q.startswith('f_') else c
                             for c in rc.percentile_ci([x[q] for x in bs])]
               for q in ('f_coh90', 'f_coh50', 'rho_lmmse', 'info_lower_bound_bits')},
            'rmse_levelled_nm_mean': float(r.mean()), 'rmse_levelled_nm_sd': float(r.std(ddof=1)),
            'rmse_levelled_nm_se': float(r.std(ddof=1) / np.sqrt(n)),
            'area_averaged_snr': float(m['rho_lmmse'] / (1 - m['rho_lmmse'])),
        }
        curves[k + '_Hp'], curves[k + '_H1sq'], curves[k + '_coh'] = Hp, np.abs(H1) ** 2, coh
        cb = np.array([rc.channel_spectra(Stt[b].sum(0), a['Syy'][b].sum(0), a['Sty'][b].sum(0))[2]
                       for b in boot[:500]])
        curves[k + '_coh_lo'], curves[k + '_coh_hi'] = np.percentile(cb, [2.5, 97.5], axis=0)
    for (ks, ko), Sso in ens['pairs'].items():
        Ss, So = ens['acc'][ks]['Syy'], ens['acc'][ko]['Syy']
        rdb = 10 * np.log10(Ss.sum(0) / So.sum(0))
        mc = np.abs(Sso.sum(0)) ** 2 / (Ss.sum(0) * So.sum(0))
        res = {f'f_psd_{d}dB': rc.first_outside(f, rdb, d) / 1e3 for d in (1, 2, 3, 6)}
        res['f_mutual_coh50'] = rc.first_below(f, mc, 0.5) / 1e3
        # crossover of the two power transfers: ensemble estimate, bootstrap interval, per-realisation scatter
        res['f_cross'] = rc.crossover(f, rdb) / 1e3
        per = np.array([rc.crossover(f, 10 * np.log10(Ss[i] / So[i])) for i in range(n)]) / 1e3
        ok = np.isfinite(per)
        res['f_cross_per_realisation'] = dict(n_defined=int(ok.sum()), mean=float(per[ok].mean()) if ok.any() else None,
                                              sd=float(per[ok].std(ddof=1)) if ok.sum() > 1 else None,
                                              values=[float(v) if np.isfinite(v) else None for v in per])
        b3, beq, bm, bc, br = [], [], [], [], []
        for j, b in enumerate(boot):
            rb = 10 * np.log10(Ss[b].sum(0) / So[b].sum(0))
            if j < 500:
                br.append(rb)
            f3 = rc.first_outside(f, rb, 3.0)
            b3.append(f3)
            bc.append(rc.crossover(f, rb))
            beq.append(np.nanmin([f3, lim[ks][j], lim[ko][j]]))
            bm.append(rc.first_below(f, np.abs(Sso[b].sum(0)) ** 2 / (Ss[b].sum(0) * So[b].sum(0)), 0.5))
        fs, fo = out['channels'][ks]['f_coh50'], out['channels'][ko]['f_coh50']
        res['f_psd_3dB_ci95'] = [c / 1e3 for c in rc.percentile_ci(b3)]
        res['f_cross_ci95'] = [c / 1e3 for c in rc.percentile_ci(bc)]
        res['f_mutual_coh50_ci95'] = [c / 1e3 for c in rc.percentile_ci(bm)]
        res['f_eq'] = float(np.nanmin([res['f_psd_3dB'], fs, fo]))
        res['f_eq_ci95'] = [c / 1e3 for c in rc.percentile_ci(beq)]
        res['lambda_eq_um'] = 1e3 / res['f_eq']
        res['limited_by'] = ['psd_3dB', ks, ko][int(np.nanargmin([res['f_psd_3dB'], fs, fo]))]
        out['pairs'][f'{ks}|{ko}'] = res
        curves[f'{ks}|{ko}_psd_ratio_db'], curves[f'{ks}|{ko}_mutual_coh'] = rdb, mc
        curves[f'{ks}|{ko}_psd_ratio_db_lo'], curves[f'{ks}|{ko}_psd_ratio_db_hi'] = np.percentile(np.array(br), [2.5, 97.5], axis=0)
    St_raw, Sy_raw = ens['raw_lowf']
    a = ens['acc']['stylus_tip']
    off = ens['offsets'] * 1e9
    out['low_frequency_excess'] = {
        'piston_offset_nm_mean': float(off.mean()), 'piston_offset_nm_sd': float(off.std(ddof=1)),
        'second_order_prediction_nm': float(np.mean(ens['p'].tip_radius / 2 * ens['slope'] ** 2) * 1e9),
        'rms_slope_mean': float(ens['slope'].mean()),
        'power_transfer_lowest_bins_without_mean_removal': [float(v) for v in (Sy_raw / St_raw)[:3]],
        'power_transfer_lowest_bins_with_mean_removal': [float(v) for v in (a['Syy'].sum(0) / Stt.sum(0))[:3]],
        'bin_centres_mm': [float(v) for v in f[:3] / 1e3],
    }
    out['registration_shift_submitted_raster_nm'] = [s * 1e9 for s in ens['shift']]
    return out, curves


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed0', type=int, default=100)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--refine', type=int, default=4)
    ap.add_argument('--tag', default='')
    args = ap.parse_args()
    print('replica check (max abs diff, m):', rc.self_check())
    ens = run_ensemble(range(args.seed0, args.seed0 + args.n), refine=args.refine)
    out, curves = analyse(ens)
    p = ens['p']
    out['design'] = dict(
        seeds=[args.seed0, args.seed0 + args.n - 1], n=args.n, grid=p.grid_size,
        dx_nm=p.dx * 1e9, field_um=p.physical_size * 1e6, dilation_refinement=args.refine,
        annulus_width_mm=20.0, window='Hann, mean removed', bootstrap_replicates=N_BOOT,
        optical_cutoff_mm=2 * p.optical_cutoff / 1e3, grid_nyquist_mm=0.5 / p.dx / 1e3,
        channels={
            'stylus': 'tip dilation on the refined grid + sampling at exact 200 nm positions',
            'stylus_tip': 'tip dilation on the refined grid, no raster step',
            'stylus_submitted': 'pipeline channel of the original submission (unrefined dilation, '
                                'sample positions snapped to the grid), not registered',
            'stylus_submitted_registered': 'the same after rigid sub-pixel registration',
            'optical': '1D row unwrapping, 1 % random 2*pi errors, camera noise (baseline)',
            'optical_0.1x / 0.01x': 'unwrapping-error probability and camera noise scaled',
            'optical_ideal_unwrap': 'error-free unwrapping; OTF and camera noise only',
        })
    tag = ('_' + args.tag) if args.tag else ''
    rc.dump_json(out, os.path.join(rc.REP, f'r1_cross_spectral_audit{tag}.json'))
    os.makedirs(os.path.join(rc.ROOT, 'pipeline', 'outputs', 'r1'), exist_ok=True)
    np.savez(os.path.join(rc.ROOT, 'pipeline', 'outputs', 'r1', f'cross_spectral_spectra{tag}.npz'),
             **{k.replace('|', '__'): v for k, v in curves.items()})
    for k, v in out['channels'].items():
        print(f"{k:28s} RMSE {v['rmse_levelled_nm_mean']:6.2f}+-{v['rmse_levelled_nm_sd']:.2f} nm | "
              f"f_coh90 {v['f_coh90']:6.0f} {np.round(v['f_coh90_ci95'])} | "
              f"f_coh50 {v['f_coh50']:6.0f} {np.round(v['f_coh50_ci95'])} | rho {v['rho_lmmse']:.4f} "
              f"{np.round(v['rho_lmmse_ci95'], 4)} | I_LB {v['info_lower_bound_bits']/1e3:6.1f} kbit | "
              f"modes {v['modes_coh50']:.0f}")
    for k, v in out['pairs'].items():
        print(f"{k:50s} f_3dB {v['f_psd_3dB']:6.0f} {np.round(v['f_psd_3dB_ci95'])} | "
              f"f_cross {v['f_cross']:6.0f} {np.round(v['f_cross_ci95'])} per-realisation {v['f_cross_per_realisation']} | "
              f"f_eq {v['f_eq']:6.0f} {np.round(v['f_eq_ci95'])} "
              f"({v['limited_by']})")
    print(json.dumps(out['low_frequency_excess'], indent=1))
    print('registration shift [nm]:', np.round(out['registration_shift_submitted_raster_nm'], 1))


if __name__ == '__main__':
    main()
