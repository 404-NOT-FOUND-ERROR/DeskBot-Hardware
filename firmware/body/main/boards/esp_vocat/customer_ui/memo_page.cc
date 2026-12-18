#include "memo_page.h"

#include "application.h"
#include "memo_store.h"
#include "system_info.h"
#include "tool_face.h"
#undef DESKBOT_INCLUDE_MEMO_ART
#include <array>
#include <cstdio>
#include <cstring>
#include <esp_attr.h>
#include <esp_lv_adapter.h>

namespace deskbot_memo {
namespace {

namespace scene = deskbot_tool_scene;
using deskbot_tool_face::Label;
using deskbot_tool_face::Place;

constexpr int kRowInset = DESKBOT_TOOL_MEMO_FACE_ROW_INSET;
constexpr int kCheckSize = DESKBOT_TOOL_MEMO_FACE_CHECK_SIZE;
constexpr int kLabelX = kRowInset + kCheckSize + DESKBOT_TOOL_MEMO_FACE_ROW_GAP;
constexpr int kLabelWidth = scene::kMemoList.w - kLabelX - kRowInset;

// UI state is owned by LVGL. Storage work runs on the application queue.
EXT_RAM_BSS_ATTR Snapshot shown;
std::array<lv_obj_t*, kCapacity> rows{}, markers{}, labels{};
std::array<const Note*, kCapacity> displayed{};
lv_obj_t *list, *summary, *empty, *scroll_arc, *confirm, *detail;
constexpr int kScrollHalfAngle = DESKBOT_TOOL_MEMO_FACE_SCROLL_HALF_ANGLE;
constexpr int kScrollSweep = kScrollHalfAngle * 2;
uint32_t generation = 0;
uint32_t confirm_id = 0;
uint32_t pressed_id = 0;
bool visible = false;
bool pending = false;

void DrawNoteIcon(lv_event_t* event) {
    lv_area_t bounds;
    lv_obj_get_coords(lv_event_get_current_target_obj(event), &bounds);
    constexpr int size = DESKBOT_TOOL_MEMO_FACE_TITLE_ICON_SIZE;
    const auto point = [&bounds](int x, int y) -> lv_point_precise_t {
        return {bounds.x1 + (x * size + 12) / 24, bounds.y1 + (y * size + 12) / 24};
    };
    constexpr int segments[][4] = {
        {4, 21, 4, 3}, {4, 3, 15, 3}, {15, 3, 20, 8}, {20, 8, 20, 21},
        {20, 21, 4, 21}, {14, 3, 14, 9}, {14, 9, 20, 9}, {8, 13, 16, 13}, {8, 17, 14, 17},
    };
    lv_draw_line_dsc_t line;
    lv_draw_line_dsc_init(&line);
    line.color = lv_color_hex(DESKBOT_TOOL_MEMO);
    line.width = 1;
    line.round_start = line.round_end = 1;
    auto* layer = lv_event_get_layer(event);
    for (const auto& segment : segments) {
        line.p1 = point(segment[0], segment[1]);
        line.p2 = point(segment[2], segment[3]);
        lv_draw_line(layer, &line);
    }
}

void UpdateScrollArc() {
    const int content = int(shown.count) * DESKBOT_TOOL_ROW_HEIGHT;
    const int overflow = content - scene::kMemoList.h;
    if (overflow <= 0 || confirm_id) {
        lv_obj_add_flag(scroll_arc, LV_OBJ_FLAG_HIDDEN);
        return;
    }
    constexpr int start = 360 - kScrollHalfAngle;
    const int length = LV_MAX(kScrollSweep * 16 / 100, kScrollSweep * scene::kMemoList.h / content);
    const int offset = LV_CLAMP(0, lv_obj_get_scroll_y(list), overflow) * (kScrollSweep - length) / overflow;
    lv_arc_set_angles(scroll_arc, start + offset, start + offset + length);
    lv_obj_remove_flag(scroll_arc, LV_OBJ_FLAG_HIDDEN);
}

void DisplayText(const Note& note, char (&text)[kMaxTextBytes + 1]) {
    std::size_t bytes = 0;
    std::string_view remaining(note.text);
    while (!remaining.empty()) {
        const auto start = remaining;
        uint32_t code;
        if (!DecodeNext(remaining, code)) break;
        const auto length = start.size() - remaining.size();
        lv_font_glyph_dsc_t glyph{};
        if (lv_font_get_glyph_dsc(&font_puhui_14_1, &glyph, code, 0) && !glyph.is_placeholder) {
            std::memcpy(text + bytes, start.data(), length);
            bytes += length;
        } else {
            text[bytes++] = '?';
        }
    }
    text[bytes] = '\0';
}

void Render(Status status = Status::Ok) {
    const auto scroll = lv_obj_get_scroll_y(list);
    std::size_t row = 0;
    std::size_t remaining = 0;
    displayed.fill(nullptr);
    // The stored array is oldest first. Reverse each group without copying notes.
    for (bool done : {false, true}) {
        for (std::size_t i = shown.count; i > 0; --i) {
            const auto& note = shown.notes[i - 1];
            if (note.done != done) continue;
            remaining += !done;
            displayed[row] = &note;
            char text[kMaxTextBytes + 1];
            DisplayText(note, text);
            const int line_height = lv_font_get_line_height(&font_puhui_14_1);
            lv_point_t size;
            lv_text_get_size(&size, text, &font_puhui_14_1, 0, 0, kLabelWidth, LV_TEXT_FLAG_NONE);
            lv_obj_set_height(labels[row], LV_CLAMP(line_height, size.y, 2 * line_height));
            lv_label_set_text(labels[row], text);
            lv_obj_set_style_text_color(labels[row], lv_color_hex(done ? DESKBOT_TOOL_MUTED : DESKBOT_TOOL_TEXT), 0);
            lv_obj_set_style_text_decor(labels[row], done ? LV_TEXT_DECOR_STRIKETHROUGH : LV_TEXT_DECOR_NONE, 0);
            lv_obj_set_style_bg_opa(markers[row], done ? LV_OPA_COVER : LV_OPA_TRANSP, 0);
            lv_obj_set_style_border_color(markers[row], lv_color_hex(done ? DESKBOT_TOOL_MEMO : 0xffffff), 0);
            lv_obj_set_style_border_opa(markers[row], done ? LV_OPA_COVER : LV_OPA_20, 0);
            lv_label_set_text_static(markers[row], done ? LV_SYMBOL_OK : "");
            lv_obj_remove_flag(rows[row], LV_OBJ_FLAG_HIDDEN);
            ++row;
        }
    }
    for (; row < rows.size(); ++row) lv_obj_add_flag(rows[row], LV_OBJ_FLAG_HIDDEN);
    const bool available = status == Status::Ok || status == Status::Missing;
    if (!available) lv_label_set_text_static(summary, "备忘录暂不可用");
    else if (!remaining) lv_label_set_text_static(summary, "暂无待办");
    else lv_label_set_text_fmt(summary, "%u 项待办", unsigned(remaining));
    if (available && !shown.count && !confirm_id) lv_obj_remove_flag(empty, LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(empty, LV_OBJ_FLAG_HIDDEN);
    lv_obj_update_layout(list);
    lv_obj_scroll_to_y(list, scroll, LV_ANIM_OFF);
    UpdateScrollArc();
}

void ReadForPage() {
    const auto request = generation;
    Application::GetInstance().Schedule([request] {
        Snapshot next;
        const auto status = List(next);
        if (esp_lv_adapter_lock(-1) != ESP_OK) return;
        if (visible && generation == request && !pending && !confirm_id) {
            shown = next;
            Render(status);
        }
        esp_lv_adapter_unlock();
    });
}

void CloseConfirm() {
    confirm_id = 0;
    lv_obj_add_flag(confirm, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_flag(list, LV_OBJ_FLAG_HIDDEN);
    UpdateScrollArc();
}

void Edit(uint32_t id, bool remove, bool done = false) {
    if (pending) return;
    pending = true;
    const auto request = generation;
    Application::GetInstance().Schedule([id, remove, done, request] {
        const auto result = remove ? Remove(id) : SetDone(id, done);
        Snapshot next;
        const auto read = List(next);
        if (esp_lv_adapter_lock(-1) != ESP_OK) return;
        pending = false;
        if (visible) {
            if (generation == request && confirm_id) CloseConfirm();
            shown = next;
            Render(result == Status::Ok || result == Status::Missing ? read : result);
        }
        esp_lv_adapter_unlock();
    });
}

bool AcceptTap(lv_event_t* event) {
    if (!visible || pending) return false;
    auto* input = lv_event_get_indev(event);
    if (!input || lv_indev_get_type(input) != LV_INDEV_TYPE_POINTER) return false;
    lv_point_t point;
    lv_indev_get_point(input, &point);
    return lv_obj_hit_test(lv_event_get_current_target_obj(event), &point);
}

void RowEvent(lv_event_t* event) {
    const auto code = lv_event_get_code(event);
    if (code != LV_EVENT_PRESSED && code != LV_EVENT_SHORT_CLICKED && code != LV_EVENT_LONG_PRESSED) return;
    if (!AcceptTap(event) || confirm_id) return;
    const auto index = reinterpret_cast<std::uintptr_t>(lv_event_get_user_data(event));
    const auto* item = displayed[index];
    if (code == LV_EVENT_PRESSED) {
        pressed_id = item ? item->id : 0;
        return;
    }
    // A voice save can reorder rows while the finger is still down.
    if (!item || item->id != pressed_id) return;
    pressed_id = 0;
    if (code == LV_EVENT_SHORT_CLICKED) {
        Edit(item->id, false, !item->done);
    } else {
        confirm_id = item->id;
        char text[kMaxTextBytes + 1];
        DisplayText(*item, text);
        lv_label_set_text(detail, text);
        lv_obj_add_flag(list, LV_OBJ_FLAG_HIDDEN);
        lv_obj_remove_flag(confirm, LV_OBJ_FLAG_HIDDEN);
        UpdateScrollArc();
    }
}

void CancelDelete(lv_event_t* event) {
    if (!AcceptTap(event) || !confirm_id) return;
    CloseConfirm();
    ReadForPage();
}

void ConfirmDelete(lv_event_t* event) {
    if (AcceptTap(event) && confirm_id) Edit(confirm_id, true);
}

void CreateWidgets(lv_obj_t* page) {
    SystemInfo::LogHeapPhase("memo-widgets-before");
    deskbot_tool_face::Background(page, deskbot_tool_face::BackgroundKind::Memo);

    auto* icon = lv_obj_create(page);
    lv_obj_remove_style_all(icon);
    lv_obj_remove_flag(icon, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(icon, LV_OBJ_FLAG_SCROLLABLE);
    constexpr int icon_size = DESKBOT_TOOL_MEMO_FACE_TITLE_ICON_SIZE;
    lv_obj_set_size(icon, icon_size, icon_size);
    lv_obj_align(icon, LV_ALIGN_TOP_MID, 0, DESKBOT_TOOL_MEMO_FACE_TITLE_Y);
    lv_obj_add_event_cb(icon, DrawNoteIcon, LV_EVENT_DRAW_MAIN, nullptr);
    lv_obj_align(Label(page, "备忘录", DESKBOT_TOOL_TEXT), LV_ALIGN_TOP_MID, 0,
                 DESKBOT_TOOL_MEMO_FACE_TITLE_Y + icon_size + DESKBOT_TOOL_MEMO_FACE_TITLE_GAP);
    summary = Label(page, "", DESKBOT_TOOL_MEMO);
    lv_obj_align(summary, LV_ALIGN_TOP_MID, 0, DESKBOT_TOOL_MEMO_FACE_SUMMARY_Y);
    empty = Label(page, scene::kMemoEmpty.text, DESKBOT_TOOL_MUTED);
    Place(empty, scene::kMemoEmpty);

    list = lv_obj_create(page);
    lv_obj_remove_style_all(list);
    Place(list, scene::kMemoList);
    lv_obj_set_scroll_dir(list, LV_DIR_VER);
    lv_obj_remove_flag(list, LV_OBJ_FLAG_SCROLL_CHAIN);
    lv_obj_remove_flag(list, LV_OBJ_FLAG_SCROLL_ELASTIC);
    lv_obj_set_scrollbar_mode(list, LV_SCROLLBAR_MODE_OFF);
    scroll_arc = lv_arc_create(page);
    lv_obj_remove_style_all(scroll_arc);
    lv_obj_remove_flag(scroll_arc, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(scroll_arc, LV_OBJ_FLAG_SCROLLABLE);
    constexpr int stroke = DESKBOT_TOOL_MEMO_FACE_SCROLL_STROKE;
    constexpr int diameter = DESKBOT_TOOL_MEMO_FACE_SCROLL_RADIUS * 2 + stroke;
    lv_obj_set_size(scroll_arc, diameter, diameter);
    lv_obj_center(scroll_arc);
    lv_obj_set_style_arc_color(scroll_arc, lv_color_hex(DESKBOT_TOOL_MEMO_FACE_TRACK), LV_PART_MAIN);
    lv_obj_set_style_arc_color(scroll_arc, lv_color_hex(DESKBOT_TOOL_MEMO), LV_PART_INDICATOR);
    for (const auto part : {LV_PART_MAIN, LV_PART_INDICATOR}) {
        lv_obj_set_style_arc_opa(scroll_arc, LV_OPA_COVER, part);
        lv_obj_set_style_arc_width(scroll_arc, stroke, part);
        lv_obj_set_style_arc_rounded(scroll_arc, true, part);
    }
    lv_arc_set_bg_angles(scroll_arc, 360 - kScrollHalfAngle, kScrollHalfAngle);
    lv_obj_add_flag(scroll_arc, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_event_cb(list, [](lv_event_t*) { UpdateScrollArc(); }, LV_EVENT_SCROLL, nullptr);

    for (std::size_t i = 0; i < rows.size(); ++i) {
        auto* row = rows[i] = lv_button_create(list);
        lv_obj_remove_style_all(row);
        lv_obj_set_size(row, scene::kMemoList.w, DESKBOT_TOOL_ROW_HEIGHT);
        lv_obj_set_pos(row, 0, i * DESKBOT_TOOL_ROW_HEIGHT);
        lv_obj_set_style_border_side(row, LV_BORDER_SIDE_BOTTOM, 0);
        lv_obj_set_style_border_width(row, 1, 0);
        lv_obj_set_style_border_color(row, lv_color_white(), 0);
        lv_obj_set_style_border_opa(row, LV_OPA_10, 0);
        lv_obj_set_style_bg_color(row, lv_color_hex(DESKBOT_TOOL_TRACK), LV_STATE_PRESSED);
        lv_obj_set_style_bg_opa(row, LV_OPA_COVER, LV_STATE_PRESSED);
        lv_obj_remove_flag(row, LV_OBJ_FLAG_SCROLLABLE);
        markers[i] = Label(row, "", DESKBOT_TOOL_SURFACE, LV_FONT_DEFAULT);
        lv_obj_set_size(markers[i], kCheckSize, kCheckSize);
        lv_obj_set_style_radius(markers[i], LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_border_width(markers[i], 1, 0);
        lv_obj_set_style_bg_color(markers[i], lv_color_hex(DESKBOT_TOOL_MEMO), 0);
        lv_obj_set_style_pad_top(markers[i], LV_MAX(0, (kCheckSize - lv_font_get_line_height(LV_FONT_DEFAULT)) / 2), 0);
        lv_obj_align(markers[i], LV_ALIGN_LEFT_MID, kRowInset, 0);
        labels[i] = Label(row, "", DESKBOT_TOOL_TEXT);
        lv_obj_set_width(labels[i], kLabelWidth);
        lv_obj_set_style_text_align(labels[i], LV_TEXT_ALIGN_LEFT, 0);
        lv_label_set_long_mode(labels[i], LV_LABEL_LONG_DOT);
        lv_obj_align(labels[i], LV_ALIGN_LEFT_MID, kLabelX, 0);
        auto* data = reinterpret_cast<void*>(i);
        lv_obj_add_event_cb(row, RowEvent, LV_EVENT_ALL, data);
    }
    confirm = lv_obj_create(page);
    lv_obj_remove_style_all(confirm);
    lv_obj_set_size(confirm, DESKBOT_DISPLAY_SCREEN_WIDTH, DESKBOT_DISPLAY_SCREEN_HEIGHT);
    lv_obj_remove_flag(confirm, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_remove_flag(confirm, LV_OBJ_FLAG_CLICKABLE);
    detail = Label(confirm, "", DESKBOT_TOOL_TEXT);
    Place(detail, scene::kMemoDetail);
    lv_label_set_long_mode(detail, LV_LABEL_LONG_DOT);
    const auto add_button = [](const scene::Object& spec) {
        auto* button = lv_button_create(confirm);
        deskbot_tool_face::Pill(button, spec.primary ? DESKBOT_TOOL_MEMO : DESKBOT_TOOL_TRACK);
        Place(button, spec);
        lv_obj_center(Label(button, spec.text,
                            spec.primary ? DESKBOT_TOOL_SURFACE : DESKBOT_TOOL_TEXT));
        return button;
    };
    DESKBOT_BIND_MEMO_CANCEL(add_button(scene::kMemoCancel), page);
    DESKBOT_BIND_MEMO_REMOVE(add_button(scene::kMemoRemove), page);
    CloseConfirm();
    SystemInfo::LogHeapPhase("memo-widgets-after");
}
}  // namespace

lv_obj_t* CreatePage(lv_obj_t* parent) {
    auto* page = lv_obj_create(parent);
    deskbot_tool_face::Surface(page);
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    return page;
}

void SetPageVisible(lv_obj_t* page, bool active) {
    if (visible == active) return;
    visible = active;
    ++generation;
    pressed_id = 0;
    if (!active) return;
    if (!list) CreateWidgets(page);
    CloseConfirm();
    shown.count = 0;
    Render();
    lv_obj_add_flag(empty, LV_OBJ_FLAG_HIDDEN);
    lv_label_set_text_static(summary, "正在读取");
    ReadForPage();
}

void RefreshVisiblePage() {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    if (visible) ReadForPage();
    esp_lv_adapter_unlock();
}
}  // namespace deskbot_memo
