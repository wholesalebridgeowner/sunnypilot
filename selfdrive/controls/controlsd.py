#!/usr/bin/env python3
import math
import threading
import time
from numbers import Number

from cereal import car, log
import cereal.messaging as messaging
from openpilot.common.constants import ACCELERATION_DUE_TO_GRAVITY, CV
from openpilot.common.params import Params
from openpilot.common.realtime import config_realtime_process, Priority, Ratekeeper
from openpilot.common.swaglog import cloudlog

from opendbc.car.car_helpers import interfaces
from opendbc.car.vehicle_model import VehicleModel
from openpilot.selfdrive.controls.lib.drive_helpers import clip_curvature
from openpilot.selfdrive.controls.lib.rampilot_lane_change import LaneChangeSmoother, LC_LEFT, LC_NONE, LC_RIGHT  # RamPilot
from openpilot.selfdrive.controls.lib import rampilot_bend_strength, rampilot_handoff, rampilot_lc_ceiling, rampilot_soft_pushback  # RamPilot
from openpilot.selfdrive.controls.lib import rampilot_look_ahead, rampilot_pose_feedback  # RamPilot
from openpilot.selfdrive.controls.lib.latcontrol import LatControl
from openpilot.selfdrive.controls.lib.latcontrol_pid import LatControlPID
from openpilot.selfdrive.controls.lib.latcontrol_angle import LatControlAngle, STEER_ANGLE_SATURATION_THRESHOLD
from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
from openpilot.selfdrive.controls.lib.longcontrol import LongControl
from openpilot.selfdrive.locationd.helpers import PoseCalibrator, Pose

from openpilot.sunnypilot.modeld.modeld_base import ModelStateBase
from openpilot.sunnypilot.selfdrive.controls.controlsd_ext import ControlsExt

State = log.SelfdriveState.OpenpilotState
LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

ACTUATOR_FIELDS = tuple(car.CarControl.Actuators.schema.fields.keys())


class Controls(ControlsExt, ModelStateBase):
  def __init__(self) -> None:
    self.params = Params()
    cloudlog.info("controlsd is waiting for CarParams")
    self.CP = messaging.log_from_bytes(self.params.get("CarParams", block=True), car.CarParams)
    cloudlog.info("controlsd got CarParams")

    # Initialize sunnypilot controlsd extension and base model state
    ControlsExt.__init__(self, self.CP, self.params)
    ModelStateBase.__init__(self)

    self.CI = interfaces[self.CP.carFingerprint](self.CP, self.CP_SP)

    self.sm = messaging.SubMaster(['liveParameters', 'liveTorqueParameters', 'modelV2', 'selfdriveState',
                                   'liveCalibration', 'livePose', 'longitudinalPlan', 'carState', 'carOutput',
                                   'driverMonitoringState', 'onroadEvents', 'driverAssistance', 'liveDelay'] + self.sm_services_ext,
                                  poll='selfdriveState')
    self.pm = messaging.PubMaster(['carControl', 'controlsState'] + self.pm_services_ext)

    self.steer_limited_by_safety = False
    self.lat_active_for_limits = False  # RamPilot: sunnypilot #1716, see publish()
    self.curvature = 0.0
    self.desired_curvature = 0.0
    self.lc_smoother = LaneChangeSmoother()  # RamPilot: gentler lane changes

    self.pose_calibrator = PoseCalibrator()
    self.calibrated_pose: Pose | None = None

    self.LoC = LongControl(self.CP)
    self.VM = VehicleModel(self.CP)
    self.LaC: LatControl
    if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
      self.LaC = LatControlAngle(self.CP, self.CP_SP, self.CI)
    elif self.CP.lateralTuning.which() == 'pid':
      self.LaC = LatControlPID(self.CP, self.CP_SP, self.CI)
    elif self.CP.lateralTuning.which() == 'torque':
      self.LaC = LatControlTorque(self.CP, self.CP_SP, self.CI)
    # RamPilot: more steering torque in real bends at highway speed (selfdrive/controls/lib/rampilot_bend_strength.py)
    self.bend_strength = rampilot_bend_strength.BendStrength(self.CP.lateralTuning.torque.latAccelFactor) \
                         if rampilot_bend_strength.applies(self.CP) else None
    # RamPilot: steering gives way to the driver's hands and comes back gently (selfdrive/controls/lib/rampilot_handoff.py)
    self.handoff = rampilot_handoff.Handoff() if rampilot_handoff.applies(self.CP) else None
    # RamPilot: softer push back on small lane-centring errors (selfdrive/controls/lib/rampilot_soft_pushback.py)
    self.LaC.rampilot_soft = rampilot_soft_pushback.applies(self.CP)
    # RamPilot: lane changes push toward the new lane by at most 0.5 m/s^2 past the road (rampilot_lc_ceiling.py)
    self.lc_ceiling = rampilot_lc_ceiling.LaneChangeCeiling() if rampilot_lc_ceiling.applies(self.CP) else None
    # RamPilot: the quick part of the truck's turn from the motion sensor, push back matched to the truck (rampilot_pose_feedback.py)
    self.pose_feedback = rampilot_pose_feedback.PoseFeedback() if rampilot_pose_feedback.applies(self.CP) else None
    self.pose_age = math.inf  # s since the last livePose
    # RamPilot: straight road at 40 to 62 mph, aims a little further along the camera's path (rampilot_look_ahead.py)
    self.look_ahead = rampilot_look_ahead.LookAhead() if rampilot_look_ahead.applies(self.CP) else None

  def update(self):
    self.sm.update(15)
    if self.sm.updated["liveCalibration"]:
      self.pose_calibrator.feed_live_calib(self.sm['liveCalibration'])
    if self.sm.updated["livePose"]:
      device_pose = Pose.from_live_pose(self.sm['livePose'])
      self.calibrated_pose = self.pose_calibrator.build_calibrated_pose(device_pose)
      self.pose_age = 0.0
    else:
      self.pose_age += rampilot_pose_feedback.DT

  def state_control(self):
    CS = self.sm['carState']

    # Update VehicleModel
    lp = self.sm['liveParameters']
    x = max(lp.stiffnessFactor, 0.1)
    sr = max(lp.steerRatio, 0.1)
    self.VM.update_params(x, sr)

    steer_angle_without_offset = math.radians(CS.steeringAngleDeg - lp.angleOffsetDeg)
    self.curvature = -self.VM.calc_curvature(steer_angle_without_offset, CS.vEgo, lp.roll)

    # Update Torque Params
    if self.CP.lateralTuning.which() == 'torque':
      torque_params = self.sm['liveTorqueParameters']
      if self.sm.all_checks(['liveTorqueParameters']) and torque_params.useParams:
        self.LaC.update_live_torque_params(torque_params.latAccelFactorFiltered, torque_params.latAccelOffsetFiltered,
                                           torque_params.frictionCoefficientFiltered)

        self.LaC.extension.update_limits()

      self.LaC.extension.update_model_v2(self.sm['modelV2'])

      self.update_lat_delay(self.params, self.sm)
      self.LaC.extension.update_lateral_lag(self.lat_delay)

    long_plan = self.sm['longitudinalPlan']
    model_v2 = self.sm['modelV2']

    CC = car.CarControl.new_message()
    CC.enabled = self.sm['selfdriveState'].enabled

    # Check which actuators can be enabled
    standstill = abs(CS.vEgo) <= max(self.CP.minSteerSpeed, 0.3) or CS.standstill

    # Get which state to use for active lateral control
    _lat_active = self.get_lat_active(self.sm)
    self.lat_active_for_limits = _lat_active  # RamPilot: reused in publish() instead of a second get_lat_active() call

    CC.latActive = _lat_active and not CS.steerFaultTemporary and not CS.steerFaultPermanent and \
                   (not standstill or self.CP.steerAtStandstill)
    CC.longActive = CC.enabled and not any(e.overrideLongitudinal for e in self.sm['onroadEvents']) and self.CP.openpilotLongitudinalControl

    actuators = CC.actuators
    actuators.longControlState = self.LoC.long_control_state

    # Enable blinkers while lane changing
    if model_v2.meta.laneChangeState != LaneChangeState.off:
      CC.leftBlinker = model_v2.meta.laneChangeDirection == LaneChangeDirection.left
      CC.rightBlinker = model_v2.meta.laneChangeDirection == LaneChangeDirection.right

    if not CC.latActive:
      self.LaC.reset()
    if not CC.longActive:
      self.LoC.reset()

    # accel PID loop
    pid_accel_limits = self.CI.get_pid_accel_limits(self.CP, CS.vEgo, CS.vCruise * CV.KPH_TO_MS)
    actuators.accel = float(self.LoC.update(CC.longActive, CS, long_plan.aTarget, long_plan.shouldStop, pid_accel_limits))

    # Steering PID loop and lateral MPC
    # Reset desired curvature to current to avoid violating the limits on engage
    new_desired_curvature = model_v2.action.desiredCurvature if CC.latActive else self.curvature
    # RamPilot: during a lane change only the RATE of the request is limited, gently for the first swing toward the
    # new lane and faster for everything after it (selfdrive/controls/lib/rampilot_lane_change.py)
    in_lane_change = model_v2.meta.laneChangeState in (LaneChangeState.laneChangeStarting, LaneChangeState.laneChangeFinishing)
    lc_finishing = model_v2.meta.laneChangeState == LaneChangeState.laneChangeFinishing
    lc_direction = model_v2.meta.laneChangeDirection
    lc_side = LC_RIGHT if lc_direction == LaneChangeDirection.right else LC_LEFT if lc_direction == LaneChangeDirection.left else LC_NONE
    lc_limited = in_lane_change or self.lc_smoother.active  # RamPilot: also true on the last cycle that step limits
    if CC.latActive:
      new_desired_curvature = self.lc_smoother.update(in_lane_change, CS.vEgo, self.desired_curvature, new_desired_curvature,
                                                      direction=lc_side, finishing=lc_finishing)
      if self.lc_ceiling is not None:
        road = rampilot_lc_ceiling.road_curvatures(model_v2.laneLines, model_v2.laneLineProbs)
        new_desired_curvature = self.lc_ceiling.update(in_lane_change, CS.vEgo, lc_side, new_desired_curvature, road)
    else:
      self.lc_smoother.pause(in_lane_change, lc_side)
      if self.lc_ceiling is not None:
        self.lc_ceiling.pause(in_lane_change)
    if self.look_ahead is not None:
      path = None
      if self.sm.all_checks(['modelV2']) and rampilot_look_ahead.path_fresh(int(time.monotonic() * 1e9), self.sm.logMonoTime['modelV2']):
        path = rampilot_look_ahead.path_shift(model_v2.orientationRate.z, model_v2.velocity.x)
      hands_on = CS.steeringPressed or (self.handoff is not None and self.handoff.holding_back)
      # nothing is added while the lane-change step limits the request: it starts from the last request, so a shift would add
      # up cycle by cycle, and its rate limit has to cover the whole request
      new_desired_curvature += self.look_ahead.update(CC.latActive and not self.LaC.extension._nnlc_enabled, CS.vEgo, new_desired_curvature,
                                                      path, hands_on, lc_limited)
      self.LaC.rampilot_straight = self.look_ahead.straight
    self.desired_curvature, curvature_limited = clip_curvature(CS.vEgo, self.desired_curvature, new_desired_curvature, lp.roll)

    actuators.curvature = self.desired_curvature
    if self.bend_strength is not None:
      nnlc = self.LaC.extension._nnlc_enabled
      learned = self.sm['liveTorqueParameters'].latAccelFactorFiltered if self.sm.all_checks(['liveTorqueParameters']) else None
      self.LaC.rampilot_bend_ff = self.bend_strength.update(CC.latActive and not nnlc, CS.vEgo, self.desired_curvature * CS.vEgo ** 2,
                                                            lp.roll * ACCELERATION_DUE_TO_GRAVITY, learned, in_lane_change)
    if self.pose_feedback is not None:
      pose_on = CC.latActive and not self.LaC.extension._nnlc_enabled
      live_pose = self.sm['livePose']
      pose_ok = self.calibrated_pose is not None and rampilot_pose_feedback.pose_usable(
        self.pose_age, self.sm.all_checks(['livePose']), live_pose.inputsOK, live_pose.sensorsOK, live_pose.posenetOK,
        live_pose.angularVelocityDevice.valid, self.pose_calibrator.calib_valid)
      yaw_rate = self.calibrated_pose.angular_velocity.yaw if self.calibrated_pose is not None else math.nan
      self.LaC.rampilot_curvature_shift = self.pose_feedback.update(pose_on, CS.vEgo, self.curvature, yaw_rate, pose_ok, in_lane_change)
      self.LaC.rampilot_push_share = rampilot_pose_feedback.push_share(CS.vEgo) if pose_on else 1.0
    steer, steeringAngleDeg, lac_log = self.LaC.update(CC.latActive, CS, self.VM, lp,
                                                       self.steer_limited_by_safety, self.desired_curvature,
                                                       self.calibrated_pose, curvature_limited)  # TODO what if not available
    if self.handoff is not None:
      ahead = rampilot_handoff.bend_ahead(model_v2.orientation.z, CS.vEgo)
      steer = self.handoff.apply(CC.latActive and not self.LaC.extension._nnlc_enabled, CS.steeringTorque, steer, lac_log,
                                 lp.roll * ACCELERATION_DUE_TO_GRAVITY, self.bend_strength.slow, ahead, self.LaC.rampilot_bend_ff,
                                 self.LaC.torque_params.latAccelFactor, 0.0 if in_lane_change else rampilot_handoff.lane_offset(model_v2))
      self.LaC.rampilot_yielding = self.handoff.holding_back
    actuators.torque = float(steer)
    actuators.steeringAngleDeg = float(steeringAngleDeg)
    # Ensure no NaNs/Infs
    for p in ACTUATOR_FIELDS:
      attr = getattr(actuators, p)
      if not isinstance(attr, Number):
        continue

      if not math.isfinite(attr):
        cloudlog.error(f"actuators.{p} not finite {actuators.to_dict()}")
        setattr(actuators, p, 0.0)

    return CC, lac_log

  def publish(self, CC, lac_log):
    CS = self.sm['carState']

    # Orientation and angle rates can be useful for carcontroller
    # Only calibrated (car) frame is relevant for the carcontroller
    CC.currentCurvature = self.curvature
    if self.calibrated_pose is not None:
      CC.orientationNED = self.calibrated_pose.orientation.xyz.tolist()
      CC.angularVelocity = self.calibrated_pose.angular_velocity.xyz.tolist()

    CC.cruiseControl.override = CC.enabled and not CC.longActive and self.CP.openpilotLongitudinalControl
    CC.cruiseControl.cancel = CS.cruiseState.enabled and (not CC.enabled or not self.CP.pcmCruise)
    CC.cruiseControl.resume = CC.enabled and CS.cruiseState.standstill and not self.sm['longitudinalPlan'].shouldStop

    hudControl = CC.hudControl
    hudControl.setSpeed = float(CS.vCruiseCluster * CV.KPH_TO_MS)
    hudControl.speedVisible = CC.enabled
    hudControl.lanesVisible = CC.enabled
    hudControl.leadVisible = self.sm['longitudinalPlan'].hasLead
    hudControl.leadDistanceBars = self.sm['selfdriveState'].personality.raw + 1
    hudControl.visualAlert = self.sm['selfdriveState'].alertHudVisual

    hudControl.rightLaneVisible = True
    hudControl.leftLaneVisible = True
    if self.sm.valid['driverAssistance']:
      hudControl.leftLaneDepart = self.sm['driverAssistance'].leftLaneDeparture
      hudControl.rightLaneDepart = self.sm['driverAssistance'].rightLaneDeparture

    # RamPilot (sunnypilot #1716, 7a43e2cb): update the flag whenever steering is active, including
    # steering-only mode. Gating on selfdriveState.active froze it once cruise was off.
    if self.lat_active_for_limits:
      CO = self.sm['carOutput']
      if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
        self.steer_limited_by_safety = abs(CC.actuators.steeringAngleDeg - CO.actuatorsOutput.steeringAngleDeg) > \
                                              STEER_ANGLE_SATURATION_THRESHOLD
      else:
        self.steer_limited_by_safety = abs(CC.actuators.torque - CO.actuatorsOutput.torque) > 1e-2

    # TODO: both controlsState and carControl valids should be set by
    #       sm.all_checks(), but this creates a circular dependency

    # controlsState
    dat = messaging.new_message('controlsState')
    dat.valid = CS.canValid
    cs = dat.controlsState

    cs.curvature = self.curvature
    cs.longitudinalPlanMonoTime = self.sm.logMonoTime['longitudinalPlan']
    cs.lateralPlanMonoTime = self.sm.logMonoTime['modelV2']
    cs.desiredCurvature = self.desired_curvature
    cs.longControlState = self.LoC.long_control_state
    cs.upAccelCmd = float(self.LoC.pid.p)
    cs.uiAccelCmd = float(self.LoC.pid.i)
    cs.ufAccelCmd = float(self.LoC.pid.f)
    cs.forceDecel = bool((self.sm['driverMonitoringState'].awarenessStatus < 0.) or
                         (self.sm['selfdriveState'].state == State.softDisabling))

    lat_tuning = self.CP.lateralTuning.which()
    if self.CP.steerControlType == car.CarParams.SteerControlType.angle:
      cs.lateralControlState.angleState = lac_log
    elif lat_tuning == 'pid':
      cs.lateralControlState.pidState = lac_log
    elif lat_tuning == 'torque':
      cs.lateralControlState.torqueState = lac_log

    self.pm.send('controlsState', dat)

    # carControl
    cc_send = messaging.new_message('carControl')
    cc_send.valid = CS.canValid
    cc_send.carControl = CC
    self.pm.send('carControl', cc_send)

  def params_thread(self, evt):
    while not evt.is_set():
      self.get_params_sp()

      time.sleep(0.1)

  def run(self):
    rk = Ratekeeper(100, print_delay_threshold=None)
    e = threading.Event()
    t = threading.Thread(target=self.params_thread, args=(e,))
    try:
      t.start()
      while True:
        self.update()
        CC, lac_log = self.state_control()
        self.publish(CC, lac_log)
        self.run_ext(self.sm, self.pm)
        rk.monitor_time()
    finally:
      e.set()
      t.join()


def main():
  config_realtime_process(4, Priority.CTRL_HIGH)
  controls = Controls()
  controls.run()


if __name__ == "__main__":
  main()
