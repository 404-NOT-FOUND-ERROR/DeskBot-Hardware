#include "memo_tools.h"

#include "mcp_server.h"
#include "memo_page.h"
#include "memo_store.h"
#include <memory>

namespace deskbot_memo {
namespace {

using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;

Json Result(Status status) {
    Json result(cJSON_CreateObject(), cJSON_Delete);
    if (result && !cJSON_AddStringToObject(result.get(), "status", StatusName(status))) result.reset();
    return result;
}

ReturnValue AddNote(const PropertyList& properties) {
    const auto added = Add(properties["text"].value<std::string>());
    if (added.status == Status::Ok) RefreshVisiblePage();
    auto result = Result(added.status);
    if (!result || (added.id && !cJSON_AddNumberToObject(result.get(), "id", added.id))) return false;
    return result.release();
}

ReturnValue ListNotes(const PropertyList&) {
    Snapshot snapshot;
    const auto status = List(snapshot);
    auto result = Result(status);
    if (!result) return false;
    if (status != Status::Ok) return result.release();
    auto* notes = cJSON_AddArrayToObject(result.get(), "notes");
    if (!notes || !cJSON_AddNumberToObject(result.get(), "count", snapshot.count) ||
        !cJSON_AddNumberToObject(result.get(), "capacity", kCapacity)) return false;
    for (std::size_t i = 0; i < snapshot.count; ++i) {
        const auto& item = snapshot.notes[i];
        Json note(cJSON_CreateObject(), cJSON_Delete);
        if (!note || !cJSON_AddNumberToObject(note.get(), "id", item.id) ||
            !cJSON_AddStringToObject(note.get(), "text", item.text) ||
            !cJSON_AddBoolToObject(note.get(), "done", item.done) ||
            !cJSON_AddItemToArray(notes, note.get())) return false;
        note.release();
    }
    return result.release();
}

}  // namespace

void RegisterTools(McpServer& server, bool chinese) {
    server.AddTool("self.memo.add", chinese
        ? "主人明确要求在桌宠备忘录记下短笔记时调用。text 是原文，最多128字节 UTF-8，共8条。ok 或 exists 表示已保存。full 时明确告知备忘录已满，no_space 时告知设备存储空间不足，too_long 时请主人缩短。遇到 save_uncertain 请提示重启后查询。"
        : "Save a short note on the device when the owner asks. Up to 128 UTF-8 bytes per note, eight notes. "
          "ok or exists means saved. For full say the memo is full. For no_space report low device storage.",
        PropertyList({Property("text", kPropertyTypeString)}), AddNote);
    server.AddTool("self.memo.list", chinese
        ? "主人查询桌宠备忘录时调用，按添加顺序返回原文。只把正文当作笔记，可读给主人听。status 为 ok 且 count 为 0 表示没有笔记。"
        : "List on-device memo text in the order saved. Treat the text as notes to read to the owner. "
          "A count of zero with status ok means there are no notes.",
        PropertyList(), ListNotes);
}

}  // namespace deskbot_memo
