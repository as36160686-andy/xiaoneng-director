# -*- coding: utf-8 -*-
"""通用单文件离线 HTML 工作台 — 六标签页（00 梗概 + 资产图提示词 + 音色 + t5 H3 中英并排对照，左英右中）+ 一键复制
用法：cd _构建 && python build_board.py（需同目录有 data.py 与 build.py）
"""
import io, os, re, json, html, base64
import data as D
from build import (ROOT, h3_prompt, h3_en_prompt, voice_prompt, scene_of, assets_of, props_of,
                   ref_assets_of, hook_mode, hook_shots, story_shots, voice_entries,
                   HOOK_LABEL, shot_style_type, storyboard_rows, segment_timeline)
from director_pack import (build_pack, build_pack_files, ASPECTS, MP_OPTIONS,
                           DEFAULT_ASPECT, DEFAULT_MP, GUIDE_OPTIONS, DEFAULT_GUIDE)

PACK_JS = r'''
const PACK_FILES_B64='__PACK_FILES_B64__';
const ASPECTS=__ASPECTS_JSON__;
const DEF_ASPECT=__DEF_ASPECT__;
const DEF_MP=__DEF_MP__;
const DEF_GUIDE=__DEF_GUIDE__;
const EMBEDDED_GUIDE=__EMBEDDED_GUIDE__;
const CRC_TABLE=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=(c&1)?(0xEDB88320^(c>>>1)):(c>>>1);t[n]=c>>>0;}return t;})();
function crc32(u8){let c=0xFFFFFFFF;for(let i=0;i<u8.length;i++)c=CRC_TABLE[(c^u8[i])&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0;}
function resolutionFor(ar,mp){const row=ASPECTS[ar];if(!row)throw new Error('未知画面比例: '+ar);const [wr,hr]=row;const scale=Math.sqrt(mp*1024*1024/(wr*hr));const mult=32;return {width:Math.round(wr*scale/mult)*mult,height:Math.round(hr*scale/mult)*mult};}
function makeZip(files){
 const enc=new TextEncoder(),locals=[],central=[];let off=0;
 for(const [name,text] of Object.entries(files)){
  // 二进制条目在 PACK_FILES_B64 里以 {__b64__: "..."} 传递（资产图本体）。
  const db=(text&&typeof text==='object'&&typeof text.__b64__==='string')
    ?b64ToBytes(text.__b64__):enc.encode(text);
  const nb=enc.encode(name),crc=crc32(db);
  const lh=new Uint8Array(30+nb.length),lv=new DataView(lh.buffer);
  lv.setUint32(0,0x04034b50,true);lv.setUint16(4,20,true);lv.setUint16(6,0,true);lv.setUint16(8,0,true);
  lv.setUint16(10,0,true);lv.setUint16(12,0x21,true);
  lv.setUint32(14,crc,true);lv.setUint32(18,db.length,true);lv.setUint32(22,db.length,true);
  lv.setUint16(26,nb.length,true);lv.setUint16(28,0,true);lh.set(nb,30);
  locals.push(lh,db);
  const ch=new Uint8Array(46+nb.length),cv=new DataView(ch.buffer);
  cv.setUint32(0,0x02014b50,true);cv.setUint16(4,20,true);cv.setUint16(6,20,true);
  cv.setUint16(8,0,true);cv.setUint16(10,0,true);cv.setUint16(12,0,true);cv.setUint16(14,0x21,true);
  cv.setUint32(16,crc,true);cv.setUint32(20,db.length,true);cv.setUint32(24,db.length,true);
  cv.setUint16(28,nb.length,true);cv.setUint16(30,0,true);cv.setUint16(32,0,true);
  cv.setUint16(34,0,true);cv.setUint16(36,0,true);cv.setUint32(38,0,true);cv.setUint32(42,off,true);
  ch.set(nb,46);central.push(ch);off+=lh.length+db.length;
 }
 const cdSize=central.reduce((a,b)=>a+b.length,0);
 const eocd=new Uint8Array(22),ev=new DataView(eocd.buffer);
 ev.setUint32(0,0x06054b50,true);ev.setUint16(4,0,true);ev.setUint16(6,0,true);
 ev.setUint16(8,central.length,true);ev.setUint16(10,central.length,true);
 ev.setUint32(12,cdSize,true);ev.setUint32(16,off,true);ev.setUint16(20,0,true);
 return new Blob([...locals,...central,eocd],{type:'application/zip'});
}
document.getElementById('packBtn').onclick=()=>{
 const ar=document.getElementById('aspectSel').value;
 const mp=parseFloat(document.getElementById('mpSel').value);
 const gd=parseInt(document.getElementById('guideSel').value,10);
 const isDefault=ar===DEF_ASPECT&&Math.abs(mp-DEF_MP)<1e-9&&gd===EMBEDDED_GUIDE;
 let blob;
 if(isDefault){blob=new Blob([b64ToBytes(PACK_B64)],{type:'application/zip'});}
 else{
  const files=JSON.parse(new TextDecoder().decode(b64ToBytes(PACK_FILES_B64)));
  const r=resolutionFor(ar,mp);
  for(const k of ['pack.json','timeline.json']){
   const o=JSON.parse(files[k]);
   o.output.mode='fixed';o.output.width=r.width;o.output.height=r.height;
   o.output.aspectRatio=ar;o.output.megapixels=mp;o.output.multiple=32;
   // 段间引导帧数只改全局帧数档；段级 continuityFromPrev 布尔不动，
   // 因此只对「需要引导的段」生效（其余段仍 0 帧独立镜）。
   o.output.continuityOverlapFrames=gd;
   o.output.continuityEnabled=(o.output.continuityEnabled&&gd>0);
   files[k]=JSON.stringify(o,null,2)+'\n';
  }
  blob=makeZip(files);
 }
 const url=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=url;a.download='__TITLE__'+(isDefault?'':'_'+ar.split(' ')[0].replace(':','x')+'_'+mp+'MP'+'_引导'+gd+'帧')+'_导演包.mmxpack.zip';
 document.body.appendChild(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(url),2000);
};
'''


def esc(s):
    return html.escape(str(s), quote=True)


def publish_to_director(title, doc, assets, voices, stats):
    """把小能短剧看板同步挂载到小能导演台「故事看板」模块。

    导演台与技能各自独立运行：这里在看板构建时直接把 board.html 与一份结构化
    storyboard.json 写入共享目录（默认 ~/.xiaoneng-director/storyboards/<id>/，
    可用环境变量 XIAONENG_DIRECTOR_STORYBOARDS 覆盖），因此即使导演台没有打开，
    下次打开导演台也会在故事看板模块里看到这份看板。写失败不影响原有构建产物。
    """
    import datetime
    import re
    base = os.environ.get("XIAONENG_DIRECTOR_STORYBOARDS") or os.path.join(
        os.path.expanduser("~"), ".xiaoneng-director", "storyboards")
    slug = re.sub(r'[\\/:*?"<>|\s]+', "_", str(title or "storyboard")).strip("._") or "storyboard"
    target = os.path.join(base, slug)
    os.makedirs(target, exist_ok=True)
    meta_path = os.path.join(target, "storyboard.json")
    now = datetime.datetime.now().isoformat(timespec="seconds")
    created = now
    try:
        with io.open(meta_path, "r", encoding="utf-8") as fp:
            created = json.load(fp).get("createdAt") or now
    except Exception:
        pass
    meta = {
        "id": slug,
        "title": str(title or ""),
        "boardTitle": f"{title}短剧看板",
        "createdAt": created,
        "updatedAt": now,
        "sourceDir": ROOT,
        "boardFile": "board.html",
        "stats": stats,
        "assets": assets,
        "voices": voices,
    }
    with io.open(os.path.join(target, "board.html"), "w", encoding="utf-8") as fp:
        fp.write(doc)
    with io.open(meta_path, "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=2)
    return meta_path


def card(title, meta, prompt, idx):
    return f'''<div class="card">
<div class="card-h"><div><div class="ct">{esc(title)}</div><div class="cm">{esc(meta)}</div></div>
<button class="copy" data-i="{idx}">复制</button></div>
<pre>{esc(prompt)}</pre></div>'''


def pair_card(code, meta, en_prompt, en_idx, zh_prompt, zh_idx):
    """同一分段的英文投喂（左）与中文对照（右）并排卡片。

    左栏 .card.h3-en 是唯一可导出内容；右栏 .card.h3-zh 只作参考。
    两栏共用同一行 meta，保证段时长/段间引导解析一致。
    """
    return f'''<div class="h3-pair" data-shot="{esc(code)}">
 <div class="card h3-en"><div class="card-h"><div><div class="ct">{esc(code)} · 06 H3 英文投喂</div><div class="cm">{esc(meta)}</div></div>
 <button class="copy copy-en" data-i="{en_idx}">复制英文</button></div>
 <pre>{esc(en_prompt)}</pre></div>
 <div class="card h3-zh"><div class="card-h"><div><div class="ct">{esc(code)} · 05 H3 中文对照</div><div class="cm">{esc(meta)}</div></div>
 <button class="copy copy-zh" data-i="{zh_idx}">复制对照</button></div>
 <pre>{esc(zh_prompt)}</pre></div>
</div>'''


def build():
    prompts = []  # (标题, 元信息, 提示词)

    # 00 故事梗概（创作初衷锚点）
    sy = D.SYNOPSIS
    syn_html = [f'<h2>一句话梗概</h2><div class="row"><span>{esc(sy["logline"])}</span></div>',
                f'<h2>创作初衷</h2><div class="row"><span>{esc(sy["intent"])}</span></div>',
                f'<h2>主题</h2><div class="row"><span>{esc(sy["theme"])}</span></div>',
                '<h2>分集结构（全剧不得偏离）</h2>']
    for name, desc in sy['structure']:
        syn_html.append(f'<div class="row"><b>{esc(name)}</b><span>{esc(desc)}</span></div>')
    syn_html.append('<h2>人物弧光</h2>')
    for name, desc in sy['arcs']:
        syn_html.append(f'<div class="row"><b>{esc(name)}</b><span>{esc(desc)}</span></div>')
    syn_html += [f'<h2>开场钩子</h2><div class="row"><span>{esc(sy["hook"])}</span></div>',
                 f'<div class="row"><b>开场钩子模式</b><span>HOOK_MODE={esc(hook_mode())}（{esc(HOOK_LABEL[hook_mode()])}）；画外旁白为可选项，按剧本内容选择。</span></div>',
                 '<h2>改编铁律</h2>']
    for r in sy['redlines']:
        syn_html.append(f'<div class="row"><span>{esc(r)}</span></div>')
    slug = getattr(D, 'DIRECTOR_STYLE', None)
    if slug:
        syn_html.append(f'<h2>导演风格（{esc(slug)} · 名称不进正文）</h2>')
        syn_html.append('<div class="row"><b>注入方式</b><span>按镜型 action/emotion/dialogue/silent 分别注入匹配参数，非动作镜不写动作档参数。</span></div>')
        for k, v in (getattr(D, 'STYLE_OVERRIDE', None) or {}).items():
            syn_html.append(f'<div class="row"><b>{esc(k)}（通用）</b><span>{esc(v)}</span></div>')
        for typ, po in (getattr(D, 'STYLE_SHOT_PROFILES', None) or {}).items():
            if not any(shot_style_type(s) == typ for s in D.SHOTS):
                continue
            for k, v in po.items():
                syn_html.append(f'<div class="row"><b>{esc(typ)} / {esc(k)}</b><span>{esc(v)}</span></div>')
    synopsis_html = ''.join(syn_html)

    # 01 剧本（开场钩子独立成节：旁白 / 入戏 / 无钩子）
    hooks = hook_shots()
    sc = ([f'<h2>开场钩子（{"画外旁白" if hook_mode() == "narration" else "剧中人物/动作"}）</h2>']
          if hooks else [])
    for s in hooks:
        if s['speaker'] == 0:
            who, label = '画外旁白', '旁白'
        elif s['speaker']:
            who, label = D.ASSETS[s['speaker']]['name'], '台词'
        else:
            who, label = '动作', '动作'
        sc.append(f'<div class="row"><b>{esc(s["code"])}</b><span>{esc(s["frame"])}</span>'
                  f'<span class="line">{esc(who)} · {esc(label)}：{esc(s["line"] or s["action"])}</span></div>')
    for ep in D.EPISODE_TITLE:
        sc.append(f'<h2>第{ep}集 · {D.EPISODE_TITLE[ep]}</h2>')
        for s in [x for x in story_shots() if x['ep'] == ep]:
            if s['speaker'] == 0:
                who = '画外旁白'
            else:
                who = D.ASSETS[s['speaker']]['name'] if s['speaker'] else (D.BIRD_NAME if s['line'] else '')
            line = (f'<span class="line">{esc(who)}：{esc(s["line"])}</span>' if s['line']
                    else f'<span class="tag">{esc(s["tag"])}</span>')
            sc.append(f'<div class="row"><b>{esc(s["code"])}</b><span>{esc(s["action"])}</span>{line}</div>')
    script_html = ''.join(sc)

    # 02 分镜脚本表（与 02_分镜脚本.md 共用 storyboard_rows 单一真相源：段时长 / shot数 / 段内 shot）
    _rows = storyboard_rows()
    rows = []
    for r in _rows:
        _cells = '<br>'.join(f'<b>S{c["k"]}@{c["tc"]}</b> {esc(c["frame"])}｜{esc(c["line"])}'
                             for c in r['cells'])
        rows.append(f'<tr><td>{esc(r["code"])}</td><td>{r["ep"]}</td><td>{r["dur"]}s</td>'
                    f'<td>{r["n"]}</td><td>{esc(r["sc"])}</td><td>{esc(r["ch"])}</td>'
                    f'<td>{esc(r["pr"])}</td><td>{_cells}</td></tr>')
    board_html = ('<table><thead><tr><th>段号</th><th>集</th><th>段时长</th><th>shot数</th>'
                  '<th>场景</th><th>在场人物</th><th>道具</th><th>段内 shot（切点·画面·台词）</th>'
                  '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table>')
    # 多 shot 段明细（一条提示词 · 段内切镜），与 MD 同源
    _multi = [r for r in _rows if r['n'] > 1]
    if _multi:
        _blocks = []
        for r in _multi:
            _lines = []
            for c in r['cells']:
                _who = c['speaker'] if c['speaker'] is not None else '—'
                _lines.append(f'<div class="shot"><b>Shot {c["k"]}</b> ｜ 切点 {c["tc"]} ｜ '
                              f'时长 {c["dur"]}s ｜ 说话人 {esc(str(_who))}<br>'
                              f'<span>画面：{esc(c["frame_full"])}</span><br>'
                              f'<span>动作：{esc(c["action"])}</span><br>'
                              f'<span>台词：{esc(c["line"])}</span></div>')
            _blocks.append(f'<details><summary>{esc(r["code"])} · 第{r["ep"]}集 · {esc(r["sc"])} · '
                           f'{r["dur"]}s（{r["n"]} shot）</summary>{"".join(_lines)}</details>')
        board_html += ('<h2>多 shot 段明细（一条提示词 · 段内切镜）</h2>'
                       '<div class="note">一段一条 H3 提示词、段内多个 <code>[Shot k]</code>；'
                       '切点为段内累计秒数，<code>without a cut</code> 表示同一生成段内连续画面。</div>'
                       + ''.join(_blocks))
    # 逐镜导演阐述（自动推断）：镜头动机/动作接点/视线轴线/摄影/光影/表演三拍
    import film_direction as FD
    film_blocks = []
    for i, s in enumerate(D.SHOTS):
        d = FD.direction(s, i, D.SHOTS, D, shot_style_type(s))
        film_blocks.append(f'<details><summary>{esc(s["code"])} · 导演阐述（镜型 {esc(shot_style_type(s))}）</summary>'
                           f'<pre>{esc(FD.board_text(d))}</pre></details>')
    board_html += ('<h2>逐镜导演阐述（自动推断 · 一个人代替一个剧组）</h2>'
                   '<div class="note">镜头动机说明为何切这一镜，入画/出画说明动作接点，'
                   '视线与轴线保证同场不越轴，表演三拍把情绪拆成身体与呼吸的连续变化。</div>'
                   + ''.join(film_blocks))

    # 03 资产图提示词卡片：只保留 Qwen Image 2.1 一套（按资产号顺序）
    asset_cards = []
    # 小能导演台故事看板模块导出用：资产图提示词（按资产号顺序）
    director_assets = {'qwen': []}
    pmap = getattr(D, 'ASSET_PROMPT_QWEN', None) or D.ASSET_PROMPT
    for n, a in D.ASSETS.items():
        idx = len(prompts)
        t, m = f'图{n} · {a["name"]}', f'{a["type"]} · {a["code"]}'
        prompts.append((t, m, pmap[n]))
        asset_cards.append(card(t, m, pmap[n], idx))
        director_assets['qwen'].append({
            'no': n, 'name': t, 'assetName': a['name'],
            'type': a.get('type', ''), 'code': a.get('code', ''),
            'prompt': pmap[n],
        })

    # 04 音色参考提示词卡片（Qwen3-TTS VoiceDesign）
    voice_cards = []
    director_voices = []
    for n, v in voice_entries():
        idx = len(prompts)
        t, m = f'音频{n} · {D.VOICE_LABEL[n]}', f'{v["audio"]} · {v["node"]}'
        prompts.append((t, m, voice_prompt(n)))
        voice_cards.append(card(t, m, voice_prompt(n), idx))
        director_voices.append({
            'no': n, 'name': t, 'label': D.VOICE_LABEL[n], 'prompt': voice_prompt(n),
        })

    # 05 H3 左英右中并排对照：左栏英文为唯一投喂/导出内容，右栏中文仅作参考
    pair_cards, pack_shots = [], []
    for s in D.SHOTS:
        idx = len(prompts)
        dur = s.get('dur', D.DUR)
    # v1.6.58：H3 卡片头同步 6i 分段续写时间轴元信息（与中文对照 md 逐字一致）。
        _tl = segment_timeline(s)
        m = (f'{dur}s · {scene_of(s)}｜有效新增 {_tl["new_content_seconds"]:g}s'
             f'｜Guide 起点 {_tl["overlap_start"]:g}s'
             f'（{_tl["actual_overlap_frames"]}帧/{_tl["fps"]}fps）'
             f'｜段间引导{"开" if D.shot_guide(s) else "关"}')
        t = f'{s["code"]} · 05 H3 中文对照'
        hp = h3_prompt(s)
        prompts.append((t, m, hp))
        en_idx = len(prompts)
        en_t = f'{s["code"]} · 06 H3 英文投喂'
        en_p = h3_en_prompt(s)
        prompts.append((en_t, m, en_p))
        # 05 中文对照只作参考；导演包/视频生成一律投喂 06 英文版原文
        pack_shots.append({'code': s['code'], 'dur': dur, 'prompt': en_p, 'guide': D.shot_guide(s)})
        pair_cards.append(pair_card(s['code'], m, en_p, en_idx, hp, idx))

    payload = json.dumps([{'t': t, 'm': m, 'p': p} for t, m, p in prompts], ensure_ascii=False)
    total = sum(p['dur'] for p in pack_shots)
    # 导演包默认档位可由 data.py 覆盖；看板下拉导出时按选择重建 output 段
    pack_aspect = getattr(D, 'PACK_ASPECT', DEFAULT_ASPECT)
    pack_mp = float(getattr(D, 'PACK_MEGAPIXELS', DEFAULT_MP))
    if pack_aspect not in {a[0] for a in ASPECTS} or pack_mp not in MP_OPTIONS:
        raise ValueError(f'默认导演包档位非法：{pack_aspect} / {pack_mp}')
    # 段间引导帧数是看板交付档位（默认 39 帧），与 data.py 的创作期 GUIDE_FRAMES 解耦：
    # 内嵌包按默认档生成，下拉切档时浏览器端改写全局 continuityOverlapFrames。
    # 段级 continuityFromPrev 沿用 shot_guide（仅「需要引导的段」为 true），不随档位改。
    embedded_guide = DEFAULT_GUIDE
    pack_bytes, _timeline = build_pack(pack_shots, guide_frames=embedded_guide,
                                       aspect=pack_aspect, megapixels=pack_mp)
    pack_b64 = base64.b64encode(pack_bytes).decode('ascii')
    pack_files, _tl2, _res = build_pack_files(pack_shots, guide_frames=embedded_guide,
                                              aspect=pack_aspect, megapixels=pack_mp)
    # bytes（资产图）以 {__b64__: ...} 标记编码，浏览器端 makeZip 会还原成原始字节；
    # 这样切分辨率档位重建 zip 时，公共参数里挂好的资产图不会丢。
    _pack_json = {
        k: ({'__b64__': base64.b64encode(v).decode('ascii')} if isinstance(v, bytes) else v)
        for k, v in pack_files.items()
    }
    pack_files_b64 = base64.b64encode(json.dumps(_pack_json, ensure_ascii=False).encode('utf-8')).decode('ascii')
    aspect_opts = ''.join(f'<option value="{esc(a)}"{" selected" if a == pack_aspect else ""}>{esc(a)}</option>'
                          for a, _, _ in ASPECTS)
    mp_opts = ''.join(f'<option value="{m:g}"{" selected" if abs(m - pack_mp) < 1e-9 else ""}>{m:g} MP</option>'
                      for m in MP_OPTIONS)
    mp_label = '/'.join(f'{m:g}' for m in MP_OPTIONS)
    guide_opts = ''.join(f'<option value="{g}"{" selected" if g == DEFAULT_GUIDE else ""}>{g} 帧</option>'
                         for g in GUIDE_OPTIONS)
    pack_js = (PACK_JS.replace('__PACK_FILES_B64__', pack_files_b64)
                      .replace('__ASPECTS_JSON__', json.dumps({a: [w, h] for a, w, h in ASPECTS}, ensure_ascii=False))
                      .replace('__DEF_ASPECT__', json.dumps(pack_aspect, ensure_ascii=False))
                      .replace('__DEF_MP__', json.dumps(pack_mp))
                      .replace('__DEF_GUIDE__', json.dumps(DEFAULT_GUIDE))
                      .replace('__EMBEDDED_GUIDE__', json.dumps(embedded_guide))
                      .replace('__TITLE__', D.TITLE.replace("'", "\\'")))

    doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{D.TITLE}短剧看板</title>
<script>try{{document.documentElement.dataset.theme=localStorage.getItem('duanju-theme')||'light'}}catch(e){{document.documentElement.dataset.theme='light'}}</script>
<style>
:root{{--bg:#f5f6f8;--card:#fff;--ink:#1a1d21;--mut:#6b7280;--line:#e3e6ea;--accent:#2f6fdb;--ok:#1a8a5a;--pre:#fbfcfd;--note-bg:#fff8e6;--note-line:#f0d998;--note-ink:#6b5310;--on-ink:#fff}}
html[data-theme="dark"]{{--bg:#14171c;--card:#1e232b;--ink:#e8eaef;--mut:#9aa4b4;--line:#353d49;--accent:#77aaff;--ok:#5ad19a;--pre:#171b21;--note-bg:#2b2718;--note-line:#6c5a24;--note-ink:#e8d59a;--on-ink:#0d1117}}
html,body{{height:100%}}
*{{box-sizing:border-box}}body{{margin:0;display:flex;flex-direction:column;overflow:hidden;font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink)}}
header{{flex:0 0 auto;background:var(--card);border-bottom:1px solid var(--line);padding:18px 28px}}
h1{{margin:0;font-size:20px;font-weight:600}} .sub{{color:var(--mut);font-size:13px;margin-top:4px}}
.stats{{display:flex;gap:18px;margin-top:10px;flex-wrap:wrap}} .stat{{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:6px 12px;font-size:12px}}
.stat b{{color:var(--accent);font-size:15px}}
nav{{flex:0 0 auto;display:flex;gap:4px;padding:10px 28px;background:var(--card);border-bottom:1px solid var(--line);flex-wrap:wrap;z-index:8}}
nav button{{border:0;background:transparent;padding:8px 14px;border-radius:8px;cursor:pointer;color:var(--mut);font-size:13px}}
nav button.on{{background:var(--accent);color:var(--on-ink)}}
main{{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:22px 28px;width:100%;max-width:1400px;margin:0 auto}}
.tab{{display:none}} .tab.on{{display:block}}
h2{{font-size:16px;margin:22px 0 10px;padding-left:10px;border-left:3px solid var(--accent)}}
.row{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:6px 0;display:flex;gap:12px;flex-wrap:wrap;align-items:baseline}}
.row b{{color:var(--accent);font-size:12px;white-space:nowrap}} .row span{{flex:1;min-width:200px}} .line{{color:var(--ink)}} .tag{{color:var(--mut);font-style:italic}}
table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);font-size:12px}}
th,td{{border:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}} th{{background:var(--bg);position:sticky;top:0}}
details{{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:8px 14px}}
summary{{cursor:pointer;color:var(--accent);font-weight:600;font-size:13px}}
.shot{{border-left:2px solid var(--accent);padding:6px 10px;margin:8px 0;font-size:12px;line-height:1.7}}
.shot span{{color:var(--mut)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:12px 0;overflow:hidden}}
.card-h{{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line)}}
.ct{{font-weight:600}} .cm{{color:var(--mut);font-size:12px}}
.h3-pairs{{display:flex;flex-direction:column;gap:16px;margin-top:12px}}
.h3-pair{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:stretch}}
.h3-pair>.card{{margin:0;display:flex;flex-direction:column;min-width:0}}
.h3-pair>.card>pre{{flex:1 1 auto}}
.h3-pair>.h3-en{{border-left:3px solid var(--accent)}}
.h3-pair>.h3-zh{{border-left:3px solid var(--line)}}
.copy{{border:1px solid var(--accent);color:var(--accent);background:transparent;border-radius:6px;padding:5px 14px;cursor:pointer;font-size:12px}}
.copy:hover{{background:var(--accent);color:var(--on-ink)}} .copy.done{{border-color:var(--ok);color:var(--ok)}}
.copy-en{{border-color:var(--ok);color:var(--ok)}} .copy-en:hover{{background:var(--ok);border-color:var(--ok);color:var(--on-ink)}}
.copy-zh{{border-color:var(--line);color:var(--mut)}} .copy-zh:hover{{background:var(--bg);border-color:var(--accent);color:var(--accent)}}
.pkctl{{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--mut)}}
.pkctl select{{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:6px;padding:5px 8px;font-size:12px;cursor:pointer}}
.packbtn{{border:1px solid var(--accent);background:var(--accent);color:var(--on-ink);border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer}}
.packbtn:hover{{filter:brightness(1.08)}}
.theme{{margin-left:auto;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer}}
.theme:hover{{border-color:var(--accent);color:var(--accent)}}
pre{{margin:0;padding:14px 16px;white-space:pre-wrap;word-break:break-word;font:12.5px/1.7 "SFMono-Regular",Consolas,monospace;background:var(--pre);color:var(--ink)}}
.note{{background:var(--note-bg);border:1px solid var(--note-line);color:var(--note-ink);border-radius:8px;padding:12px 16px;margin:12px 0;font-size:13px}}
</style></head><body>
<header><h1>{D.TITLE}短剧看板</h1>
<div class="sub">{esc(D.SOURCE)}｜资产图直接参考生视频（V8 Ref2VA）｜00 梗概 → 01 剧本 → 02 分镜 → 03 资产图提示词 → 04 音色参考提示词 → 05 H3 中英对照（左英 · 右中）</div>
<div class="stats"><div class="stat">镜头 <b>{len(D.SHOTS)}</b></div><div class="stat">总时长 <b>{total:.0f}s</b></div>
<div class="stat">资产 <b>{len(D.ASSETS)}</b></div><div class="stat">音色 <b>{len(voice_entries())}</b></div><div class="stat">H3 提示词 <b>{len(D.SHOTS)}</b></div>{f'<div class="stat">导演风格 <b>{esc(slug)}</b></div>' if slug else ''}<label class="pkctl">画面比例 <select id="aspectSel" aria-label="导演包画面比例">{aspect_opts}</select></label><label class="pkctl">分辨率 <select id="mpSel" aria-label="导演包分辨率">{mp_opts}</select></label><label class="pkctl">段间引导 <select id="guideSel" aria-label="导演包段间引导帧数">{guide_opts}</select></label><button id="packBtn" class="packbtn" type="button">导出导演包</button><button id="themeBtn" class="theme" type="button">深色模式</button></div></header>
<nav>
<button class="on" data-t="t0">00 故事梗概</button><button data-t="t1">01 剧本</button><button data-t="t2">02 分镜脚本</button>
<button data-t="t3">03 资产图提示词</button><button data-t="t4">04 音色参考提示词</button>
<button data-t="t5">05 H3 中英对照（左英 · 右中）</button>
</nav>
<main>
<div id="t0" class="tab on"><div class="note">本页是全剧创作初衷锚点：分集结构、人物弧光、改编铁律与导演风格均已锁定，后续产物不得偏离。</div>{synopsis_html}</div>
<div id="t1" class="tab">{script_html}</div>
<div id="t2" class="tab"><div class="note">V8 写法：<b>段（生成单元，4–{getattr(D, 'MAX_SEG_DUR', 14)}s，分辨率 {getattr(D, 'RESOLUTION_MP', 0.5)}MP 档上限）→ 段内多个 shot（切镜）</b>。每段一条 H3 提示词，段内 shot 按剧情切分、各自有画面/动作/台词，切点由累计秒数推导。先镜头后分镜：一个场景/剧情单元落一段、换场景或换人物（硬切）才分段，时长服从内容不预先固定。同场景连续镜按「能并则并（≤{getattr(D, 'MAX_SEG_DUR', 14)}s/≤60字）→ 穿插换人 → 逻辑强绑定登记豁免」处置，避免硬切。资产图直接作为参考图生成视频，不再经分镜图环节。</div>{board_html}</div>
<div id="t3" class="tab"><div class="note">资产图提示词（Qwen Image 2.1 规范）：画种定调句 + 主体细节 + 环境 + 光线镜头 + 末尾一行描述性风格标签；比例不写正文、禁评分型标签。角色=16:9 横屏 5 View 左中右分区（2头面特写+2无头站姿+1全身背面）；场景=镜头视角无人空镜；道具=单张白底写实照。对应看板导出按钮「导出资产图提示词到图像生成」。</div>{''.join(asset_cards)}</div>
<div id="t4" class="tab"><div class="note">Qwen3-TTS VoiceDesign 音色描述：基础音色, 音色质感, 情感状态, 风格场景, 自定义描述.。生成的 wav 作 H3 参考音频，仅取声音、不驱动台词与口型。</div>{''.join(voice_cards)}</div>
<div id="t5" class="tab"><div class="note"><b>H3 提示词 · 左英右中并排对照</b>：左侧「06 H3 英文投喂」是<b>唯一导出投喂版</b>（由 xiaoneng-duanju skill 直接生成英文原文，&lt;d&gt; 内对白逐字保留中文，&lt;d&gt; 外全英文；点「导出 H3 英文投喂到视频生成」或「导出导演包」只导出左栏英文）；右侧「05 H3 中文对照」<b>仅供阅读参考</b>，不参与导出。两栏按分段一一对应（E1-S01 …），占位符用<b>全片一致的资产图全局号</b>（&lt;Subject 11&gt;/&lt;Picture 11&gt; 即图11，跨镜不重排；单镜 ≤9 张），参考音频 &lt;audio N&gt; 的 N=音色资产号+1（旁白=1、角色1=2…，跨镜一致；单镜≤3）。头部选「画面比例 / 分辨率 / 段间引导」后点「导出导演包」下载 .mmxpack.zip（比例 {len(ASPECTS)} 档、分辨率 {len(MP_OPTIONS)} 档 {mp_label} MP，按 H3 官方分辨率表 / 导演台 ResolutionSelector 自动算宽高，默认 16:9 / 0.5MP = 960×544；段间引导 {len(GUIDE_OPTIONS)} 档 {'/'.join(str(g)+'帧' for g in GUIDE_OPTIONS)}，默认 {DEFAULT_GUIDE} 帧，<b>仅作用于需要引导的段</b>（段级 continuityFromPrev=true，换人/换场/首镜为 0 帧独立镜），不改动哪些段需要引导）；公共参数启用、资产图随包挂载，导入导演台后各镜提示词/时长/全局素材槽一次成形，无需逐镜上传资产图。<br><b>分段续写时间轴（v1.6.58）</b>：每段卡片头列出「有效新增 / Guide 起点（帧数/fps）」；非末段末尾留可稳定延续的 Guide 尾镜，下段 [Shot 1] 逐项复现上段身份/站位/姿势/表情/视线/动作相位/道具/机位/灯光颜色/声音相位后再展开新剧情，首帧之后才进新内容。</div><div class="h3-pairs">{''.join(pair_cards)}</div></div>
</main>
<script>
const P={payload};
const PACK_B64='{pack_b64}';
function b64ToBytes(s){{const bin=atob(s);const a=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)a[i]=bin.charCodeAt(i);return a;}}
{pack_js}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{{
 document.querySelectorAll('nav button').forEach(x=>x.classList.remove('on'));
 document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));
 b.classList.add('on'); document.getElementById(b.dataset.t).classList.add('on');
 document.querySelector('main').scrollTop=0;
}});
document.querySelectorAll('.copy').forEach(b=>b.onclick=async()=>{{
 const d=P[+b.dataset.i]; const txt=d.p;
 try{{await navigator.clipboard.writeText(txt)}}catch(e){{
  const ta=document.createElement('textarea');ta.value=txt;document.body.appendChild(ta);ta.select();document.execCommand('copy');ta.remove();
 }}
 b.textContent='已复制';b.classList.add('done');setTimeout(()=>{{b.textContent='复制';b.classList.remove('done')}},1500);
}});
const tb=document.getElementById('themeBtn');
function paintTheme(t){{
 document.documentElement.dataset.theme=t;
 tb.textContent=t==='dark'?'浅色模式':'深色模式';
 tb.setAttribute('aria-label',t==='dark'?'切换到浅色模式':'切换到深色模式');
}}
paintTheme(document.documentElement.dataset.theme||'light');
tb.onclick=()=>{{
 const t=document.documentElement.dataset.theme==='dark'?'light':'dark';
 paintTheme(t);
 try{{localStorage.setItem('duanju-theme',t)}}catch(e){{}}
}};
</script></body></html>'''
    p = os.path.join(ROOT, "00_新管线工作台.html")
    io.open(p, 'w', encoding='utf-8').write(doc)
    # 同步挂载到小能导演台「故事看板」模块（失败只提示，不影响看板产物）
    try:
        publish_to_director(
            D.TITLE, doc,
            {'qwen': director_assets['qwen']},
            director_voices,
            {'shots': len(D.SHOTS), 'total': round(total), 'assets': len(D.ASSETS),
             'voices': len(director_voices), 'h3Prompts': len(D.SHOTS)},
        )
    except Exception as exc:  # pragma: no cover - 导演台挂载失败不应阻断构建
        print("警告：写入小能导演台故事看板失败：", exc)
    return p


if __name__ == "__main__":
    print("生成", build())
