#include "memo_page.h"
#include "memo_rows.h"
#include "memo_store.h"
#include "memo_tools.h"
#include "mcp_server.h"
#include <nvs.h>
#include <cassert>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <iterator>
#include <memory>
#include <vector>

using deskbot_memo::Status;
namespace {
std::vector<uint8_t> stored, pending;
std::size_t available = 100;
int writes = 0, refreshes = 0;
bool stats_fail = false;
esp_err_t open_error = ESP_OK, set_error = ESP_OK, commit_error = ESP_OK;
}

esp_err_t nvs_get_stats(const char* name, nvs_stats_t* stats) {
    assert(name == nullptr);
    stats->available_entries = available;
    return stats_fail ? ESP_FAIL : ESP_OK;
}
esp_err_t nvs_open(const char* ns, nvs_open_mode_t mode, nvs_handle_t* handle) {
    assert(std::strcmp(ns, "deskbot_memo") == 0);
    if (mode == NVS_READONLY && stored.empty()) return ESP_ERR_NVS_NOT_FOUND;
    if (mode == NVS_READWRITE && open_error != ESP_OK) return open_error;
    *handle = mode + 1;
    return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t handle, const char* key, void* value, std::size_t* size) {
    assert(handle == NVS_READONLY + 1 && std::strcmp(key, "notes") == 0);
    if (*size < stored.size()) return ESP_ERR_NVS_INVALID_LENGTH;
    std::memcpy(value, stored.data(), stored.size());
    *size = stored.size();
    return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t handle, const char* key, const void* value, std::size_t size) {
    assert(handle == NVS_READWRITE + 1 && std::strcmp(key, "notes") == 0);
    if (set_error != ESP_OK) return set_error;
    const auto* bytes = static_cast<const uint8_t*>(value);
    pending.assign(bytes, bytes + size);
    return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t handle) {
    assert(handle == NVS_READWRITE + 1);
    ++writes;
    // A late commit error can accompany durable bytes.
    stored = pending;
    return commit_error;
}
void nvs_close(nvs_handle_t) {}
const char* esp_err_to_name(esp_err_t) { return "TEST_ERROR"; }

namespace deskbot_memo {
void RefreshVisiblePage() { ++refreshes; }
}

McpServer::McpServer() = default;
McpServer::~McpServer() { for (auto* tool : tools_) delete tool; }
void McpServer::AddTool(const std::string& name, const std::string& description, const PropertyList& properties,
                        std::function<ReturnValue(const PropertyList&)> callback) {
    tools_.push_back(new McpTool(name, description, properties, std::move(callback)));
}

extern "C" int mbedtls_base64_encode(unsigned char*, std::size_t, std::size_t*,
                                      const unsigned char*, std::size_t) {
    assert(false && "memo replies use text");
    return -1;
}

using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
Json Reply(McpTool& tool, const PropertyList& arguments) {
    const auto message = tool.Call(arguments);
    Json reply(cJSON_Parse(message.c_str()), cJSON_Delete);
    assert(reply);
    auto* item = cJSON_GetArrayItem(cJSON_GetObjectItem(reply.get(), "content"), 0);
    auto* text = cJSON_GetStringValue(cJSON_GetObjectItem(item, "text"));
    assert(text);
    return Json(cJSON_Parse(text), cJSON_Delete);
}

void McpServer::ParseMessage(const std::string&) {
    assert(tools_.size() == 2);
    auto& add = *tools_[0];
    auto& list = *tools_[1];
    assert(add.name() == "self.memo.add" && list.name() == "self.memo.list");
    assert(add.description().find("full 时明确告知备忘录已满") != std::string::npos);
    assert(!add.user_only() && !list.user_only());
    auto input = add.properties();
    assert(input.GetRequired() == std::vector<std::string>{"text"});
    input.begin()->set_value(std::string("  周六带“充电线”  "));
    auto saved = Reply(add, input);
    assert(saved && std::strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(saved.get(), "status")), "ok") == 0);
    const auto id = cJSON_GetNumberValue(cJSON_GetObjectItem(saved.get(), "id"));
    assert(id == 1 && writes == 1 && refreshes == 1);
    auto repeated = Reply(add, input);
    assert(std::strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(repeated.get(), "status")), "exists") == 0);
    assert(cJSON_GetNumberValue(cJSON_GetObjectItem(repeated.get(), "id")) == id && writes == 1 && refreshes == 1);

    auto listing = Reply(list, {});
    assert(listing && cJSON_GetNumberValue(cJSON_GetObjectItem(listing.get(), "count")) == 1);
    auto* note = cJSON_GetArrayItem(cJSON_GetObjectItem(listing.get(), "notes"), 0);
    assert(std::strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(note, "text")), "周六带“充电线”") == 0);
    assert(cJSON_IsFalse(cJSON_GetObjectItem(note, "done")));
    // The circular screen uses the same deletion API with the returned ID.
    assert(deskbot_memo::Remove(static_cast<uint32_t>(id)) == Status::Ok);
    listing = Reply(list, {});
    assert(cJSON_GetNumberValue(cJSON_GetObjectItem(listing.get(), "count")) == 0);

    for (int i = 0; i < 8; ++i) {
        assert(deskbot_memo::Add("待办 " + std::to_string(i)).status == Status::Ok);
    }
    const auto full_snapshot = stored;
    input.begin()->set_value(std::string("第九条"));
    auto rejected = Reply(add, input);
    assert(rejected && std::strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(rejected.get(), "status")), "full") == 0);
    assert(cJSON_GetObjectItem(rejected.get(), "id") == nullptr && refreshes == 1 && stored == full_snapshot);
}

int main(int argc, char** argv) {
    using namespace deskbot_memo;
    assert(argc >= 2);
    const std::string mode(argv[1]);
    Snapshot snapshot;
    assert(List(snapshot) == Status::Ok && snapshot.count == 0);
    if (mode == "trace") {
        // A separate process for each boot, preserving only committed bytes.
        assert(argc == 3);
        std::ifstream input(argv[2], std::ios::binary);
        if (input) stored.assign(std::istreambuf_iterator<char>(input), {});
        input.close();
        std::string op;
        while (std::getline(std::cin, op)) {
            if (!op.empty() && op.back() == '\r') op.pop_back();
            assert(!op.empty());
            if (op[0] == '!') {
                set_error = op[1] == '1' ? ESP_ERR_NVS_NOT_ENOUGH_SPACE : ESP_OK;
                commit_error = op[1] == '2' ? ESP_FAIL : ESP_OK;
                continue;
            }
            uint32_t id = 0;
            Status status;
            if (op[0] == '+') {
                const auto result = Add(op.substr(1));
                id = result.id;
                status = result.status;
            } else if (op[0] == '-') {
                status = Remove(std::stoul(op.substr(1)));
            } else if (op[0] == '=') {
                status = SetDone(std::stoul(op.substr(2)), op[1] == '1');
            } else {
                assert(op == "?");
                status = List(snapshot);
            }
            if (status == Status::NoSpace) set_error = ESP_OK;
            if (status == Status::SaveUncertain) commit_error = ESP_OK;
            const auto loaded = List(snapshot);
            Rows rows{};
            OrderRows(snapshot, rows);
            std::cout << StatusName(status) << ':' << id << ':' << writes << ':' << StatusName(loaded) << ':';
            for (const auto* row : rows) {
                if (row) std::cout << row->id << (row->done ? "x" : "o") << row->text << '|';
            }
            std::cout << ':' << std::hex << std::setfill('0');
            for (auto b : stored) std::cout << std::setw(2) << static_cast<unsigned>(b);
            std::cout << std::dec << '\n';
        }
        std::ofstream output(argv[2], std::ios::binary);
        output.write(reinterpret_cast<const char*>(stored.data()), stored.size());
        assert(output.good());
    } else if (mode == "voice") {
        auto& server = McpServer::GetInstance();
        RegisterTools(server, true);
        server.ParseMessage(std::string{});
    } else if (mode == "limits") {
        assert(Add(" 　 ").status == Status::Empty);
        assert(Add("a\nb").status == Status::Invalid);
        assert(Add(std::string("a\0b", 3)).status == Status::Invalid);
        assert(Add("\xc0\x80").status == Status::Invalid);
        assert(Add("\x80").status == Status::Invalid);
        assert(Add("\xed\xa0\x80").status == Status::Invalid);
        assert(Add("\xf4\x90\x80\x80").status == Status::Invalid);
        assert(Add("\xe5\xa4").status == Status::Invalid);
        assert(Add(std::string(129, 'a')).status == Status::TooLong);
        assert(writes == 0);
        std::string chinese;
        for (int i = 0; i < 42; ++i) chinese += "字";
        assert(Add(chinese + "好").status == Status::TooLong);
        assert(Add(chinese + "ab").status == Status::Ok);
        for (int i = 0; i < 7; ++i) assert(Add(std::string(128, 'a' + i)).status == Status::Ok);
        assert(stored.size() == 1069 && writes == 8);
        assert(Add("额外记录").status == Status::Full);
        assert(Add(chinese + "ab").id == 1);
        assert(Remove(4) == Status::Ok && Remove(4) == Status::Missing);
        assert(Add("新笔记").id == 9);
        assert(List(snapshot) == Status::Ok && snapshot.count == 8);
        assert(snapshot.notes[3].id == 5 && snapshot.notes[7].id == 9);
    } else if (mode == "completion") {
        for (int i = 0; i < 8; ++i) assert(Add(std::string(128, 'a' + i)).status == Status::Ok);
        assert(stored[0] == 1);
        assert(Add("第九条").status == Status::Full && writes == 8);
        assert(SetDone(4, true) == Status::Ok);
        assert(SetDone(2, true) == Status::Ok);
        assert(SetDone(4, true) == Status::Ok && writes == 10);
        assert(List(snapshot) == Status::Ok && snapshot.notes[1].done && snapshot.notes[3].done);
        Rows rows{};
        OrderRows(snapshot, rows);
        const uint32_t order[] = {8, 7, 6, 5, 3, 1, 4, 2};
        for (std::size_t i = 0; i < snapshot.count; ++i)
            assert(rows[i]->id == order[i]);
        assert(stored.size() == 1069 && stored[0] == 2);
        set_error = ESP_ERR_NVS_NOT_ENOUGH_SPACE;
        assert(Add("第九条").status == Status::NoSpace);
        assert(List(snapshot) == Status::Ok && snapshot.notes[1].id == 2);
        set_error = ESP_OK;
        assert(Add("第九条").id == 9 && writes == 11);
        assert(List(snapshot) == Status::Ok && snapshot.count == 8);
        assert(snapshot.notes[0].id == 1 && snapshot.notes[1].id == 3 && snapshot.notes[2].id == 4);
        assert(snapshot.notes[2].done && snapshot.notes[7].id == 9 && !snapshot.notes[7].done);
        OrderRows(snapshot, rows);
        assert(rows.front()->id == 9 && rows.back()->id == 4);
        assert(SetDone(2, false) == Status::Missing);
        assert(SetDone(4, false) == Status::Ok && stored[0] == 1);
        assert(Add("第十条").status == Status::Full);
        assert(Remove(4) == Status::Ok && List(snapshot) == Status::Ok);
        OrderRows(snapshot, rows);
        assert(rows[6]->id == 1 && !rows.back());
        assert(Remove(4) == Status::Missing);
    } else if (mode == "failures") {
        available = 100;
        assert(Add("先保存这一条").status == Status::Ok);
        const auto first = stored;
        available = 3;
        assert(Add("余量不足").status == Status::NoSpace);
        available = 200;
        stats_fail = true;
        assert(Add("统计失败").status == Status::StorageError);
        stats_fail = false;
        open_error = ESP_FAIL;
        assert(Add("无法打开").status == Status::StorageError);
        open_error = ESP_OK;
        set_error = ESP_ERR_NVS_NOT_ENOUGH_SPACE;
        assert(Add("空间不足").status == Status::NoSpace);
        set_error = ESP_OK;
        assert(stored == first && writes == 1);
        // A delete remains possible below the reservation for additions.
        available = 20;
        assert(Remove(1) == Status::Ok);
        assert(Add("暂缓添加").status == Status::NoSpace);
        available = 100;
        commit_error = ESP_FAIL;
        assert(Add("结果未知").status == Status::SaveUncertain);
        commit_error = ESP_OK;
        assert(List(snapshot) == Status::SaveUncertain && snapshot.count == 0);
        assert(Add("本轮暂缓").status == Status::SaveUncertain);
        assert(writes == 3);
    } else if (mode == "corrupt") {
        assert(Add("保留这条笔记").status == Status::Ok);
        const auto good = stored;
        stored[0] = 127;
        assert(List(snapshot) == Status::StorageError && snapshot.count == 0);
        assert(Add("另一条").status == Status::StorageError && writes == 1);
        stored = good;
        stored.pop_back();
        assert(Remove(1) == Status::StorageError && writes == 1);
        stored = good;
        assert(List(snapshot) == Status::Ok && snapshot.count == 1);
    } else if (mode == "write" || mode == "reboot") {
        assert(argc == 3);
        if (mode == "write") {
            assert(Add("周六带充电线").id == 1);
            assert(Add("周日寄快递").id == 2);
            assert(Remove(1) == Status::Ok);
            std::ofstream output(argv[2], std::ios::binary);
            output.write(reinterpret_cast<const char*>(stored.data()), stored.size());
            assert(output.good());
        } else {
            std::ifstream input(argv[2], std::ios::binary);
            stored.assign(std::istreambuf_iterator<char>(input), {});
            assert(List(snapshot) == Status::Ok && snapshot.count == 1);
            assert(snapshot.notes[0].id == 2 && std::strcmp(snapshot.notes[0].text, "周日寄快递") == 0);
            assert(Add("第三条").id == 3);
        }
    } else {
        assert(false && "unknown test");
    }
}
