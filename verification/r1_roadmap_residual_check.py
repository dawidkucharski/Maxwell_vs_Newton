#!/usr/bin/env python3
"""Revision audit K: where the residual non-equivalent bins of the gap-closure
sweep lie.

The gap-closure sweep of the main text (pipeline/run_gap_closure.py, N = 256)
reaches an equivalence fraction of 82.4 % at its optimum. This script recomputes
the optimum and the sweep baseline with the pipeline's own functions and counts
the non-equivalent bins of the noise-supported domain by spatial-frequency
band, with the fields as simulated and with their means removed (levelled).

Writes reports/r1_roadmap_residual_check.json.
"""
import contextlib
import copy
import io
import json
import os

import numpy as np

import r1_common as rc
import run_gap_closure as g
from block5_discovery_engine import compute_psd_2d, run_discovery

BANDS = [(0, 20), (20, 200), (200, 640), (640, 1280), (1280, 1e9)]


def analyse(result):
    with contextlib.redirect_stdout(io.StringIO()):
        tf = run_discovery(result).transfer_functions
    dx = result.params.dx
    P_t = compute_psd_2d(result.h_true, dx)
    H_s = np.clip(np.asarray(tf.H_stylus), 0, None)
    H_o = np.clip(np.asarray(tf.H_optical), 0, None)
    signed_db = 10 * np.log10(np.maximum(H_s, 1e-12) / np.maximum(H_o, 1e-12))
    diff_db = np.abs(signed_db)
    nf = lambda h: float(np.median(compute_psd_2d(h - result.h_true, dx)))  # noqa: E731
    mask = (H_s ** 2 * P_t >= nf(result.h_stylus)) | (H_o ** 2 * P_t >= nf(result.h_optical))
    FX, FY = np.meshgrid(tf.fx, tf.fy)
    fr = np.sqrt(FX ** 2 + FY ** 2) / 1e3
    neq = mask & (diff_db >= 3.0)
    out = dict(equivalence_fraction=float(np.mean(diff_db[mask] < 3.0)), bins_in_domain=int(mask.sum()),
               non_equivalent_bins=int(neq.sum()), by_band_mm={})
    for lo, hi in BANDS:
        b = (fr >= lo) & (fr < hi)
        mb = mask & b
        out['by_band_mm'][f'{lo:g}-{hi:g}' if hi < 1e9 else f'{lo:g}+'] = dict(
            bins_in_domain=int(mb.sum()), non_equivalent=int((neq & b).sum()),
            share_of_non_equivalent=float((neq & b).sum() / max(neq.sum(), 1)),
            non_equivalent_fraction_of_band=float((neq & b).sum() / max(mb.sum(), 1)),
            median_power_ratio_stylus=float(np.median(H_s[mb])), median_power_ratio_optical=float(np.median(H_o[mb])),
            median_difference_db=float(np.median(signed_db[mb])))
    return out


def main():
    rows = json.load(open(os.path.join(rc.ROOT, 'pipeline', 'outputs', 'iter01', 'gap_closure', 'gap_closure_sweep.json')))['results']
    best = max(rows, key=lambda r: r['eq_union'])
    base = [r for r in rows if r['NA'] == 0.55 and r['wavelength_nm'] == 550.0 and r['noise_mult'] == 1.0][0]
    out = {}
    for cfg, name in ((best, 'optimum'), (base, 'baseline')):
        p = g.params_for(cfg['NA'], cfg['wavelength_nm'], cfg['noise_mult'])
        with contextlib.redirect_stdout(io.StringIO()):
            res = g.run_simulation(p, seed=42)
        lev = copy.copy(res)
        lev.h_true, lev.h_stylus, lev.h_optical = (a - a.mean() for a in (res.h_true, res.h_stylus, res.h_optical))
        out[name] = dict(NA=cfg['NA'], wavelength_nm=cfg['wavelength_nm'], noise_multiplier=cfg['noise_mult'],
                         sweep_value=cfg['eq_union'], as_simulated=analyse(res), levelled=analyse(lev))
        a = out[name]['as_simulated']
        hi = sum(v['share_of_non_equivalent'] for k, v in a['by_band_mm'].items() if k in ('640-1280', '1280+'))
        out[name]['share_of_non_equivalent_above_640_mm'] = float(hi)
        # whole-row offsets of the optical field (row-wise unwrapping): rows whose mean error is closer to
        # half a wavelength than to zero
        row_error = np.mean(lev.h_optical - lev.h_true, axis=1)
        lam = cfg['wavelength_nm'] * 1e-9
        out[name]['optical_row_offsets'] = dict(
            rows=int(row_error.size), rows_offset_by_half_wavelength=int(np.sum(np.abs(row_error) > lam / 4)),
            largest_row_offset_nm=float(np.max(np.abs(row_error)) * 1e9), half_wavelength_nm=float(lam / 2 * 1e9))
        print(f"{name}: sweep {cfg['eq_union']:.4f}, recomputed {a['equivalence_fraction']:.4f}, levelled "
              f"{out[name]['levelled']['equivalence_fraction']:.4f}; non-equivalent bins below 20 mm^-1: "
              f"{a['by_band_mm']['0-20']['share_of_non_equivalent']:.4f}, above 640 mm^-1: {hi:.3f}")
    rc.dump_json(out, os.path.join(rc.REP, 'r1_roadmap_residual_check.json'))


if __name__ == '__main__':
    main()
