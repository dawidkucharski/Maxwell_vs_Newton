#!/usr/bin/env python3
"""Shared helpers for the revision (R1) audits.

Ensemble cross-spectral estimators (coherent transfer H1 = S_ty / S_tt and
magnitude-squared coherence) on mean-removed, Hann-windowed fields, plus
replicas of the pipeline instrument channels that expose the switches needed
for the sensitivity analyses. The replicas reproduce
block4_physics_simulator.simulate_stylus / simulate_optical bit-for-bit at
their default settings (checked by self_check()).
"""
import json
import os
import sys

import numpy as np
from scipy.ndimage import grey_dilation
from scipy.signal import resample

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))

from block4_physics_simulator import (SimulationParams,  # noqa: E402
                                      generate_self_affine_surface,
                                      simulate_optical, simulate_stylus)

REP = os.path.join(ROOT, 'reports')
FIG = os.path.join(ROOT, 'pipeline', 'outputs', 'r1', 'figures')
os.makedirs(REP, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

TAN_HALF_CONE = np.tan(np.radians(22.5))


def baseline_params(**kw):
    return SimulationParams(**kw)


# ------------------------------------------------------------------ stylus
def dilate(h, p, refine=1):
    """Tip dilation with the paraboloid cap of the pipeline.

    refine > 1 evaluates the dilation on a grid refined by that factor (the
    surface is band-limited, so Fourier interpolation is exact) and returns
    the result on the original grid.
    """
    dxf = p.dx / refine
    hf = h if refine == 1 else resample(resample(h, h.shape[0] * refine, axis=0),
                                         h.shape[1] * refine, axis=1)
    contact_radius = p.tip_radius * np.tan(np.radians(p.cone_angle / 2.0))
    r_px = max(2, int(contact_radius / dxf))
    y, x = np.ogrid[-r_px:r_px + 1, -r_px:r_px + 1]
    r2 = (x * dxf) ** 2 + (y * dxf) ** 2
    tip = r2 / (2.0 * p.tip_radius)
    tip[r2 > contact_radius ** 2] = 1e6
    hd = grey_dilation(hf, footprint=np.ones(tip.shape, dtype=bool),
                       structure=(-tip).astype(np.float64))
    return hd if refine == 1 else hd[::refine, ::refine]


def spectral_derivatives(h, dx):
    """Slope magnitude |grad h| and Laplacian of the periodic, band-limited field h.

    Derivatives are taken in the Fourier domain and are therefore exact for the
    band-limited surface; finite differences at the grid spacing underestimate
    the slope and curvature of self-affine surfaces, whose derivatives are
    dominated by the shortest wavelengths present.
    """
    k1 = 2.0 * np.pi * np.fft.fftfreq(h.shape[0], d=dx)
    kx, ky = np.meshgrid(k1, k1)
    F = np.fft.fft2(h)
    gx = np.fft.ifft2(1j * kx * F).real
    gy = np.fft.ifft2(1j * ky * F).real
    lap = np.fft.ifft2(-(kx ** 2 + ky ** 2) * F).real
    return np.sqrt(gx ** 2 + gy ** 2), lap


def dilate_resolved(h, p, refine=1):
    """Same result as dilate(), with a smaller stencil where that is exact.

    A contact point displaced laterally by u from the tip axis requires
    h(x + u) - h(x) > |u|^2 / (2 r_tip), hence |u| < 2 r_tip max|grad h|. Stencil
    entries beyond that reach can never be selected, so the stencil is limited
    to the smaller of the cap radius and that reach (with a 10 % margin plus two
    grid spacings). This makes strongly refined grids affordable for smooth
    surfaces.
    """
    dxf = p.dx / refine
    hf = h if refine == 1 else resample(resample(h, h.shape[0] * refine, axis=0),
                                         h.shape[1] * refine, axis=1)
    reach = 2.2 * p.tip_radius * float(spectral_derivatives(hf, dxf)[0].max()) + 2 * dxf
    contact_radius = p.tip_radius * np.tan(np.radians(p.cone_angle / 2.0))
    r_px = min(max(2, int(contact_radius / dxf)), max(2, int(np.ceil(reach / dxf))))
    y, x = np.ogrid[-r_px:r_px + 1, -r_px:r_px + 1]
    r2 = (x * dxf) ** 2 + (y * dxf) ** 2
    tip = r2 / (2.0 * p.tip_radius)
    tip[r2 > contact_radius ** 2] = 1e6
    hd = grey_dilation(hf, footprint=np.ones(tip.shape, dtype=bool),
                       structure=(-tip).astype(np.float64))
    return hd if refine == 1 else hd[::refine, ::refine]


def raster_pipeline(hd, p):
    """Raster step of the pipeline: sample positions snapped down to the grid."""
    N = hd.shape[0]
    M = min(N, max(2, int(p.physical_size / p.sampling_interval)))
    s = np.linspace(0, N - 1, M, dtype=int)
    k = np.arange(N) * (M - 1) / (N - 1)
    lo = np.floor(k).astype(int)
    hi = np.minimum(lo + 1, M - 1)
    w = k - lo
    rows = (1 - w)[:, None] * hd[s[lo], :] + w[:, None] * hd[s[hi], :]
    return (1 - w)[None, :] * rows[:, s[lo]] + w[None, :] * rows[:, s[hi]]


def raster_exact(hd, p):
    """Sampling at exact positions k * sampling_interval, linear reconstruction."""
    N = hd.shape[0]
    M = int(round(p.physical_size / p.sampling_interval))
    if M >= N:
        return hd
    hs = resample(resample(hd, M, axis=0), M, axis=1)
    u = np.arange(N) * M / N
    lo = np.floor(u).astype(int)
    hi = (lo + 1) % M
    w = u - lo
    rows = (1 - w)[:, None] * hs[lo, :] + w[:, None] * hs[hi, :]
    return (1 - w)[None, :] * rows[:, lo] + w[None, :] * rows[:, hi]


def stylus_channel(h, p, raster='pipeline', noise_seed=7, refine=1):
    """raster: 'pipeline' (as submitted), 'none' (tip only), 'exact'."""
    hd = dilate(h, p, refine)
    hs = {'pipeline': raster_pipeline, 'exact': raster_exact,
          'none': lambda a, _p: a}[raster](hd, p)
    noise = np.random.RandomState(noise_seed).randn(*h.shape) * p.rms_roughness * 0.001
    return hs + noise


# ----------------------------------------------------------------- optical
def optical_channel(h, p, unwrap='1d', cutoff_scale=1.0, spike_seed=123,
                    noise_seed=8):
    """Replica of simulate_optical.

    unwrap='1d'    row-wise unwrapping plus random 2*pi errors (pipeline);
    unwrap='ideal' error-free unwrapping (no wrapping, no random errors);
    cutoff_scale   multiplies the incoherent cutoff 2 NA / lambda.
    """
    N, L, dx = p.grid_size, p.physical_size, p.dx
    f1 = np.fft.fftfreq(N, d=dx)
    FX, FY = np.meshgrid(f1, f1)
    fr = np.sqrt(FX ** 2 + FY ** 2)
    f_cut = p.optical_cutoff
    fn = np.clip(fr / (2.0 * f_cut * cutoff_scale), 0, 1)
    H = np.where(fn < 1.0,
                 (2.0 / np.pi) * (np.arccos(fn) - fn * np.sqrt(1.0 - fn ** 2)), 0.0)
    H = H / np.max(H)
    hf = np.real(np.fft.ifft2(np.fft.fft2(h) * H))
    if unwrap == 'ideal':
        hu = hf.copy()
    else:
        phase = (4.0 * np.pi / p.wavelength) * hf
        wrapped = np.mod(phase + np.pi, 2.0 * np.pi) - np.pi
        hu = np.zeros_like(hf)
        for iy in range(N):
            hu[iy, :] = np.unwrap(wrapped[iy, :]) * p.wavelength / (4.0 * np.pi)
        rng = np.random.RandomState(spike_seed)
        mask = rng.rand(N, N) < p.unwrapping_error_prob
        hu += mask * ((rng.randint(0, 2, (N, N)) * 2 - 1) * p.wavelength / 2.0)
    noise = (np.random.RandomState(noise_seed).randn(N, N)
             * p.camera_noise_std * p.rms_roughness)
    ho = hu + noise
    sig_px = (L / N / p.magnification) / np.sqrt(12)
    if 1.0 / (2.0 * np.pi * sig_px) < 10 * f_cut:
        ho = np.real(np.fft.ifft2(np.fft.fft2(ho) * np.exp(
            -2.0 * np.pi ** 2 * sig_px ** 2 * (FX ** 2 + FY ** 2))))
    return ho


def confocal_transfer(p):
    """Lateral confocal transfer: autocorrelation of the incoherent OTF, unity at DC.

    Evaluated on a twice finer spatial grid so that the support 4 NA / lambda is
    not aliased, then restricted to the frequencies of the analysis grid.
    """
    N, M = p.grid_size, 2 * p.grid_size
    f1 = np.fft.fftfreq(M, d=p.dx / 2)
    FX, FY = np.meshgrid(f1, f1)
    fn = np.clip(np.sqrt(FX ** 2 + FY ** 2) / (2.0 * p.optical_cutoff), 0, 1)
    otf = np.where(fn < 1.0, (2.0 / np.pi) * (np.arccos(fn) - fn * np.sqrt(1.0 - fn ** 2)), 0.0)
    Hc = np.real(np.fft.fft2(np.real(np.fft.ifft2(otf)) ** 2))
    idx = np.r_[0:N // 2, M - N // 2:M]
    return Hc[np.ix_(idx, idx)] / Hc[0, 0]


def confocal_channel(h, p, noise_seed=8):
    """Linear confocal channel: lateral transfer plus camera noise (no unwrapping)."""
    hc = np.real(np.fft.ifft2(np.fft.fft2(h) * confocal_transfer(p)))
    return hc + np.random.RandomState(noise_seed).randn(*h.shape) * p.camera_noise_std * p.rms_roughness


def raster_lines(hd, p, line_spacing):
    """Raster with sampling_interval along x and line_spacing between scan lines (y)."""
    N = hd.shape[0]

    def one_axis(a, step, axis):
        M = int(round(p.physical_size / step))
        if M >= N:
            return a
        s = resample(a, M, axis=axis)
        u = np.arange(N) * M / N
        lo = np.floor(u).astype(int)
        hi, w = (lo + 1) % M, u - lo
        if axis == 0:
            return (1 - w)[:, None] * s[lo, :] + w[:, None] * s[hi, :]
        return (1 - w)[None, :] * s[:, lo] + w[None, :] * s[:, hi]
    return one_axis(one_axis(hd, p.sampling_interval, 1), line_spacing, 0)


def self_check(seed=101):
    """The replicas must equal the pipeline channels at default settings."""
    p = baseline_params()
    h = generate_self_affine_surface(p, seed=seed)
    ds = np.max(np.abs(stylus_channel(h, p) - simulate_stylus(h, p)[0]))
    do = np.max(np.abs(optical_channel(h, p) - simulate_optical(h, p)[0]))
    assert ds < 1e-18 and do < 1e-18, (ds, do)
    return float(ds), float(do)


# ---------------------------------------------------------------- spectra
class Annuli:
    """Annular bins of width df_bin (1/m) up to the axis Nyquist frequency."""

    def __init__(self, N, dx, df_bin=20e3, f_max=None, sector=None, half_angle_deg=15.0):
        f1 = np.fft.fftfreq(N, d=dx)
        self.fx, self.fy = np.meshgrid(f1, f1)
        fr = np.sqrt(self.fx ** 2 + self.fy ** 2)
        f_max = 0.5 / dx if f_max is None else f_max
        self.edges = np.arange(0.0, f_max + 0.5 * df_bin, df_bin)
        self.f = 0.5 * (self.edges[:-1] + self.edges[1:])
        idx = np.digitize(fr.ravel(), self.edges) - 1
        self.ok = (idx >= 0) & (idx < len(self.f))
        if sector is not None:  # 'x' or 'y': bins within half_angle of that frequency axis
            t = np.tan(np.radians(half_angle_deg))
            a, b = (self.fx, self.fy) if sector == 'x' else (self.fy, self.fx)
            self.ok &= (np.abs(b) <= t * np.abs(a)).ravel()
        self.idx = idx[self.ok]
        self.count = np.bincount(self.idx, minlength=len(self.f)).astype(float)
        w1 = np.hanning(N)
        self.win = w1[:, None] * w1[None, :]
        self.norm = dx ** 2 / np.sum(self.win ** 2)

    def fft(self, a):
        """Windowed FFT of the mean-removed field."""
        return np.fft.fft2((a - a.mean()) * self.win)

    def sum(self, a):
        a = a.ravel()[self.ok]
        n = len(self.f)
        if np.iscomplexobj(a):
            return np.bincount(self.idx, a.real, n) + 1j * np.bincount(self.idx, a.imag, n)
        return np.bincount(self.idx, a, n)


def estimate_shift(t_fields, y_fields, dx, f_fit=300e3):
    """Rigid lateral shift of y relative to t from the cross-spectrum phase slope."""
    N = t_fields[0].shape[0]
    f1 = np.fft.fftfreq(N, d=dx)
    FX, FY = np.meshgrid(f1, f1)
    S = 0.0
    for t, y in zip(t_fields, y_fields):
        S = S + np.conj(np.fft.fft2(t - t.mean())) * np.fft.fft2(y - y.mean())
    m = (np.sqrt(FX ** 2 + FY ** 2) < f_fit) & (np.abs(S) > 0)
    A = -2.0 * np.pi * np.column_stack([FX[m], FY[m]])
    wgt = np.sqrt(np.abs(S[m]))
    sol, *_ = np.linalg.lstsq(A * wgt[:, None], np.angle(S[m]) * wgt, rcond=None)
    return float(sol[0]), float(sol[1])


def apply_shift(y, dx, shift):
    """Translate the periodic field y by -shift (undo a measured shift)."""
    N = y.shape[0]
    f1 = np.fft.fftfreq(N, d=dx)
    FX, FY = np.meshgrid(f1, f1)
    ph = np.exp(2j * np.pi * (FX * shift[0] + FY * shift[1]))
    return np.real(np.fft.ifft2(np.fft.fft2(y) * ph))


def first_below(f, y, thr):
    """Lowest frequency at which y falls below thr (linear interpolation)."""
    i = np.where(y < thr)[0]
    if len(i) == 0:
        return float('nan')
    i = i[0]
    if i == 0:
        return float(f[0])
    return float(f[i - 1] + (y[i - 1] - thr) / (y[i - 1] - y[i]) * (f[i] - f[i - 1]))


def first_outside(f, y_db, thr_db):
    """Lowest frequency at which |y_db| reaches thr_db (linear interpolation)."""
    return first_below(f, thr_db - np.abs(y_db), 0.0)


def channel_spectra(Stt, Syy, Sty):
    """Ensemble estimates from annular sums (arrays over bins)."""
    Hp = Syy / Stt
    H1 = Sty / Stt
    coh = np.abs(Sty) ** 2 / (Stt * Syy)
    return Hp, H1, np.clip(coh, 0.0, 1.0)


def summary_metrics(f, count, Stt, Syy, Sty):
    Hp, H1, coh = channel_spectra(Stt, Syy, Sty)
    return {
        'f_coh90': first_below(f, coh, 0.9),
        'f_coh50': first_below(f, coh, 0.5),
        'rho_lmmse': float(np.sum(Stt * coh) / np.sum(Stt)),
        'info_lower_bound_bits': float(-0.5 * np.sum(count * np.log2(np.clip(1.0 - coh, 1e-12, 1.0)))),
        'modes_coh50': float(np.sum(count[coh >= 0.5])),
    }


def crossover(f, r_db, f_min=100e3):
    """First frequency above f_min at which r_db changes sign (linear interpolation)."""
    i0 = int(np.searchsorted(f, f_min))
    s = np.sign(r_db[i0:])
    j = np.where(s[:-1] * s[1:] < 0)[0]
    if len(j) == 0:
        return float('nan')
    i = i0 + int(j[0])
    return float(f[i] + (f[i + 1] - f[i]) * r_db[i] / (r_db[i] - r_db[i + 1]))


def percentile_ci(samples, level=95.0):
    a = np.asarray(samples, dtype=float)
    a = a[np.isfinite(a)]
    if a.size == 0:  # limit beyond the evaluated band in every replicate
        return [float('nan'), float('nan')]
    lo, hi = np.percentile(a, [(100 - level) / 2, 100 - (100 - level) / 2])
    return [float(lo), float(hi)]


def dump_json(obj, path):
    """json.dump with non-finite numbers stored as null."""
    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (float, np.floating)):
            return float(o) if np.isfinite(o) else None
        if isinstance(o, np.integer):
            return int(o)
        return o
    with open(path, 'w') as fh:
        json.dump(clean(obj), fh, indent=1)
