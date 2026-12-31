// DeskBot round-screen characters. Uses the player's scan conversion, RGB565 and pose clock.
// Both designs share the contour primitives. Each build includes a single cast.
namespace deskbot_face {
void CharacterInk::Include(unsigned part,int left,int top,int right,int bottom) {
    left=std::max(0,left); top=std::max(0,top);
    right=std::min(kSide,right); bottom=std::min(kSide,bottom);
    if (left>=right || top>=bottom) return;
    Region& box=bounds[part];
    if (box.w) {
        left=std::min<int>(left,box.x);
        top=std::min<int>(top,box.y);
        right=std::max(right,box.x+box.w);
        bottom=std::max(bottom,box.y+box.h);
    }
    box={int16_t(left),int16_t(top),int16_t(right-left),int16_t(bottom-top)};
}

// Limit only LCD invalidation. Keep the back buffer's independent redraw
// history intact. Both silhouettes matter when a prop vanishes or eyes move.
unsigned CharacterInk::ClipDamage(const CharacterInk& previous,Region* regions,unsigned count) const {
    if (!count) return 0;
    CharacterInk visible=previous;
    for (unsigned i=0;i<3;++i) {
        const auto& box=bounds[i];
        visible.Include(i,box.x,box.y,box.x+box.w,box.y+box.h);
    }
    CharacterInk clipped;
    for (unsigned i=0;i<3;++i) {
        const auto& box=visible.bounds[i];
        for (unsigned j=0;j<count;++j) {
            const auto& r=regions[j];
            clipped.Include(i,std::max(box.x,r.x),std::max(box.y,r.y),
                            std::min(box.x+box.w,r.x+r.w),std::min(box.y+box.h,r.y+r.h));
        }
    }
    unsigned n=0;
    int pixels=0,original=0;
    for (unsigned i=0;i<count;++i) original+=regions[i].w*regions[i].h;
    // Even X and width keep the source and every destination row 32-bit
    // aligned for the panel-order copy. Repainting a neighbour is safe.
    for (auto& r:clipped.bounds) {
        if (!r.w) continue;
        const int right=(r.x+r.w+1)&~1;
        r.x&=~1;
        r.w=right-r.x;
        pixels+=r.w*r.h;
    }
    if (!pixels || pixels>=original) return count;
    for (const auto& r:clipped.bounds) if (r.w) regions[n++]=r;
    return n;
}

namespace {
constexpr bool vampire = DESKBOT_IS_VAMPIRE;
using Color = uint32_t;

// Local drawing basis. Positive x points inward on the eyes, outward on the whiskers.
struct Basis {
    float x, y, sx, sy, c, s;
    Basis(float x, float y, float w, float h, float angle, float hand=1.f)
        : x(x), y(y), sx(w*hand), sy(h), c(std::cos(angle)), s(std::sin(angle)) {}
    Outline::Point At(float u, float v) const {
        return {x + sx*u*c - sy*v*s, y + sx*u*s + sy*v*c};
    }
};

struct Path : Outline {
    Basis basis;
    float u = 0, v = 0;
    explicit Path(Basis b) : basis(b) {}
    void To(float x, float y) {
        u=x; v=y;
        const auto p = basis.At(x,y);
        if (!count) min=max=p;
        min={std::min(min.x,p.x),std::min(min.y,p.y)};
        max={std::max(max.x,p.x),std::max(max.y,p.y)};
        if (count < 64) points[count++]=p;
    }
    void Curve(float x1,float y1,float x2,float y2,float x,float y,int steps=10) {
        const float x0=u,y0=v;
        for (int i=1;i<=steps;++i) {
            float t=float(i)/steps, r=1-t;
            To(r*r*r*x0 + 3*r*t*(r*x1+t*x2) + t*t*t*x,
               r*r*r*y0 + 3*r*t*(r*y1+t*y2) + t*t*t*y);
        }
    }
    void Oval(float x,float y,float w,float h) {
        constexpr float k=.552285f;
        To(x-w,y);
        Curve(x-w,y-k*h,x-k*w,y-h,x,y-h);
        Curve(x+k*w,y-h,x+w,y-k*h,x+w,y);
        Curve(x+w,y+k*h,x+k*w,y+h,x,y+h);
        Curve(x-k*w,y+h,x-w,y+k*h,x-w,y);
    }
    void Heart() {
        To(0,.96f);
        Curve(-.26f,.68f,-1,.13f,-1,-.35f);
        Curve(-1,-1,-.35f,-1.15f,0,-.59f);
        Curve(.35f,-1.15f,1,-1,1,-.35f);
        Curve(1,.13f,.26f,.68f,0,.96f);
    }
};

struct Paint {
    uint16_t* image;
    int origin_x, origin_y, width, height, stride;
    bool swap;
    CharacterInk* ink;
    bool mirrored = false;
    unsigned part=0;

    float Hand() const { return mirrored ? -1.f : 1.f; }

    struct Span { float left, right; };

    static uint16_t Blend(uint16_t pixel, unsigned r, unsigned g, unsigned b, unsigned alpha, bool swap) {
        const unsigned old=swap ? __builtin_bswap16(pixel) : pixel, inv=256-alpha;
        return To565((r*alpha+((old>>11)*255/31)*inv+128)>>8,
                     (g*alpha+(((old>>5)&63)*255/63)*inv+128)>>8,
                     (b*alpha+((old&31)*255/31)*inv+128)>>8,swap);
    }

    // Keep the original two subpixel samples. Most rows have one interval
    // per sample. Only the two fringes need a coverage buffer in that case.
    void Fill(Path& p, Color color, Path* mask=nullptr, float opacity=1) {
        if (opacity<=.002f || !p.count) return;
        // Collect even off-tile outlines on the first pass. Inner paths
        // (teeth, glints, iris) are already clipped by their parent.
        if (ink && !mask) ink->Include(part,int(std::floor(p.min.x)),int(std::floor(p.min.y)),
                                      int(std::ceil(p.max.x)),int(std::ceil(p.max.y)));
        const int x=std::max(origin_x,int(std::floor(p.min.x)));
        const int w=std::min(origin_x+width,int(std::ceil(p.max.x)))-x;
        int y=std::max(origin_y,int(std::floor(p.min.y)));
        int end=std::min(origin_y+height,int(std::ceil(p.max.y)));
        if (mask) {
            y=std::max(y,int(std::floor(mask->min.y)));
            end=std::min(end,int(std::ceil(mask->max.y)));
        }
        if (w<=0 || y>=end) return;
        p.BuildScanIndex(); p.ResetScan();
        if (mask) mask->ResetScan();
        uint16_t cov[kSide]; float a[64],b[64];
        const unsigned r=EyeChannel(color,0), g=EyeChannel(color,1), blue=EyeChannel(color,2);
        const uint16_t pix=To565(r,g,blue,swap);
        const unsigned solid_alpha=unsigned(256.f*opacity);
        for (;y<end;++y) {
            Span spans[2];
            unsigned n=0;
            bool complex=false;
            for (float sample : {.25f,.75f}) {
                unsigned na=p.Intersections(y+sample,a);
                if (na<2) continue;
                unsigned nb=mask ? mask->Intersections(y+sample,b) : 0;
                if (mask && nb<2) continue;
                if (!complex && na==2 && nb<=2) {
                    const float l=mask ? std::max(a[0],b[0]) : a[0];
                    const float h=mask ? std::min(a[1],b[1]) : a[1];
                    if (l<h && l<x+w && h>x) spans[n++]={l,h};
                    continue;
                }
                // Concave shapes and overlapping clips retain all intervals.
                if (!complex) {
                    complex=true;
                    std::fill(cov,cov+w,0);
                    if (n) Cover(cov,spans[0].left,spans[0].right,x,w);
                }
                for (unsigned i=0;i+1<na;i+=2) {
                    if (!mask) Cover(cov,a[i],a[i+1],x,w);
                    else for (unsigned j=0;j+1<nb;j+=2)
                        Cover(cov,std::max(a[i],b[j]),std::min(a[i+1],b[j+1]),x,w);
                }
            }
            if (!complex && !n) continue;
            auto dst=image+(y-origin_y)*stride+(x-origin_x);
            auto composite=[&](int begin,int limit) {
                if (begin>=limit) return;
                if (!complex) {
                    std::fill(cov+begin,cov+limit,0);
                    for (unsigned k=0;k<n;++k)
                        Cover(cov+begin,spans[k].left,spans[k].right,x+begin,limit-begin);
                }
                for (int i=begin;i<limit;++i) {
                    if (!cov[i]) continue;
                    unsigned alpha=unsigned(std::min(256,int(cov[i]))*opacity);
                    dst[i]=alpha>=256 ? pix : Blend(dst[i],r,g,blue,alpha,swap);
                }
            };
            if (complex) { composite(0,w); continue; }
            const Span& first=spans[0];
            const Span& last=spans[n-1];
            const int left=std::max(0,int(std::floor(std::min(first.left,last.left)))-x);
            const int right=std::min(w,int(std::ceil(std::max(first.right,last.right)))-x);
            const int begin=std::max(0,int(std::ceil(std::max(first.left,last.left)))-x);
            const int limit=std::min(w,int(std::floor(std::min(first.right,last.right)))-x);
            if (n<2 || begin>=limit) { composite(left,right); continue; }
            composite(left,begin);
            if (solid_alpha>=256) {
                FillPixels(dst+begin,limit-begin,pix);
            } else {
                // A translucent iris usually covers a flat eye. Blend once
                // per run of equal destination pixels, including byte swap.
                for (int i=begin;i<limit;) {
                    const uint16_t old=dst[i];
                    const uint16_t result=Blend(old,r,g,blue,solid_alpha,swap);
                    do { dst[i++]=result; } while (i<limit && dst[i]==old);
                }
            }
            composite(limit,right);
        }
    }

    void Ellipse(Basis b, float x,float y,float w,float h,Color color,
                 Path* mask=nullptr,float opacity=1) {
        Path p(b); p.Oval(x,y,w,h); Fill(p,color,mask,opacity);
    }
    void Star(float x,float y,float size,float rotation,Color color) {
        if (size<.6f) return;
        Path star({x,y,size*.78f,size,rotation});
        star.To(0,-1);
        star.Curve(.14f,-.24f,.18f,-.15f,1,0);
        star.Curve(.18f,.15f,.14f,.24f,0,1);
        star.Curve(-.14f,.24f,-.18f,.15f,-1,0);
        star.Curve(-.18f,-.15f,-.14f,-.24f,0,-1);
        Fill(star,color);
    }

    // Swept upper lid. Negative pressure reverses its slope for the worried brow.
    void Lid(Path& p,float pressure,float grin,float scale=1,float shift=0) {
        float cut=std::abs(pressure);
        float outer=-1 + std::max(0.f,-pressure)*.74f + .43f*(1-cut);
        float inner=-1 + std::max(0.f, pressure)*.74f + .43f*(1-cut);
        float arch=PMix(-1.32f,-.17f,cut);
        float a=PMix(outer,.82f,grin), b=PMix(inner,.82f,grin);
        float top=PMix(arch,-1.61f,grin);
        float center=PMix(1.24f,-.56f,grin);
        float edge=PMix(.84f,.96f,grin);
        float c1=top-std::max(0.f,pressure)*.22f*(1-grin);
        float c2=top-std::max(0.f,-pressure)*.22f*(1-grin);
        p.To(-edge*scale,shift+a*scale);
        p.Curve(-.42f*scale,shift+c1*scale,.36f*scale,shift+c2*scale,edge*scale,shift+b*scale,16);
        p.Curve((1.11f-.13f*grin)*scale,shift+(b+.28f)*scale,1.055f*scale,shift+(.38f+.68f*grin)*scale,.72f*scale,shift+(.72f+.13f*grin)*scale,8);
        p.Curve(.36f*scale,shift+center*scale,-.36f*scale,shift+center*scale,-.72f*scale,shift+(.72f+.13f*grin)*scale,16);
        p.Curve(-1.055f*scale,shift+(.38f+.68f*grin)*scale,(-1.11f+.13f*grin)*scale,shift+(a+.28f)*scale,-edge*scale,shift+a*scale,8);
    }

    void Eye(const ProceduralPose& pose, unsigned i) {
        const auto& e=pose.eyes[i];
        const auto& f=pose.features;
        const float s=i?-1.f:1.f;
        float w=std::max(5.f,e.w*.5f), h=std::max(3.f,e.h*.5f);
        float px=PClamp(e.px,-40.f,40.f)*s/w, py=PClamp(e.py,-26.f,26.f)/std::max(36.f,h);
        float pupil=PClamp(e.pw/(vampire?13.f:80.f),.36f,1.6f);
        float open=PSmooth((h-6)/18.f)*(1-PSmooth(f.grin));
        float cut=PClamp(e.pupilArc,-1,1);
        Basis base(e.x,e.y,s*w,h,e.tilt);
        Path eye(base);
        Lid(eye,cut,f.grin);
        if (vampire) {
            Fill(eye,pose.eye_color);
            // The slit widens at its crown and tapers to a soft point.
            Path slit(base);
            float r=.109f*std::max(.66f,pupil), y=-.045f+py;
            slit.To(px,y-.98f);
            slit.Curve(px+r*1.8f,y-.81f,px+r*.58f,y+.51f,px,y+.56f);
            slit.Curve(px-r*.58f,y+.51f,px-r*1.8f,y-.81f,px,y-.98f);
            Fill(slit,0x75082b,&eye,open);
        } else {
            Fill(eye,pose.eye_color);
            Path iris(base);
            Lid(iris,cut,f.grin,.868f,-.035f);
            Fill(iris,0x9a431b,&eye,open);
            Ellipse(base,px*.83f,py*.75f-.15f,.565f*pupil,.704f*pupil,0xffbd55,&eye,open);
        }
        // Bright reflection moves less than the iris. Two lights read at 1:1.
        float hand=Hand();
        float gx=px*.56f-s*(vampire?.265f:.47f)*hand, gy=-.24f+.29f*std::abs(cut)+py*.46f;
        if (cut<0) gy+=.09f;
        Ellipse(base,gx,gy,vampire?.237f:.19f,vampire?.167f:.21f,0xfff5fa,&eye,open);
        Ellipse(base,gx+s*.26f*hand,gy+.16f,.062f,.067f,0xfffcf5,&eye,.84f*open);
        if (f.heart>0 && open>.01f) {
            float size=std::min(h,w)*(.20f+.14f*f.heart);
            auto mark=base.At((vampire ? -s*.60f : s*.38f)*hand,-.42f);
            Basis hb(mark.x,mark.y,size*.49f,size*.49f,e.tilt,hand);
            Path heart(hb); heart.Heart();
            Fill(heart,vampire?0xfffbf4:0xfffddc,&eye,f.heart*open);
            Ellipse(hb,-.47f,-.46f,.18f,.13f,0xffffff,&eye,f.heart*open);
        }
        if (pose.accent>.01f) {
            float q=pose.accent;
            auto pos=base.At(-.40f,-1);
            float x=PClamp(pos.x,92.f,268.f), y=std::max(59.f,pos.y-24);
            Star(x,y,17*q,-s*.24f*q,vampire?0xff4362:0xffb821);
            Star(x+s*21,y-12,8*q,s*.27f*q,vampire?0xffc0d4:0xffeb81);
        }
        auto cheek=base.At(-.56f,1.12f);
        if (f.blush>0) {
            Basis b(cheek.x,cheek.y+6,23,9,e.tilt);
            Ellipse(b,0,0,1,1,0xff3f70,nullptr,.86f*f.blush);
            for (float x : {-.38f,0.f,.38f}) {
                Path stripe({cheek.x+23*x,cheek.y+6,2,5,.37f*hand+e.tilt,hand});
                stripe.Oval(0,0,1,1);
                Fill(stripe,0xffd8b6,nullptr,f.blush);
            }
        }
        const bool restrained_tear_eye = vampire && (mirrored ? i==0 : i!=0);
        if (f.tear>0 && (!restrained_tear_eye || f.tear>.75f)) {
            float t=restrained_tear_eye ? (f.tear-.75f)*3.2f : f.tear;
            auto point=base.At(-.53f,.84f);
            float drop=std::min(251.f,point.y+19*t*t);
            Basis b(point.x,drop,15*t,24*t,.08f*s,hand);
            Path tear(b); tear.To(0,-1);
            tear.Curve(-.16f,-.32f,-1,.04f,-1,.42f);
            tear.Curve(-1,1.32f,1,1.32f,1,.42f);
            tear.Curve(1,.04f,.16f,-.32f,0,-1);
            Fill(tear,0x58d8f5);
            Ellipse(b,-.39f,.32f,.21f,.16f,0xffffff);
        }
    }
    void Fangs(const ProceduralPose::Features& f) {
        // Articulate around the resting mouth centre. The smile returns only
        // after a phrase. Vowels gather the corners, brighter sounds spread them.
        const float talk=PClamp(f.talk), open=PClamp(f.voice), spread=PClamp(f.spread);
        const float pout=std::max(0.f,-f.curl);
        const float round=4.f*open*(1.f-open)*(1.f-spread);
        const float width=f.width*PMix(1.f,.76f+.12f*open+.15f*spread-.22f*round,talk);
        const float spoken_h=10.f+open*(43.f+.40f*f.height)-3.f*spread;
        const float height=PMix(f.height,spoken_h,talk);
        const float lift=talk*(.13f*f.height-5.f+open*4.f);
        Basis b(f.x,f.y-lift,width*.5f,height*.5f,f.angle,Hand());
        Path lip(b);
        const float corner=PMix(-.82f+1.16f*pout,-.37f-.28f*f.curl-.21f*spread+.23f*round,talk);
        const float arch=PMix(-1.f+.45f*f.curl,-1.08f+.22f*f.curl-.12f*round,talk);
        const float shoulder=PMix(.72f+.23f*pout,.66f+.08f*open,talk);
        const float bottom=PMix(1.04f+.18f*f.curl-.84f*pout,1.13f+.15f*f.curl,talk);
        const float edge=.86f+.10f*talk;
        const float control=.57f+.26f*talk;
        const float side=PMix(1.08f,1.02f,talk);
        const float turn=corner+.1f+talk*.26f;
        const float cheek=PMix(.46f+.51f*pout,.40f,talk);
        lip.To(-edge,corner);
        lip.Curve(-control,arch,control,arch,edge,corner);
        lip.Curve(side,turn,.97f,cheek,.65f,shoulder);
        lip.Curve(.34f,bottom,-.34f,bottom,-.65f,shoulder);
        lip.Curve(-.97f,cheek,-side,turn,-edge,corner);
        Fill(lip,0xaa1837);
        const float tongue=PMix(1.17f-.13f*f.curl+.64f*pout,1.73f-.47f*open+.18f*spread,talk);
        Ellipse(b,0,tongue,1.11f-.24f*round*talk,.96f,0xff5961,&lip);
        const float tooth_alpha=PMix(1.f,PSmooth((height-11.f)/17.f),talk);
        if (f.fang<=.005f || tooth_alpha<=.002f) return;
        for (float side : {-1.f,1.f}) {
            // Sample the cubic top edge at the base of a tooth. A shallow
            // warning lifts the lip for a few pixels while a laugh opens it.
            float t=.092f,u=1-t;
            float y=corner*(u*u*u+t*t*t)+3*u*t*arch;
            float depth=std::min(1.22f,54*f.fang/std::max(18.f,height));
            float half=.15f*std::min(1.f,f.fang*3.4f)*std::min(1.18f,f.width/std::max(1.f,width));
            Path tooth(b);
            tooth.To(side*(.76f+half),y-.46f);
            tooth.Curve(side*(.76f+half),y+depth*.34f,side*.72f,y+depth,side*.61f,y+depth);
            tooth.Curve(side*.56f,y+depth,side*(.76f-half),y+depth*.43f,side*(.76f-half),y-.55f);
            Fill(tooth,0xfff9ed,&lip,std::min(1.f,f.fang*6)*tooth_alpha);
        }
    }
    // A crooked grin is hidden behind the moustache until the first
    // syllable. Leave the right corner free when juggling the cigar.
    void CowboySpeech(const ProceduralPose::Features& f) {
        const float talk=PClamp(f.talk);
        if (talk<.012f) return;
        const float grip=PSmooth(f.prop)*PSmooth((f.propY-208.f)/45.f);
        const float cheer=PClamp(.53f+.68f*f.curl+.18f*f.grin);
        const float open=f.voice*(.80f+.25f*cheer-.23f*grip);
        const float spread=f.spread;
        const float round=4.f*open*(1.f-open)*(1.f-spread);
        const float width=(22.f+13.f*cheer+15.f*spread-9.f*round+6.f*open)*(1.f-.18f*grip);
        const float height=(5.f+21.f*open-1.5f*spread)*talk;
        const float shift=talk*(4.f*cheer-14.f*grip);
        const float hand=Hand();
        Basis pivot(f.x,f.y,1,1,f.angle,hand);
        const auto anchor=pivot.At(shift,6.f+talk*(4.f+4.f*open+4.f*grip));
        Basis b(anchor.x,anchor.y,width*(.5f+.5f*talk),height,
                f.angle+hand*talk*(.03f-.15f*cheer-.12f*spread),hand);
        const float corner=.20f-.92f*cheer-.24f*spread;
        Path mouth(b);
        mouth.To(-1,corner+.15f);
        mouth.Curve(-.83f,-1.04f,.70f,-1.12f,1,corner-.09f);
        mouth.Curve(.94f,.52f,.56f,1.08f,-.08f,1.f);
        mouth.Curve(-.65f,.98f,-1.04f,.48f,-1,corner+.15f);
        Fill(mouth,0xb43e31,nullptr,talk);
        if (height>4) {
            Ellipse(b,-.08f,1.09f-.16f*open,.84f,.58f,0xff8060,&mouth,talk);
            // One flash of ivory on bright, self-assured vowels.
            const float ivory=talk*PSmooth((cheer-.15f)*1.6f)*PSmooth((height-5.f)/6.f);
            if (ivory>.01f)
                Ellipse(b,.12f,-.76f+.26f*spread,.96f,.56f,0xfff0ce,&mouth,ivory);
        }
    }
    void Whiskers(const ProceduralPose::Features& f) {
        Basis pivot(f.x,f.y,1,1,f.angle);
        const float hand=Hand();
        for (float s : {-1.f,1.f}) {
            const float role_side=s*hand;
            const float grip=PSmooth(f.prop)*PSmooth((f.propY-208.f)/45.f);
            const float confidence=PClamp(.55f+f.curl*.63f);
            const float play=f.talk*(.56f+.44f*confidence)*(1.f-(role_side>0?.84f:.36f)*grip);
            const float delayed=role_side>0 ? f.lead : f.trail;
            const float accent=play*(delayed+.66f*(f.lead-f.trail)*role_side);
            const float lift=play*(2.f+9.f*f.voice+2.f*f.spread)+2.f*accent;
            auto root=pivot.At(s*(3.f+play*(4.f*f.spread+2.f*f.voice)), -lift);
            const float authored=s<0 ? f.whiskerL : f.whiskerR;
            const float curl=PClamp(authored+accent*(role_side>0?.43f:.30f)
                                -play*.18f*f.voice,-.78f,1.04f);
            // A drooping tip follows a different silhouette from a proud
            // curl. Keep the root seated and bend the whole outer third.
            auto shape=[curl](Path& tuft) {
                const float tilt=-curl*.92f;
                const float tip=.02f+tilt;
                tuft.To(.015f,.02f);
                tuft.Curve(.11f,-.89f,.46f,-.90f,.72f,-.42f+.52f*tilt);
                tuft.Curve(.90f,-.09f+.62f*tilt,1.04f,tip+.06f,1.13f,tip-.29f);
                tuft.Curve(1.16f,tip-.42f,1.26f,tip-.32f,1.20f,tip-.12f);
                tuft.Curve(1.02f,tip+.51f,.83f,.58f+.65f*tilt,.59f,.62f+.42f*tilt);
                tuft.Curve(.32f,.69f+.29f*tilt,.06f,.33f,.015f,.02f);
            };
            Basis outline(root.x,root.y,s*f.width*.60f,f.height*.66f,f.angle-s*.13f*f.curl);
            Path border(outline);shape(border);Fill(border,0x714015);
            Basis b(root.x,root.y,s*f.width*.55f,f.height*.60f,f.angle-s*.13f*f.curl);
            Path tuft(b);shape(tuft);Fill(tuft,0xffc328);
            Path glint(b);
            glint.To(.14f,-.20f);
            glint.Curve(.27f,-.69f,.48f,-.68f,.64f,-.36f-.35f*curl);
            glint.Curve(.49f,-.42f-.16f*curl,.34f,-.45f,.23f,-.18f);
            glint.Curve(.19f,-.08f,.13f,-.11f,.14f,-.20f);
            Fill(glint,0xffed89,&tuft,.90f);
            Ellipse(b,1.10f,.03f-.89f*curl,.064f,.063f,0xfff4aa,&tuft,.94f);
        }
    }
    void Bat(const ProceduralPose::Features& f) {
        if (f.prop<=.02f) return;
        float size=1.88f*f.prop;
        const float hand=Hand();
        float angle=(f.propAngle+7*hand*f.propBeat)*.01745329252f;
        Basis body(f.propX,f.propY,8*size,10*size,angle,hand);
        for (float side : {-1.f,1.f}) {
            float lift=.72f*f.propBeat;
            Basis wing(f.propX+side*6*size,f.propY-1*size,side*17*size,12*size,angle);
            Path membrane(wing);
            membrane.To(0,.06f);
            membrane.Curve(.10f,-.48f,.47f,-.93f,1,-.94f+lift);
            membrane.Curve(.87f,-.31f,.79f,-.05f,.73f,.20f);
            membrane.Curve(.53f,-.04f,.39f,.02f,.34f,.35f);
            membrane.Curve(.15f,.18f,.04f,.22f,0,.35f);
            membrane.Curve(-.01f,.20f,-.02f,.10f,0,.06f);
            Fill(membrane,0xd63d91);
            Ellipse(wing,.34f,-.13f,.30f,.19f,0xff89a7,&membrane,.88f);
        }
        Ellipse(body,0,0,1,1,0x732057);
        Path ears(body);
        ears.To(-.72f,-.42f); ears.Curve(-.88f,-1.44f,-.28f,-.91f,-.12f,-.62f);
        ears.To(.12f,-.62f); ears.Curve(.28f,-.91f,.88f,-1.44f,.72f,-.42f);
        ears.Curve(.48f,-.18f,-.48f,-.18f,-.72f,-.42f);
        Fill(ears,0x732057);
        Ellipse(body,-.35f,-.23f,.17f,.15f,0xffed90);
        Ellipse(body,.35f,-.23f,.17f,.15f,0xffed90);
    }
    void Cigar(const ProceduralPose::Features& f) {
        if (f.prop<=.02f) return;
        float angle=f.propAngle*.01745329252f;
        float size=1.58f*f.prop;
        const float hand=Hand();
        Basis cigar(f.propX,f.propY,25*size,6.45f*size,angle,hand);
        Path roll(cigar);
        roll.To(-.98f,-.74f); roll.Curve(-.55f,-1.05f,.65f,-1.02f,.96f,-.55f);
        roll.Curve(1.04f,0,.98f,.59f,.89f,.73f);
        roll.Curve(.35f,1.0f,-.67f,1.0f,-.98f,.65f);
        roll.Curve(-1.06f,.25f,-1.04f,-.23f,-.98f,-.74f);
        Fill(roll,0xb55732);
        Ellipse(cigar,0,-.46f,.96f,.13f,0xf9a068,&roll);
        Basis band(f.propX,f.propY,25*size,6.45f*size,angle,hand);
        Path ring(band); ring.To(-.66f,-.8f); ring.Curve(-.57f,-.93f,-.43f,-.93f,-.34f,-.8f);
        ring.To(-.34f,.8f); ring.Curve(-.44f,.94f,-.58f,.94f,-.67f,.8f); ring.To(-.66f,-.8f);
        Fill(ring,0xffdf81,&roll);
        Ellipse(cigar,.93f,0,.12f,.72f,0xf24d34,&roll,.95f*f.prop);
        auto ember=cigar.At(1.02f,0);
        // Keep the wisp on the ember. While tumbling, the band alone
        // shows orientation so the smoke never crosses the eyes.
        float smokeAlpha=f.prop*PClamp(1.f-(std::abs(f.propAngle)-30)/26,0,1);
        if (smokeAlpha<.02f) return;
        float sway=hand*4*f.propBeat;
        Basis smoke(ember.x+sway,ember.y-9,.83f,1.04f,angle*.2f,hand);
        Path curl(smoke);
        curl.To(-4,10); curl.Curve(7,7,-8,3,3,-4); curl.Curve(11,-12,-4,-18,4,-25);
        curl.Curve(7,-27,9,-24,8,-22); curl.Curve(2,-13,14,-10,6,-1);
        curl.Curve(-3,6,8,8,0,10); curl.To(-4,10);
        Fill(curl,0xffe7c4,nullptr,.85f*smokeAlpha);
        Ellipse(smoke,3,-28,2.1f,2.1f,0xffe7c4,nullptr,.75f*smokeAlpha);
    }
};
} // namespace

void DrawCharacter(const ProceduralPose& pose, uint16_t* pixels, int x, int y,
                   int width, int height, int stride, bool swap, CharacterInk* ink) {
    const uint16_t background=To565(unsigned(PClamp(pose.color[0],0,255)),
                                    unsigned(PClamp(pose.color[1],0,255)),
                                    unsigned(PClamp(pose.color[2],0,255)),swap);
    if (!width || !height) return;
    if (width==stride && !background) {
        std::memset(pixels,0,std::size_t(width)*height*sizeof(*pixels));
    } else {
        for (int row=0;row<height;++row)
            FillPixels(pixels+row*stride,width,background);
    }
    if (ink) *ink={};
    Paint p{pixels,x,y,width,height,stride,swap,ink,pose.mirrored};
    p.Eye(pose,0);
    p.part=1;
    p.Eye(pose,1);
    p.part=2;
    if constexpr (vampire) {
        p.Fangs(pose.features);
        p.Bat(pose.features);
    } else {
        // Let the curled tips cradle the cigar after a full turn.
        bool caught=(pose.mirrored ? pose.features.propAngle > 340 : pose.features.propAngle < -340)
                    && pose.features.propY>242;
        p.CowboySpeech(pose.features);
        if (caught) p.Cigar(pose.features);
        p.Whiskers(pose.features);
        if (!caught) p.Cigar(pose.features);
    }
}
void DrawCharacter(const ProceduralPose& pose, uint16_t* pixels) {
    DrawCharacter(pose,pixels,0,0,kSide,kSide,kSide,false);
}
} // namespace deskbot_face
