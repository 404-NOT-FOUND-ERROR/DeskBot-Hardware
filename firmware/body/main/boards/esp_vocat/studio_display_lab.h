#pragma once

#include <cstdint>
#include <cstring>
#include <initializer_list>

namespace deskbot_display_lab {

enum class Action : uint8_t {
    None, HomeTap, MenuOpen, MuyuTap, MenuBack, MemoOpen, MemoBack,
    AlarmOpen, AlarmBack, TimerOpen, TimerBack, TimerTest, ReminderStop,
    ShellOpen, ShellBack, ShellLive, ShellArchive, ShellToLive, ShellToHome,
};

inline const char* Name(Action action) {
    switch (action) {
        case Action::HomeTap: return "home-tap";
        case Action::MenuOpen: return "menu-open";
        case Action::MuyuTap: return "muyu-tap";
        case Action::MenuBack: return "menu-back";
        case Action::MemoOpen: return "memo-open";
        case Action::MemoBack: return "memo-back";
        case Action::AlarmOpen: return "alarm-open";
        case Action::AlarmBack: return "alarm-back";
        case Action::TimerOpen: return "timer-open";
        case Action::TimerBack: return "timer-back";
        case Action::TimerTest: return "timer-test";
        case Action::ReminderStop: return "reminder-stop";
        case Action::ShellOpen: return "shell-open";
        case Action::ShellBack: return "shell-back";
        case Action::ShellLive: return "shell-live";
        case Action::ShellArchive: return "shell-archive";
        case Action::ShellToLive: return "shell-to-live";
        case Action::ShellToHome: return "shell-to-home";
        default: return "";
    }
}

inline Action Parse(const char* operation) {
    if (std::strncmp(operation, "ui.", 3)) return Action::None;
    for (auto action : {Action::HomeTap, Action::MenuOpen, Action::MuyuTap, Action::MenuBack,
                        Action::MemoOpen, Action::MemoBack, Action::AlarmOpen, Action::AlarmBack,
                        Action::TimerOpen, Action::TimerBack, Action::TimerTest, Action::ReminderStop,
                        Action::ShellOpen, Action::ShellBack, Action::ShellLive, Action::ShellArchive,
                        Action::ShellToLive, Action::ShellToHome}) {
        if (!std::strcmp(operation + 3, Name(action))) return action;
    }
    return Action::None;
}

// The USB task queues one action. The existing LVGL input callback consumes it.
bool QueueTouch(Action action, const char* request_id);
void CancelTouch();
void LogMemory(const char* request_id);
void PageReady(const char* page);
#if DESKBOT_N32R16_PROFILE
void ReminderDue();
void PollTiming();
void LvglRenderStart();
#endif

}  // namespace deskbot_display_lab
