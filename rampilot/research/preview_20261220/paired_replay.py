"""Recorded-input benchmark, independent of the closed-loop sensitivity study."""
from pathlib import Path
import csv
import numpy as np
from response_forecast import DT, adapt, forecast, identify, trace

ROOT = Path(__file__).resolve().parent
H = (3, 5, 10, 20, 30)
# Never use bend labels to select a fit. AM and PM are separate drives.
SPLITS = {"dec": (47985, 48017), "am": (1020, 1140), "pm": (20717, 21017),
          "bend": (0, 132)}


def eligible(x):
    return ((x[:, 8] == 1) & (x[:, 9] == 0) & (x[:, 11] == 0) &
            (x[:, 13] == 0) & (x[:, 20] == 0) & (x[:, 10] > 20))


def fit_reference(data):
    a = data['am']
    a = a[(a[:, 0] >= 960) & (a[:, 0] < 1020)]
    if not eligible(a).all():
        raise ValueError("reference includes non-autonomous samples")
    return identify(trace(a), '466 first minute')


def evaluate(x, start, end, prior):
    # Score the future separately. Invalid target intervals exclude ALL models.
    a = trace(x)
    t = a[:, 0]
    valid = eligible(x)
    samples = []
    for i in range(300, len(a)-30, 5):
        if not start <= t[i] < end-3 or not valid[i-300:i+1].all():
            continue
        old = a[i-300:i+1]
        now = t[i]
        adaptive = adapt(old, now, prior)
        f = lambda m, **kw: forecast(old, now, m, **kw)['path']
        zero = np.zeros((30, 3))
        const = zero.copy()
        const[:, 2] = a[i, 4]
        const[:, 1] = const[:, 2] * DT * np.arange(1, 31)
        const[:, 0] = np.cumsum(DT*a[i, 1]*np.sin(const[:, 1]-.5*DT*a[i, 4]))
        # Use only the current request, never future controller output.
        paths = dict(zero_rotation=zero, constant_yaw=const,
                     request_hold=f(prior, hold=x[i, 7]), sent_hold=f(prior),
                     adaptive=f(adaptive))
        # Negate no additional yaw here. A straight tangent has zero curvature.
        if not valid[i:i+31].all() or np.max(np.diff(t[i:i+31])) > .135:
            continue
        y = a[i:i+31, 4]
        intervals = np.diff(t[i:i+31])
        heading = np.cumsum(.5*(y[1:]+y[:-1])*intervals)
        offset = np.cumsum(a[i:i+30, 1]*intervals*np.sin(.5*(heading+np.r_[0, heading[:-1]])))
        truth = np.column_stack((offset, heading, y[1:]))
        for name, path in paths.items():
            for h in H:
                samples.append((name, h, now, *(path[h-1]-truth[h-1])))
    return samples


def summarize(samples):
    for name in sorted({s[0] for s in samples}):
        for h in H:
            z = np.array([s[2:] for s in samples if s[:2] == (name, h)])
            errors = z[:, 1:] * [100, 180/np.pi, 180/np.pi]
            rms = np.sqrt(np.mean(errors**2, axis=0))
            blocks = (z[:, 0]-z[0, 0])//15
            br = [np.sqrt(np.mean(errors[blocks == b, 0]**2)) for b in np.unique(blocks)]
            yield [name, h*DT, len(z), *rms, np.max(abs(errors[:, 0])), min(br), max(br)]


if __name__ == '__main__':
    data = dict(np.load(ROOT/'controller/traces.npz'))
    prior = fit_reference(data)
    print(prior)
    with open('forecast_results.csv', 'w', newline='') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow('split model seconds n tangent_cm heading_deg yaw_deg_s worst_cm block_min_cm block_max_cm'.split())
        for key, (a, b) in SPLITS.items():
            scores = evaluate(data[key], a, b, prior)
            for row in summarize(scores):
                writer.writerow([key, row[0], *np.round(row[1:], 5)])
                if row[1] == 1:
                    print(key, row[0], row[2], np.round(row[3:6], 3))
