"""Unit and integration tests for Phase 4 Local Voice Stack."""

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.voice.devices import audio_device_manager
from backend.voice.dialogue import VoiceDialogueCoordinator
from backend.voice.stt import stt_engine
from backend.voice.tts import TTSManager, tts_manager
from backend.voice.wake_word import WakeWordDetector


def test_audio_device_manager() -> None:
    """Test device enumeration and default endpoints."""
    devices = audio_device_manager.list_devices()
    assert "inputs" in devices
    assert "outputs" in devices
    assert len(devices["inputs"]) > 0
    assert len(devices["outputs"]) > 0
    assert devices["default_input"] is not None
    assert devices["default_output"] is not None


def test_tts_voices_listing() -> None:
    """Test TTS voice enumeration."""
    voices = tts_manager.list_voices()
    assert len(voices) >= 1
    voice_names = [v["name"] for v in voices]
    assert any("Microsoft" in name or "David" in name or "Zira" in name for name in voice_names)


@pytest.mark.asyncio
async def test_tts_synthesis() -> None:
    """Test Windows SAPI speech synthesis produces valid WAV bytes."""
    wav_bytes = await tts_manager.active_engine.synthesize("System online.", rate=1.0)
    assert len(wav_bytes) > 44  # Valid WAV header
    # Verify RIFF WAV magic bytes
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"


def test_tts_sentence_splitting() -> None:
    """Test markdown stripping and sentence splitting for streamed playback."""
    mgr = TTSManager()
    text = "Hello! **JARVIS** is operational. How can I help you today?\nHere is another line."
    sentences = mgr.split_into_sentences(text)
    assert len(sentences) >= 3
    assert "**" not in sentences[1]
    assert sentences[0] == "Hello!"


def test_tts_session_invalidation() -> None:
    """Test speech session tracking prevents double-speaking."""
    mgr = TTSManager()
    session1 = mgr.new_session()
    assert mgr.is_session_active(session1)

    # Invalidate session
    mgr.cancel_speech()
    assert not mgr.is_session_active(session1)

    # Starting a new session invalidates previous session
    session2 = mgr.new_session()
    assert not mgr.is_session_active(session1)
    assert mgr.is_session_active(session2)


@pytest.mark.asyncio
async def test_stt_transcription_and_latency() -> None:
    """Test faster-whisper transcribes real audio and reports latency."""
    # Synthesize short audio with TTS
    wav_bytes = await tts_manager.active_engine.synthesize("Welcome home.", rate=1.0)
    assert len(wav_bytes) > 44

    # Transcribe synthesized audio
    res = await stt_engine.transcribe_bytes(wav_bytes, language="en")
    assert "text" in res
    assert "transcribe_time_sec" in res
    assert "real_time_factor" in res
    assert res["transcribe_time_sec"] > 0
    # Whisper should accurately recognize 'welcome'
    assert "welcome" in res["text"].lower()


def test_wake_word_detector_opt_in() -> None:
    """Verify wake word is strictly opt-in and toggles properly."""
    detector = WakeWordDetector()
    assert detector.enabled is False  # Never enabled at launch
    assert detector.is_listening is False

    detector.enable()
    assert detector.enabled is True

    detector.set_sensitivity(0.8)
    assert detector.sensitivity == 0.8

    detector.disable()
    assert detector.enabled is False
    assert detector.is_listening is False


def test_wake_word_zero_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify wake word processing makes 0 network requests."""
    detector = WakeWordDetector()
    detector.enable()

    # If any network socket or request is initiated, fail
    def _blocked_connect(*args, **kwargs):
        raise RuntimeError("Network call attempted during wake word processing!")

    import socket

    monkeypatch.setattr(socket.socket, "connect", _blocked_connect)

    # Process local dummy frame
    dummy_frame = b"\x00\x00" * 1280
    result = detector.process_pcm_frame(dummy_frame)
    assert isinstance(result, bool)


def test_voice_dialogue_coordinator() -> None:
    """Test barge-in interruption and spoken confirmations."""
    coord = VoiceDialogueCoordinator()

    # Barge-in halts active speech
    coord.on_tts_start("session-1")
    assert coord.is_jarvis_speaking is True
    barge_res = coord.handle_barge_in()
    assert barge_res["interrupted"] is True
    assert coord.is_jarvis_speaking is False

    # Immediate fast acknowledgment
    ack = coord.format_acknowledgment()
    assert ack == "On it."

    # Spoken confirmation flow
    prompt = coord.build_spoken_confirmation("T2", "delete_file", "report.pdf")
    assert "delete file" in prompt.lower()
    assert "report.pdf" in prompt

    # Spoken evaluation
    assert coord.evaluate_spoken_response("Yes please do it") == "approved"
    coord.build_spoken_confirmation("T2", "delete_file")
    assert coord.evaluate_spoken_response("No cancel that") == "denied"


def test_voice_rest_api() -> None:
    """Test voice endpoints through FastAPI TestClient."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    test_app = create_app()
    with TestClient(test_app) as client:
        # 1. Devices endpoint
        dev_res = client.get("/voice/devices", headers=auth_headers)
        assert dev_res.status_code == 200
        data = dev_res.json()
        assert "inputs" in data
        assert "outputs" in data

        # 2. Voices endpoint
        voices_res = client.get("/voice/voices", headers=auth_headers)
        assert voices_res.status_code == 200
        voices = voices_res.json()
        assert len(voices) >= 1

        # 3. TTS Synthesize endpoint
        synth_res = client.post(
            "/voice/tts/synthesize",
            headers=auth_headers,
            json={"text": "Hello test.", "rate": 1.0},
        )
        assert synth_res.status_code == 200
        assert synth_res.headers["content-type"] == "audio/wav"
        assert len(synth_res.content) > 44

        # 4. Wake word status and toggle
        ww_res = client.get("/voice/wake-word/status", headers=auth_headers)
        assert ww_res.status_code == 200
        assert "enabled" in ww_res.json()

        toggle_res = client.post(
            "/voice/wake-word/toggle",
            headers=auth_headers,
            json={"enabled": True, "sensitivity": 0.65},
        )
        assert toggle_res.status_code == 200
        assert toggle_res.json()["enabled"] is True
        assert toggle_res.json()["sensitivity"] == 0.65


@pytest.mark.asyncio
async def test_echo_and_self_transcription_prevention() -> None:
    """Verify that synthesized speech loopback is suppressed and not forwarded to the brain."""
    coordinator = VoiceDialogueCoordinator()
    tts = TTSManager()

    # 1. Synthesize speech through TTS
    wav_bytes = await tts.active_engine.synthesize("System ready for deployment.", rate=1.0)
    assert len(wav_bytes) > 44

    # 2. Simulate Whisper transcribing the audio
    res = await stt_engine.transcribe_bytes(wav_bytes, language="en")
    transcript = res.get("text", "")
    assert len(transcript) > 0

    # 3. Simulate JARVIS active speech state
    session_id = tts.new_session()
    coordinator.on_tts_start(session_id)
    assert coordinator.is_jarvis_speaking is True

    # 4. Incoming STT matching self-spoken audio must be suppressed
    filter_res = coordinator.filter_stt_transcript(transcript)
    assert filter_res["forward_to_brain"] is False
    assert filter_res["reason"] == "self_echo_suppressed"

    # 5. Spoken barge-in interrupt must be recognized and halt speech
    barge_res = coordinator.filter_stt_transcript("JARVIS stop talking please")
    assert barge_res["forward_to_brain"] is False
    assert barge_res["reason"] == "barge_in"
    assert coordinator.is_jarvis_speaking is False

    # 6. When JARVIS finishes speaking, normal commands pass through
    coordinator.on_tts_finish(session_id)
    normal_res = coordinator.filter_stt_transcript("Open calculator")
    assert normal_res["forward_to_brain"] is True
    assert normal_res["reason"] == "normal"
    assert normal_res["transcript"] == "Open calculator"


def test_voice_approval_exact_readback_and_echo_gating() -> None:
    """Verify exact action read-back in spoken confirmation and strict echo gating."""
    import time

    coordinator = VoiceDialogueCoordinator(echo_cooldown_seconds=1.0)

    # 1. WhatsApp confirmation read-back
    prompt_wa = coordinator.build_spoken_confirmation(
        tier="T3",
        action="whatsapp_message",
        target="Priya",
        details={
            "recipient": "Priya",
            "phone": "+919876543210",
            "message": "I will arrive at 6 PM",
        },
    )
    assert "Priya" in prompt_wa
    assert "+919876543210" in prompt_wa
    assert "I will arrive at 6 PM" in prompt_wa
    assert "Say yes to approve or no to cancel" in prompt_wa

    # 2. Echo Gating: While JARVIS is speaking, affirmative reply MUST be rejected
    coordinator.on_tts_start("session-test-1")
    assert coordinator.is_jarvis_speaking is True
    res_speaking = coordinator.evaluate_spoken_response("yes proceed")
    assert res_speaking == "echo_gated"
    assert coordinator.pending_confirmation is not None

    # 3. Echo Gating: Immediately after TTS finishes (cooldown active), affirmative reply MUST still be rejected
    coordinator.on_tts_finish("session-test-1")
    assert coordinator.is_jarvis_speaking is False
    res_cooldown = coordinator.evaluate_spoken_response("yes, do it")
    assert res_cooldown == "echo_gated"
    assert coordinator.pending_confirmation is not None

    # 4. After cooldown expires, affirmative reply is approved
    time.sleep(1.05)
    res_approved = coordinator.evaluate_spoken_response("yes proceed")
    assert res_approved == "approved"
    assert coordinator.pending_confirmation is None

    # 5. Destructive delete confirmation read-back and denial
    prompt_del = coordinator.build_spoken_confirmation(
        tier="T4",
        action="recycle_file",
        target="C:\\Users\\pc\\Desktop\\notes.txt",
    )
    assert "notes.txt" in prompt_del
    assert "Windows Recycle Bin" in prompt_del
    time.sleep(0.1)
    res_denied = coordinator.evaluate_spoken_response("no, cancel that")
    assert res_denied == "denied"
    assert coordinator.pending_confirmation is None
