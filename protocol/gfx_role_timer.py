"""Keep the accepted role timer behavior when GFX frame preparation fails."""


def patch(raw: bytes) -> bytes:
    text = raw.decode("utf-8").replace("\r\n", "\n")
    before = "        gfx_anim_prepare_frame(obj);\n        anim->current_frame++;"
    include = "#include <string.h>"
    if text.count(before) != 1 or text.count(include) != 1:
        raise ValueError("reviewed GFX timer anchor changed")
    original_line = text[:text.index(before)].count("\n") + 1
    include_line = text[:text.index(include)].count("\n") + 1
    after = """#if CONFIG_DESKBOT_ROLE_ACTIVATION_ENABLE
        if (gfx_anim_prepare_frame(obj) != ESP_OK) {
            anim->is_playing = false;
            if (ctx->callbacks.update_cb)
                ctx->callbacks.update_cb(ctx, GFX_PLAYER_EVENT_ALL_FRAME_DONE, obj);
            return;
        }
#else
        gfx_anim_prepare_frame(obj);
#endif
        anim->current_frame++;"""
    # ESP error macros embed the original logical line in the compiled image.
    after = after.replace("        anim->current_frame++;",
                          f"#line {original_line + 1}\n        anim->current_frame++;")
    return text.replace(include, f'#include "sdkconfig.h"\n#line {include_line}\n{include}', 1).replace(
        before, after, 1).encode("utf-8")
