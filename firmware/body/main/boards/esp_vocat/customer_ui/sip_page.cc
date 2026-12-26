#ifdef DESKBOT_SAMPLE_PAGES
#include "sip_page.h"

#include "application.h"
#include "clock_face.h"
#include "esp_log.h"
#include "esp_lv_adapter.h"
#include "sip_store.h"
#include "tool_face.h"

LV_FONT_DECLARE(deskbot_clock_digits);

namespace deskbot_sip {
namespace {
namespace face = deskbot_tool_face;
namespace scene = deskbot_tool_scene;
Counter counter(DESKBOT_TOOL_SIP_MAX_CUPS, DESKBOT_TOOL_SIP_TAP_SLOP);
lv_obj_t* count_label;
lv_obj_t* caption;
bool visible;
bool loaded;
PendingSave pending;

void Render() {
    if (loaded) lv_label_set_text_fmt(count_label, "%u", unsigned(counter.Cups()));
    lv_label_set_text(caption, loaded ? scene::kSipUnit.text : "读取失败");
}

void QueueSave() {
    if (!pending.Offer(counter.Cups())) return;
    Application::GetInstance().Schedule([] {
        const auto value = pending.Take();
        const auto result = SaveCount(value);
        if (result == ESP_OK) return;
        ESP_LOGW("Sip", "Save failed: %s", esp_err_to_name(result));
        if (esp_lv_adapter_lock(100) != ESP_OK) return;
        if (pending.Empty() && value == counter.Cups()) lv_label_set_text(caption, "保存失败");
        esp_lv_adapter_unlock();
    });
}

void Handle(lv_event_t* event, Action action) {
    if (!visible || !loaded) return;
    switch (lv_event_get_code(event)) {
    case LV_EVENT_PRESSED: {
        const auto p = deskbot_clock_face::Point(event);
        counter.Press(action, p.x, p.y);
        break;
    }
    case LV_EVENT_PRESSING: {
        const auto p = deskbot_clock_face::Point(event);
        counter.Move(p.x, p.y);
        break;
    }
    case LV_EVENT_PRESS_LOST:
    case LV_EVENT_LONG_PRESSED:
        counter.Cancel();
        break;
    case LV_EVENT_SHORT_CLICKED: {
        const auto p = deskbot_clock_face::Point(event);
        if (counter.ShortClick(action, p.x, p.y)) {
            Render();
            QueueSave();
        }
        break;
    }
    default:
        break;
    }
}

void AddCup(lv_event_t* event) { Handle(event, Action::Add); }
void UndoCup(lv_event_t* event) { Handle(event, Action::Undo); }
}  // namespace

lv_obj_t* CreatePage(lv_obj_t* parent) {
    auto* page = lv_obj_create(parent);
    face::Surface(page);
    face::Background(page, face::BackgroundKind::Timer);
    face::Place(face::Label(page, scene::kSipTitle.text, DESKBOT_TOOL_CLOCK_TIMER_ACCENT), scene::kSipTitle);
    count_label = face::Label(page, "", DESKBOT_TOOL_TEXT, &deskbot_clock_digits);
    face::Place(count_label, scene::kSipCount);
    caption = face::Label(page, "", DESKBOT_TOOL_MUTED);
    face::Place(caption, scene::kSipUnit);
    auto* undo = face::Button(page, scene::kSipUndo, DESKBOT_TOOL_CLOCK_TRACK, DESKBOT_TOOL_TEXT);
    auto* add = face::Button(page, scene::kSipAdd, DESKBOT_TOOL_CLOCK_TIMER_ACCENT, DESKBOT_TOOL_CLOCK_INK);
    DESKBOT_BIND_SIP_UNDO(undo, page);
    DESKBOT_BIND_SIP_ADD(add, page);
    loaded = LoadCount(counter) == ESP_OK;
    Render();
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    return page;
}

void SetPageVisible(lv_obj_t*, bool active) {
    visible = active;
    counter.Cancel();
}
}  // namespace deskbot_sip
#endif
