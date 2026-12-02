#!/usr/bin/env python3
"""Revision audit D: optical channel model versus measured WLI spectra over the
whole passband (not only at the cutoff).

Data: Hirose et al., Applied Optics 64 (2025) 5461; Zenodo 10.5281/zenodo.15750880
(CC-BY-4.0). Zygo ZeGage Pro HR, 50x objective, binary pseudo-random arrays
(BPRA) with minimum feature (cell) sizes d = 80, 160 and 240 nm.

The inherent PSD of a discretely sampled BPRA is known analytically (derived
by the dataset authors; bpra_psd below reproduces the formula of their code),
so the measured PSD divided by the theoretical PSD is a direct measurement of
the squared instrument transfer function up to one amplitude constant. The
model compared with the data is

    P(fx, fy) = A * P_BPRA(fx, fy) * |OTF(f; f_c)|^2 * sinc^2(D fx) sinc^2(D fy) + N0

radially averaged like the data. Three cutoff choices are evaluated: the
nominal 2 NA / lambda with the 0.55 um centre wavelength assumed by the dataset
authors, the same with the 0.65 um wavelength stored in the instrument files,
and a fitted cutoff. Residuals are reported in dB over the noise-supported
passband (model signal >= noise floor) and in its lower, middle and upper
thirds.

Writes reports/r1_optical_passband_validation.json and the curves used for the
figure (pipeline/outputs/r1/optical_passband_curves.npz).
"""
import json
import os
import sys

import numpy as np
from scipy.optimize import least_squares

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPTICA = os.path.join(ROOT, 'data_public', 'hirose2025', 'optica')
sys.path.insert(0, OPTICA)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from public_data_benchmark import WLI_DIR, read_datx_surface  # noqa: E402
from psd import calculate_frequency_mesh_and_axes, compute_psd2d  # noqa: E402
from surface_process import subtract_polynomial_fit  # noqa: E402

SAMPLES = [('080nm_50x.datx', 0.080), ('160nm_50x.datx', 0.160), ('240nm_50x.datx', 0.240)]
LAMBDA_AUTHORS = 0.55   # um, centre wavelength assumed in the dataset code
F_LO = 0.05             # 1/um, lowest evaluated frequency (first bins carry the detrending)


def bpra_psd(f, D, d):
    """1D PSD of a BPRA of cell width d sampled with pixel width D (normalised).

    Formula of the dataset code (bpra.psd, discretely sampled case).
    """
    k = d / D
    if D < d:
        ki = int(np.floor(k))
        s = np.zeros_like(f)
        for m in range(1, ki):
            s += (1 - m / k) * np.cos(2 * np.pi * m * (d / k) * f)
        m = ki
        t1 = (-k ** 3 + 3 * k ** 2 * (m + 1) - 3 * k * (-1 + 2 * m + m ** 2)
              + (1 - 3 * m + 3 * m ** 2 + m ** 3)) / (6 * k) * np.cos(2 * np.pi * m * (d / k) * f)
        m = ki + 1
        t2 = (k + 1 - m) ** 3 / (6 * k) * np.cos(2 * np.pi * m * (d / k) * f)
        return (1 - 1 / (3 * k) + 2 * (s + t1 + t2)) / k
    return (1 - k / 3) + (k / 3) * np.cos(2 * np.pi * D * f)


def otf(fr, f_c):
    F = np.minimum(fr / f_c, 1.0)
    return 2.0 / np.pi * (np.arccos(F) - F * np.sqrt(1 - F ** 2))


class Radial:
    """Radial average on the binning of the dataset code (calculate_radial_psd)."""

    def __init__(self, freqs_x, f_x, f_y):
        edges = np.append(freqs_x[freqs_x >= 0], -freqs_x[0])
        fr = np.sqrt(f_x ** 2 + f_y ** 2).ravel()
        idx = np.digitize(fr, edges) - 1
        self.ok = (idx >= 0) & (idx < len(edges) - 1)
        self.idx, self.n = idx[self.ok], len(edges) - 1
        self.cnt = np.maximum(np.bincount(self.idx, minlength=self.n), 1)
        self.f = 0.5 * (edges[1:] + edges[:-1])

    def __call__(self, a):
        return np.bincount(self.idx, a.ravel()[self.ok], self.n) / self.cnt


def analyse(name, d):
    wli, na, D, lam_meta = read_datx_surface(os.path.join(WLI_DIR, name))
    wli = subtract_polynomial_fit(wli, degree=2)
    freqs_x, freqs_y, f_x, f_y = calculate_frequency_mesh_and_axes(wli.shape, D)
    rad = Radial(freqs_x, f_x, f_y)
    p_meas = rad(compute_psd2d(wli, D))
    fr = np.sqrt(f_x ** 2 + f_y ** 2)
    base = (bpra_psd(np.abs(f_x), D, d) * bpra_psd(np.abs(f_y), D, d)
            * np.sinc(D * f_x) ** 2 * np.sinc(D * f_y) ** 2)
    p_th = rad(bpra_psd(np.abs(f_x), D, d) * bpra_psd(np.abs(f_y), D, d))
    f = rad.f
    f_nyq = 0.5 / D
    band = (f >= F_LO) & (f <= 0.95 * f_nyq) & (p_meas > 0)

    def shape(f_c):
        return rad(base * otf(fr, f_c) ** 2)

    def model(p, f_c):
        return np.exp(p[0]) * shape(f_c) + np.exp(p[1])

    def run(f_c_fixed=None):
        if f_c_fixed is None:
            def res(p):
                return np.log(p_meas[band]) - np.log(model(p, p[2])[band])
            p0 = [np.log(np.median(p_meas[band][:50])), np.log(np.median(p_meas[band][-50:])),
                  2 * na / LAMBDA_AUTHORS]
            sol = least_squares(res, p0)
            p, f_c = sol.x, float(sol.x[2])
        else:
            def res(p):
                return np.log(p_meas[band]) - np.log(model(p, f_c_fixed)[band])
            p0 = [np.log(np.median(p_meas[band][:50])), np.log(np.median(p_meas[band][-50:]))]
            sol = least_squares(res, p0)
            p, f_c = sol.x, float(f_c_fixed)
        sig = np.exp(p[0]) * shape(f_c)
        n0 = float(np.exp(p[1]))
        supported = band & (sig >= n0)
        f_hi = float(f[supported].max())
        r_db = 10 * np.log10(p_meas / (sig + n0))
        thirds = np.linspace(F_LO, f_hi, 4)

        def stats(m):
            v = r_db[m]
            return dict(rms_db=float(np.sqrt(np.mean(v ** 2))), mean_db=float(np.mean(v)),
                        max_abs_db=float(np.max(np.abs(v))), n_bins=int(m.sum()))
        out = dict(cutoff_per_um=f_c, cutoff_per_mm=1e3 * f_c, lambda_equivalent_um=2 * na / f_c,
                   noise_floor_nm2um2=n0, passband_upper_limit_per_um=f_hi,
                   passband_fraction_of_cutoff=f_hi / f_c, passband=stats(supported))
        for j, lab in enumerate(('lower_third', 'middle_third', 'upper_third')):
            out[lab] = stats(supported & (f >= thirds[j]) & (f <= thirds[j + 1]))
        out['r0_band_0.4_to_limit'] = stats(supported & (f >= 0.4))
        itf2_meas = (p_meas - n0) / (np.exp(p[0]) * p_th)
        return out, dict(f=f, p_meas=p_meas, p_model=sig + n0, itf2_meas=itf2_meas,
                         itf2_model=sig / (np.exp(p[0]) * p_th), supported=supported, r_db=r_db)

    res = dict(sample=name.replace('.datx', ''), bpra_cell_size_nm=1e3 * d, NA=na,
               sampling_um=D, wavelength_in_file_um=lam_meta,
               wavelength_assumed_by_dataset_authors_um=LAMBDA_AUTHORS,
               bpra_inherent_psd_drop_at_cutoff_db=float(
                   10 * np.log10(bpra_psd(np.array([2 * na / LAMBDA_AUTHORS]), D, d)[0]
                                 / bpra_psd(np.array([0.0]), D, d)[0])))
    curves = {}
    for tag, fc in (('nominal_lambda_0.55', 2 * na / LAMBDA_AUTHORS),
                    ('nominal_lambda_file', 2 * na / lam_meta), ('fitted', None)):
        res[tag], c = run(fc)
        curves[tag] = c
    res['fitted']['ratio_to_nominal_0.55'] = res['fitted']['cutoff_per_um'] / (2 * na / LAMBDA_AUTHORS)
    res['fitted']['ratio_to_nominal_file'] = res['fitted']['cutoff_per_um'] / (2 * na / lam_meta)
    return res, curves


def main():
    results, store = [], {}
    for name, d in SAMPLES:
        r, c = analyse(name, d)
        results.append(r)
        for tag, cc in c.items():
            for k, v in cc.items():
                store[f"{r['sample']}__{tag}__{k}"] = v
        print(f"{r['sample']}: cell {r['bpra_cell_size_nm']:.0f} nm, NA {r['NA']}, D {r['sampling_um']:.4f} um, "
              f"lambda(file) {r['wavelength_in_file_um']:.4f} um")
        for tag in ('nominal_lambda_0.55', 'nominal_lambda_file', 'fitted'):
            t = r[tag]
            print(f"   {tag:20s} f_c {t['cutoff_per_um']:.3f}/um  passband to {t['passband_upper_limit_per_um']:.2f}/um "
                  f"({100 * t['passband_fraction_of_cutoff']:.0f}% of cutoff)  residual rms {t['passband']['rms_db']:.2f} dB, "
                  f"mean {t['passband']['mean_db']:+.2f}, max {t['passband']['max_abs_db']:.2f} | thirds rms "
                  f"{t['lower_third']['rms_db']:.2f}/{t['middle_third']['rms_db']:.2f}/{t['upper_third']['rms_db']:.2f} dB")
        print(f"   fitted cutoff / nominal(0.55 um) = {r['fitted']['ratio_to_nominal_0.55']:.3f}; "
              f"/ nominal(file) = {r['fitted']['ratio_to_nominal_file']:.3f}; lambda_eq = {r['fitted']['lambda_equivalent_um']:.3f} um")
    fit = np.array([r['fitted']['ratio_to_nominal_0.55'] for r in results])
    summary = dict(
        fitted_cutoff_over_nominal_0p55_mean=float(fit.mean()), fitted_cutoff_over_nominal_0p55_sd=float(fit.std(ddof=1)),
        fitted_cutoff_over_nominal_file_mean=float(np.mean([r['fitted']['ratio_to_nominal_file'] for r in results])),
        passband_rms_db_nominal_0p55=[r['nominal_lambda_0.55']['passband']['rms_db'] for r in results],
        passband_rms_db_fitted=[r['fitted']['passband']['rms_db'] for r in results])
    with open(os.path.join(ROOT, 'reports', 'r1_optical_passband_validation.json'), 'w') as fh:
        json.dump(dict(samples=results, summary=summary), fh, indent=1)
    os.makedirs(os.path.join(ROOT, 'pipeline', 'outputs', 'r1'), exist_ok=True)
    np.savez(os.path.join(ROOT, 'pipeline', 'outputs', 'r1', 'optical_passband_curves.npz'), **store)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
