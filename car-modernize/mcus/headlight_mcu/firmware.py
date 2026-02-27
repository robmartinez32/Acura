from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any


@dataclass
class HeadlightCommandResult:
    accepted: bool
    reason: str


class HeadlightMCUFirmware:
    def __init__(
        self,
        *,
        move_timeout_s: float = 1.8,
        simulate_limit_switches: bool = True,
        simulated_move_duration_s: float = 0.35,
        reversal_cooldown_s: float = 0.25,
        flash_hold_s: float = 0.18,
    ) -> None:
        self._move_timeout_s = max(0.2, float(move_timeout_s))
        self._simulate_limit_switches = bool(simulate_limit_switches)
        self._simulated_move_duration_s = max(0.05, float(simulated_move_duration_s))
        self._reversal_cooldown_s = max(0.0, float(reversal_cooldown_s))
        self._flash_hold_s = max(0.05, float(flash_hold_s))

        self._state = "DOWN"
        self._oem_override_active = False
        self._fault_active = False
        self._fault_code = ""
        self._auto_mode_enabled = False
        self._ignition_on = True

        self._move_started_mono: float | None = None
        self._move_target_state = "DOWN"
        self._last_move_end_mono = time.monotonic() - self._reversal_cooldown_s
        self._flash_return_pending = False
        self._flash_hold_started_mono: float | None = None
        self._down_requested_on_ignition_off = False

    def snapshot(self) -> dict[str, Any]:
        return {
            "state": self._state,
            "oem_override_active": self._oem_override_active,
            "fault_active": self._fault_active,
            "fault_code": self._fault_code,
            "auto_mode_enabled": self._auto_mode_enabled,
            "ignition_on": self._ignition_on,
            "flash_return_pending": self._flash_return_pending,
            "down_requested_on_ignition_off": self._down_requested_on_ignition_off,
        }

    def set_oem_override(self, active: bool) -> HeadlightCommandResult:
        self._oem_override_active = bool(active)
        if self._oem_override_active:
            self._state = "OEM_OVERRIDE"
            self._clear_motion_state()
            self._clear_fault()
            return HeadlightCommandResult(accepted=True, reason="oem_override_active")

        if self._fault_active:
            self._state = "FAULT"
        elif self._state == "OEM_OVERRIDE":
            self._state = "DOWN"
        return HeadlightCommandResult(accepted=True, reason="oem_override_cleared")

    def set_ignition(self, ignition_on: bool) -> HeadlightCommandResult:
        self._ignition_on = bool(ignition_on)
        if self._ignition_on:
            self._down_requested_on_ignition_off = False
            return HeadlightCommandResult(accepted=True, reason="ignition_on")

        if self._state in {"UP", "MOVING_UP"} and not self._oem_override_active:
            self._down_requested_on_ignition_off = True
            return self.command_down(reason="ignition_off_retract")
        self._down_requested_on_ignition_off = False
        return HeadlightCommandResult(accepted=True, reason="ignition_off")

    def command_up(self) -> HeadlightCommandResult:
        return self._request_move("UP", reason="user_up")

    def command_down(self, *, reason: str = "user_down") -> HeadlightCommandResult:
        return self._request_move("DOWN", reason=reason)

    def command_auto(self, enabled: bool = True) -> HeadlightCommandResult:
        if self._oem_override_active:
            return HeadlightCommandResult(accepted=False, reason="oem_override_active")
        self._auto_mode_enabled = bool(enabled)
        return HeadlightCommandResult(accepted=True, reason="auto_mode_updated")

    def command_flash(self, *, user_initiated: bool) -> HeadlightCommandResult:
        if not user_initiated:
            self._set_fault("FLASH_REQUIRES_USER")
            return HeadlightCommandResult(accepted=False, reason="flash_requires_user")
        if self._oem_override_active:
            return HeadlightCommandResult(accepted=False, reason="oem_override_active")
        if self._fault_active:
            return HeadlightCommandResult(accepted=False, reason=self._fault_code or "fault_active")

        if self._state in {"UP", "MOVING_UP"}:
            self._flash_return_pending = False
            return self.command_down(reason="flash_return")

        self._flash_return_pending = True
        self._flash_hold_started_mono = None
        return self._request_move("UP", reason="flash_up")

    def tick(self) -> bool:
        now = time.monotonic()
        changed = False

        if self._oem_override_active and self._state != "OEM_OVERRIDE":
            self._state = "OEM_OVERRIDE"
            self._clear_motion_state()
            return True

        if self._state in {"MOVING_UP", "MOVING_DOWN"} and self._move_started_mono is not None:
            elapsed = now - self._move_started_mono
            if elapsed >= self._move_timeout_s:
                self._set_fault("MOVE_TIMEOUT")
                return True

            if self._simulate_limit_switches and elapsed >= self._simulated_move_duration_s:
                self._state = self._move_target_state
                self._move_started_mono = None
                self._last_move_end_mono = now
                changed = True
                if self._flash_return_pending and self._state == "UP":
                    self._flash_hold_started_mono = now

        if (
            self._flash_return_pending
            and self._state == "UP"
            and self._flash_hold_started_mono is not None
            and now - self._flash_hold_started_mono >= self._flash_hold_s
        ):
            result = self.command_down(reason="flash_complete_return")
            if result.accepted:
                changed = True
            self._flash_return_pending = False
            self._flash_hold_started_mono = None

        return changed

    def _request_move(self, target_state: str, *, reason: str) -> HeadlightCommandResult:
        if self._oem_override_active:
            return HeadlightCommandResult(accepted=False, reason="oem_override_active")
        if self._fault_active:
            return HeadlightCommandResult(accepted=False, reason=self._fault_code or "fault_active")
        if target_state == "UP" and not self._ignition_on:
            return HeadlightCommandResult(accepted=False, reason="ignition_off")

        if target_state == self._state:
            return HeadlightCommandResult(accepted=True, reason="already_in_state")

        now = time.monotonic()
        if now - self._last_move_end_mono < self._reversal_cooldown_s and self._state in {
            "UP",
            "DOWN",
        }:
            return HeadlightCommandResult(accepted=False, reason="reversal_cooldown")

        if target_state == "UP":
            self._state = "MOVING_UP"
            self._move_target_state = "UP"
        else:
            self._state = "MOVING_DOWN"
            self._move_target_state = "DOWN"
        self._move_started_mono = now
        self._down_requested_on_ignition_off = reason == "ignition_off_retract"
        return HeadlightCommandResult(accepted=True, reason=reason)

    def _set_fault(self, fault_code: str) -> None:
        self._fault_active = True
        self._fault_code = fault_code
        self._state = "FAULT"
        self._clear_motion_state()
        self._flash_return_pending = False
        self._flash_hold_started_mono = None

    def _clear_fault(self) -> None:
        self._fault_active = False
        self._fault_code = ""

    def _clear_motion_state(self) -> None:
        self._move_started_mono = None
        self._move_target_state = "DOWN"
