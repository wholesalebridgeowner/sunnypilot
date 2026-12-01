"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
import time
import pyray as rl

from openpilot.common.swaglog import cloudlog

from openpilot.selfdrive.ui.mici.onroad.hud_renderer import HudRenderer
from openpilot.selfdrive.ui.sunnypilot.onroad.blind_spot_indicators import BlindSpotIndicators
from openpilot.selfdrive.ui.sunnypilot.mici.onroad.ram_readouts import current_ram_message, diesel_rows, sign_value
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.text_measure import measure_text_cached


class HudRendererSP(HudRenderer):
  def __init__(self):
    super().__init__()
    self.blind_spot_indicators = BlindSpotIndicators()
    self._ram_readouts_failed = False

  def _update_state(self) -> None:
    super()._update_state()
    self.blind_spot_indicators.update()

  def _render(self, rect: rl.Rectangle) -> None:
    super()._render(rect)
    self.blind_spot_indicators.render(rect)
    if not self._can_draw_top_icons or self.blind_spot_indicators.detected or ui_state.sm["carState"].gearShifter == "reverse":
      return

    if self._ram_readouts_failed:
      return
    # RamPilot: the readouts are display-only; a failure here must never crash-loop the screen and its alerts.
    try:
      msg = current_ram_message(ui_state.sm, ui_state.started_frame, time.monotonic())
      limit = sign_value(msg, ui_state.is_metric)
      if limit is not None:
        self._draw_ram_sign(rect, limit)
      rows = diesel_rows(msg, ui_state.is_metric)
      if rows:
        self._draw_ram_diesel(rect, rows)
    except Exception:
      self._ram_readouts_failed = True
      cloudlog.exception("rampilot: Ram readouts failed; hidden until the screen restarts")

  def _draw_ram_diesel(self, rect: rl.Rectangle, rows: list[tuple[str, str]]) -> None:
    font, size = self._font_semi_bold, 14
    row_height = 18
    padding = 6
    label_width = max(measure_text_cached(font, label, size).x for label, _ in rows)
    value_width = max(measure_text_cached(font, value, size).x for _, value in rows)
    right, top = rect.x + rect.width - 18, rect.y + 13
    width = label_width + value_width + 3 * padding
    if width > rect.width * 0.45:
      return
    box = rl.Rectangle(right - width, top, width, row_height * len(rows) + 2 * padding)
    rl.draw_rectangle_rounded(box, 0.12, 6, rl.Color(0, 0, 0, 195))
    for index, (label, value) in enumerate(rows):
      y = top + padding + index * row_height
      value_x = right - padding - measure_text_cached(font, value, size).x
      rl.draw_text_ex(font, label, rl.Vector2(box.x + padding, y), size, 0, rl.LIGHTGRAY)
      rl.draw_text_ex(font, value, rl.Vector2(value_x, y), size, 0, rl.WHITE)

  def _draw_ram_sign(self, rect: rl.Rectangle, limit: int) -> None:
    # Reserve the upper right for validated diesel rows and the lower strip for the torque bar.
    x, y = int(rect.x + rect.width * 0.55 - 52), int(rect.y + 40)
    if ui_state.is_metric:
      rl.draw_circle(x, y, 27, rl.RED)
      rl.draw_circle(x, y, 23, rl.WHITE)
      self._ram_centered_text(str(limit), x, y - 12, 23)
    else:
      box = rl.Rectangle(x - 34, y - 26, 68, 55)
      rl.draw_rectangle_rounded(box, 0.16, 8, rl.WHITE)
      rl.draw_rectangle_rounded_lines_ex(box, 0.16, 8, 2, rl.BLACK)
      self._ram_centered_text("SPEED LIMIT", x, y - 19, 10)
      self._ram_centered_text(str(limit), x, y - 7, 26)

  def _ram_centered_text(self, text: str, center_x: int, y: int, size: int) -> None:
    width = measure_text_cached(self._font_bold, text, size).x
    rl.draw_text_ex(self._font_bold, text, rl.Vector2(center_x - width / 2, y), size, 0, rl.BLACK)

  def _has_blind_spot_detected(self) -> bool:

    return self.blind_spot_indicators.detected
