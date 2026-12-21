import math
import numpy as np

from cereal import log
from opendbc.car.lateral import FRICTION_THRESHOLD, get_friction
from openpilot.common.constants import ACCELERATION_DUE_TO_GRAVITY
from openpilot.selfdrive.controls.lib.latcontrol import LatControl
from openpilot.selfdrive.controls.lib.rampilot_soft_pushback import p_scale as rampilot_p_scale
from openpilot.selfdrive.controls.lib.rampilot_closing_pushback import ClosingGate as RampilotClosingGate, p_share as rampilot_closing_share
from openpilot.common.pid import PIDController

from openpilot.sunnypilot.selfdrive.controls.lib.latcontrol_torque_ext import LatControlTorqueExt

# At higher speeds (25+mph) we can assume:
# Lateral acceleration achieved by a specific car correlates to
# torque applied to the steering rack. It does not correlate to
# wheel slip, or to speed.

# This controller applies torque to achieve desired lateral
# accelerations. To compensate for the low speed effects we
# use a LOW_SPEED_FACTOR in the error. Additionally, there is
# friction in the steering wheel that needs to be overcome to
# move it at all, this is compensated for too.

LOW_SPEED_X = [0, 10, 20, 30]
LOW_SPEED_Y = [15, 13, 10, 5]


class LatControlTorque(LatControl):
  def __init__(self, CP, CP_SP, CI):
    super().__init__(CP, CP_SP, CI)
    self.torque_params = CP.lateralTuning.torque.as_builder()
    self.torque_from_lateral_accel = CI.torque_from_lateral_accel()
    self.lateral_accel_from_torque = CI.lateral_accel_from_torque()
    self.pid = PIDController(self.torque_params.kp, self.torque_params.ki,
                             k_f=self.torque_params.kf)
    self.update_limits()
    self.steering_angle_deadzone_deg = self.torque_params.steeringAngleDeadzoneDeg
    self.rampilot_bend_ff = 0.0  # RamPilot: extra for real bends, set by controlsd (rampilot_bend_strength.py); 0 = stock
    self.rampilot_yielding = False  # RamPilot: torque held back for the driver's hands (rampilot_handoff.py); False = stock
    self.rampilot_soft = False  # RamPilot: half push back on small errors, set by controlsd (rampilot_soft_pushback.py); False = stock
    self.rampilot_curvature_shift = 0.0  # RamPilot: quick part of the turn from the motion sensor (rampilot_pose_feedback.py); 0 = stock
    self.rampilot_push_share = 1.0  # RamPilot: push back matched to the truck (rampilot_pose_feedback.py); 1 = stock
    self.rampilot_closing = RampilotClosingGate()  # RamPilot: soft push back only on what the truck is already closing (rampilot_closing_pushback.py)

    self.extension = LatControlTorqueExt(self, CP, CP_SP, CI)

  def update_live_torque_params(self, latAccelFactor, latAccelOffset, friction):
    self.torque_params.latAccelFactor = latAccelFactor
    self.torque_params.latAccelOffset = latAccelOffset
    self.torque_params.friction = friction
    self.update_limits()

  def update_limits(self):
    self.pid.set_limits(self.lateral_accel_from_torque(self.steer_max, self.torque_params),
                        self.lateral_accel_from_torque(-self.steer_max, self.torque_params))

  def update(self, active, CS, VM, params, steer_limited_by_safety, desired_curvature, calibrated_pose, curvature_limited):
    pid_log = log.ControlsState.LateralTorqueState.new_message()
    if not active:
      output_torque = 0.0
      pid_log.active = False
      self.rampilot_closing.reset()
    else:
      actual_curvature = -VM.calc_curvature(math.radians(CS.steeringAngleDeg - params.angleOffsetDeg), CS.vEgo, params.roll)
      # RamPilot: the turn the controller works from; the wheel reading, with its quick part from the motion sensor when set
      rampilot_on = not self.extension._nnlc_enabled
      measured_curvature = actual_curvature + self.rampilot_curvature_shift if rampilot_on and self.rampilot_curvature_shift else actual_curvature
      roll_compensation = params.roll * ACCELERATION_DUE_TO_GRAVITY
      curvature_deadzone = abs(VM.calc_curvature(math.radians(self.steering_angle_deadzone_deg), CS.vEgo, 0.0))
      desired_lateral_accel = desired_curvature * CS.vEgo ** 2

      # desired rate is the desired rate of change in the setpoint, not the absolute desired curvature
      # desired_lateral_jerk = desired_curvature_rate * CS.vEgo ** 2
      actual_lateral_accel = actual_curvature * CS.vEgo ** 2
      measured_lateral_accel = measured_curvature * CS.vEgo ** 2
      lateral_accel_deadzone = curvature_deadzone * CS.vEgo ** 2

      low_speed_factor = np.interp(CS.vEgo, LOW_SPEED_X, LOW_SPEED_Y)**2
      setpoint = desired_lateral_accel + low_speed_factor * desired_curvature
      measurement = measured_lateral_accel + low_speed_factor * measured_curvature
      gravity_adjusted_lateral_accel = desired_lateral_accel - roll_compensation

      # do error correction in lateral acceleration space, convert at end to handle non-linear torque responses correctly
      pid_log.error = float(setpoint - measurement)
      ff = gravity_adjusted_lateral_accel
      ff += get_friction(desired_lateral_accel - measured_lateral_accel, lateral_accel_deadzone, FRICTION_THRESHOLD, self.torque_params)
      ff += self.rampilot_bend_ff

      freeze_integrator = steer_limited_by_safety or CS.steeringPressed or CS.vEgo < 5 or self.rampilot_yielding
      pid_error = pid_log.error * self.rampilot_push_share if rampilot_on and self.rampilot_push_share != 1.0 else pid_log.error
      output_lataccel = self.pid.update(pid_error,
                                      feedforward=ff,
                                      speed=CS.vEgo,
                                      freeze_integrator=freeze_integrator)
      if self.rampilot_soft and not self.extension._nnlc_enabled:
        # RamPilot: only the proportional part, and only for small errors; integrator, feed-forward and limits as stock
        soft_error = desired_lateral_accel - measured_lateral_accel
        closing = self.rampilot_closing.update(True, measured_lateral_accel, soft_error)
        # RamPilot: the soft share applies to the part of the error the truck is already closing, stock on the rest
        p_share = rampilot_closing_share(rampilot_p_scale(soft_error, CS.vEgo), closing)
        if p_share < 1.0:
          self.pid.p *= p_share
          self.pid.control = float(np.clip(self.pid.p + self.pid.i + self.pid.d + self.pid.f, self.pid.neg_limit, self.pid.pos_limit))
          output_lataccel = self.pid.control
      output_torque = self.torque_from_lateral_accel(output_lataccel, self.torque_params)

      # Lateral acceleration torque controller extension updates
      # Overrides pid_log.error and output_torque
      pid_log, output_torque = self.extension.update(CS, VM, self.pid, params, ff, pid_log, setpoint, measurement, calibrated_pose, roll_compensation,
                                                     desired_lateral_accel, actual_lateral_accel, lateral_accel_deadzone, gravity_adjusted_lateral_accel,
                                                     desired_curvature, actual_curvature, steer_limited_by_safety, output_torque)

      pid_log.active = True
      pid_log.p = float(self.pid.p)
      pid_log.i = float(self.pid.i)
      pid_log.d = float(self.pid.d)
      pid_log.f = float(self.pid.f)
      pid_log.output = float(-output_torque)  # TODO: log lat accel?
      pid_log.actualLateralAccel = float(actual_lateral_accel)
      pid_log.desiredLateralAccel = float(desired_lateral_accel)
      pid_log.saturated = bool(self._check_saturation(self.steer_max - abs(output_torque) < 1e-3, CS, steer_limited_by_safety, curvature_limited))

    # TODO left is positive in this convention
    return -output_torque, 0.0, pid_log
