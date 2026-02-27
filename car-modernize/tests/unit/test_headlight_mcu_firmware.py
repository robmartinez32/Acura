from __future__ import annotations

import time

from mcus.headlight_mcu.firmware import HeadlightMCUFirmware


def _tick_until(
    condition: callable[[], bool],
    controller: HeadlightMCUFirmware,
    timeout_s: float,
) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        controller.tick()
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_headlight_mcu_reaches_up_with_simulated_limits() -> None:
    controller = HeadlightMCUFirmware(simulate_limit_switches=True, simulated_move_duration_s=0.08)
    result = controller.command_up()
    assert result.accepted is True
    assert _tick_until(lambda: controller.snapshot()["state"] == "UP", controller, timeout_s=1.0)


def test_headlight_mcu_times_out_when_no_limit_feedback() -> None:
    controller = HeadlightMCUFirmware(
        move_timeout_s=0.12,
        simulate_limit_switches=False,
    )
    result = controller.command_up()
    assert result.accepted is True
    assert _tick_until(lambda: controller.snapshot()["state"] == "FAULT", controller, timeout_s=1.0)
    assert controller.snapshot()["fault_code"] == "MOVE_TIMEOUT"


def test_headlight_mcu_oem_override_blocks_commands() -> None:
    controller = HeadlightMCUFirmware()
    controller.set_oem_override(True)
    result = controller.command_up()
    assert result.accepted is False
    assert result.reason == "oem_override_active"
    assert controller.snapshot()["state"] == "OEM_OVERRIDE"


def test_headlight_mcu_flash_requires_user_initiation() -> None:
    controller = HeadlightMCUFirmware()
    result = controller.command_flash(user_initiated=False)
    assert result.accepted is False
    snapshot = controller.snapshot()
    assert snapshot["state"] == "FAULT"
    assert snapshot["fault_code"] == "FLASH_REQUIRES_USER"
