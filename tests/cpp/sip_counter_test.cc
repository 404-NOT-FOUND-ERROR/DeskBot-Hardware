#include "sip_store.h"

#include <cassert>
#include <cstring>
#include <initializer_list>

using namespace deskbot_sip;
namespace {
uint32_t saved, pending;
bool present, opened, fail_open, fail_write, fail_commit;
int commits;

void Check(nvs_handle_t handle, const char* key = "cups") {
    assert(opened && handle == 42 && std::strcmp(key, "cups") == 0);
}
}  // namespace

esp_err_t nvs_open(const char* name, nvs_open_mode_t mode, nvs_handle_t* handle) {
    assert(std::strcmp(name, "deskbot_sip") == 0 && !opened);
    if (fail_open) return ESP_FAIL;
    if (!present && mode == NVS_READONLY) return ESP_ERR_NVS_NOT_FOUND;
    *handle = 42;
    opened = true;
    return ESP_OK;
}
esp_err_t nvs_get_u32(nvs_handle_t handle, const char* key, uint32_t* value) {
    Check(handle, key);
    *value = saved;
    return ESP_OK;
}
esp_err_t nvs_set_u32(nvs_handle_t handle, const char* key, uint32_t value) {
    Check(handle, key);
    if (fail_write) return ESP_FAIL;
    pending = value;
    return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t handle) {
    Check(handle);
    if (fail_commit) return ESP_FAIL;
    saved = pending;
    present = true;
    ++commits;
    return ESP_OK;
}
void nvs_close(nvs_handle_t handle) {
    Check(handle);
    opened = false;
}

int main(int argc, char** argv) {
    assert(argc == 2);
    const auto add = Action::Add, undo = Action::Undo;
    Counter c(2, 10);
    auto tap = [&](Action action) {
        c.Press(action, 200, 266);
        return c.ShortClick(action, 200, 266);
    };
    if (std::strcmp(argv[1], "tap") == 0) {
        assert(!tap(undo) && c.Cups() == 0);
        c.Press(add, 200, 266);
        assert(c.ShortClick(add, 210, 256));
        assert(!c.ShortClick(add, 210, 256));
        assert(tap(add) && !tap(add) && c.Cups() == 2);
        assert(tap(undo) && c.Cups() == 1);
    } else if (std::strcmp(argv[1], "cancel") == 0) {
        assert(tap(add));
        c.Press(add, 200, 266);
        c.Move(211, 266);
        c.Move(200, 266);
        assert(!c.ShortClick(add, 200, 266));
        c.Press(undo, 100, 266);
        assert(!c.ShortClick(undo, 100, 255));
        c.Press(add, 200, 266);
        c.Cancel();
        assert(!c.ShortClick(add, 200, 266));
        c.Press(undo, 100, 266);
        assert(!c.ShortClick(add, 100, 266));
        assert(c.Cups() == 1);
    } else if (std::strcmp(argv[1], "storage") == 0) {
        assert(LoadCount(c) == ESP_OK && c.Cups() == 0);
        assert(tap(add) && SaveCount(c.Cups()) == ESP_OK);
        Counter reboot(2, 10);
        assert(LoadCount(reboot) == ESP_OK && reboot.Cups() == 1 && commits == 1);
        assert(tap(add) && reboot.Cups() == 1);
        saved = 3;
        assert(LoadCount(reboot) == ESP_FAIL && reboot.Cups() == 1);
    } else if (std::strcmp(argv[1], "queue") == 0) {
        PendingSave queue;
        assert(queue.Empty() && queue.Offer(1));
        assert(!queue.Offer(2) && !queue.Offer(3));
        const auto first = queue.Take();
        assert(first == 3 && queue.Empty());
        // While the first write is in progress, another tap gets its own task.
        assert(queue.Offer(4) && !queue.Offer(5));
        fail_commit = true;
        assert(SaveCount(first) == ESP_FAIL && !queue.Empty());
        fail_commit = false;
        // No display callback is needed to unblock subsequent writes.
        assert(SaveCount(queue.Take()) == ESP_OK && saved == 5);
        assert(queue.Offer(1) && !queue.Offer(0));
        assert(SaveCount(queue.Take()) == ESP_OK && saved == 0 && commits == 2);
        assert(queue.Empty() && queue.Offer(9999) && queue.Take() == 9999);
    } else if (std::strcmp(argv[1], "failure") == 0) {
        assert(SaveCount(1) == ESP_OK);
        for (bool* fail : {&fail_open, &fail_write, &fail_commit}) {
            *fail = true;
            assert(SaveCount(2) == ESP_FAIL && !opened && saved == 1);
            *fail = false;
        }
        assert(commits == 1 && SaveCount(2) == ESP_OK && saved == 2);
    } else {
        return 1;
    }
    assert(!opened);
}
