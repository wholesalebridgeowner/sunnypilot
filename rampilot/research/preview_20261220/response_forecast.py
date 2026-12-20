"""Offline response identification. No bus, network, vehicle or control interface.

Rows use seconds, m/s, left-positive normalised sent torque, wheel-derived
lateral acceleration (m/s²), yaw (rad/s), and roll (rad). A model predicts
incremental response relative to the trim already reaching the plant.
"""
from dataclasses import dataclass
import numpy as np
from shadow_preview import pending_motion, compare_preview

DT = .1


@dataclass(frozen=True)
class Response:
    delay: int
    gain: float
    wheel_tau: float
    yaw_tau: float
    yaw_lag: int
    coupling: float
    samples: int
    source: str


def trace(x):
    """Columns in controller/traces.npz. Pose yaw already has left positive."""
    return np.column_stack((x[:, 0], x[:, 10], x[:, 16], -x[:, 2], x[:, 17], x[:, 14]))


def identify(history, source):
    """Fit stable two-stage first-order responses, with intercept and bank nuisance.

    Lag counts input intervals before the first state update. Closed-loop
    associations, not estimates of isolated actuator dead time.
    """
    t, v, u, w, yaw, roll = np.asarray(history, float).T
    if (len(t) < 100 or not np.isfinite(history).all() or
            np.max(abs(np.diff(t) - DT)) > .035 or min(v) < 10 or np.std(u) < .005):
        raise ValueError("need continuous excited history")
    y = yaw * v
    def stage(x, target, delays, gains):
        best = None
        j = np.arange(10, len(t)-1)
        for lag in delays:
            for tau in (.08, .15, .25, .4, .65, 1.):
                a = -np.expm1(-DT/tau)
                # Fit the increment. No forward labels after the training cutoff.
                residual = target[j+1] - (1-a)*target[j]
                m = np.column_stack((x[j-lag], roll[j], np.ones(len(j))))
                beta = np.linalg.lstsq(a*m, residual, rcond=None)[0]
                g = float(np.clip(beta[0], *gains))
                # Refit nuisance terms after bounding the gain.
                r = residual - a*g*m[:, 0]
                err = r - m[:, 1:] @ np.linalg.lstsq(m[:, 1:], r, rcond=None)[0]
                item = (np.mean(err**2), lag, g, tau)
                if best is None or item < best:
                    best = item
        return best[1:]
    delay, gain, wheel_tau = stage(u, w, range(9), (.05, 4.))
    lag, coupling, tau = stage(w, y, range(4), (.1, 2.))
    return Response(delay, gain, wheel_tau, tau, lag, coupling, len(t), source)


def history_at(rows, now):
    """Select a prefix before any validation or estimation of signal values."""
    if not np.isfinite(now):
        raise ValueError("invalid origin")
    a = np.asarray(rows, float)
    h = a[a[:, 0] <= now]
    if len(h) < 11 or not np.isfinite(h[-11:]).all():
        raise ValueError("missing history")
    h = h[-11:]
    if (now-h[-1, 0] > .12 or np.max(abs(np.diff(h[:, 0])-DT)) > .035
            or min(h[:, 1]) < 10 or np.max(abs(h[:, 2])) > 1.001):
        raise ValueError("stale, discontinuous or invalid history")
    return h


def adapt(rows, now, prior):
    """Shrink a trailing, completed 30 s fit towards an independent drive fit."""
    h = rows[(rows[:, 0] <= now) & (rows[:, 0] > now-30)]
    history_at(h, now)
    if len(h) < 290 or not np.isfinite(h).all() or np.std(h[:, 2]) < .015:
        return prior
    local = identify(h, "trailing")
    def mix(name):
        return .7*getattr(prior, name) + .3*getattr(local, name)
    return Response(round(mix("delay")), mix("gain"), mix("wheel_tau"),
                    mix("yaw_tau"), round(mix("yaw_lag")), mix("coupling"),
                    len(h), prior.source + " + trailing 30s")


def queued_targets(h, model, n, hold=None):
    """Hold the most recent sent input beyond the observed queue.

    Incremental roll/trim and the initial yaw innovation are assumed constant
    at origin. Only the pending changes are propagated. The target is BEFORE
    yaw relaxation, which pending_motion applies exactly once.
    """
    u = h[:, 2]
    v, w0, y0 = h[-1, [1, 3, 4]]
    wheel = list(h[:, 3])
    targets = []
    for k in range(n):
        j = k-model.delay
        drive = u[j-1] if j <= 0 else (u[-1] if hold is None else hold)
        targets.append(y0 + model.coupling*(wheel[-1-model.yaw_lag]-w0)/v)
        eq = w0 + model.gain*(drive-u[-2-model.delay])
        wheel.append(wheel[-1] + (eq-wheel[-1])*(-np.expm1(-DT/model.wheel_tau)))
    return np.array(targets)


def forecast(rows, now, model, camera=None, *, heading=0., offset=0.,
             steps=30, hold=None, road=None):
    """Road is an optional callable (origin, speed, midpoint times) -> Observation.

    Missing geometry leaves absolute motion in the initial tangent frame.
    Never silently label this lane-relative. No future observed road samples.
    """
    if not isinstance(steps, int) or not 1 <= steps <= 30:
        raise ValueError("horizon")
    h = history_at(rows, now)
    speed, yaw = h[-1, [1, 4]]
    horizons = (np.arange(steps)+.5)*DT
    if road is not None:
        camera = road(now, speed, horizons)
    k = np.zeros(steps)
    relative = False
    if camera is not None:
        vals = compare_preview(now, speed, camera, horizons=horizons)
        k = np.array([r["camera_curvature"] for r in vals], float)
        if not np.isfinite(k).all():
            raise ValueError("missing or stale road preview")
        relative = True
    target = queued_targets(h, model, steps, hold)
    path = pending_motion(speed, heading, offset, yaw, target, k, DT, model.yaw_tau)
    return dict(path=path, queued=target, lane_relative=relative, source=model.source,
                age_s=now-h[-1, 0], confidence=None if camera is None else camera.confidence,
                road_age_s=None if camera is None else now-camera.stamp,
                observed_queue_s=model.delay*DT, extrapolated_s=max(0, steps-model.delay)*DT)
