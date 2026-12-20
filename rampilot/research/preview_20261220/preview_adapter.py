"""Offline adapter: CGWM camera plan and earlier-drive road geometry, on one clock and one sign convention.

Research only. No control, device or network APIs. Nothing here produces a steering command.

Conventions (TASKS.md "Shared interface"):
  time      seconds on the log's monotonic clock (logMonoTime / 1e9)
  yaw       rad/s, LEFT positive
  curvature 1/m, LEFT positive
  lateral   m or m/s^2, LEFT positive

Source conventions, converted exactly once here and verified against GPS compass bearing on routes 433 and 46b
(corr(compass bearing rate, x) = +0.98 livePose yaw z, +0.95..0.97 controlsState.curvature and desiredCurvature,
-0.94..-0.96 carState.steeringAngleDeg):
  modelV2 plan / drivingModelData path   y RIGHT positive, orientationRate.z RIGHT positive
  controlsState curvature, desiredCurvature, torqueState lateral accelerations   RIGHT positive
  livePose angularVelocityDevice.z      RIGHT positive
  carState.steeringAngleDeg             LEFT positive (not used here)
  GPS bearingDeg                        compass, clockwise: a right turn increases it
  laneLineMeta leftY < 0 < rightY       (y RIGHT positive), so truck offset from lane centre,
                                        LEFT positive, is +(leftY + rightY) / 2

Plan sources:
  "plan"  modelV2 33-point plan (full logs only). orientationRate.z at ModelConstants.T_IDXS, 0..10 s.
  "poly"  drivingModelData.path: a degree-4 least-squares polynomial of plan position over T_IDXS (qlogs, 2 Hz).
          Curvature comes from its derivatives, so it is smoothed and least reliable at the far end. It is a
          different quantity from the plan and is labelled as such; never mixed silently.
  The steering itself reads one point: desiredCurvature from the plan heading at
  lat_action_t = liveDelay + LAT_SMOOTH_SECONDS + DT_MDL (about 0.43 s on Dec 7, 0.50 s on Dec 20), plus current yaw rate.
"""
from dataclasses import dataclass
from math import isfinite
import numpy as np

from shadow_preview import Observation, RouteMatch

T_IDXS = np.array([10.0 * (i / 32) ** 2 for i in range(33)])
HORIZONS = (0.5, 1.0, 2.0, 3.0, 5.0, 10.0)


@dataclass(frozen=True)
class PlanSample:
  stamp: float          # logMonoTime of the model message, s
  source: str           # "plan" or "poly"
  yaw_rate: tuple       # rad/s LEFT positive at T_IDXS ("plan" only)
  speed: tuple          # m/s at T_IDXS ("plan" only)
  poly_x: tuple = ()    # "poly" only, coefficients low to high order, metres
  poly_y: tuple = ()    # "poly" only, y RIGHT positive as logged


def from_model_plan(stamp, orientation_rate_z, velocity_x):
  """modelV2 plan -> PlanSample. Raises on malformed input rather than guessing."""
  r = np.asarray(orientation_rate_z, float); v = np.asarray(velocity_x, float)
  if r.shape != (33,) or v.shape != (33,) or not np.all(np.isfinite(r)) or not np.all(np.isfinite(v)) or not isfinite(stamp):
    raise ValueError("plan must be 33 finite samples")
  return PlanSample(float(stamp), "plan", tuple(-r), tuple(v))     # right -> left positive, once


def from_path_poly(stamp, x_coefficients, y_coefficients):
  """drivingModelData.path -> PlanSample (coefficients as logged, y RIGHT positive)."""
  x = np.asarray(x_coefficients, float); y = np.asarray(y_coefficients, float)
  if x.shape != (5,) or y.shape != (5,) or not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)) or not isfinite(stamp):
    raise ValueError("path polynomial must be 5 finite coefficients each")
  return PlanSample(float(stamp), "poly", (), (), tuple(x), tuple(y))


def curvature_at(sample, horizons=HORIZONS):
  """Planned path curvature (1/m, LEFT positive) at each horizon in seconds after the model stamp. None beyond 10 s."""
  out = []
  for h in horizons:
    if not 0 <= h <= 10:
      out.append(None); continue
    if sample.source == "plan":
      w = np.interp(h, T_IDXS, sample.yaw_rate); v = np.interp(h, T_IDXS, sample.speed)
      out.append(float(w / v) if v > 1.0 else None)
    else:
      px = np.polynomial.Polynomial(sample.poly_x); py = np.polynomial.Polynomial(sample.poly_y)
      dx, dy, ddx, ddy = px.deriv()(h), py.deriv()(h), px.deriv(2)(h), py.deriv(2)(h)
      sp = np.hypot(dx, dy)
      out.append(float(-(dx * ddy - dy * ddx) / sp ** 3) if sp > 1.0 else None)   # y right -> left positive
  return out


def observation(sample, confidence, horizons=None):
  """PlanSample -> shadow_preview.Observation, seconds relative to the model stamp."""
  hs = tuple(T_IDXS[1:]) if horizons is None else tuple(horizons)
  ks = curvature_at(sample, hs)
  keep = [(h, k) for h, k in zip(hs, ks) if k is not None]
  if len(keep) < 2:
    return None
  return Observation(sample.stamp, tuple(h for h, _ in keep), tuple(k for _, k in keep), float(confidence))


# ---------------------------------------------------------------- earlier-drive road index

@dataclass
class RoadIndex:
  """Earlier drive indexed by distance travelled. xy in a local metric frame (never stored in the package).

  heading: rad, LEFT positive (counter-clockwise from east), from GPS bearing; used only to match direction.
  path_heading: rad, LEFT positive, the integral of that drive's gyro curvature over distance; what
                shadow_preview.historical_curve differentiates (its +-15 m window gives mean curvature).
  curvature: 1/m, LEFT positive, that drive's gyro yaw / speed (its own path, not the lane centre).
  """
  s: np.ndarray
  xy: np.ndarray
  heading: np.ndarray
  path_heading: np.ndarray
  curvature: np.ndarray

  @staticmethod
  def build(xy, compass_bearing_deg, yaw_left, speed, min_speed=8.0):
    """All inputs sampled on one time grid (e.g. 5 Hz pose times with GPS interpolated onto it)."""
    xy = np.asarray(xy, float); b = np.asarray(compass_bearing_deg, float)
    yaw = np.asarray(yaw_left, float); v = np.asarray(speed, float)
    keep = np.all(np.isfinite(xy), 1) & np.isfinite(b) & np.isfinite(yaw) & np.isfinite(v) & (v > min_speed)
    xy, b, yaw, v = xy[keep], b[keep], yaw[keep], v[keep]
    s = np.cumsum(np.r_[0.0, np.hypot(*np.diff(xy, axis=0).T)])
    ok = np.r_[True, np.diff(s) > 0.05]                       # strictly increasing distance
    xy, b, yaw, v, s = xy[ok], b[ok], yaw[ok], v[ok], s[ok]
    k = yaw / v
    path_heading = np.r_[0.0, np.cumsum(0.5 * (k[1:] + k[:-1]) * np.diff(s))]
    heading = np.unwrap(np.deg2rad(90.0 - b))               # compass (clockwise from north) -> CCW from east
    return RoadIndex(s, xy, heading, path_heading, k)


@dataclass
class Matcher:
  """Causal association of the current drive with a RoadIndex. Uses only the current and earlier fixes.

  Rejects: no candidate within max_cross_m and max_heading_deg; two separated candidates (parallel road, the
  opposite carriageway turned round, loops); a jump in along-track distance inconsistent with the distance driven
  since the last accepted match (fork, ramp, re-entry); stale or missing fixes.
  """
  index: RoadIndex
  max_cross_m: float = 8.0
  max_heading_deg: float = 15.0
  ambiguity_m: float = 60.0
  max_fix_gap_s: float = 1.5
  last: tuple = None          # (stamp, along_m)

  def match(self, stamp, xy, compass_bearing_deg, speed):
    idx = self.index
    if not all(map(isfinite, (stamp, xy[0], xy[1], compass_bearing_deg, speed))) or speed <= 0:
      self.last = None; return None
    head = np.deg2rad(90.0 - compass_bearing_deg)
    d = np.hypot(*(idx.xy - np.asarray(xy, float)).T)
    dh = np.abs((idx.heading - head + np.pi) % (2 * np.pi) - np.pi)
    cand = np.where((d < self.max_cross_m) & (dh < np.deg2rad(self.max_heading_deg)))[0]
    if not len(cand):
      self.last = None; return None
    best = cand[np.argmin(d[cand])]
    others = cand[np.abs(idx.s[cand] - idx.s[best]) > self.ambiguity_m]
    ambiguous = bool(len(others))
    along = float(idx.s[best])
    if self.last is not None:
      dt = stamp - self.last[0]
      if dt <= 0 or dt > self.max_fix_gap_s:
        self.last = None
      else:
        expected = self.last[1] + speed * dt
        if abs(along - expected) > max(15.0, 0.5 * speed * dt):
          ambiguous = True
    # signed cross-track, LEFT positive, relative to the matched heading
    hx, hy = np.cos(idx.heading[best]), np.sin(idx.heading[best])
    rel = np.asarray(xy, float) - idx.xy[best]
    cross = float(hx * rel[1] - hy * rel[0])
    m = RouteMatch(float(stamp), along, cross, float(np.degrees(dh[best])), True, ambiguous)
    self.last = (stamp, along) if not ambiguous else None
    return m
