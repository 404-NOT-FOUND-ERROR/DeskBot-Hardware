"""Use the firmware's event callbacks in the host player harness."""

from pathlib import Path

def write_inputs(root: Path, out: Path) -> None:
    body = root / "firmware/body/main"
    board = body / "boards/esp_vocat"
    fragments = []

    def fragment(path, start, end, before="", after="", *, within=None):
        source = path.read_text(encoding="utf-8")
        try:
            first = source.index(start, source.index(within) + len(within) if within else 0)
            last = source.index(end, first + len(start))
        except ValueError as error:
            raise ValueError(f"{path.relative_to(root)}: callback source boundary changed ({start.strip()})") from error
        line = source.count("\n", 0, first) + 1
        return (f'{before}\n#line {line} "{path.relative_to(root).as_posix()}"\n'
                f'{source[first:last]}\n{after}\n')

    def include(*args, **kwargs):
        fragments.append(fragment(*args, **kwargs))

    application = body / "application.cc"
    include(application, "void Application::StartListening(", "void Application::StopListening(")
    include(application, "bool Application::OpenAudioChannel(", "// The Main Event Loop controls")
    include(application, "void Application::AbortSpeaking(", "void Application::Reboot(")
    include(application, "void Application::WakeWordInvoke(", "bool Application::CanEnterSleepMode(")
    include(application, "        // Parse JSON data\n", '        } else if (strcmp(type->valuestring, "mcp")',
            "void Application::ReceiveJson(const cJSON* root) {\n"
            "    auto* display = Board::GetInstance().GetDisplay();", "    }\n}",
            within="    protocol_->OnIncomingJson([this, display](const cJSON* root) {")
    display = body / "display/emote_display.cc"
    include(display, "void EmoteDisplay::SetEmotion(", "    static const std::unordered_map",
            after="}")  # End at the independent actuator mapping.
    include(display, "void EmoteDisplay::SetStatus(", "void EmoteDisplay::ShowNotification(")
    include(board / "touch_sensor.cc", "static void ScheduleHeadTouchResponse(", "#if TOUCH_SLIDER_ENABLED",
            before="#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_LAYERED_FACE")

    reminder = board / "customer_ui/alarm_end.cc"
    include(reminder, "constexpr int kTimer =", "lv_obj_t *page", before="namespace reminder {")
    include(reminder, "void ShowNext()", "void Snooze(", after="}")
    base = board / "base_control.cc"
    include(base, "            int64_t current_time = esp_timer_get_time()", "            break;",
            "#define DESKBOT_N32R16_PROFILE 1\nvoid BaseControl::ReceiveAlive() {\n"
            "    auto* emote_display = Board::GetInstance().GetDisplay();",
            "}\n#undef DESKBOT_N32R16_PROFILE", within="        case VOCAT_BASE_CMD_RECV_HEARTBEAT_ALIVE: {")
    include(base, "void BaseControl::HeartbeatCheckTimerCallback(", "bool BaseControl::WaitForCalibrationComplete(")
    types = fragment(body / "protocols/protocol.h", "enum AbortReason {", "class Protocol {")
    types += fragment(board / "base_control.h", "    static constexpr int64_t HEARTBEAT_TIMEOUT_MS", "\n",
                      "namespace daily_interaction {", "}")
    (out / "daily_interaction_types.inc").write_text(types, encoding="utf-8")
    (out / "daily_interaction_inputs.inc").write_text("".join(fragments), encoding="utf-8")
