"""Derive the N32R16 UDP receiver from the locked ESP network component."""


def patch(source: bytes) -> bytes:
    replacements = (
        (b'#include <esp_log.h>', b'''#include <esp_log.h>
#include <esp_heap_caps.h>
#include <freertos/idf_additions.h>'''),
        (b'    if (connected_) {', b'    if (udp_fd_ != -1) {'),
        (b'    connected_ = true;', b'''    const timeval receive_timeout{0, 250000};
    if (setsockopt(udp_fd_, SOL_SOCKET, SO_RCVTIMEO, &receive_timeout, sizeof(receive_timeout)) != 0) {
        last_error_ = errno;
        close(udp_fd_);
        udp_fd_ = -1;
        ESP_LOGE(TAG, "Could not configure UDP receive timeout");
        return false;
    }
    __atomic_store_n(&connected_, true, __ATOMIC_RELEASE);'''),
        (b'''    xEventGroupClearBits(event_group_, ESP_UDP_EVENT_RECEIVE_TASK_EXIT);
    xTaskCreate([](void* arg) {''', b'''    if (event_group_) xEventGroupClearBits(event_group_, ESP_UDP_EVENT_RECEIVE_TASK_EXIT);
    if (!event_group_ || xTaskCreateWithCaps([](void* arg) {'''),
        (b'''        vTaskDelete(NULL);
    }, "udp_receive", 2048, this, 1, &receive_task_handle_);
    return true;''', b'''        vTaskSuspend(nullptr);
    }, "udp_receive", 2048, this, 1, &receive_task_handle_,
       MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT) != pdPASS) {
        last_error_ = ENOMEM;
        connected_ = false;
        close(udp_fd_);
        udp_fd_ = -1;
        ESP_LOGE(TAG, "Could not start audio receive task");
        return false;
    }
    return true;'''),
        (b'''    connected_ = false;

    if (udp_fd_ != -1) {
        close(udp_fd_);
        udp_fd_ = -1;

        auto bits = xEventGroupWaitBits(event_group_, ESP_UDP_EVENT_RECEIVE_TASK_EXIT, pdFALSE, pdFALSE, pdMS_TO_TICKS(10000));
        if (!(bits & ESP_UDP_EVENT_RECEIVE_TASK_EXIT)) {
            ESP_LOGE(TAG, "Failed to wait for receive task exit");
        }''', b'''    __atomic_store_n(&connected_, false, __ATOMIC_RELEASE);

    if (receive_task_handle_) {
        // The bounded recv wakes to observe the stop before we free the socket
        // or the event group. Its callback can still finish safely.
        xEventGroupWaitBits(event_group_, ESP_UDP_EVENT_RECEIVE_TASK_EXIT, pdFALSE, pdFALSE, portMAX_DELAY);
        vTaskDeleteWithCaps(receive_task_handle_);
        receive_task_handle_ = nullptr;
    }
    if (udp_fd_ != -1) {
        close(udp_fd_);
        udp_fd_ = -1;'''),
        (b'    if (!connected_) {', b'    if (!__atomic_load_n(&connected_, __ATOMIC_ACQUIRE)) {'),
        (b'''    while (connected_) {
        data.resize(1500);
        int ret = recv(udp_fd_, data.data(), data.size(), 0);
        if (ret <= 0) {
            connected_ = false;
            break;
        }''', b'''    while (__atomic_load_n(&connected_, __ATOMIC_ACQUIRE)) {
        data.resize(1500);
        const int ret = recv(udp_fd_, data.data(), data.size(), 0);
        if (ret < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) continue;
        if (ret < 0) {
            ESP_LOGW(TAG, "UDP receive stopped (errno=%d)", errno);
            __atomic_store_n(&connected_, false, __ATOMIC_RELEASE);
            break;
        }
        if (ret == 0 || !__atomic_load_n(&connected_, __ATOMIC_ACQUIRE)) continue;'''),
    )
    for original, replacement in replacements:
        if source.count(original) != 1:
            raise ValueError("locked ESP UDP receiver source changed")
        source = source.replace(original, replacement)
    return source
