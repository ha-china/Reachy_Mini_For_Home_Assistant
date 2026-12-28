"""
Reachy Mini for Home Assistant Application

This is the main entry point for the Reachy Mini application that integrates
with Home Assistant via ESPHome protocol for voice control.
"""

import asyncio
import logging
import sys
import threading

import numpy as np
from reachy_mini import ReachyMiniApp
from reachy_mini.reachy_mini import SLEEP_HEAD_POSE
from reachy_mini.utils.interpolation import distance_between_poses

from .voice_assistant import VoiceAssistantService

logger = logging.getLogger(__name__)

_SLEEP_HEAD_TRANSLATION_TOLERANCE_M = 0.05
_SLEEP_HEAD_ROTATION_TOLERANCE_RAD = 0.35


def _ensure_motors_enabled(reachy_mini) -> None:
    """Re-enable head motors if the daemon left them disabled.

    The daemon's app manager disables the motors when an app stops while
    the head is in the sleep pose ("Robot is asleep; leaving it limp").
    This app's idle rest pose is the sleep pose, so after every app
    restart the motors come up disabled and the robot stays limp: no
    wake-up movement, no listening animation. The SDK's ``wake_up()``
    does not re-enable them, so this runs before the wake-up check.

    See issue #74.
    """
    try:
        reachy_mini.enable_motors()
    except Exception as e:
        logger.warning("Could not enable motors at startup: %s", e)


def _wake_up_if_sleeping(reachy_mini) -> None:
    """Run the SDK wake-up movement if the robot starts from the sleep pose."""
    try:
        head_pose = reachy_mini.get_current_head_pose()
    except Exception as e:
        logger.warning("Could not read robot pose before startup wake-up check: %s", e)
        return

    try:
        distances = distance_between_poses(np.asarray(head_pose), SLEEP_HEAD_POSE)
        if float(distances[0]) <= _SLEEP_HEAD_TRANSLATION_TOLERANCE_M and float(distances[1]) <= _SLEEP_HEAD_ROTATION_TOLERANCE_RAD:
            logger.info("Robot is in sleep pose; running wake-up movement.")
            reachy_mini.wake_up()
    except Exception as e:
        logger.warning("Startup wake-up check failed: %s", e)


class ReachyMiniHaVoice(ReachyMiniApp):
    """
    Reachy Mini for Home Assistant Application.

    This app runs an ESPHome-compatible server that connects
    to Home Assistant for STT/TTS processing while providing local
    wake word detection and robot motion feedback.
    """

    # No custom web UI needed - configuration is automatic via Home Assistant
    custom_app_url: str | None = None

    def __init__(self, *args, **kwargs):
        """Initialize the app."""
        super().__init__(*args, **kwargs)
        self.stop_event = threading.Event()

    def wrapped_run(self, *args, **kwargs) -> None:
        """
        Override wrapped_run to handle Reachy Mini connection failures.
        """
        logger.info("Starting Reachy Mini HA Voice App...")

        # Connect to ReachyMini
        try:
            logger.info("Attempting to connect to Reachy Mini...")
            super().wrapped_run(*args, **kwargs)
        except TimeoutError as e:
            logger.error(f"Timeout connecting to Reachy Mini: {e}")
            sys.exit(1)
        except Exception as e:
            error_str = str(e)
            if "Unable to connect" in error_str or "Timeout" in error_str:
                logger.error(f"Failed to connect to Reachy Mini: {e}")
                sys.exit(1)
            else:
                raise

    def run(self, reachy_mini, stop_event: threading.Event) -> None:
        """
        Main application entry point.

        Args:
            reachy_mini: The Reachy Mini robot instance (required, cannot be None)
            stop_event: Event to signal graceful shutdown
        """
        logger.info("Starting Reachy Mini for Home Assistant...")

        _ensure_motors_enabled(reachy_mini)
        _wake_up_if_sleeping(reachy_mini)

        # Create and run the HA service
        service = VoiceAssistantService(reachy_mini)

        # Always create a new event loop to avoid conflicts with SDK
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        logger.debug("Created new event loop for HA service")

        try:
            loop.run_until_complete(service.start())

            logger.info("=" * 50)
            logger.info("Reachy Mini for Home Assistant Started!")
            logger.info("=" * 50)
            logger.info("ESPHome Server: 0.0.0.0:6053")
            logger.info("Camera Server: 0.0.0.0:8081")
            logger.info("Wake word: Okay Nabu")
            logger.info("Motion control: enabled")
            logger.info("Camera: enabled (Reachy Mini)")
            logger.info("=" * 50)
            logger.info("To connect from Home Assistant:")
            logger.info("  Settings -> Devices & Services -> Add Integration")
            logger.info("  -> ESPHome -> Enter this device's IP:6053")
            logger.info("  -> Generic Camera -> http://<ip>:8081/stream")
            logger.info("=" * 50)

            # Wait for stop signal - keep event loop running
            # We need to keep the event loop alive to handle ESPHome connections
            while not stop_event.is_set():
                loop.run_until_complete(asyncio.sleep(0.1))

        except KeyboardInterrupt:
            logger.info("Keyboard interruption in main thread... closing server.")
        except Exception as e:
            logger.error(f"Error running Reachy Mini HA: {e}")
            raise
        finally:
            logger.info("Shutting down Reachy Mini HA...")
            try:
                loop.run_until_complete(service.stop())
            except Exception as e:
                logger.error(f"Error stopping service: {e}")

            # Note: Robot connection cleanup is handled by SDK's context manager
            # in wrapped_run(). We only need to close our event loop here.

            # Close event loop
            try:
                loop.close()
            except Exception as e:
                logger.debug(f"Error closing event loop: {e}")

            logger.info("Reachy Mini HA stopped.")


# This is called when running as: python -m reachy_mini_home_assistant.main
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Reduce verbosity for some noisy modules
    logging.getLogger("reachy_mini.media.media_manager").setLevel(logging.WARNING)
    logging.getLogger("reachy_mini.media.camera_base").setLevel(logging.WARNING)
    logging.getLogger("reachy_mini.media.audio_base").setLevel(logging.WARNING)
    logging.getLogger("matplotlib").setLevel(logging.WARNING)

    app = ReachyMiniHaVoice()
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()
