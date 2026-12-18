#define DESKBOT_INCLUDE_SHELL_ART
#include "shell_page.h"
#include "application.h"
#include "clock_face.h"
#include "display/emote_display.h"
#include "esp_lv_adapter.h"
#include "esp_vocat.h"
#include "studio_role_player.h"
#include "tool_face.h"
#include <array>
#include <cstdio>
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
#include "studio_display_lab.h"
#include "system_info.h"
#endif

namespace deskbot_shell {
namespace {
namespace face = deskbot_tool_face;
namespace scene = deskbot_tool_scene;
namespace clock = deskbot_clock_face;
using Recognition = BaseMagneticRecognition;
using Status = Recognition::Status;
using Query = BaseMagneticObserver::QueryResult;

constexpr auto kIcon = face::Art(kShellIconPixels, kShellIconWidth, kShellIconHeight, LV_COLOR_FORMAT_RGB565A8);
constexpr auto kFigure = face::Art(kShellFigurePixels, kShellFigureWidth, kShellFigureHeight, LV_COLOR_FORMAT_RGB565A8);


#ifndef DESKBOT_DISPLAY_LAB_ENABLE
enum class View { Home, Live, Archive, Count };
#endif
lv_obj_t* root;
lv_obj_t* active_view;
std::array<lv_obj_t*, static_cast<size_t>(View::Count)> views{};
lv_obj_t* role;
lv_obj_t* score;
lv_obj_t* state;
lv_obj_t* progress;
lv_obj_t* live_axes;
struct ArchiveColumn {
    lv_obj_t* name;
    lv_obj_t* axes[3];
};
ArchiveColumn archive_current{};
ArchiveColumn archive_previous{};
lv_obj_t* archive_status;
lv_timer_t* refresh;
unsigned visit;
uint8_t matched;
uint8_t previous;

void Show(View next);

BaseControl* Base() {
    auto* board = dynamic_cast<EspS3Cat*>(&Board::GetInstance());
    return board ? board->GetBaseControl() : nullptr;
}

lv_obj_t* Text(lv_obj_t* content, const scene::Object& spec, unsigned color,
               const lv_font_t* font = &font_puhui_14_1) {
    auto* label = face::Label(content, spec.text, color, font);
    face::Place(label, spec);
    lv_label_set_long_mode(label, LV_LABEL_LONG_DOT);
    return label;
}

void OpenHome(lv_event_t*) {
    Show(View::Home);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    deskbot_display_lab::PageReady("SHELL");
#endif
}

void OpenLive(lv_event_t*) {
    Show(View::Live);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    deskbot_display_lab::PageReady("SHELL_LIVE");
#endif
}

void OpenArchive(lv_event_t*) {
    Show(View::Archive);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    deskbot_display_lab::PageReady("SHELL_ARCHIVE");
#endif
}

const char* StatusText(Status status) {
    switch (status) {
    case Status::Collecting: return "正在采样";
    case Status::Unstable: return "磁场波动";
    case Status::Stale: return "读数已过期";
    case Status::NoProfiles: return "本体暂无登记";
    case Status::Known: return "识别置信度";
    case Status::Unknown: return "请在电脑确认新壳";
    case Status::Ambiguous: return "请在电脑确认外壳";
    case Status::UnsupportedSensor: return "传感器不支持";
    case Status::NoData: return "等待底座读数";
    }
    return "等待底座读数";
}

void UpdateLive(lv_timer_t*) {
    Recognition::Snapshot reading{};
    auto* base = Base();
    const auto result = base ? base->IdentifyMagnetic(esp_timer_get_time() / 1000, &reading) : Query::NoData;
    const bool active = result == Query::Ok && reading.status != Status::Stale;
    const bool known = active && reading.status == Status::Known;
    if (known && reading.matched_profile_id && matched != reading.matched_profile_id) {
        previous = matched;
        matched = reading.matched_profile_id;
    }
    char number[12] = "--";
    if (known) std::snprintf(number, sizeof(number), "%d%%", reading.confidence);
    clock::SetText(score, number);
    clock::SetText(state, result == Query::Busy ? "正在读取" : StatusText(reading.status));
    const auto value = known ? reading.confidence : 0;
    if (lv_bar_get_value(progress) != value) lv_bar_set_value(progress, value, LV_ANIM_OFF);

    char axes[46] = "X --     Y --     Z --";
    if (active && reading.sensor_supported)
        std::snprintf(axes, sizeof(axes), "X %d     Y %d     Z %d", reading.x, reading.y, reading.z);
    clock::SetText(live_axes, axes);
}

void ReadRole(unsigned request) {
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && CONFIG_DESKBOT_ROLE_ACTIVATION_ENABLE
    // Resolve the running role outside the LVGL lock.
    Application::GetInstance().Schedule([request] {
        deskbot_role::Details roles{};
        auto* display = dynamic_cast<emote::EmoteDisplay*>(Board::GetInstance().GetDisplay());
        if (display && display->GetEmoteHandle()) roles = deskbot_role::Describe(display->GetEmoteHandle());
        if (esp_lv_adapter_lock(-1) != ESP_OK) return;
        if (visit == request) {
            const auto index = roles.rendered < roles.count ? roles.rendered : roles.target;
            clock::SetText(role, roles.loaded && index < roles.count ? roles.roles[index] : "暂无角色");
        }
        esp_lv_adapter_unlock();
    });
#else
    (void)request;
#endif
}

void BuildHome(lv_obj_t* content) {
    face::IllustratedTitle(content, scene::kShellHomeTitle, DESKBOT_TOOL_SHELL, &kIcon);
    face::Place(face::Image(content, &kFigure), scene::kShellHomeFigure);
    role = Text(content, scene::kShellHomeRole, DESKBOT_TOOL_TEXT);
    Text(content, scene::kShellHomeIntro, DESKBOT_TOOL_MUTED);
    auto* action = clock::Button(content, scene::kShellHomeRecognition);
    DESKBOT_BIND_SHELL_HOME_RECOGNITION(action, content);
}

void BuildLive(lv_obj_t* content) {
    face::IllustratedTitle(content, scene::kShellLiveTitle, DESKBOT_TOOL_SHELL, &kIcon);
    score = Text(content, scene::kShellLiveScore, DESKBOT_TOOL_TEXT, &lv_font_montserrat_40);
    state = Text(content, scene::kShellLiveState, DESKBOT_TOOL_MUTED);
    progress = lv_bar_create(content);
    lv_obj_remove_style_all(progress);
    lv_obj_remove_flag(progress, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(progress, LV_OBJ_FLAG_SCROLLABLE);
    face::Place(progress, scene::kShellLiveProgress);
    lv_obj_set_style_bg_color(progress, lv_color_hex(DESKBOT_TOOL_TRACK), LV_PART_MAIN);
    lv_obj_set_style_bg_color(progress, lv_color_hex(DESKBOT_TOOL_SHELL), LV_PART_INDICATOR);
    for (auto part : {LV_PART_MAIN, LV_PART_INDICATOR}) {
        lv_obj_set_style_bg_opa(progress, LV_OPA_COVER, part);
        lv_obj_set_style_radius(progress, LV_RADIUS_CIRCLE, part);
    }
    Text(content, scene::kShellLiveReadings, DESKBOT_TOOL_MUTED);
    live_axes = Text(content, scene::kShellLiveAxes, DESKBOT_TOOL_TEXT);
    auto* home = clock::Button(content, scene::kShellLiveHome);
    auto* archive = clock::Button(content, scene::kShellLiveArchive);
    DESKBOT_BIND_SHELL_LIVE_HOME(home, content);
    DESKBOT_BIND_SHELL_LIVE_ARCHIVE(archive, content);
}

const Recognition::Profile* FindProfile(const Recognition::Profile* profiles, size_t count, uint8_t id) {
    for (size_t i = 0; i < count; ++i)
        if (profiles[i].valid && profiles[i].id == id) return &profiles[i];
    return nullptr;
}

void BuildArchive(lv_obj_t* content) {
    face::IllustratedTitle(content, scene::kShellArchiveTitle, DESKBOT_TOOL_SHELL, &kIcon);
    Text(content, scene::kShellArchiveCurrentHead, DESKBOT_TOOL_MUTED);
    Text(content, scene::kShellArchivePreviousHead, DESKBOT_TOOL_MUTED);
    archive_current.name = Text(content, scene::kShellArchiveCurrentName, DESKBOT_TOOL_TEXT);
    archive_previous.name = Text(content, scene::kShellArchivePreviousName, DESKBOT_TOOL_TEXT);
    constexpr const scene::Object* heads[] = {&scene::kShellArchiveXHead, &scene::kShellArchiveYHead, &scene::kShellArchiveZHead};
    constexpr const scene::Object* current[] = {&scene::kShellArchiveCurrentX, &scene::kShellArchiveCurrentY, &scene::kShellArchiveCurrentZ};
    constexpr const scene::Object* previous[] = {&scene::kShellArchivePreviousX, &scene::kShellArchivePreviousY, &scene::kShellArchivePreviousZ};
    for (int i = 0; i < 3; ++i) {
        Text(content, *heads[i], DESKBOT_TOOL_MUTED);
        archive_current.axes[i] = Text(content, *current[i], DESKBOT_TOOL_TEXT);
        archive_previous.axes[i] = Text(content, *previous[i], DESKBOT_TOOL_TEXT);
    }
    archive_status = Text(content, scene::kShellArchiveStatus, DESKBOT_TOOL_MUTED);
    auto* action = clock::Button(content, scene::kShellArchiveRecognition);
    DESKBOT_BIND_SHELL_ARCHIVE_RECOGNITION(action, content);
}

void UpdateArchiveColumn(const ArchiveColumn& column, const Recognition::Profile* profile, const char* empty) {
    clock::SetText(column.name, profile ? profile->name : empty);
    const int axes[] = {profile ? profile->x : 0, profile ? profile->y : 0, profile ? profile->z : 0};
    for (int i = 0; i < 3; ++i) {
        char value[8] = "--";
        if (profile) std::snprintf(value, sizeof(value), "%d", axes[i]);
        clock::SetText(column.axes[i], value);
    }
}

void UpdateArchive() {
    Recognition::Profile profiles[Recognition::kMaxProfiles];
    size_t count = 0;
    auto* base = Base();
    const auto result = base ? base->ListMagneticProfiles(profiles, Recognition::kMaxProfiles, &count) : Query::NoData;
    UpdateArchiveColumn(archive_current, FindProfile(profiles, count, matched), "未登记");
    UpdateArchiveColumn(archive_previous, FindProfile(profiles, count, previous), "暂无");
    clock::SetText(archive_status, count ? "" : result == Query::Busy ? "正在读取" : "电脑档案请在电脑查看");
}

void Show(View next) {
    ++visit;
    if (refresh) lv_timer_pause(refresh);
    if (active_view) lv_obj_add_flag(active_view, LV_OBJ_FLAG_HIDDEN);
    if (!active_view) face::Background(root, face::BackgroundKind::Shell);
    auto*& content = views[static_cast<size_t>(next)];
    if (!content) {
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
        constexpr const char* before[] = {"shell-home-widgets-before", "shell-live-widgets-before",
                                          "shell-archive-widgets-before"};
        constexpr const char* after[] = {"shell-home-widgets-after", "shell-live-widgets-after",
                                         "shell-archive-widgets-after"};
        SystemInfo::LogHeapPhase(before[static_cast<size_t>(next)]);
#endif
        content = lv_obj_create(root);
        lv_obj_remove_style_all(content);
        lv_obj_set_size(content, LV_PCT(100), LV_PCT(100));
        lv_obj_remove_flag(content, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_remove_flag(content, LV_OBJ_FLAG_SCROLLABLE);
        switch (next) {
        case View::Home: BuildHome(content); break;
        case View::Live: BuildLive(content); break;
        case View::Archive: BuildArchive(content); break;
        case View::Count: break;
        }
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
        SystemInfo::LogHeapPhase(after[static_cast<size_t>(next)]);
#endif
    }
    active_view = content;
    lv_obj_remove_flag(active_view, LV_OBJ_FLAG_HIDDEN);
    switch (next) {
    case View::Home: ReadRole(visit); break;
    case View::Live:
        UpdateLive(nullptr);
        if (!refresh) refresh = lv_timer_create(UpdateLive, DESKBOT_TOOL_SHELL_FACE_REFRESH_MS, nullptr);
        else {
            lv_timer_reset(refresh);
            lv_timer_resume(refresh);
        }
        break;
    case View::Archive: UpdateArchive(); break;
    case View::Count: break;
    }
}
}  // namespace

lv_obj_t* CreatePage(lv_obj_t* parent) {
    root = lv_obj_create(parent);
    face::Surface(root);
    lv_obj_add_flag(root, LV_OBJ_FLAG_HIDDEN);
    return root;
}

void SetPageVisible(lv_obj_t*, bool visible) {
    if (visible) Show(View::Home);
    else {
        ++visit;
        if (refresh) lv_timer_pause(refresh);
    }
}

#ifdef DESKBOT_DISPLAY_LAB_ENABLE
bool Showing(View view) {
    return root && !lv_obj_has_flag(root, LV_OBJ_FLAG_HIDDEN) &&
           active_view && active_view == views[static_cast<size_t>(view)];
}
#endif
}  // namespace deskbot_shell
