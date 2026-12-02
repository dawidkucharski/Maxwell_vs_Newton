#!/usr/bin/env python3
"""Figures added or redrawn in the revision (main text and supplement).

Every curve, point and bar is read from the reports written by the r1_* audit
scripts (reports/r1_*.json, pipeline/outputs/r1/*.npz) and, for the roadmap
figure, from the gap-closure sweep of the original pipeline. The only curves
computed here are the two closed-form reference lines of the cross-spectral
figure, the squared incoherent OTF and the Gaussian tip filter of the main
text. The figures are drawn at the text width of the manuscript, so the font
sizes set below are the printed sizes. Output: pipeline/outputs/r1/figures/*.pdf.
"""
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import NullFormatter

import r1_common as rc

TW = 390 / 72          # text width of the manuscript (in)
plt.rcParams.update({
    'font.family': 'serif', 'mathtext.fontset': 'cm', 'font.size': 8.5, 'axes.labelsize': 8.5,
    'axes.titlesize': 9.0, 'legend.fontsize': 7.5, 'xtick.labelsize': 7.5, 'ytick.labelsize': 7.5,
    'axes.linewidth': 0.6, 'lines.linewidth': 1.3, 'xtick.direction': 'in', 'ytick.direction': 'in',
    'xtick.top': True, 'ytick.right': True, 'legend.frameon': False, 'legend.handlelength': 1.9,
    'legend.labelspacing': 0.35, 'legend.handletextpad': 0.5, 'legend.borderaxespad': 0.4,
    'hatch.linewidth': 0.6, 'pdf.fonttype': 42, 'figure.dpi': 150,
})
C = dict(sty='#0072B2', opt='#D55E00', ideal='#009E73', mid='#E69F00', ref='#444444', aux='#CC79A7')
TIP = dict(zip((0.5, 1.0, 2.0, 5.0, 10.0), plt.cm.plasma([0.0, 0.2, 0.4, 0.6, 0.8])))     # tip radius (um) -> colour
RED = '#C0392B'
OUT = rc.FIG
NPZ = os.path.join(rc.ROOT, 'pipeline', 'outputs', 'r1')
FLAB = r'spatial frequency $f$ (mm$^{-1}$)'


def J(name):
    with open(os.path.join(rc.REP, name + '.json')) as fh:
        return json.load(fh)


def new_fig(height):
    fig = plt.figure(figsize=(TW, height), layout='constrained')
    fig.get_layout_engine().set(w_pad=0.03, h_pad=0.04, wspace=0.05, hspace=0.06)
    return fig


def tag(ax, s, title=None):
    ax.set_title(s, loc='left', fontweight='bold', pad=4)
    if title:
        ax.set_title(title, loc='right', fontsize=8.0, pad=4)


def key(ax, handles, y=1.0, **kw):
    """Legend drawn in an otherwise empty cell of the grid."""
    ax.axis('off')
    leg = ax.legend(handles=handles, loc='upper left', bbox_to_anchor=(0.0, y), borderaxespad=0, alignment='left', **kw)
    ax.add_artist(leg)
    ax.legend_ = None      # several keys can share one cell
    return leg


def plain_ticks(axis, ticks):
    axis.set_ticks(ticks, [f'{t:g}' for t in ticks])
    axis.set_minor_formatter(NullFormatter())


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + '.pdf'))
    plt.close(fig)
    print('wrote', name)


def nz(v, default=np.nan):
    return default if v is None else v


def fig_cross_spectral():
    z = np.load(os.path.join(NPZ, 'cross_spectral_spectra.npz'))
    A = J('r1_cross_spectral_audit')
    f = z['f_mm']
    fig = new_fig(4.3)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.8, 1])
    ax = fig.add_subplot(gs[0, 0])
    s = np.clip(f / A['design']['optical_cutoff_mm'], 0, 1)
    otf = (2 / np.pi) * (np.arccos(s) - s * np.sqrt(1 - s ** 2))
    ax.semilogy(f, z['stylus_Hp'], color=C['sty'], label=r'stylus $H_P$')
    ax.semilogy(f, z['stylus_H1sq'], color=C['sty'], ls='--', label=r'stylus $|H_1|^2$')
    ax.semilogy(f, z['optical_Hp'], color=C['opt'], label=r'optical $H_P$')
    ax.semilogy(f, z['optical_H1sq'], color=C['opt'], ls='--', label=r'optical $|H_1|^2$')
    ax.semilogy(f, np.maximum(otf ** 2, 1e-12), color=C['ref'], lw=1.0, ls=':', label=r'$|H_\mathrm{optical}|^2$, Eq. (4)')
    ax.semilogy(f, np.exp(-4 * np.pi ** 2 * (2e-3) ** 2 * f ** 2), color=C['aux'], lw=1.0, ls='-.', label='Gaussian tip filter')
    ax.set_ylim(1e-4, 40); ax.set_xlim(0, 2560)
    ax.set_ylabel('power transfer'); ax.tick_params(labelbottom=False)
    tag(ax, '(a)')
    key(fig.add_subplot(gs[0, 1]), ax.get_legend_handles_labels()[0], y=0.96, title='Curves of panel (a)')

    ax = fig.add_subplot(gs[1, 0], sharex=ax)
    for k, c in (('stylus', C['sty']), ('optical', C['opt']), ('optical_ideal_unwrap', C['ideal'])):
        ax.fill_between(f, z[k + '_coh_lo'], z[k + '_coh_hi'], color=c, alpha=0.25, lw=0)
        ax.plot(f, z[k + '_coh'], color=c)
    for thr in (0.9, 0.5):
        ax.axhline(thr, color=C['ref'], lw=0.6, ls=':')
        ax.text(2535, thr + 0.012, fr'$\gamma^2={thr}$', ha='right', va='bottom', fontsize=7.5, color=C['ref'])
    ax.text(1500, 0.33, 'stylus', color=C['sty'], va='bottom')
    ax.text(45, 0.2, 'optical,\nas modelled', color=C['opt'], va='center', linespacing=1.15)
    ax.text(1880, 0.73, 'optical,\nerror-free\nunwrapping', color=C['ideal'], va='center', ha='right', linespacing=1.15)
    ax.set_xlim(0, 2560); ax.set_ylim(0, 1.04)
    ax.set_xlabel(FLAB); ax.set_ylabel(r'coherence $\gamma^2$')
    tag(ax, '(b)')

    ax = fig.add_subplot(gs[1, 1])
    lf = A['low_frequency_excess']
    x = np.arange(3)
    ax.bar(x - 0.2, lf['power_transfer_lowest_bins_without_mean_removal'], 0.38, color='white', edgecolor=C['sty'], hatch='////',
           lw=0.8, label='mean retained')
    ax.bar(x + 0.2, lf['power_transfer_lowest_bins_with_mean_removal'], 0.38, color=C['sty'], edgecolor=C['sty'], lw=0.8,
           label='mean removed')
    ax.axhline(1, color='k', lw=0.6)
    ax.set_xticks(x, [f'{b:.0f}' for b in lf['bin_centres_mm']])
    ax.set_xlabel(r'annulus centre (mm$^{-1}$)'); ax.set_ylabel(r'stylus power transfer $H_P$')
    ax.set_ylim(0, 5.6)
    ax.legend(loc='upper right')
    tag(ax, '(c)')
    save(fig, 'fig_r1_cross_spectral')


def fig_optical_validation():
    z = np.load(os.path.join(NPZ, 'optical_passband_curves.npz'))
    P = J('r1_optical_passband_validation')
    cols = {'080nm_50x': C['sty'], '160nm_50x': C['opt'], '240nm_50x': C['ideal']}
    fig = new_fig(4.4)
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 0.85])
    ax = fig.add_subplot(gs[0, 0])
    for smp in P['samples']:
        n = smp['sample']
        k = f'{n}__nominal_lambda_0.55__'
        f, sup = z[k + 'f'], z[k + 'supported'].astype(bool)
        ax.semilogy(f[sup], z[k + 'p_meas'][sup], color=cols[n], lw=1.0, label=f"{smp['bpra_cell_size_nm']:.0f} nm features")
        ax.semilogy(f[sup], z[k + 'p_model'][sup], color='k', lw=0.8, ls='--')
    ax.plot([], [], color='k', lw=0.8, ls='--', label='model, nominal cutoff')
    ax.set_xlabel(r'spatial frequency ($\mu$m$^{-1}$)'); ax.set_ylabel(r'PSD (nm$^2\,\mu$m$^2$)')
    ax.set_xlim(0, 2.05); ax.legend(loc='lower left')
    tag(ax, '(a)')

    ax = fig.add_subplot(gs[0, 1])
    for smp in P['samples']:
        n = smp['sample']
        k = f'{n}__nominal_lambda_0.55__'
        f, sup = z[k + 'f'], z[k + 'supported'].astype(bool)
        ax.plot(f[sup], z[k + 'itf2_meas'][sup], color=cols[n], lw=0.7)
    k = '160nm_50x__nominal_lambda_0.55__'
    ax.plot(z[k + 'f'], z[k + 'itf2_model'], color='k', lw=1.2, ls='--', label=r'model, $\lambda=0.55\,\mu$m')
    k2 = '160nm_50x__nominal_lambda_file__'
    ax.plot(z[k2 + 'f'], z[k2 + 'itf2_model'], color=C['ref'], lw=1.2, ls=':', label=r'model, $\lambda=0.65\,\mu$m')
    ax.set_xlabel(r'spatial frequency ($\mu$m$^{-1}$)'); ax.set_ylabel('squared transfer function')
    ax.set_xlim(0, 2.05); ax.set_ylim(0, 1.15); ax.legend(loc='upper right')
    tag(ax, '(b)')

    ax = fig.add_subplot(gs[1, :])
    ax.axhspan(-1, 1, color='0.9', lw=0)
    for smp in P['samples']:
        n = smp['sample']
        fc = smp['nominal_lambda_0.55']['cutoff_per_um']
        for kk, ls, lw in ((f'{n}__nominal_lambda_0.55__', '-', 0.9), (f'{n}__nominal_lambda_file__', ':', 0.8)):
            f, sup = z[kk + 'f'], z[kk + 'supported'].astype(bool)
            ax.plot(f[sup] / fc, z[kk + 'r_db'][sup], color=cols[n], lw=lw, ls=ls)
    ax.axhline(0, color='k', lw=0.5)
    ax.set_xlabel('frequency / nominal cutoff'); ax.set_ylabel('measured $-$ model (dB)')
    ax.set_xlim(0, 1.0); ax.set_ylim(-6, 15)
    h = [Line2D([], [], color='0.3', lw=0.9, label=r'model with $\lambda=0.55\,\mu$m (nominal)'),
         Line2D([], [], color='0.3', lw=0.8, ls=':', label=r'model with $\lambda=0.65\,\mu$m (data files)')]
    ax.legend(handles=h, loc='upper left')
    tag(ax, '(c)')
    save(fig, 'fig_r1_optical_validation')


def fig_linearity():
    L = J('r1_stylus_linearity')
    cs = [c for c in L['cases'] if c.get('resolved', True)]
    tips = sorted({c['tip_radius_um'] for c in cs})
    tcol = {t: TIP[t] for t in tips}
    ms = 5.0
    fig = new_fig(4.5)
    gs = fig.add_gridspec(2, 2)
    axs = [fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, 0])]
    for c in cs:
        x = c['tip_radius_times_rms_curvature']
        bad = c['fraction_slopes_above_cap_limit'] > 0.01
        kw = dict(marker='s' if bad else 'o', ms=ms, mew=1.0, color=tcol[c['tip_radius_um']],
                  mfc='none' if c['hurst'] < 0.5 else tcol[c['tip_radius_um']], ls='none')
        axs[0].loglog(x, c['nonlinear_variance_fraction'], **kw)
        axs[2].loglog(x, c['levelled_rmse_over_sigma'], **kw)
        if c['f_coh90_mm'] is not None and c['f_coh90_mm'] > 10.5:   # 10 = below 0.9 already in the lowest annulus
            axs[1].loglog(x, c['f_coh90_mm'], **kw)
    fit = L['collapse_nonlinear_fraction_vs_r_kappa']
    xx = np.array(fit['r_kappa_range'])
    axs[0].loglog(xx, 10 ** (fit['intercept'] + fit['slope'] * np.log10(xx)), color='k', lw=0.9, ls='--')
    base = [c for c in cs if c['tip_radius_um'] == 2.0 and c['sigma_nm'] == 50.0 and c['hurst'] == 0.7][0]
    for ax, t in zip(axs, ('(a)', '(b)', '(c)')):
        ax.axvline(base['tip_radius_times_rms_curvature'], color=C['ref'], lw=0.7, ls=':')
        ax.set_xlabel(r'dimensionless curvature $r_{\mathrm{tip}}\,\kappa_{\mathrm{rms}}$')
        ax.set_xlim(0.09, 80); plain_ticks(ax.xaxis, [0.1, 1, 10])
        tag(ax, t)
    axs[0].set_ylabel(r'nonlinear variance fraction $1-\rho_\gamma$'); plain_ticks(axs[0].yaxis, [0.001, 0.01, 0.1, 1])
    axs[1].set_ylabel(r'coherence limit $f_{0.9}$ (mm$^{-1}$)'); plain_ticks(axs[1].yaxis, [100, 200, 500, 1000, 2000])
    axs[2].set_ylabel(r'levelled RMSE / $\sigma$'); plain_ticks(axs[2].yaxis, [0.05, 0.1, 0.2, 0.5, 1])
    h = [Line2D([], [], marker='o', ls='none', ms=ms, color=tcol[t], label=fr'$r_{{\mathrm{{tip}}}}={t:g}\,\mu$m') for t in tips]
    h += [Line2D([], [], marker='o', ls='none', ms=ms, color='k', label=r'$H=0.7$'),
          Line2D([], [], marker='o', ls='none', ms=ms, mew=1.0, color='k', mfc='none', label=r'$H=0.3$'),
          Line2D([], [], marker='s', ls='none', ms=ms, mew=1.0, color='k', mfc='none',
                 label='more than 1 % of slopes\nbeyond the tip flank'),
          Line2D([], [], color='k', lw=0.9, ls='--', label='power-law fit, panel (a)'),
          Line2D([], [], color=C['ref'], lw=0.7, ls=':', label='baseline surface')]
    key(fig.add_subplot(gs[1, 1]), h, y=0.96, labelspacing=0.55)
    save(fig, 'fig_r1_linearity')


def fig_equivalence():
    A, B = J('r1_cross_spectral_audit'), J('r1_cross_spectral_audit_independent_ensemble')
    z = np.load(os.path.join(NPZ, 'cross_spectral_spectra.npz'))
    zb = np.load(os.path.join(NPZ, 'cross_spectral_spectra_independent_ensemble.npz'))
    f = z['f_mm']
    pa, pb = A['pairs']['stylus|optical'], B['pairs']['stylus|optical']
    fig = new_fig(2.8)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.65, 1])
    ax = fig.add_subplot(gs[0, 0])
    ax.axhspan(-3, 3, color='0.9', lw=0)
    ax.fill_between(f, z['stylus__optical_psd_ratio_db_lo'], z['stylus__optical_psd_ratio_db_hi'], color=C['sty'], alpha=0.3, lw=0)
    ax.plot(f, z['stylus__optical_psd_ratio_db'], color=C['sty'], label='ensemble 1 (seeds 100\u2013129)')
    ax.plot(f, zb['stylus__optical_psd_ratio_db'], color=C['opt'], ls='--', lw=1.1, label='ensemble 2 (seeds 200\u2013229)')
    ax.axhline(0, color='k', lw=0.5)
    for v, lab in ((pa['f_cross'], r'$f_\mathrm{cross}$'), (pa['f_psd_3dB'], r'$f_\mathrm{eq}(3\,\mathrm{dB})$')):
        ax.axvline(v, ymin=0.3, color=C['ref'], lw=0.7, ls=':')      # stops above the legend
        ax.text(v + 20, 9.4, lab, fontsize=8.0, rotation=90, va='top')
    ax.set_xlim(0, 1600); ax.set_ylim(-14, 10)
    ax.set_xlabel(FLAB); ax.set_ylabel('PSD ratio, stylus/optical (dB)')
    ax.legend(loc='lower left')
    tag(ax, '(a)')

    ax = fig.add_subplot(gs[0, 1])
    rng = np.random.RandomState(3)
    for i, (p, c) in enumerate(((pa, C['sty']), (pb, C['opt']))):
        v = np.array([q for q in p['f_cross_per_realisation']['values'] if q is not None])
        ax.plot(i + 0.14 * (rng.rand(len(v)) - 0.5) - 0.2, v, 'o', ms=3.0, mew=0, color=c, alpha=0.7)
        lo, hi = p['f_cross_ci95']
        ax.errorbar([i + 0.2], [p['f_cross']], yerr=[[p['f_cross'] - lo], [hi - p['f_cross']]], color='k', marker='s', ms=4.5,
                    capsize=3, lw=1.0)
    ax.set_xticks([0, 1], ['ensemble 1', 'ensemble 2']); ax.set_xlim(-0.6, 1.6)
    ax.set_ylabel(r'crossover frequency (mm$^{-1}$)'); ax.set_ylim(0, 1300)
    h = [Line2D([], [], marker='o', ls='none', ms=3.5, color='0.4', label='single realisations'),
         Line2D([], [], marker='s', ls='-', ms=4.5, color='k', lw=1.0, label='ensemble estimate,\n95 % interval')]
    ax.legend(handles=h, loc='upper left', handlelength=1.4)
    tag(ax, '(b)')
    save(fig, 'fig_r1_equivalence')


def fig_directional():
    G = J('r1_surface_class_audit')
    fig = new_fig(2.75)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.5, 1])
    panels = (
        ('(a)', 'isotropic surface', G['instrument_anisotropy']['channels'],
         [('stylus_lines_0.2um', 'stylus\n0.2 $\\mu$m'), ('stylus_lines_1um', 'stylus\n1 $\\mu$m'), ('stylus_lines_2um', 'stylus\n2 $\\mu$m'),
          ('optical_row_unwrap', 'optical\nrow-wise'), ('optical_ideal_unwrap', 'optical\nerror-\nfree')],
         (r'along $f_x$ (scan axis)', r'along $f_y$'), 'channel (stylus: scan-line spacing)'),
        ('(b)', 'ground-type surface', G['directional_ground']['channels'],
         [('stylus', 'stylus'), ('optical', 'optical\nas\nmodelled'), ('optical_ideal_unwrap', 'optical\nerror-\nfree')],
         (r'across the lay ($f_x$)', r'along the lay ($f_y$)'), 'channel'))
    for i, (t, title, src, names, labs, xlab) in enumerate(panels):
        ax = fig.add_subplot(gs[0, i])
        x = np.arange(len(names))
        ax.bar(x - 0.2, [nz(src[k]['f_coh50_x']) for k, _ in names], 0.38, color=C['sty'], label=labs[0])
        ax.bar(x + 0.2, [nz(src[k]['f_coh50_y']) for k, _ in names], 0.38, color=C['mid'], label=labs[1])
        ax.set_xticks(x, [n for _, n in names], linespacing=1.1)
        ax.tick_params(axis='x', length=0, top=False)
        ax.set_ylim(0, 2700); ax.legend(loc='upper left'); ax.set_xlabel(xlab)
        tag(ax, t, title)
        if i == 0:
            ax.set_ylabel(r'coherence limit $f_{0.5}$ (mm$^{-1}$)')
    save(fig, 'fig_r1_directional')


def fig_roadmap():
    with open(os.path.join(rc.ROOT, 'pipeline', 'outputs', 'iter01', 'gap_closure', 'gap_closure_sweep.json')) as fh:
        res = json.load(fh)['results']
    R = J('r1_roadmap_residual_check')['optimum']
    at550 = [r for r in res if abs(r['wavelength_nm'] - 550.0) < 1.0]
    nms = sorted({r['noise_mult'] for r in res})
    nas = sorted({r['NA'] for r in res})
    cmap = ListedColormap(plt.cm.viridis(np.linspace(0, 0.95, len(nms))))
    fig = new_fig(4.7)
    top, bot = fig.subfigures(2, 1, height_ratios=[2.5, 2.2])
    gs = top.add_gridspec(1, 2, width_ratios=[1.15, 1])
    ax = top.add_subplot(gs[0, 0])
    for i, nm in enumerate(nms):
        sub = sorted((r for r in at550 if r['noise_mult'] == nm), key=lambda r: r['NA'])
        ax.plot([r['NA'] for r in sub], [100 * r['eq_union'] for r in sub], 'o-', color=cmap(i), ms=3.5,
                lw=2.2 if nm == 1.0 else 1.1, zorder=3 if nm == 1.0 else 2)
    h = [Line2D([], [], color=cmap(nms.index(1.0)), lw=2.2, marker='o', ms=3.5, label='baseline noise (1\u00d7)'),
         ax.axhline(11.5, color=RED, ls='--', lw=1.0, label='ensemble baseline, 11.5 %'),   # n = 30, N = 512 (main text)
         ax.axhline(50.0, color='0.45', ls=':', lw=1.0, label='50 % equivalence')]
    ax.set_xlabel('numerical aperture NA'); ax.set_ylabel('equivalence fraction (%)')
    ax.set_xlim(0.27, 0.93); ax.set_ylim(0, 125); ax.set_xticks([0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    ax.legend(handles=h, loc='upper left')
    cb = top.colorbar(plt.cm.ScalarMappable(norm=BoundaryNorm(np.arange(len(nms) + 1) - 0.5, cmap.N), cmap=cmap), ax=ax,
                      ticks=range(len(nms)), pad=0.02, aspect=26)
    cb.set_ticklabels([f'{nm:g}' for nm in nms]); cb.ax.tick_params(length=0)
    cb.set_label('noise multiplier')
    tag(ax, '(a)', r'$\lambda$ = 550 nm')

    ax = top.add_subplot(gs[0, 1])
    tcol = {50: C['sty'], 60: C['mid'], 70: C['ideal']}
    for target, ms, lw in ((50, 7.0, 2.8), (60, 5.2, 1.9), (70, 3.4, 1.0)):
        win = []
        for na in nas:
            q = sorted(r['noise_mult'] for r in at550 if abs(r['NA'] - na) < 1e-3 and 100 * r['eq_union'] > target)
            if q:
                win.append((na, q[0], q[-1]))
        if win:
            na_, lo, hi = zip(*win)
            ax.plot(na_, hi, 's-', color=tcol[target], ms=ms, lw=lw, label=f'{target} %')
            if len(win) > 1:
                ax.plot(na_, lo, 'o--', color=tcol[target], ms=3.6, lw=1.1)
    for lo, hi, c, a in ((0.005, 0.1, 'green', 0.12), (0.1, 1.0, 'orange', 0.10), (1.0, 50.0, 'red', 0.10)):
        ax.axhspan(lo, hi, color=c, alpha=a, lw=0, zorder=0)
    ax.axhline(1.0, color=RED, ls='--', lw=1.0)
    it = dict(fontsize=7.5, style='italic', ha='left')
    ax.text(0.285, 1.12, 'current baseline (1\u00d7)', color=RED, va='bottom', **it)
    ax.text(0.285, 3.6, 'above baseline', color=RED, va='center', **it)
    ax.text(0.285, 0.32, 'challenging\n(long integration)', color='#B9770E', va='center', linespacing=1.15, **it)
    ax.text(0.285, 0.0062, 'achievable\n(cooled sCMOS,\nbrighter source)', color='#1E8449', va='bottom', linespacing=1.15, **it)
    ax.set_yscale('log'); ax.set_xlim(0.27, 0.93); ax.set_ylim(0.005, 50)
    plain_ticks(ax.yaxis, [0.01, 0.1, 1, 10]); ax.set_xticks([0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    ax.set_xlabel('numerical aperture NA'); ax.set_ylabel('tolerable noise multiplier')
    ax.legend(loc='upper right', ncol=3, columnspacing=0.8, handlelength=1.5, handletextpad=0.3, title='equivalence target',
              title_fontsize=7.5)
    tag(ax, '(b)', r'$\lambda$ = 550 nm')

    ax = bot.add_axes([0.005, 0.02, 0.99, 0.87])
    ax.axis('off')
    ax.add_patch(FancyBboxPatch((0.0, 0.0), 1.0, 1.0, transform=ax.transAxes, boxstyle='round,pad=0,rounding_size=0.02',
                                fc='#FCFBEF', ec='#C8C8A0', lw=0.6))
    bot.text(0.005, 0.945, '(c)  Four improvements to close the gap', fontweight='bold', fontsize=9.0, va='center')
    fs = 7.8
    lh = 1.3 * fs

    def put(x, y, s, **kw):      # offsets in points from the top-left corner of the box
        ax.annotate(s, (0, 1), xycoords='axes fraction', xytext=(x, -y), textcoords='offset points', va='top', fontsize=fs,
                    linespacing=1.3, **kw)

    items = (
        (10, 9, '1.', 'Reduce optical noise floor\n(10\u00d7 sweep optimum)',
         'Cooled sCMOS, brighter LED/laser,\nmulti-frame averaging ($\\sqrt{N}$ gain)\n$\\rightarrow$ Single most impactful change'),
        (10, 9 + 5 * lh + 7, '2.', 'Increase NA to 0.7\u20130.9',
         'High-NA Mirau objectives (NA 0.8)\n$\\rightarrow$ $f_c$ from 2000 to 2909 mm$^{-1}$ ($2\\mathrm{NA}/\\lambda$)'),
        (198, 9, '3.', 'Shorter $\\lambda$ = 400\u2013450 nm',
         'Blue LED / diode laser\n$\\rightarrow$ $f_c$ reaches 4000 mm$^{-1}$\n(NA 0.8, $\\lambda$ = 400 nm)'),
        (198, 9 + 4 * lh + 7, '4.', '2D phase unwrapping',
         'Quality-guided or temporal PSI\n$\\rightarrow$ 1 % $\\rightarrow$ 0.1 % error rate'))
    for x, y, num, head, body in items:
        put(x, y, num, fontweight='bold')
        put(x + 13, y, head, fontweight='bold')
        put(x + 13, y + lh * (head.count('\n') + 1), body)
    best = max(res, key=lambda r: r['eq_union'])
    put(10, 9 + 8 * lh + 16, f"11.5 % $\\rightarrow$ {100 * best['eq_union']:.1f} % equivalence within the sweep; "
        f"{100 * R['share_of_non_equivalent_above_640_mm']:.0f} % of the\nresidual {100 * (1 - best['eq_union']):.1f} % "
        'lies above 640 mm$^{-1}$', fontweight='bold')
    save(fig, 'fig_r1_roadmap')


def fig_scaling():
    S = J('r1_scaling_reanalysis')['resolved_sweep']
    rec = S['records']
    g = lambda k: np.array([q[k] for q in rec], float)  # noqa: E731
    r, na, H, sg = g('tip_radius'), g('na'), g('hurst_exponent'), g('rms_roughness')
    es, eo, ei = g('rmse_stylus_levelled') * 1e9, g('rmse_optical_levelled') * 1e9, g('rmse_optical_ideal_unwrap') * 1e9
    co = S['stylus_regression_log10']['coef']
    pred = 10 ** (co['const'] + co['log_r_tip'] * np.log10(r) + co['log_sigma'] * np.log10(sg) + co['H'] * H) * 1e9
    ms = 3.2
    fig = new_fig(4.5)
    gs = fig.add_gridspec(2, 2)
    tips = sorted(set(r)); tcol = {t: TIP[round(t * 1e6, 3)] for t in tips}
    ax = fig.add_subplot(gs[0, 0])
    for t in tips:
        m = r == t
        ax.loglog(pred[m], es[m], 'o', ms=ms, mew=0, color=tcol[t])
    lim = [0.5, 60]
    ax.loglog(lim, lim, color='k', lw=0.7)
    ax.set_xlim(lim); ax.set_ylim(lim); plain_ticks(ax.xaxis, [1, 2, 5, 10, 20, 50]); plain_ticks(ax.yaxis, [1, 2, 5, 10, 20, 50])
    ax.set_xlabel(r'fitted $c\,r_{\mathrm{tip}}^{a}\sigma^{b}10^{dH}$ (nm)'); ax.set_ylabel('stylus levelled RMSE (nm)')
    tag(ax, '(a)')

    ax = fig.add_subplot(gs[0, 1])
    sig_nm = sg * 1e9
    jit = 1 + 0.07 * (np.random.RandomState(1).rand(len(sg)) - 0.5)
    for e, c, shift in ((eo, C['opt'], 0.86), (ei, C['ideal'], 1.0), (es, C['sty'], 1.0 / 0.86)):      # channels side by side
        ax.loglog(sig_nm * jit * shift, e, 'o', ms=ms, mew=0, color=c, alpha=0.75)
    ax.set_xlabel(r'RMS roughness $\sigma$ (nm)'); ax.set_ylabel('levelled RMSE (nm)')
    sv = sorted(set(np.round(sig_nm, 6)))
    ax.set_xlim(7, 70); plain_ticks(ax.xaxis, sv); plain_ticks(ax.yaxis, [1, 2, 5, 10, 20, 50])
    tag(ax, '(b)')

    ax = fig.add_subplot(gs[1, 0])
    xr = np.pi * na * r / rc.baseline_params().wavelength        # cutoff ratio as defined in the original sweep
    scol = dict(zip(sv, ('0.68', '0.40', '0.0')))
    for v in sv:
        m = np.isclose(sig_nm, v)
        ax.loglog(xr[m], (es / eo)[m], 'o', ms=ms, mew=0, color=scol[v])
    ax.set_xlabel(r'cutoff ratio $f_{c,\mathrm{opt}}/f_{c,\mathrm{stylus}}$'); ax.set_ylabel('RMSE ratio, stylus/optical')
    plain_ticks(ax.xaxis, [0.5, 1, 2, 5, 10, 20]); plain_ticks(ax.yaxis, [0.02, 0.05, 0.1, 0.2, 0.5, 1])
    tag(ax, '(c)')

    dot = lambda c, lab: Line2D([], [], marker='o', ls='none', ms=4.5, mew=0, color=c, label=lab)  # noqa: E731
    kax = fig.add_subplot(gs[1, 1])
    key(kax, [dot(tcol[t], fr'{t * 1e6:g} $\mu$m') for t in tips], y=0.97, ncol=2, columnspacing=1.2,
        title=r'(a) tip radius $r_{\mathrm{tip}}$')
    key(kax, [dot(C['opt'], 'optical, as modelled'), dot(C['ideal'], 'optical, error-free unwrapping'), dot(C['sty'], 'stylus')],
        y=0.60, title='(b) channel')
    key(kax, [dot(scol[v], f'{v:g} nm') for v in sv], y=0.25, ncol=3, columnspacing=1.0, handletextpad=0.1,
        title=r'(c) RMS roughness $\sigma$')
    save(fig, 'fig_r1_scaling')


def fig_si_convergence():
    Cv = J('r1_convergence_audit')['levels']
    z = np.load(os.path.join(NPZ, 'cross_spectral_spectra.npz'))
    f = z['f_mm']
    ref = [c['refinement'] for c in Cv]
    fig = new_fig(4.5)
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.2])
    ax = fig.add_subplot(gs[0, 0])
    ax.plot(ref, [c['piston_offset_nm'] for c in Cv], 'o-', ms=5, color=C['mid'], label='mean-height offset')
    ax.plot(ref, [c['levelled_rmse_nm'] for c in Cv], 's-', ms=5, color=C['sty'], label='levelled RMSE')
    ax.set_ylabel('offset and RMSE (nm)'); ax.set_ylim(7, 13.5); ax.legend(loc='lower right')
    axb = fig.add_subplot(gs[0, 1])
    axb.plot(ref, [c['f_coh90_mm'] for c in Cv], 'o-', ms=5, color=C['sty'], label=r'$f_{0.9}$')
    axb.plot(ref, [c['f_coh50_mm'] for c in Cv], 's-', ms=5, color=C['opt'], label=r'$f_{0.5}$')
    axb.set_ylabel(r'coherence limit (mm$^{-1}$)'); axb.set_ylim(0, 1500); axb.legend(loc='center right')
    for a, t in ((ax, '(a)'), (axb, '(b)')):
        a.set_xscale('log', base=2); plain_ticks(a.xaxis, ref)
        a.set_xlabel('refinement of the dilation grid'); tag(a, t)

    ax = fig.add_subplot(gs[1, :])
    for k, c, ls, lab in (('stylus_submitted', C['opt'], '-', 'original raster step'),
                          ('stylus_submitted_registered', C['mid'], '-', 'the same, registered'),
                          ('stylus', C['sty'], '-', 'refined grid, exact positions'), ('stylus_tip', 'k', ':', 'tip dilation only')):
        ax.plot(f, z[k + '_coh'], color=c, ls=ls, label=lab)
    for thr, x, ha in ((0.9, 2535, 'right'), (0.5, 30, 'left')):
        ax.axhline(thr, color=C['ref'], lw=0.6, ls=':')
        ax.text(x, thr + 0.012, fr'$\gamma^2={thr}$', ha=ha, va='bottom', fontsize=7.5, color=C['ref'])
    ax.set_xlim(0, 2560); ax.set_ylim(0, 1.04)
    ax.set_xlabel(FLAB); ax.set_ylabel(r'stylus coherence $\gamma^2$')
    ax.legend(loc='upper right', bbox_to_anchor=(1.0, 0.87), labelspacing=0.25)
    tag(ax, '(c)')
    save(fig, 'figS_r1_convergence')


def fig_si_classes():
    G = J('r1_surface_class_audit')['classes']
    order = [('gaussian_self_affine', 'self-affine'), ('ground', 'ground'), ('turned', 'turned'),
             ('laser_textured', 'laser-textured'), ('periodic_grating', 'grating'), ('biological_like', 'biological-like')]
    chans = [('stylus', C['sty'], 'stylus'), ('optical', C['opt'], 'optical, as modelled'),
             ('optical_ideal_unwrap', C['ideal'], 'optical, error-free unwrapping')]
    x = np.arange(len(order))
    fig = new_fig(4.2)
    gs = fig.add_gridspec(2, 1)
    axs = [fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[1, 0])]
    for i, (k, c, lab) in enumerate(chans):
        axs[0].bar(x + (i - 1) * 0.27, [G[n]['channels'][k]['rmse_over_sigma'] for n, _ in order], 0.25, color=c, label=lab)
        v = np.array([1 - G[n]['channels'][k]['rho_all'] for n, _ in order])
        axs[1].bar(x + (i - 1) * 0.27, np.maximum(v, 1.3e-7), 0.25, color=c)
        for xi in x[v < 1e-7]:
            axs[1].text(xi + (i - 1) * 0.27, 1.8e-7, r'$<10^{-7}$', rotation=90, ha='center', va='bottom', fontsize=7.5, color=c)
    axs[0].set_ylabel(r'levelled RMSE / $\sigma$'); axs[0].set_ylim(0, 1.0)
    axs[0].legend(loc='upper center', ncol=3, columnspacing=1.2, handlelength=1.3)
    axs[1].set_ylabel('unrecovered variance\n' r'fraction $1-\rho_\gamma$'); axs[1].set_yscale('log'); axs[1].set_ylim(1e-7, 1)
    for ax, t in zip(axs, ('(a)', '(b)')):
        ax.set_xticks(x, [n for _, n in order]); ax.tick_params(axis='x', length=0, top=False); tag(ax, t)
    axs[0].tick_params(labelbottom=False)
    fig.align_ylabels(axs)
    save(fig, 'figS_r1_surface_classes')


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        os.remove(os.path.join(OUT, old))
    fig_cross_spectral(); fig_optical_validation(); fig_linearity(); fig_equivalence(); fig_directional()
    fig_roadmap(); fig_scaling(); fig_si_convergence(); fig_si_classes()
