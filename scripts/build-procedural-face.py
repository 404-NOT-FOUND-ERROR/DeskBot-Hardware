"""Compile sparse motion poses into the DeskBot procedural face table."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'assets/procedural-face/motion.json'
OUTPUT = ROOT / 'firmware/body/main/boards/esp_vocat/studio_procedural_motion.h'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify the generated header without rewriting it')
    parser.add_argument('--output', type=Path, default=OUTPUT, help='write the table to an alternate build path')
    parser.add_argument('--summary-json', type=Path, help='write the generation inputs and output summary as JSON')
    args = parser.parse_args()
    source = DATA.read_bytes()
    data = json.loads(source)
    clips = data['clips']
    neutral = clips['idle']['keys'][0][1]

    def pose(color, left, right=None, accent=0):
        eyes = [{**neutral['eyes'][0], **left}]
        eyes.append({**neutral['eyes'][1], **(right if right is not None else {
            **left, 'x': 360-left.get('x', 112), 'px': -left.get('px', 0),
            'tilt': -left.get('tilt', 0)})})
        return dict(eyes=eyes, color=color, accent=accent)

    def clip(keys, loop=False, pupil=.5):
        return dict(keys=keys, loop=loop, pupilLead=pupil)

    pink, blue, purple = [255, 126, 170], [90, 158, 245], [164, 130, 240]
    green, orange = [40, 207, 96], [255, 151, 56]
    tired = pose(purple, dict(y=207, h=48, py=14, ph=29, tilt=-.12))
    clips['tried'] = clip([
        [0, pose(purple, dict(y=193, h=80, py=12))],
        [420, tired], [780, pose(purple, dict(y=214, h=18, ph=10, py=3))],
        [1230, pose(purple, dict(y=192, h=94, py=19), dict(x=248, y=204, h=56, py=15))],
        [1470, pose(purple, dict(y=177, h=121, py=19), dict(x=248, y=185, h=100, py=17))],
        [1730, pose(purple, dict(y=199, h=63, py=13))], [2260, tired],
        [2440, pose(purple, dict(y=216, h=10, ph=4, py=0))],
        [2780, pose(purple, dict(y=197, h=68, py=17))], [3300, tired]])
    clips['sad'] = clip([
        [0, pose(blue, dict(y=185, h=104, tilt=.22, py=23, pw=73, ph=64))],
        [320, pose(blue, dict(y=199, h=83, tilt=.31, py=25, pw=74, ph=62))],
        [520, pose(blue, dict(y=191, h=106, tilt=.20, px=-5, py=22))],
        [720, pose(blue, dict(y=198, h=88, tilt=.25, px=4, py=24))],
        [920, pose(blue, dict(y=196, h=94, tilt=.24, px=-2, py=23))],
        [1500, pose(blue, dict(y=201, h=75, tilt=.27, py=23))],
        [1930, pose(blue, dict(y=189, h=108, tilt=.19, py=18))],
        [2530, pose(blue, dict(y=195, h=91, tilt=.24, py=24))]])
    clips['embarrassed'] = clip([
        [0, pose(pink, dict(y=188, h=102, px=-18, py=19))],
        [180, pose(pink, dict(x=115, y=198, h=82, px=-29, py=21, tilt=.13))],
        [450, pose(pink, dict(y=189, h=107, px=-24, py=18, tilt=.08))],
        [820, pose(pink, dict(y=184, h=116, px=24, py=19, tilt=-.08))],
        [1030, pose(pink, dict(y=197, h=62, px=18, py=18), dict(x=248, y=191, h=95, px=18, py=20))],
        [1280, pose(pink, dict(y=187, h=112, px=21, py=18))],
        [1920, pose(pink, dict(y=195, h=86, px=-18, py=21, tilt=.10))]])
    clips['winking'] = clip([
        [0, pose(green, dict(px=19, py=4))],
        [200, pose(green, dict(y=174, h=144, px=17, py=7), dict(x=250, y=180, h=48, py=1, ph=22, tilt=.13))],
        [380, pose(green, dict(y=164, h=148, px=15, py=3), dict(x=251, y=183, w=132, h=10, ph=4, py=0, tilt=.12), .6)],
        [690, pose(green, dict(y=176, h=130, px=17, py=9), dict(x=250, y=180, h=20, ph=8, py=0))],
        [980, pose(green, dict(y=170, h=143, px=5, py=16))], [1450, neutral]])
    clips['angry'] = clip([
        [0, pose(orange, dict(y=182, h=91, tilt=-.28, py=-2, pw=49, ph=59))],
        [150, pose(orange, dict(x=116, y=177, w=130, h=84, tilt=-.38, px=5, py=-3, pw=44, ph=56))],
        [310, pose(orange, dict(x=109, y=185, h=95, tilt=-.31, px=-4, py=1))],
        [440, pose(orange, dict(x=114, y=180, h=89, tilt=-.35, px=3, py=0))],
        [600, pose(orange, dict(y=184, h=87, tilt=-.30, py=3))],
        [1120, pose(orange, dict(y=179, h=104, tilt=-.24, py=2))],
        [1780, pose(orange, dict(y=185, h=88, tilt=-.30, py=3))]])
    clips['relaxed'] = clip([
        [0, pose(green, dict(y=185, h=94, py=17))],
        [600, pose(green, dict(y=196, h=67, py=13, pw=71, ph=43))],
        [1150, pose(green, dict(y=190, h=89, py=19))],
        [1600, pose(green, dict(y=185, h=102, px=9, py=18))],
        [2300, pose(green, dict(y=191, h=84, py=15))]])
    clips['confident'] = clip([
        [0, pose([186, 227, 57], dict(y=178, h=109, tilt=-.15, py=8))],
        [240, pose([186, 227, 57], dict(x=108, y=163, h=116, tilt=-.21, px=14, py=3), dict(x=250, y=177, h=81, tilt=.17, px=12, py=4), .6)],
        [560, pose([186, 227, 57], dict(y=177, h=96, tilt=-.17, px=10, py=9))],
        [1000, pose([186, 227, 57], dict(y=170, h=107, tilt=-.13, px=8, py=7))],
        [1750, pose([186, 227, 57], dict(y=177, h=96, tilt=-.16, py=9))]])
    clips['look_around'] = clip([
        [0, neutral], [120, pose(green, dict(px=-28, py=3), dict(x=248, px=-27, py=4))],
        [380, pose(green, dict(x=103, y=177, h=119, tilt=-.14, px=-24, py=7), dict(x=239, y=180, h=125, tilt=-.12, px=-23, py=6))],
        [840, pose(green, dict(px=-19, py=7), dict(x=248, px=-18, py=6))],
        [1000, pose(green, dict(px=28, py=-7), dict(x=248, px=27, py=-6))],
        [1280, pose(green, dict(x=119, y=170, h=143, tilt=.13, px=23, py=-4), dict(x=256, y=173, h=131, tilt=.10, px=23, py=-3))],
        [1890, neutral]])
    clips['confused'] = clip([
        [0, pose([151, 125, 241], dict(px=-13, py=2), dict(x=248, px=-13, py=3))],
        [160, pose([151, 125, 241], dict(x=108, y=162, w=122, h=154, px=-22, py=-6, tilt=-.13), dict(x=249, y=187, h=83, px=-21, py=-3, tilt=-.12))],
        [400, pose([151, 125, 241], dict(x=115, y=180, h=102, tilt=.15, px=18, py=7), dict(x=252, y=163, h=145, tilt=.15, px=18, py=5))],
        [580, pose([151, 125, 241], dict(x=109, y=169, h=140, tilt=-.10, px=-13, py=-2), dict(x=247, y=185, h=95, tilt=-.12, px=-13, py=1))],
        [820, pose([151, 125, 241], dict(y=178, h=119, tilt=.07, px=8, py=4))],
        [1820, pose([151, 125, 241], dict(y=176, h=129, px=5, py=9))]])
    clips['funny'] = clip([
        [0, pose([57, 219, 133], dict(w=126, h=125, px=-13, py=2))],
        [200, pose([57, 219, 133], dict(x=106, y=159, w=111, h=161, radius=30, px=-20, py=-5, pw=44, ph=84, tilt=-.18), dict(x=250, y=191, w=142, h=76, radius=28, px=17, py=8, pw=82, ph=35, tilt=.13))],
        [430, pose([57, 219, 133], dict(x=116, y=199, w=141, h=70, radius=30, px=19, py=5, pw=84, ph=31, tilt=.14), dict(x=244, y=155, w=111, h=163, radius=30, px=-16, py=-4, pw=43, ph=84, tilt=-.14))],
        [670, pose([57, 219, 133], dict(x=108, y=165, h=148, px=-11, py=7, tilt=-.10), dict(x=252, y=187, h=94, px=14, py=1, tilt=.10))],
        [920, pose([57, 219, 133], dict(y=180, h=115, px=8, py=11))],
        [1500, pose([57, 219, 133], dict(y=174, h=137, px=-7, py=10))]])
    clips['loving'] = clip([
        [0, pose(pink, dict(y=178, h=133, pw=76, ph=77, py=9))],
        [260, pose(pink, dict(x=117, y=165, w=128, h=148, pw=84, ph=84, py=4), dict(x=244, y=169, w=128, h=144, pw=84, ph=84, py=6), .8)],
        [500, pose(pink, dict(y=185, h=117, pw=76, ph=73, py=10))],
        [780, pose(pink, dict(y=173, h=139, pw=81, ph=80, py=7), accent=.5)],
        [1130, pose(pink, dict(y=183, h=122, pw=77, ph=75, py=9))],
        [2050, pose(pink, dict(y=178, h=129, pw=77, ph=73, py=10))]])
    clips['beat_swing'] = clip([
        [0, neutral],
        [200, pose(green, dict(x=103, y=162, tilt=-.22, px=-14, py=4), dict(x=239, y=183, h=111, tilt=-.18, px=-14, py=6))],
        [470, pose(green, dict(x=121, y=190, h=107, tilt=.20, px=15, py=8), dict(x=257, y=163, h=144, tilt=.22, px=14, py=5))],
        [760, pose(green, dict(x=106, y=168, tilt=-.15, px=-10, py=10), dict(x=242, y=186, h=117, tilt=-.13, px=-10, py=9))],
        [1030, pose(green, dict(x=116, y=183, h=120, tilt=.10, px=7, py=12), dict(x=252, y=170, tilt=.10, px=7, py=10))],
        [1400, neutral]])
    for name, offset in [('look_left', -28), ('look_right', 28)]:
        clips[name] = clip([[0, neutral], [130, pose(green, dict(px=offset, py=5), dict(x=248, px=offset, py=5))],
            [380, pose(green, dict(x=112+offset*.2, y=175, tilt=offset*.004, px=offset*.8, py=8), dict(x=248+offset*.2, y=178, tilt=offset*.004, px=offset*.8, py=8))],
            [1400, neutral]])
    aliases = dict(shocked='surprised', question='confused', insert='winking', silly='funny',
                   eat='funny', delicious='funny', crying='sad', laughing='happy',
                   neutral='idle', sleepy='tried')
    fields = ['x', 'y', 'w', 'h', 'radius', 'tilt', 'px', 'py', 'pw', 'ph', 'pupilArc']
    def f(value):
        return format(value, '.7g') + ('f' if '.' in format(value, '.7g') else '.0f')
    def packed(p):
        eyes = ','.join('{' + ','.join(f(e[k]) for k in fields) + '}' for e in p['eyes'])
        return '{{' + eyes + '},{' + ','.join(f(v) for v in p['color']) + '},' + f(p['accent']) + '}'
    lines = ['// Generated by scripts/build-procedural-face.py from sparse geometric poses.', '#pragma once',
             'namespace deskbot_face {', 'struct ProceduralKey { uint32_t ms; ProceduralPose pose; };',
             'struct ProceduralClip { const ProceduralKey* keys; unsigned count; bool loop; float shape_lead, pupil_lead; };']
    for name, c in clips.items():
        lines.append(f'inline constexpr ProceduralKey motion_{name}[] = {{')
        lines += ['    {'+str(ms)+','+packed(p)+'},' for ms, p in c['keys']]
        lines.append('};')
    lines.append('inline const ProceduralClip* FindProceduralClip(const char* name) {')
    for name, c in clips.items():
        matches = [name] + [a for a, target in aliases.items() if target == name]
        cond = ' || '.join(f'!std::strcmp(name,"{n}")' for n in matches)
        lines += [f'    if ({cond}) {{',
                  f'        static constexpr ProceduralClip clip{{motion_{name}, sizeof(motion_{name})/sizeof(ProceduralKey), {str(c.get("loop",False)).lower()}, {f(c.get("shapeLead",0))}, {f(c.get("pupilLead",0))}}};',
                  '        return &clip;', '    }']
    lines += ['    return nullptr;', '}', '}  // namespace deskbot_face']
    header = '\n'.join(lines) + '\n'
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding='utf-8') != header:
            parser.error('motion header is stale; run python scripts/build-procedural-face.py')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(header, encoding='utf-8', newline='\n')

    summary = {
        'schema': 'deskbot.procedural_face_generation/v1',
        'performances': len(clips),
        'sparse_poses': sum(len(clip['keys']) for clip in clips.values()),
        'aliases': len(aliases),
        'input': {
            'path': DATA.relative_to(ROOT).as_posix(),
            'bytes': len(source),
            'sha256': hashlib.sha256(source).hexdigest(),
        },
        'generator': {
            'path': Path(__file__).resolve().relative_to(ROOT).as_posix(),
            'sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        'output': {
            'path': args.output.resolve().relative_to(ROOT).as_posix(),
            'bytes': len(header.encode('utf-8')),
            'sha256': hashlib.sha256(header.encode('utf-8')).hexdigest(),
        },
    }
    if args.summary_json:
        args.summary_json.parent.mkdir(parents=True, exist_ok=True)
        args.summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                     encoding='utf-8', newline='\n')
    else:
        print(f'{summary["performances"]} performances, {summary["sparse_poses"]} sparse poses, '
              f'{summary["aliases"]} aliases')


if __name__ == '__main__':
    main()
