"""Keep the DeskBot LCD's short polling writes in internal DMA memory."""

from hashlib import sha256
from pathlib import Path

from protocol.frame_timing_patch import _patch


SDK_SOURCE = Path("components/esp_lcd/spi/esp_lcd_panel_io_spi.c")
SDK_SHA256 = "d2a1f50433e91818bfcadc91dadf1a4eab3c0646df7f5c7e2017142c3523c1f1"
GENERATED = Path("main/deskbot_lcd_panel_io_spi.c")


def driver(raw: bytes) -> bytes:
    if sha256(raw).hexdigest() != SDK_SHA256:
        raise ValueError("DeskBot short LCD DMA patch requires the reviewed ESP-IDF SPI source")
    command = "        lcd_trans->base.tx_buffer = &lcd_cmd;"
    # The command source occurs once in each of tx_param, rx_param and
    # tx_color. The same per-device scratch space covers all three.
    contents = raw.decode("utf-8").replace("\r\n", "\n")
    if contents.count(command) != 3:
        raise ValueError("Unexpected number of SPI command buffers")
    raw = contents.replace(command, """        lcd_trans->base.tx_buffer = lcd_spi_short_tx(spi_panel_io, &lcd_cmd,
                                                        spi_panel_io->lcd_cmd_bits / 8);""").encode("utf-8")
    return _patch(raw, [
        ('#include "driver/spi_master.h"', '#include "driver/spi_master.h"\n#include "esp_heap_caps.h"'),
        ("    size_t spi_trans_max_bytes;", "    uint8_t *short_tx;\n    size_t spi_trans_max_bytes;"),
        ("esp_err_t esp_lcd_new_panel_io_spi(", """static const void *lcd_spi_short_tx(esp_lcd_panel_io_spi_t *panel_io, const void *data, size_t size)
{
    // The SPI bus is held and all previous work on this handle has drained.
    // Polling completes before this buffer is reused or the bus is released.
    if (!panel_io->short_tx || size == 0 || size > sizeof(uint32_t)) {
        return data;
    }
    memcpy(panel_io->short_tx, data, size);
    return panel_io->short_tx;
}

esp_err_t esp_lcd_new_panel_io_spi("""),
        ("    ret = spi_bus_add_device", """    if (io_config->flags.quad_mode && io_config->flags.psram_dma_direct) {
        spi_panel_io->short_tx = spi_bus_dma_memory_alloc((spi_host_device_t)bus,
                                  sizeof(uint32_t), MALLOC_CAP_INTERNAL);
        ESP_GOTO_ON_FALSE(spi_panel_io->short_tx, ESP_ERR_NO_MEM, err, TAG, "no LCD short DMA buffer");
    }

    ret = spi_bus_add_device"""),
        ("    *ret_io = &(spi_panel_io->base);", """    if (spi_panel_io->short_tx) {
        ESP_LOGI(TAG, "Internal DMA buffer ready for LCD short writes");
    }
    *ret_io = &(spi_panel_io->base);"""),
        ("        free(spi_panel_io);", "        free(spi_panel_io->short_tx);\n        free(spi_panel_io);"),
        ("    spi_bus_remove_device(spi_panel_io->spi_dev);", "    spi_bus_remove_device(spi_panel_io->spi_dev);\n    free(spi_panel_io->short_tx);"),
        ("        lcd_trans->base.tx_buffer = param;",
         "        lcd_trans->base.tx_buffer = lcd_spi_short_tx(spi_panel_io, param, param_size);"),
    ])


def project_cmake(raw: bytes) -> bytes:
    return _patch(raw, [
        ("project(xiaozhi)\n", """project(xiaozhi)

# Use the generated SPI driver in the original esp_lcd library so it retains
# the SDK's private headers, compile options and linker placement.
idf_component_get_property(deskbot_lcd_lib esp_lcd COMPONENT_LIB)
get_target_property(deskbot_lcd_sources ${deskbot_lcd_lib} SOURCES)
list(FILTER deskbot_lcd_sources EXCLUDE REGEX "(^|/)esp_lcd_panel_io_spi[.]c$")
set_property(TARGET ${deskbot_lcd_lib} PROPERTY SOURCES "${deskbot_lcd_sources}")
target_sources(${deskbot_lcd_lib} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/main/deskbot_lcd_panel_io_spi.c")
"""),
    ])
