// Included inside the role player's namespace. All entry points hold Emote.
#if DESKBOT_FACE_RASTER
#include "studio_face_raster.inc"
#endif
struct Layered {
    deskbot_face::Pack pack{};
    ActiveFace player{};
    uint8_t* workspace=nullptr;
    Runtime* owner=nullptr;
    bool attached=false;
    bool clock_valid=false;
#if DESKBOT_FRAME_TIMING
    bool timing_started=false;
#endif
    bool full_damage=true;
    unsigned damage_count=0;
    gfx_anim_surface_area_t damage[3]{};
#if DESKBOT_PROCEDURAL_FACE
    deskbot_face::VoiceMouthEnvelope voice_mouth{};
#endif
    uint64_t tick_us=0,period_us=0;
    uint32_t rendered_frames=0,draw_max_us=0,frame_us=0,frame_max_us=0;
    uint64_t draw_us=0;
#if DESKBOT_FACE_RASTER
    FaceRaster raster;
    uint64_t raster_us=0;
#if DESKBOT_FRAME_TIMING
    DeskBotFrameSample front_sample{};
#endif
#endif
};
deskbot_face::Phase RenderedFacePhase(const Layered& face) {
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) return face.raster.Front().phase;
#endif
    return face.player.GetPhase();
}
uint32_t FaceClock(const Layered& face) {
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) return face.raster.Front().clock;
#endif
    return face.player.Clock();
}
void CancelFace(Layered& face) {
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) {
        face.raster.Request("idle",face.pack.Find("idle"),false,true);
        return;
    }
#endif
    const uint64_t now=esp_timer_get_time();
    if(!face.clock_valid || now-face.tick_us>ActiveFace::kMaxMotionSampleMs*1000)
        face.player.DiscardMotionSample();
    face.player.Cancel();
    face.tick_us=now;
    face.clock_valid=true;
}
Phase FacePhase(const Runtime& runtime) {
    switch(RenderedFacePhase(*runtime.face)) {
        case deskbot_face::Phase::Entry: return Phase::Entry;
        case deskbot_face::Phase::Exit: return Phase::Exit;
        default: return Phase::Loop;
    }
}
bool FaceDigest(const uint8_t* data,size_t bytes,const char* expected) {
    if(!expected || std::strlen(expected)!=64) return false;
    uint8_t digest[32]; if(mbedtls_sha256(data,bytes,digest,0)) return false;
    constexpr char hex[]="0123456789abcdef";
    for(unsigned i=0;i<32;++i) if(expected[i*2]!=hex[digest[i]>>4] || expected[i*2+1]!=hex[digest[i]&15]) return false;
    return true;
}
void FaceDetached(void* context) {
    auto& face=*static_cast<Layered*>(context);
    face.attached=false;face.clock_valid=false;
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) face.raster.Activate(false);
#endif
}
esp_err_t FaceTick(void* context) {
    auto& face=*static_cast<Layered*>(context); auto& runtime=*face.owner;
    if(Blocked(runtime)) return ESP_ERR_INVALID_STATE;
    deskbot_face::Region regions[3];
    const uint64_t now=esp_timer_get_time();
    uint32_t elapsed,advance_us;
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) {
        const auto previous = face.raster.Front().pose;
#if DESKBOT_PROCEDURAL_FACE && defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_EFC_HAPPY_TRIAL
        // Promote releases the old front buffer to the worker immediately.
        const auto previous_ink=face.raster.FrontInk();
#endif
#if DESKBOT_FRAME_TIMING
        int64_t promoted_us = 0;
        const int64_t promote_start_us = esp_timer_get_time();
        if (!face.raster.Promote(promoted_us)) {
#else
        if (!face.raster.Promote()) {
#endif
            face.damage_count = 0;
            return ESP_ERR_INVALID_STATE;
        }
        const auto& frame = face.raster.Front();
        face.damage_count = ActiveFace::Damage(previous,frame.pose,regions);
#if DESKBOT_PROCEDURAL_FACE && defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_EFC_HAPPY_TRIAL
        if (!face.full_damage && std::equal(previous.color,previous.color+3,frame.pose.color)) {
            face.damage_count=face.raster.FrontInk().ClipDamage(previous_ink,regions,face.damage_count);
        }
#endif
        advance_us = frame.advance_us;
        face.raster_us += frame.compose_us;
#if DESKBOT_FRAME_TIMING
        face.front_sample = {frame.ready_us, promoted_us, esp_timer_get_time(), frame.id,
                             frame.compose_us, uint32_t(promoted_us - promote_start_us),
                             frame.stack_free_bytes, deskbot_frame_timing_gfx_pass(), int64_t(now),
                             frame.worker_due_us, frame.worker_start_us, frame.draw_start_us,
                             frame.voice_gaze_sample};
        deskbot_frame_timing_worker(frame.id, frame.compose_us,
            uint32_t(promoted_us - frame.ready_us), frame.stack_free_bytes,
            frame.phase==deskbot_face::Phase::Entry || frame.phase==deskbot_face::Phase::Exit);
#endif
        elapsed = face.clock_valid ? uint32_t((now - face.tick_us)/1000) : 40;
        face.tick_us = now;
        face.clock_valid = true;
    } else
#endif
    {
        elapsed=face.clock_valid?uint32_t(std::min<uint64_t>((now-face.tick_us)/1000,60000)):40;
        // Preserve authored duration and fractional milliseconds during rendering delays.
        face.tick_us=face.clock_valid?face.tick_us+uint64_t(elapsed)*1000:now;
        face.clock_valid=true;
        const auto previous=face.player.CurrentPose();
        const int64_t advance_start=esp_timer_get_time();
#if DESKBOT_PROCEDURAL_FACE
        bool fresh_speech=false;
        const auto speech=ReadSpeechSamples(now/1000,fresh_speech);
        face.voice_mouth.Advance(speech,fresh_speech,elapsed);
        face.player.SetSpeech(face.voice_mouth.Weight(),face.voice_mouth.Open(),face.voice_mouth.Spread(),
                              face.voice_mouth.Lead(),face.voice_mouth.Trail());
#endif
        face.player.Advance(elapsed);
        advance_us=uint32_t(esp_timer_get_time()-advance_start);
        face.damage_count=face.player.Damage(previous,regions);
    }
    face.frame_max_us=std::max(face.frame_max_us,face.frame_us);face.frame_us=0;
    face.period_us+=uint64_t(elapsed)*1000;
#if DESKBOT_FRAME_TIMING
    const auto phase=RenderedFacePhase(face);
    deskbot_frame_timing_pose(now,advance_us,!face.timing_started,
        phase==deskbot_face::Phase::Entry || phase==deskbot_face::Phase::Exit);
    face.timing_started=true;
#else
    (void)advance_us;
#endif
    for(unsigned i=0;i<face.damage_count;++i) face.damage[i]={regions[i].x,regions[i].y,regions[i].w,regions[i].h};
    if(face.full_damage) {face.damage_count=1;face.damage[0]={0,0,360,360};face.full_damage=false;}
#if DESKBOT_FRAME_TIMING
    deskbot_frame_timing_damage(face.damage_count!=0,
        phase==deskbot_face::Phase::Entry || phase==deskbot_face::Phase::Exit);
#endif
    // Only the first processed frame acknowledges an activation. Drawing does
    // not call SetEmotion, touch the network, or retrigger a base action.
    const bool first=runtime.rendered_selection!=runtime.selection || runtime.rendered!=0;
    runtime.rendered=0; runtime.rendered_selection=runtime.selection;
    if(first && runtime.schedule) runtime.schedule(0);
    ++face.rendered_frames;
#ifdef ESP_PLATFORM
    if(face.rendered_frames==2 || (face.rendered_frames<250 && face.rendered_frames%50==0) || face.rendered_frames%250==0) ESP_LOGD("LayeredFace",
        "frames=%lu draw_avg_us=%lu draw_max_frame_us=%lu tick_avg_us=%lu internal_free=%u psram_free=%u",
        (unsigned long)face.rendered_frames,(unsigned long)(face.draw_us/face.rendered_frames),
        (unsigned long)face.frame_max_us,(unsigned long)(face.period_us/face.rendered_frames),
        unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),
        unsigned(heap_caps_get_free_size(MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));
#if DESKBOT_FACE_RASTER
    if (face.raster.Running() && (face.rendered_frames==50 || face.rendered_frames%250==0))
        ESP_LOGD("LayeredFace","raster_avg_us=%u",unsigned(face.raster_us/face.rendered_frames));
#endif
#endif
    return ESP_OK;
}
unsigned FaceDamage(void* context,gfx_anim_surface_area_t* areas) {
    auto& face=*static_cast<Layered*>(context);
    std::copy(face.damage,face.damage+face.damage_count,areas);return face.damage_count;
}
esp_err_t FaceDraw(void* context,int x,int y,int w,int h,uint16_t* out,int stride,bool swap) {
    auto& face=*static_cast<Layered*>(context);
    const uint64_t start=esp_timer_get_time();
    bool ok;
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) ok=face.raster.Copy(x,y,w,h,out,stride,swap);
    else
#endif
    ok=face.player.Draw(x,y,w,h,out,stride,swap);
    uint32_t us=uint32_t(esp_timer_get_time()-start); face.draw_us+=us;
#if DESKBOT_FRAME_TIMING
    if (ok) {
#if DESKBOT_FACE_RASTER
        if (face.raster.Running() && face.front_sample.frame_id)
            deskbot_frame_timing_draw(&face.front_sample, start);
#endif
        const auto phase=RenderedFacePhase(face);
        deskbot_frame_timing_compose(us,phase==deskbot_face::Phase::Entry || phase==deskbot_face::Phase::Exit);
    }
#endif
    face.frame_us+=us;
    face.draw_max_us=std::max(face.draw_max_us,us);
    return ok?ESP_OK:ESP_ERR_INVALID_ARG;
}
esp_err_t AttachFace(Runtime& runtime) {
    auto& face=*runtime.face;
    if(Blocked(runtime)) return ESP_OK;
    auto* eye=Eye(runtime.handle); if(!eye) return ESP_ERR_INVALID_STATE;
    const bool resuming=!face.attached || runtime.paused;
    if(!face.attached) {
        const gfx_anim_surface_t surface{&face,FaceTick,FaceDraw,FaceDetached,FaceDamage};
        unsigned poll_fps=25;
#if DESKBOT_FACE_RASTER
        if (face.raster.Running()) poll_fps=50;
#endif
        auto result=gfx_anim_set_surface(eye,&surface,360,360,poll_fps);
        if(result!=ESP_OK) return result;
        face.attached=true;
        ESP_LOGI("LayeredFace","surface attached owners=%u visible=%u",unsigned(runtime.blocked),unsigned(gfx_obj_get_visible(eye)));
        if(gfx_obj_set_pos(eye,0,0)!=ESP_OK || gfx_obj_align(eye,GFX_ALIGN_CENTER,0,0)!=ESP_OK) return ESP_ERR_INVALID_STATE;
    }
    auto result=gfx_anim_start(eye);
    if(result==ESP_OK && (resuming || !gfx_obj_get_visible(eye))) result=gfx_obj_set_visible(eye,true);
    if(resuming && result==ESP_OK) {
        face.tick_us=esp_timer_get_time();face.clock_valid=true;face.full_damage=true;
#if DESKBOT_FACE_RASTER
        if (face.raster.Running()) face.raster.Activate(true);
#endif
#if DESKBOT_FRAME_TIMING
        face.timing_started=false;
#endif
    }
    runtime.paused=false;
    return result;
}
void PollFace(Runtime& runtime) {
    if(Blocked(runtime)) {
        if(!runtime.paused) ESP_LOGI("LayeredFace","paused owners=%u overlay=%u",unsigned(runtime.blocked),unsigned(Overlay(runtime.handle)));
        Stop(runtime); runtime.paused=true;
        runtime.face->clock_valid=false;
#if DESKBOT_FACE_RASTER
        if (runtime.face->raster.Running()) runtime.face->raster.Activate(false);
#endif
    }
    else if(AttachFace(runtime)!=ESP_OK) runtime.failed=true;
}
bool FaceRequest(Runtime& runtime,const char* semantic,bool replay,esp_err_t& result) {
    if(!semantic) return false;
    // Keep upstream cloud aliases on this role as well.
    // Application requests neutral after showing the listen overlay.
    const char* name=runtime.listening && !std::strcmp(semantic,"neutral")?"listening":
        !std::strcmp(semantic,"sleep")?"sleepy":!std::strcmp(semantic,"scared")?"shocked":
        !std::strcmp(semantic,"tired")?"tried":!std::strcmp(semantic,"microchip_ai")?"idle":semantic;
    // Startup/system icons keep their original EAF fallback. A role owns only
    // semantics present in its verified pack; the GFX detach callback records
    // replacement and the next role request reattaches the same player.
    auto& face=*runtime.face;
#if DESKBOT_FACE_RASTER
    if (face.raster.Running()) {
        const int index=face.pack.Find(name);
        if (index<0) return false;
        face.raster.Request(name,!std::strcmp(name,"neutral")?face.pack.Find("idle"):index,replay);
        result=AttachFace(runtime);
        runtime.failed=result!=ESP_OK;
        return true;
    }
#endif
    const uint64_t now=esp_timer_get_time();
    if(!face.clock_valid || now-face.tick_us>ActiveFace::kMaxMotionSampleMs*1000)
        face.player.DiscardMotionSample();
    const auto phase=face.player.GetPhase();const auto clock=face.player.Clock();
    const auto current=face.player.Current();
    if(!face.player.Request(name,replay)) return false;
    if(replay || current!=face.player.Current() || phase!=face.player.GetPhase() || clock!=face.player.Clock()) {
        face.tick_us=esp_timer_get_time();face.clock_valid=true;
    }
    result=AttachFace(runtime); runtime.failed=result!=ESP_OK;
    return true;
}
bool SetFaceListening(Runtime& runtime,bool listening) {
    if(runtime.listening==listening) return false;
    runtime.listening=listening;
    esp_err_t result=ESP_OK;
    return FaceRequest(runtime,listening?"listening":"neutral",false,result);
}
void ClearFace(Runtime& runtime) {
    auto* face=runtime.face; if(!face) return;
    if(auto* eye=Eye(runtime.handle)) { gfx_anim_stop(eye); gfx_anim_clear_surface(eye); }
    if(auto* listen=emote_get_obj_by_name(runtime.handle,"listen_anim")) gfx_anim_set_white_mask(listen,false);
#if DESKBOT_FACE_RASTER
    face->raster.Stop();
#endif
#if DESKBOT_PROCEDURAL_FACE
    face->voice_mouth.Reset();
#endif
    ESP_LOGI("LayeredFace","frames=%lu draw_total_us=%lu draw_max_us=%lu workspace=%u",
        (unsigned long)face->rendered_frames,(unsigned long)std::min<uint64_t>(face->draw_us,0xffffffffu),
        (unsigned long)face->draw_max_us,unsigned(kActiveSnapshotBytes+sizeof(Layered)));
    heap_caps_free(face->workspace); face->~Layered(); heap_caps_free(face);runtime.face=nullptr;
}
LoadResult LoadFace(Runtime& runtime) {
    const uint8_t* binary=nullptr;size_t bytes=0;
    if(emote_get_asset_data_by_name(runtime.handle,"face-motion.dfm",&binary,&bytes)!=ESP_OK) return LoadResult::Absent;
    const uint8_t* graph_raw=nullptr;size_t graph_bytes=0;
    if(emote_get_asset_data_by_name(runtime.handle,"deskbot-roles.json",&graph_raw,&graph_bytes)!=ESP_OK || graph_bytes>4096) return LoadResult::Invalid;
    deskbot_role_json::Document document;
    const auto* graph=document.Parse(graph_raw,graph_bytes);
    auto text=[](const deskbot_role_json::Node* n,const char* key) -> const char* {
        const auto* v=deskbot_role_json::GetObjectItemCaseSensitive(n,key);
        return deskbot_role_json::IsString(v)?v->valuestring:nullptr;
    };
    auto eq=[](const char* a,const char* b) {return a && b && !std::strcmp(a,b);};
    const auto* renderer=deskbot_role_json::GetObjectItemCaseSensitive(graph,"renderer");
    const auto* layout=deskbot_role_json::GetObjectItemCaseSensitive(graph,"layout");
    const auto* roles=deskbot_role_json::GetObjectItemCaseSensitive(graph,"roles");
    const auto* role=deskbot_role_json::GetArrayItem(roles,0);
    const uint8_t* layout_raw=nullptr;size_t layout_bytes=0;
    if(!eq(text(graph,"schema"),"deskbot.layered_role/v1") || !eq(text(graph,"default_role_id"),"airboat-face-v1") ||
       !eq(text(renderer,"file"),"face-motion.dfm") || !eq(text(renderer,"format"),"DFM1") ||
       !(eq(text(renderer,"source_commit"),"22bb4746c0d115dea62b15ff5adf25725cb7d512") ||
         eq(text(renderer,"source_afm_sha256"),"f97deb06407f1549c142e81da1455a9380c9649f7fda74eff31ac21ea565aa7e")) ||
       !FaceDigest(binary,bytes,text(renderer,"sha256")) || deskbot_role_json::GetArraySize(roles)!=1 ||
       !eq(text(role,"id"),"airboat-face-v1") || !eq(text(layout,"file"),"deskbot-layout.json") ||
       emote_get_asset_data_by_name(runtime.handle,"deskbot-layout.json",&layout_raw,&layout_bytes)!=ESP_OK ||
       !FaceDigest(layout_raw,layout_bytes,text(layout,"sha256"))) return LoadResult::Invalid;
    auto* mem=heap_caps_malloc(sizeof(Layered),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(!mem) return LoadResult::Invalid;
    auto* face=new(mem) Layered{};
    runtime.face=face; face->owner=&runtime;
#if DESKBOT_PROCEDURAL_FACE
    const bool initialized = face->pack.Open(binary,bytes) && face->player.Init();
    ESP_LOGI("LayeredFace","procedural geometry active semantics=29 snapshots=0");
#else
    face->workspace=static_cast<uint8_t*>(heap_caps_malloc(kActiveSnapshotBytes,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
    const bool initialized = face->pack.Open(binary,bytes) && face->player.Init(face->pack,face->workspace,kActiveSnapshotBytes);
#endif
    if(!initialized) {
        ClearFace(runtime);return LoadResult::Invalid;
    }
    runtime.graph.roles=static_cast<Role*>(heap_caps_malloc(sizeof(Role),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
    if(!runtime.graph.roles) { ClearFace(runtime);return LoadResult::Invalid; }
    new(runtime.graph.roles) Role{};std::strcpy(runtime.graph.roles[0].id,"airboat-face-v1");
    if(auto* listen=emote_get_obj_by_name(runtime.handle,"listen_anim")) {
        if(gfx_anim_set_white_mask(listen,true)!=ESP_OK) { ClearGraph(runtime.graph);ClearFace(runtime);return LoadResult::Invalid; }
    }
    runtime.graph.count=1;runtime.graph.initial=0;
#if DESKBOT_FACE_RASTER
    const bool raster = face->raster.Start(face->player
#if DESKBOT_EFC_HAPPY_TRIAL
        , FaceDigest(binary, bytes, "25b39d74cd08e29c0a2c2b954ffde67f20054b9dec17c60560ed476f40742d73"),
          face->pack.GetClip(unsigned(face->pack.Find("happy"))).body,
          face->pack.Find("happy")
#endif
    );
    if (!raster) ESP_LOGW("LayeredFace","background raster unavailable; synchronous draw");
#endif
    uint8_t digest[32];mbedtls_sha256(graph_raw,graph_bytes,digest,0);
    constexpr char hex[]="0123456789abcdef";
    for(unsigned i=0;i<32;++i) {runtime.graph.sha256[i*2]=hex[digest[i]>>4];runtime.graph.sha256[i*2+1]=hex[digest[i]&15];}
    ESP_LOGI("LayeredFace","360x360 25fps pack=%u workspace=%u",unsigned(bytes),unsigned(kActiveSnapshotBytes+sizeof(Layered)));
    return LoadResult::Applied;
}
