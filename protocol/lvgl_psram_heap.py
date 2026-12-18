"""Route N32R16 LVGL allocations through the PSRAM-capable heap."""


def patch(source: bytes) -> bytes:
    replacements = (
        (b"#include <stdlib.h>", b"#include <stdlib.h>\n#include <esp_heap_caps.h>"),
        (b"return malloc(size);",
         b"return heap_caps_malloc_prefer(size, 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT, MALLOC_CAP_DEFAULT);"),
        (b"return realloc(p, new_size);",
         b"return heap_caps_realloc_prefer(p, new_size, 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT, MALLOC_CAP_DEFAULT);"),
    )
    for original, updated in replacements:
        if source.count(original) != 1:
            raise ValueError(f"unexpected LVGL allocator source: {original!r}")
        source = source.replace(original, updated)
    return source
