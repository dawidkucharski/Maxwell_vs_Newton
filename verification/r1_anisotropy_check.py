#!/usr/bin/env python3
"""Revision audit J: what the anisotropy degree of the main text responds to.

The anisotropy degree alpha (second-moment tensor of the PSD-ratio transfer
function, pipeline/block5_discovery_engine.py) is evaluated with the pipeline's
own estimator for the 30 baseline realisations (seeds 100-129) and for three
stylus variants: the pipeline channel (tip dilation + raster step), tip
dilation without the raster step, and the true surface with the additive noise
only. The comparison shows how much of alpha_s is associated with the raster
step. The optical value of the pipeline is reported for reference.

Writes reports/r1_anisotropy_check.json.
"""
import contextlib
import copy
import io
import os

import numpy as np

import r1_common as rc
import block4_physics_simulator as b4
import block5_discovery_engine as b5

SEEDS = list(range(100, 130))


def alpha(res):
    return b5.compute_anisotropy_tensor(b5.compute_transfer_functions(res), res)


def main():
    p = rc.baseline_params()
    rows = []
    for sd in SEEDS:
        with contextlib.redirect_stdout(io.StringIO()):
            res = b4.run_simulation(p, seed=sd)
        a = alpha(res)
        tip = copy.copy(res)
        tip.h_stylus = rc.stylus_channel(res.h_true, p, raster='none', refine=1)
        ident = copy.copy(res)
        ident.h_stylus = res.h_true + np.random.RandomState(7).randn(*res.h_true.shape) * p.rms_roughness * 1e-3
        rows.append(dict(seed=sd, stylus_pipeline=a.stylus['anisotropy_degree'], optical_pipeline=a.optical['anisotropy_degree'],
                         stylus_tip_only=alpha(tip).stylus['anisotropy_degree'],
                         identity_plus_noise=alpha(ident).stylus['anisotropy_degree']))
        print(rows[-1], flush=True)
    out = dict(design=dict(seeds=[SEEDS[0], SEEDS[-1]], n=len(SEEDS), estimator='pipeline/block5_discovery_engine.py'), records=rows)
    for k in ('stylus_pipeline', 'stylus_tip_only', 'identity_plus_noise', 'optical_pipeline'):
        v = np.array([r[k] for r in rows])
        out[k] = dict(mean=float(v.mean()), sd=float(v.std(ddof=1)))
        print(f'{k:22s} {v.mean():.4f} +- {v.std(ddof=1):.4f}')
    rc.dump_json(out, os.path.join(rc.REP, 'r1_anisotropy_check.json'))


if __name__ == '__main__':
    main()
