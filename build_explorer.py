"""
台大雙轉輔路徑圖：只需要 ntu_transfer_double_minor.csv 就能產生互動網頁。

Repo：https://github.com/LaipoHsun/Directed-Network-Graph-Double-Majors-Minors-and-Transfers-at-NTU
網頁：https://laipohsun.github.io/Directed-Network-Graph-Double-Majors-Minors-and-Transfers-at-NTU/

用法：
    python build_explorer.py                              # 自動找 CSV，輸出 output/ntu_flow_explorer.html
    python build_explorer.py --csv 路徑/ntu_transfer_double_minor.csv --out 路徑/xxx.html

每筆紀錄只輸出：類型、原系、目標系、是否錄取、學年、GPA、相關課程、心得。
不含 person_id、排名、來源連結。
"""
import argparse
import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
CSV_NAME = "ntu_transfer_double_minor.csv"
TYPE_KEY = {"轉系": "transfer", "雙主修": "double", "輔系": "minor"}

# ---- 系所 -> 學院（顏色與排序）----
COLLEGE_OF = {
    "文學院": ["中文系", "外文系", "歷史系", "哲學系", "人類系", "圖資系", "日文系", "戲劇系"],
    "理學院": ["數學系", "物理系", "化學系", "地質系", "地理系", "大氣系", "心理系"],
    "社科院": ["政治系", "經濟系", "社會系", "社工系", "社科院學士學位學程"],
    "醫學院/公衛": ["醫學系", "牙醫系", "藥學系", "醫技系", "護理系", "物治系", "職治系", "公衛系"],
    "工學院": ["土木系", "機械系", "化工系", "工海系", "材料系", "醫工系"],
    "生農學院": ["農藝系", "生工系", "農化系", "森林環資系", "動科系", "畜產系", "農經系", "園藝系",
              "獸醫系", "生傳系", "生機系", "昆蟲系", "植微系", "農推系", "生農學院學士學位學程"],
    "管理學院": ["工管系", "會計系", "財金系", "國企系", "資管系"],
    "電資學院": ["電機系", "資工系"],
    "法律學院": ["法律系"],
    "生科院": ["生科系", "生技系", "生化系"],
    "其他學程": ["創新領域學士學位學程", "校學士學位學程"],
}
DEPT2COLLEGE = {d: c for c, ds in COLLEGE_OF.items() for d in ds}
COLLEGE_ORDER = list(COLLEGE_OF)


def base_dept(name):
    """外文系文學組 -> 外文系；工管系企管組 -> 工管系"""
    return re.sub(r"系.+組$", "系", name)


def college(dept):
    return DEPT2COLLEGE.get(base_dept(dept), "其他學程")


def find_csv(arg):
    if arg:
        return Path(arg)
    for p in [HERE / CSV_NAME, HERE / "data" / CSV_NAME, Path.cwd() / CSV_NAME, Path.cwd() / "data" / CSV_NAME]:
        if p.exists():
            return p
    raise FileNotFoundError(f"找不到 {CSV_NAME}，請放在程式旁邊或 data/ 底下，或用 --csv 指定")


def clean(x):
    return "" if pd.isna(x) else str(x).strip()


def gpa_text(r):
    # 優先學年 GPA，否則上下學期平均；數值與宣稱制度不符時退回原文
    g = r.gpa_year if pd.notna(r.gpa_year) else pd.Series([r.gpa_fall, r.gpa_spring]).mean()
    scale = r.gpa_scale
    ok = pd.notna(g) and ((scale == 4.3 and g <= 4.3) or (scale == 100 and g > 4.3))
    suffix = " / 4.3" if scale == 4.3 else (" / 100" if scale == 100 else "")
    if ok:
        return f"{g:.2f}{suffix}"
    raw = clean(r.gpa_raw)
    return raw + suffix if raw else ""


def build_data(df):
    df = df.dropna(subset=["origin_dept", "target_dept"]).copy()
    df["o"] = df["origin_dept"].map(base_dept)
    df["t"] = df["target_dept"].map(base_dept)
    df = df[df["o"] != df["t"]].sort_values(["academic_year", "record_id"], ascending=[False, True])

    depts = sorted(set(df.o) | set(df.t), key=lambda d: (COLLEGE_ORDER.index(college(d)), d))
    idx = {d: i for i, d in enumerate(depts)}
    records = [[
        TYPE_KEY[r.type], idx[r.o], idx[r.t], int(r.admitted == "是"),
        int(r.academic_year) if pd.notna(r.academic_year) else None,
        gpa_text(r), clean(r.related_courses), clean(r.comment),
        r.origin_dept if r.origin_dept != r.o else "", r.target_dept if r.target_dept != r.t else "",
    ] for r in df.itertuples()]
    return {
        "years": [int(df.academic_year.min()), int(df.academic_year.max())],
        "colleges": [c for c in COLLEGE_ORDER if any(college(d) == c for d in depts)],
        "nodes": [{"name": d, "college": college(d)} for d in depts],
        # [type, src, tgt, admitted, year, gpa, courses, comment, src_sub, tgt_sub]
        "records": records,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help=f"{CSV_NAME} 的路徑（預設自動尋找）")
    ap.add_argument("--out", default=str(HERE / "output" / "ntu_flow_explorer.html"))
    args = ap.parse_args()

    csv = find_csv(args.csv)
    data = build_data(pd.read_csv(csv, encoding="utf-8-sig"))
    html = TEMPLATE.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"讀取 {csv}\n{len(data['nodes'])} 系, {len(data['records'])} 筆紀錄 -> {out}")


# =========================================================================
# 網頁模板（資料會取代 /*__DATA__*/null）
# =========================================================================
TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>台大雙轉輔路徑圖</title>
<meta name="description" content="台大轉系、雙主修、輔系的科系流向，可逐筆查看學年、GPA、修課與心得。">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* Hallmark · Cobalt — 冷調近白紙面、髮絲分隔線、單一鈷藍訊號色 */
:root{
  color-scheme: light dark;

  /* 紙面與墨色 */
  --paper:oklch(98.6% 0.005 250);
  --paper-2:oklch(96.2% 0.008 252);
  --paper-3:oklch(93% 0.011 252);
  --ink:oklch(21% 0.028 262);
  --ink-2:oklch(36% 0.022 260);
  --muted:oklch(50% 0.018 258);
  --faint:oklch(62% 0.015 256);
  --rule:oklch(90% 0.009 252);
  --rule-2:oklch(83% 0.012 252);

  /* 訊號色：整頁唯一的強調色，面積低於 5% */
  --accent:oklch(52% 0.19 258);
  --accent-wash:oklch(95% 0.028 256);
  --accent-ink:oklch(98.6% 0.005 250);
  --focus:oklch(52% 0.19 258);

  /* 路徑狀態（語意色，與訊號色分開） */
  --yes:oklch(52% 0.125 155);
  --mixed:oklch(60% 0.135 72);
  --no:oklch(54% 0.17 28);
  --none:oklch(85% 0.011 252);

  /* 學院分類色：等明度、等彩度，只有色相不同 */
  --c0:oklch(56% 0.125 255);
  --c1:oklch(63% 0.135 62);
  --c2:oklch(56% 0.115 152);
  --c3:oklch(56% 0.145 25);
  --c4:oklch(55% 0.130 305);
  --c5:oklch(50% 0.070 60);
  --c6:oklch(62% 0.140 350);
  --c7:oklch(55% 0.025 250);
  --c8:oklch(58% 0.100 115);
  --c9:oklch(60% 0.095 205);
  --c10:oklch(66% 0.015 250);

  /* 相容別名 */
  --bg:var(--paper-2);
  --panel:var(--paper);
  --line:var(--rule);
  --accent-soft:var(--accent-wash);
  --edge:var(--ink-2);

  /* 字體：一個內文家族加一個數字家族 */
  --sans:"Noto Sans TC","PingFang TC","Heiti TC","Microsoft JhengHei",system-ui,sans-serif;
  --display:var(--sans);
  --mono:"JetBrains Mono",ui-monospace,Menlo,monospace;

  /* 字級 */
  --text-display:40px;
  --text-section:24px;
  --text-title:17px;
  --text-md:16px;
  --text-sm:14px;
  --text-xs:13px;

  /* 間距：2 4 8 12 16 24 40 64 */
  --s2:2px; --s4:4px; --s8:8px; --s12:12px; --s16:16px; --s24:24px; --s40:40px; --s64:64px;

  /* 圓角與切角 */
  --r-card:8px;
  --r-input:6px;
  --r-pill:999px;
  --cut:16px;

  /* 動態 */
  --dur-micro:120ms;
  --dur-short:220ms;
  --ease:cubic-bezier(.2,.6,.3,1);

  --shadow-card:0 1px 2px oklch(21% 0.028 262 / .06);
}
[data-mode="dark"]{
  --paper:oklch(15% 0.012 262);
  --paper-2:oklch(18% 0.014 262);
  --paper-3:oklch(21% 0.016 262);
  --ink:oklch(94% 0.010 250);
  --ink-2:oklch(80% 0.014 254);
  --muted:oklch(68% 0.016 256);
  --faint:oklch(58% 0.016 256);
  --rule:oklch(30% 0.014 260);
  --rule-2:oklch(38% 0.016 260);

  --accent:oklch(70% 0.155 256);
  --accent-wash:oklch(28% 0.055 258);
  --accent-ink:oklch(15% 0.012 262);
  --focus:oklch(72% 0.150 256);

  --yes:oklch(72% 0.125 155);
  --mixed:oklch(78% 0.125 75);
  --no:oklch(68% 0.150 28);
  --none:oklch(38% 0.014 258);

  --c0:oklch(70% 0.110 255);
  --c1:oklch(76% 0.120 62);
  --c2:oklch(70% 0.100 152);
  --c3:oklch(70% 0.125 25);
  --c4:oklch(70% 0.115 305);
  --c5:oklch(66% 0.065 60);
  --c6:oklch(74% 0.120 350);
  --c7:oklch(70% 0.022 250);
  --c8:oklch(72% 0.090 115);
  --c9:oklch(74% 0.082 205);
  --c10:oklch(72% 0.014 250);

  --shadow-card:none;
}
@media (prefers-color-scheme:dark){
  :root:not([data-mode]){
    --paper:oklch(15% 0.012 262);
    --paper-2:oklch(18% 0.014 262);
    --paper-3:oklch(21% 0.016 262);
    --ink:oklch(94% 0.010 250);
    --ink-2:oklch(80% 0.014 254);
    --muted:oklch(68% 0.016 256);
    --faint:oklch(58% 0.016 256);
    --rule:oklch(30% 0.014 260);
    --rule-2:oklch(38% 0.016 260);

    --accent:oklch(70% 0.155 256);
    --accent-wash:oklch(28% 0.055 258);
    --accent-ink:oklch(15% 0.012 262);
    --focus:oklch(72% 0.150 256);

    --yes:oklch(72% 0.125 155);
    --mixed:oklch(78% 0.125 75);
    --no:oklch(68% 0.150 28);
    --none:oklch(38% 0.014 258);

    --c0:oklch(70% 0.110 255);
    --c1:oklch(76% 0.120 62);
    --c2:oklch(70% 0.100 152);
    --c3:oklch(70% 0.125 25);
    --c4:oklch(70% 0.115 305);
    --c5:oklch(66% 0.065 60);
    --c6:oklch(74% 0.120 350);
    --c7:oklch(70% 0.022 250);
    --c8:oklch(72% 0.090 115);
    --c9:oklch(74% 0.082 205);
    --c10:oklch(72% 0.014 250);

    --shadow-card:none;
  }
}

*{box-sizing:border-box}
html,body{overflow-x:clip}
html,body{margin:0}
body{
  background:var(--paper);
  color:var(--ink);
  font-family:var(--sans);
  font-size:var(--text-md);
  font-weight:400;
  line-height:1.6;
  -webkit-font-smoothing:antialiased;
}
[data-mode="dark"] body{font-weight:350}
img{max-width:100%}
[hidden]{display:none!important}
::selection{background:var(--accent-wash)}

.wrap{
  max-width:1560px;
  margin:0 auto;
  padding-inline:var(--s24);
  padding-block:var(--s40) var(--s64);
}

/* ---------- 報頭 ---------- */
.masthead{
  display:flex;
  flex-wrap:wrap;
  align-items:flex-end;
  justify-content:space-between;
  gap:var(--s16) var(--s40);
  padding-bottom:var(--s24);
  border-bottom:1px solid var(--rule-2);
}
h1{
  font-family:var(--display);
  font-weight:700;
  font-size:clamp(28px, 4vw, var(--text-display));
  letter-spacing:-0.028em;
  line-height:1.08;
  margin:0;
  text-wrap:balance;
  font-variant-numeric:tabular-nums;
}
.lead{
  margin:var(--s12) 0 0;
  max-width:62ch;
  color:var(--ink-2);
  font-size:var(--text-title);
  line-height:1.55;
}
.mast-side{
  display:flex;
  align-items:flex-end;
  gap:var(--s16);
  margin-left:auto;
}
.note{
  margin:0;
  max-width:46ch;
  color:var(--muted);
  font-size:var(--text-sm);
  line-height:1.5;
}

/* ---------- 版面 ---------- */
.grid{
  display:grid;
  grid-template-columns:232px minmax(0,1fr) 384px;
  gap:0;
  align-items:start;
  margin-top:var(--s24);
}
.controls{
  position:sticky;
  top:var(--s16);
  display:flex;
  flex-direction:column;
  gap:var(--s24);
  padding-right:var(--s24);
  border-right:1px solid var(--rule);
}
.stage{
  padding-inline:var(--s24);
  min-width:0;
}
.detail{
  position:sticky;
  top:var(--s16);
  display:flex;
  flex-direction:column;
  gap:var(--s16);
  padding-left:var(--s24);
  border-left:1px solid var(--rule);
  max-height:calc(100vh - var(--s40));
  overflow:auto;
  scrollbar-width:thin;
}

/* ---------- 控制項 ---------- */
.field{display:flex;flex-direction:column;gap:var(--s8)}
.label{
  font-size:var(--text-sm);
  font-weight:500;
  color:var(--muted);
  letter-spacing:0;
}
.seg{
  display:grid;
  grid-auto-flow:column;
  grid-auto-columns:minmax(0,1fr);
  gap:var(--s2);
  padding:var(--s2);
  background:var(--paper-2);
  border:1px solid var(--rule);
  border-radius:var(--r-input);
}
.seg button{
  font:inherit;
  font-size:var(--text-sm);
  color:var(--muted);
  background:transparent;
  border:0;
  border-radius:4px;
  padding:var(--s8) var(--s4);
  cursor:pointer;
  white-space:nowrap;
  transition:color var(--dur-micro) var(--ease), background-color var(--dur-micro) var(--ease);
}
.seg button:hover{color:var(--ink)}
.seg button[aria-pressed="true"]{
  background:var(--paper);
  color:var(--ink);
  font-weight:500;
  box-shadow:var(--shadow-card);
}
[data-mode="dark"] .seg button[aria-pressed="true"]{background:var(--paper-3)}

.pick{display:flex;gap:var(--s8)}
select{
  flex:1;
  min-width:0;
  font:inherit;
  font-size:var(--text-sm);
  color:var(--ink);
  background:var(--paper);
  border:1px solid var(--rule-2);
  border-radius:var(--r-input);
  padding:var(--s8) var(--s12);
}
button.ghost,button.mode{
  font:inherit;
  font-size:var(--text-sm);
  color:var(--ink-2);
  background:var(--paper);
  border:1px solid var(--rule-2);
  border-radius:var(--r-input);
  padding:var(--s8) var(--s12);
  cursor:pointer;
  white-space:nowrap;
  transition:color var(--dur-micro) var(--ease), border-color var(--dur-micro) var(--ease), background-color var(--dur-micro) var(--ease);
}
button.ghost:hover,button.mode:hover{color:var(--ink);border-color:var(--ink-2)}
:where(a,button,select,input,[tabindex]):focus-visible{
  outline:2px solid var(--focus);
  outline-offset:2px;
}
.node:focus-visible,.hitline:focus-visible{outline:2px solid var(--focus);outline-offset:2px}

.legend{display:flex;flex-direction:column;gap:var(--s8)}
.chk{
  display:flex;
  align-items:center;
  gap:var(--s8);
  font-size:var(--text-sm);
  color:var(--ink-2);
  cursor:pointer;
  user-select:none;
}
.chk input{accent-color:var(--accent);margin:0}
.sw{width:20px;height:3px;border-radius:2px;flex:none}
.sw.dash{background:repeating-linear-gradient(90deg,var(--no) 0 5px,transparent 5px 8px)!important}
.hint{
  margin:0;
  font-size:var(--text-xs);
  line-height:1.55;
  color:var(--muted);
}

/* ---------- 圖面 ---------- */
.stage-top{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:var(--s12);
  flex-wrap:wrap;
  min-height:34px;
  margin-bottom:var(--s12);
}
.crumb{
  display:flex;
  align-items:baseline;
  flex-wrap:wrap;
  gap:var(--s8) var(--s12);
  font-size:var(--text-sm);
  color:var(--muted);
}
.crumb b{color:var(--ink);font-weight:500;font-size:var(--text-md)}
.crumb .chip{
  color:var(--ink-2);
  background:var(--paper-3);
  border-radius:var(--r-pill);
  padding:var(--s2) var(--s8);
  font-size:var(--text-xs);
}
.canvas{
  background:var(--paper-2);
  border:1px solid var(--rule);
  border-radius:var(--cut) var(--r-card);
  padding:var(--s16);
}
@supports (corner-shape: bevel){
  .canvas{corner-shape:bevel round bevel round;border-radius:var(--cut) var(--r-card)}
}
svg{
  display:block;
  width:100%;
  height:auto;
  max-height:calc(100vh - 150px);
  margin:0 auto;
}
.colleges{
  display:flex;
  flex-wrap:wrap;
  gap:var(--s4) var(--s16);
  margin-top:var(--s12);
  font-size:var(--text-xs);
  color:var(--muted);
}
.colleges span{display:inline-flex;align-items:center;gap:var(--s4)}
.colleges i{width:8px;height:8px;border-radius:50%;display:inline-block}

.edge{fill:none;stroke-linecap:round;pointer-events:none;transition:opacity var(--dur-short) var(--ease)}
.hitline{fill:none;stroke:transparent;stroke-width:14;cursor:pointer;pointer-events:stroke}
.hitline:hover + .edge{opacity:1}
.node circle{stroke:var(--paper-2);stroke-width:1.5;cursor:pointer;transition:opacity var(--dur-short) var(--ease)}
.node text{
  font-size:16.5px;
  fill:var(--ink);
  cursor:pointer;
  transition:opacity var(--dur-short) var(--ease);
}
.node:hover text{fill:var(--accent);font-weight:500}
.node.dim circle,.node.dim text{opacity:.2}
.node.hit text{font-weight:500}
.node.sel text{font-weight:700;fill:var(--accent)}
.node.sel circle{stroke:var(--accent);stroke-width:3}
.center-label{
  font-family:var(--display);
  font-weight:700;
  font-size:36px;
  letter-spacing:-0.028em;
  fill:var(--ink);
}
.side-title{font-size:17px;fill:var(--muted)}
.empty-side{font-size:17px;fill:var(--faint)}
#ego{animation:fade var(--dur-short) var(--ease)}
g[hidden]{display:none}
@keyframes fade{from{opacity:0}to{opacity:1}}

/* ---------- 右欄 ---------- */
.dh{display:flex;flex-direction:column;gap:var(--s4)}
.dh h2{
  font-family:var(--display);
  font-weight:700;
  font-size:var(--text-section);
  letter-spacing:-0.024em;
  line-height:1.2;
  margin:0;
  text-wrap:balance;
}
.dh .meta{
  display:flex;
  flex-wrap:wrap;
  gap:var(--s4) var(--s12);
  color:var(--muted);
  font-size:var(--text-sm);
}
.back{align-self:flex-start}

.stats{
  display:grid;
  grid-template-columns:repeat(3,minmax(0,1fr));
  gap:var(--s12);
}
.stat{border-top:1px solid var(--rule-2);padding-top:var(--s8)}
.stat b{
  display:block;
  font-family:var(--mono);
  font-weight:500;
  font-size:22px;
  letter-spacing:-0.02em;
  font-variant-numeric:tabular-nums;
}
.stat span{font-size:var(--text-xs);color:var(--muted)}

.group h3{
  display:flex;
  align-items:center;
  gap:var(--s8);
  margin:0 0 var(--s4);
  font-size:var(--text-sm);
  font-weight:500;
  color:var(--ink-2);
}
.group h3 .count{
  font-family:var(--mono);
  font-weight:400;
  color:var(--muted);
  font-size:var(--text-xs);
}
.side-h{
  margin:var(--s8) 0 calc(var(--s4) * -1);
  font-size:var(--text-sm);
  font-weight:500;
  color:var(--muted);
}
.dot{width:8px;height:8px;border-radius:50%;flex:none}
.rows{display:flex;flex-direction:column}
.row{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:var(--s8);
  padding:var(--s8);
  border-radius:var(--r-input);
  border-bottom:1px solid var(--rule);
  cursor:pointer;
  transition:background-color var(--dur-micro) var(--ease), color var(--dur-micro) var(--ease);
}
.row:last-child{border-bottom:0}
.row:hover{background:var(--accent-wash)}
.row .nm{display:flex;align-items:center;gap:var(--s8);min-width:0;font-size:var(--text-sm)}
.row .nm i{width:7px;height:7px;border-radius:50%;flex:none}
.row .num{
  font-family:var(--mono);
  font-size:var(--text-xs);
  color:var(--muted);
  white-space:nowrap;
  font-variant-numeric:tabular-nums;
}
.row .right{display:flex;align-items:center;gap:var(--s8);flex:none}
.pills{display:flex;gap:var(--s2);flex:none}
.pill{
  font-size:var(--text-xs);
  line-height:1;
  padding:var(--s4) var(--s4);
  border-radius:4px;
  border:1px solid var(--none);
  color:var(--faint);
}
.pill.yes{background:var(--yes);border-color:var(--yes);color:var(--paper)}
.pill.mixed{background:var(--mixed);border-color:var(--mixed);color:var(--paper)}
.pill.no{background:transparent;border-color:var(--no);color:var(--no)}
.empty{margin:0;font-size:var(--text-sm);color:var(--faint)}
.caveat{
  margin:0;
  padding-top:var(--s12);
  border-top:1px solid var(--rule);
  font-size:var(--text-xs);
  line-height:1.55;
  color:var(--muted);
}
.links{display:flex;flex-wrap:wrap;gap:var(--s8)}

.rec-bar{
  display:flex;
  flex-wrap:wrap;
  gap:var(--s8);
  position:sticky;
  top:0;
  z-index:1;
  background:var(--paper);
  padding-block:var(--s8);
}
.rec-bar .seg{grid-auto-columns:auto}
.rec-bar .seg button span{
  font-family:var(--mono);
  font-size:var(--text-xs);
  color:var(--faint);
  margin-left:var(--s4);
}
.recs{display:flex;flex-direction:column;gap:var(--s12)}
.rec{
  display:flex;
  flex-direction:column;
  gap:var(--s8);
  padding:var(--s12) var(--s16);
  background:var(--paper);
  border:1px solid var(--rule);
  border-left:2px solid var(--yes);
  border-radius:var(--r-card);
  box-shadow:var(--shadow-card);
}
[data-mode="dark"] .rec{background:var(--paper-2)}
.rec.rej{border-left-color:var(--no)}
.rec-top{display:flex;align-items:center;gap:var(--s8);flex-wrap:wrap}
.tag{
  font-size:var(--text-xs);
  padding:var(--s2) var(--s8);
  border-radius:var(--r-pill);
  background:var(--paper-3);
  color:var(--ink-2);
  white-space:nowrap;
}
.tag.ok{background:var(--yes);color:var(--paper)}
.tag.bad{background:transparent;color:var(--no);box-shadow:inset 0 0 0 1px var(--no)}
.yr{
  font-family:var(--mono);
  font-size:var(--text-sm);
  font-variant-numeric:tabular-nums;
  color:var(--ink);
}
.gpa{
  margin-left:auto;
  font-family:var(--mono);
  font-size:var(--text-md);
  font-variant-numeric:tabular-nums;
}
.gpa small{
  font-family:var(--sans);
  font-size:var(--text-xs);
  color:var(--muted);
  margin-right:var(--s4);
}
.sub-dept{font-size:var(--text-xs);color:var(--muted)}
.fld{
  margin:0;
  font-size:var(--text-sm);
  line-height:1.6;
  max-width:68ch;
  white-space:pre-wrap;
  overflow-wrap:anywhere;
}
.fld b{
  display:block;
  font-size:var(--text-xs);
  font-weight:500;
  color:var(--muted);
}

/* ---------- 窄螢幕 ---------- */
@media (max-width:1200px){
  .grid{grid-template-columns:minmax(0,1fr) 352px}
  .controls{
    grid-column:1 / -1;
    position:static;
    flex-direction:row;
    flex-wrap:wrap;
    gap:var(--s16) var(--s24);
    padding:0 0 var(--s16);
    border-right:0;
    border-bottom:1px solid var(--rule);
    margin-bottom:var(--s16);
  }
  .controls > .field{flex:1 1 200px}
  .controls > .hint{flex:1 1 100%}
  .stage{padding-left:0}
}
@media (max-width:860px){
  .grid{grid-template-columns:minmax(0,1fr)}
  .stage{padding-inline:0}
  .detail{
    position:static;
    max-height:none;
    padding-left:0;
    padding-top:var(--s24);
    border-left:0;
    border-top:1px solid var(--rule);
    margin-top:var(--s24);
  }
  svg{max-height:none}
}
@media (prefers-reduced-motion:reduce){
  *{transition-duration:1ms!important;animation-duration:1ms!important}
}
</style>
</head>
<body>
<script>try{var m=localStorage.getItem("ntu-mode");if(m)document.documentElement.dataset.mode=m;}catch(e){}</script>

<div class="wrap">
  <header class="masthead">
    <div>
      <h1>台大雙轉輔路徑圖</h1>
      <p class="lead">每條線是一次申請，從原系指向目標系。選一個科系，看誰曾經進得來、又能去哪；點一條線，讀每一筆回報。</p>
    </div>
    <div class="mast-side">
      <p class="note" id="srcnote"></p>
      <button class="mode" id="modeBtn" type="button">深色</button>
    </div>
  </header>

  <div class="grid">
    <aside class="controls" aria-label="篩選">
      <div class="field">
        <div class="label">申請類型</div>
        <div class="seg" id="typeSeg">
          <button data-v="all" aria-pressed="true">全部</button>
          <button data-v="transfer" aria-pressed="false">轉系</button>
          <button data-v="double" aria-pressed="false">雙主修</button>
          <button data-v="minor" aria-pressed="false">輔系</button>
        </div>
      </div>
      <div class="field">
        <label class="label" for="deptSel">科系</label>
        <div class="pick">
          <select id="deptSel"></select>
          <button class="ghost" id="clearBtn" type="button">全覽</button>
        </div>
      </div>
      <div class="field">
        <div class="label">方向</div>
        <div class="seg" id="dirSeg">
          <button data-v="both" aria-pressed="true">雙向</button>
          <button data-v="in" aria-pressed="false">流入</button>
          <button data-v="out" aria-pressed="false">流出</button>
        </div>
      </div>
      <div class="field">
        <div class="label">路徑狀態</div>
        <div class="legend">
          <label class="chk"><input type="checkbox" id="f-yes" checked><span class="sw" style="background:var(--yes)"></span>曾有人錄取</label>
          <label class="chk"><input type="checkbox" id="f-mixed" checked><span class="sw" style="background:var(--mixed)"></span>有人錄取，也有人未錄取</label>
          <label class="chk"><input type="checkbox" id="f-no" checked><span class="sw dash" style="background:var(--no)"></span>只有未錄取紀錄</label>
        </div>
      </div>
      <p class="hint">流入是想進這個系的人從哪裡來，流出是這個系的人去了哪裡。沒有線代表資料中沒人回報過，不代表不能申請。</p>
    </aside>

    <section class="stage" aria-label="網路圖">
      <div class="stage-top">
        <div class="crumb" id="crumb"></div>
        <button class="ghost" id="backBtn" type="button" hidden>回到全覽</button>
      </div>
      <div class="canvas">
        <svg id="svg" viewBox="-500 -500 1000 1000" role="img" aria-label="科系流向網路圖">
          <defs id="defs"></defs>
          <g id="ring">
            <g id="bands"></g>
            <g id="ringEdges"></g>
            <g id="ringNodes"></g>
          </g>
          <g id="ego" hidden></g>
        </svg>
      </div>
      <div class="colleges" id="colleges"></div>
    </section>

    <aside class="detail" id="detail" aria-live="polite"></aside>
  </div>
</div>

<script>
const DATA = /*__DATA__*/null;
const TYPES = [["transfer","轉"],["double","雙"],["minor","輔"]];
const TYPE_NAME = {all:"全部類型",transfer:"轉系",double:"雙主修",minor:"輔系"};
const STATUS_TEXT = {yes:"曾有人錄取",mixed:"有人錄取，也有人未錄取",no:"只有未錄取紀錄"};
const SHORT = {"社科院學士學位學程":"社科院學程","生農學院學士學位學程":"生農學院學程","創新領域學士學位學程":"創新領域學程","校學士學位學程":"校學士學程"};
const N = DATA.nodes.length;
const cIdx = Object.fromEntries(DATA.colleges.map((c,i)=>[c,i]));
const col = i => `var(--c${cIdx[DATA.nodes[i].college] % 11})`;
const nm = i => DATA.nodes[i].name;
const short = i => SHORT[nm(i)] || nm(i);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const $ = id => document.getElementById(id);

document.getElementById("srcnote").textContent =
  `資料：PTT DoubleMajor 版與雙轉輔分享表單的自願回報，${DATA.years[0]}–${DATA.years[1]} 學年，共 ${DATA.records.length} 筆有原系的紀錄。`;

/* ---------- 紀錄索引 ---------- */
// REC["s,t"] = [{type, adm, year, gpa, courses, comment, ssub, tsub}]
const REC = new Map();
for (const [type,s,t,adm,year,gpa,courses,comment,ssub,tsub] of DATA.records){
  const k = s+","+t;
  if (!REC.has(k)) REC.set(k, []);
  REC.get(k).push({type,adm,year,gpa,courses,comment,ssub,tsub});
}
const statusOf = recs => {
  const y = recs.some(r=>r.adm), n = recs.some(r=>!r.adm);
  return y && n ? "mixed" : y ? "yes" : "no";
};
// 目前類型下的所有路徑
function edgeList(type){
  const out = [];
  for (const [k,recs] of REC){
    const rs = type==="all" ? recs : recs.filter(r=>r.type===type);
    if (!rs.length) continue;
    const [s,t] = k.split(",").map(Number);
    const types = {};
    for (const [ty] of TYPES){ const x = recs.filter(r=>r.type===ty); if (x.length) types[ty] = statusOf(x); }
    out.push({s,t,st:statusOf(rs),n:rs.length,types});
  }
  return out;
}

/* ---------- 全覽：環狀佈局 ---------- */
const R = 300, GAP = 1.6;
const pos = []; let u = 0;
DATA.nodes.forEach((n,i)=>{ if (i>0 && n.college!==DATA.nodes[i-1].college) u += GAP; pos.push(u); u += 1; });
const TOTAL = u + GAP;
const ang = pos.map(p => -Math.PI/2 + (p + .5) / TOTAL * 2*Math.PI);
const XY = ang.map(a => [R*Math.cos(a), R*Math.sin(a)]);
const svgNS = "http://www.w3.org/2000/svg";

(function(){
  let html = "";
  for (const c of DATA.colleges){
    const ids = DATA.nodes.map((n,i)=>n.college===c?i:-1).filter(i=>i>=0);
    const a0 = ang[ids[0]] - .45/TOTAL*2*Math.PI, a1 = ang[ids.at(-1)] + .45/TOTAL*2*Math.PI;
    const r = R + 7, large = a1-a0 > Math.PI ? 1 : 0;
    html += `<path d="M${r*Math.cos(a0)} ${r*Math.sin(a0)} A${r} ${r} 0 ${large} 1 ${r*Math.cos(a1)} ${r*Math.sin(a1)}" fill="none" stroke="var(--c${cIdx[c]%11})" stroke-width="3.5" stroke-linecap="round" opacity=".75"/>`;
  }
  $("bands").innerHTML = html;
  $("colleges").innerHTML = DATA.colleges.map(c=>`<span><i style="background:var(--c${cIdx[c]%11})"></i>${c}</span>`).join("");
  $("defs").innerHTML = ["yes","mixed","no","accent"].map(k=>
    `<marker id="ar-${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 1L10 5L0 9z" fill="var(--${k})"/></marker>`).join("");
})();

const ringNodes = DATA.nodes.map((n,i)=>{
  const g = document.createElementNS(svgNS,"g");
  g.setAttribute("class","node"); g.setAttribute("tabindex","0"); g.setAttribute("role","button");
  g.setAttribute("aria-label", n.name);
  const [x,y] = XY[i], a = ang[i]*180/Math.PI, flip = Math.cos(ang[i]) < 0, lr = R + 19;
  g.innerHTML = `<circle cx="${x}" cy="${y}" r="5"/>` +
    `<text transform="translate(${lr*Math.cos(ang[i])} ${lr*Math.sin(ang[i])}) rotate(${flip?a+180:a})" text-anchor="${flip?"end":"start"}" dominant-baseline="central">${short(i)}</text>`;
  g.querySelector("circle").style.fill = col(i);
  g.addEventListener("click", e=>{ e.stopPropagation(); select(i); });
  g.addEventListener("keydown", e=>{ if (e.key==="Enter"||e.key===" "){ e.preventDefault(); select(i);} });
  g.addEventListener("mouseenter", ()=>{ state.hover=i; renderRing(); });
  g.addEventListener("mouseleave", ()=>{ state.hover=null; renderRing(); });
  $("ringNodes").appendChild(g);
  return g;
});

/* ---------- 狀態 ---------- */
const state = {type:"all", dir:"both", sel:null, path:null, hover:null, show:{yes:true,mixed:true,no:true}, recAdm:"all", recOrder:"desc"};

function segment(id, key){
  const seg = $(id);
  seg.addEventListener("click", e=>{
    const b = e.target.closest("button"); if (!b) return;
    state[key] = b.dataset.v;
    seg.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed", x===b));
    render();
  });
}
segment("typeSeg","type"); segment("dirSeg","dir");
["yes","mixed","no"].forEach(k=> $("f-"+k).addEventListener("change", e=>{ state.show[k]=e.target.checked; render(); }));

(function(){
  let html = `<option value="">— 選擇科系 —</option>`;
  for (const c of DATA.colleges){
    html += `<optgroup label="${c}">` + DATA.nodes.map((n,i)=>n.college===c?`<option value="${i}">${n.name}</option>`:"").join("") + `</optgroup>`;
  }
  $("deptSel").innerHTML = html;
})();
$("deptSel").addEventListener("change", e=> select(e.target.value===""?null:+e.target.value));
$("clearBtn").addEventListener("click", ()=>select(null));
$("backBtn").addEventListener("click", ()=>select(null));

function select(i){
  state.sel = i; state.path = null; state.hover = null;
  $("deptSel").value = i===null ? "" : String(i);
  render();
}
function openPath(s,t){
  state.path = {s,t};
  if (state.sel!==s && state.sel!==t){ state.sel = s; $("deptSel").value = String(s); }
  render();
  if (window.matchMedia("(max-width:760px)").matches) $("detail").scrollIntoView({behavior:"smooth",block:"start"});
}

/* ---------- 繪圖 ---------- */
function render(){
  const list = edgeList(state.type);
  const ego = state.sel!==null;
  // SVG <g> 沒有 .hidden 屬性，要直接設 attribute
  $("ring").toggleAttribute("hidden", ego); $("svg").setAttribute("viewBox", ego ? "-500 -500 1000 1000" : "-455 -455 910 910"); $("ego").toggleAttribute("hidden", !ego); $("backBtn").hidden = !ego;
  if (ego) renderEgo(list); else renderRing(list);
  renderDetail(list);
}

let lastList = null;
function renderRing(list){
  list = list || lastList || edgeList(state.type); lastList = list;
  const h = state.hover;
  const inDeg = new Array(N).fill(0);
  list.forEach(e=>inDeg[e.t]++);
  const hit = new Set();
  let html = "";
  for (const e of list){
    if (!state.show[e.st]) continue;
    const mine = h!==null && ((state.dir!=="out" && e.t===h) || (state.dir!=="in" && e.s===h));
    if (h===null){
      html += `<path class="edge" d="${ringCurve(e.s,e.t)}" stroke="var(--edge)" stroke-width=".9" opacity=".11"/>`;
    } else if (mine){
      hit.add(e.s===h ? e.t : e.s);
      html += `<path class="edge" d="${ringCurve(e.s,e.t)}" stroke="var(--${e.st})" stroke-width="1.6" opacity=".75" marker-end="url(#ar-${e.st})"${e.st==="no"?' stroke-dasharray="5 4"':""}/>`;
    }
  }
  $("ringEdges").innerHTML = html;
  ringNodes.forEach((g,i)=>{
    g.querySelector("circle").setAttribute("r", (3.2 + 1.15*Math.sqrt(inDeg[i])).toFixed(1));
    g.classList.toggle("sel", i===h);
    g.classList.toggle("hit", hit.has(i));
    g.classList.toggle("dim", h!==null && i!==h && !hit.has(i));
  });
  $("crumb").innerHTML = `<span class="chip">${TYPE_NAME[state.type]}</span><b>全覽</b><span>節點越大，代表越多不同科系申請過。點科系看細節</span>`;
}
function ringCurve(s,t){
  const [x1,y1] = XY[s], [x2,y2] = XY[t];
  const cx = (x1+x2)/2*.18, cy = (y1+y2)/2*.18;
  const dx = cx-x2, dy = cy-y2, d = Math.hypot(dx,dy)||1;
  return `M${x1.toFixed(1)} ${y1.toFixed(1)}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${(x2+dx/d*8).toFixed(1)} ${(y2+dy/d*8).toFixed(1)}`;
}

const ORDER = {yes:0,mixed:1,no:2};
const sortEdges = other => (a,b) => ORDER[a.st]-ORDER[b.st] || cIdx[DATA.nodes[other(a)].college]-cIdx[DATA.nodes[other(b)].college] || other(a)-other(b);
function neighbors(list, c){
  const inE = state.dir==="out" ? [] : list.filter(e=>e.t===c && state.show[e.st]).sort(sortEdges(e=>e.s));
  const outE = state.dir==="in" ? [] : list.filter(e=>e.s===c && state.show[e.st]).sort(sortEdges(e=>e.t));
  return {inE, outE};
}

/* ---------- 單一科系：以它為中心 ---------- */
function renderEgo(list){
  const c = state.sel;
  const {inE, outE} = neighbors(list, c);
  const both = state.dir==="both";
  const P = state.path;
  let edges = "", nodes = "";

  function side(arr, sgn, isIn){
    const n = arr.length;
    const colX = both ? 300 : 300;
    const baseX = both ? sgn*colX : sgn*colX;
    const sp = Math.min(40, 920/Math.max(n-1,1));
    arr.forEach((e,k)=>{
      const j = isIn ? e.s : e.t;
      const y = (k-(n-1)/2)*sp;
      const x = baseX - sgn*38*(y/440)**2;
      const on = P && P.s===e.s && P.t===e.t;
      const dimmed = P && !on;
      const d = isIn
        ? `M${(x+8).toFixed(1)} ${y.toFixed(1)}C${(x*.45).toFixed(1)} ${y.toFixed(1)} -110 0 -34 0`
        : `M34 0C110 0 ${(x*.45).toFixed(1)} ${y.toFixed(1)} ${(x-8).toFixed(1)} ${y.toFixed(1)}`;
      const stroke = on ? "var(--accent)" : `var(--${e.st})`;
      edges += `<path class="hitline" d="${d}" data-s="${e.s}" data-t="${e.t}" tabindex="0" role="button" aria-label="${nm(e.s)} 到 ${nm(e.t)}"><title>${nm(e.s)} → ${nm(e.t)}：${e.n} 筆</title></path>` +
        `<path class="edge" d="${d}" stroke="${stroke}" stroke-width="${on?4:(1.2+Math.min(e.n,12)*.22).toFixed(2)}" opacity="${dimmed?.18:.8}" marker-end="url(#ar-${on?"accent":e.st})"${e.st==="no"&&!on?' stroke-dasharray="5 4"':""}/>`;
      const anchor = sgn<0 ? "end" : "start";
      nodes += `<g class="node${on?" sel":""}${dimmed?" dim":""}" data-i="${j}" tabindex="0" role="button" aria-label="切換到${nm(j)}">` +
        `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" style="fill:${col(j)}"/>` +
        `<text x="${(x+sgn*12).toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" dominant-baseline="central">${short(j)}<tspan fill="var(--faint)" font-family="var(--mono)" font-size="14"> ${e.n}</tspan></text></g>`;
    });
    if (!n) nodes += `<text class="empty-side" x="${sgn*300}" y="0" text-anchor="middle">沒有紀錄</text>`;
  }
  if (state.dir!=="out") side(inE, -1, true);
  if (state.dir!=="in") side(outE, 1, false);

  const heads = (state.dir!=="out" ? `<text class="side-title" x="-300" y="-484" text-anchor="middle">從這些系進來（${inE.length}）</text>` : "") +
                (state.dir!=="in" ? `<text class="side-title" x="300" y="-484" text-anchor="middle">去了這些系（${outE.length}）</text>` : "");
  $("ego").innerHTML = heads + `<g>${edges}</g><g>${nodes}</g>` +
    `<circle cx="0" cy="0" r="26" style="fill:${col(c)}" stroke="var(--paper-2)" stroke-width="3"/>` +
    `<text class="center-label" x="0" y="62" text-anchor="middle">${esc(nm(c))}</text>` +
    `<text class="side-title" x="0" y="86" text-anchor="middle">${DATA.nodes[c].college}</text>`;

  $("ego").querySelectorAll(".hitline").forEach(p=>{
    const go = ()=>openPath(+p.dataset.s, +p.dataset.t);
    p.addEventListener("click", go);
    p.addEventListener("keydown", e=>{ if (e.key==="Enter"||e.key===" "){ e.preventDefault(); go(); } });
  });
  $("ego").querySelectorAll(".node").forEach(g=>{
    const go = ()=>select(+g.dataset.i);
    g.addEventListener("click", go);
    g.addEventListener("keydown", e=>{ if (e.key==="Enter"||e.key===" "){ e.preventDefault(); go(); } });
  });

  $("crumb").innerHTML = `<span class="chip">${TYPE_NAME[state.type]}</span><b>${esc(nm(c))}</b><span>點線看紀錄，點外圍科系換中心</span>`;
}

/* ---------- 右側面板 ---------- */
function pillsFor(types){
  return `<span class="pills">` + TYPES.map(([k,lab])=>`<span class="pill ${types[k]||""}" title="${TYPE_NAME[k]}：${types[k]?STATUS_TEXT[types[k]]:"無紀錄"}">${lab}</span>`).join("") + `</span>`;
}
function bindRows(D){
  D.querySelectorAll("[data-go]").forEach(r=>{
    const go = ()=>{
      const [kind,a,b] = r.dataset.go.split(",");
      kind==="dept" ? select(+a) : openPath(+a,+b);
    };
    r.addEventListener("click", go);
    r.addEventListener("keydown", e=>{ if (e.key==="Enter"||e.key===" "){ e.preventDefault(); go(); } });
  });
  // 路徑紀錄的篩選與排序
  D.querySelectorAll("[data-rec]").forEach(b=>b.addEventListener("click", ()=>{
    const [key,val] = b.dataset.rec.split(",");
    state[key] = val;
    const top = D.scrollTop;
    renderDetail(edgeList(state.type));
    D.scrollTop = Math.min(top, D.scrollHeight);
    D.querySelector(`[data-rec="${key},${val}"]`)?.focus();
  }));
}

function renderDetail(list){
  const D = $("detail");
  if (state.sel===null) D.innerHTML = overviewHTML(list);
  else if (state.path) D.innerHTML = pathHTML(list);
  else D.innerHTML = deptHTML(list);
  bindRows(D);
  D.scrollTop = 0;
}

function overviewHTML(list){
  const good = list.filter(e=>e.st!=="no");
  const inGood = new Array(N).fill(0), outGood = new Array(N).fill(0);
  good.forEach(e=>{ inGood[e.t]++; outGood[e.s]++; });
  const top = arr => arr.map((v,i)=>[i,v]).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]).slice(0,8);
  const rows = arr => arr.map(([i,v])=>
    `<div class="row" tabindex="0" data-go="dept,${i}"><span class="nm"><i style="background:${col(i)}"></i>${nm(i)}</span><span class="num">${v} 系</span></div>`).join("");
  const nRec = list.reduce((a,e)=>a+e.n,0);
  return `
    <div class="dh"><h2>整體樣貌</h2><span class="meta"><span>${TYPE_NAME[state.type]}</span><span>點科系看細節</span></span></div>
    <div class="stats">
      <div class="stat"><b>${nRec}</b><span>筆紀錄</span></div>
      <div class="stat"><b>${list.length}</b><span>條路徑</span></div>
      <div class="stat"><b>${list.length?Math.round(good.length/list.length*100):0}%</b><span>路徑曾有人錄取</span></div>
    </div>
    <div class="group"><h3>最多科系曾成功進入</h3><div class="rows">${rows(top(inGood))}</div></div>
    <div class="group"><h3>出路最多元（曾錄取的去向數）</h3><div class="rows">${rows(top(outGood))}</div></div>
    <p class="caveat">資料來自自願回報，錄取者較常分享，因此「曾有人錄取」的比例會偏高；「只有未錄取紀錄」通常只有少數幾筆，只能當參考。</p>`;
}

function deptHTML(list){
  const c = state.sel;
  const {inE, outE} = neighbors(list, c);
  const block = (arr, isIn) => {
    const other = e => isIn ? e.s : e.t;
    return ["yes","mixed","no"].filter(st=>state.show[st]).map(st=>{
      const g = arr.filter(e=>e.st===st);
      if (!g.length) return "";
      return `<div class="group"><h3><span class="dot" style="background:var(--${st})"></span>${STATUS_TEXT[st]}<span class="count">${g.length}</span></h3><div class="rows">` +
        g.map(e=>{ const j = other(e);
          return `<div class="row" tabindex="0" data-go="path,${e.s},${e.t}"><span class="nm"><i style="background:${col(j)}"></i>${nm(j)}</span><span class="right">${state.type==="all"?pillsFor(e.types):""}<span class="num">${e.n} 筆</span></span></div>`;
        }).join("") + `</div></div>`;
    }).join("") || `<p class="empty">沒有紀錄</p>`;
  };
  const n = DATA.nodes[c];
  return `
    <div class="dh"><h2>${esc(n.name)}</h2><span class="meta"><span>${n.college}</span><span>${TYPE_NAME[state.type]}</span><span>點一列看紀錄</span></span></div>
    ${state.dir!=="out" ? `<div class="side-h">流入：從這些系進來</div>${block(inE,true)}` : ""}
    ${state.dir!=="in" ? `<div class="side-h">流出：去了這些系</div>${block(outE,false)}` : ""}
    ${state.type==="all"?`<p class="caveat">小標「轉／雙／輔」：實心綠 = 曾有人錄取，實心橘 = 有錄取也有未錄取，紅框 = 只有未錄取，灰框 = 無紀錄。</p>`:""}`;
}

function pathHTML(list){
  const {s,t} = state.path;
  const all = REC.get(s+","+t) || [];
  const byType = state.type==="all" ? all : all.filter(r=>r.type===state.type);
  const nY = byType.filter(r=>r.adm).length;
  const sgn = state.recOrder==="asc" ? 1 : -1;
  const recs = byType
    .filter(r => state.recAdm==="all" || (state.recAdm==="adm") === !!r.adm)
    // 沒填學年的一律排最後
    .sort((a,b)=> (a.year==null)-(b.year==null) || sgn*((a.year??0)-(b.year??0)) || b.adm-a.adm);
  const segBtn = (key,val,label,count) =>
    `<button type="button" data-rec="${key},${val}" aria-pressed="${state[key]===val}">${label}${count==null?"":`<span>${count}</span>`}</button>`;
  const rev = REC.has(t+","+s);
  const cards = recs.map(r=>{
    const sub = (r.ssub || r.tsub) ? `<div class="sub-dept">${esc(r.ssub||nm(s))} → ${esc(r.tsub||nm(t))}</div>` : "";
    return `<article class="rec${r.adm?"":" rej"}">
      <div class="rec-top">
        <span class="yr">${r.year ?? "?"} 學年</span>
        <span class="tag">${TYPE_NAME[r.type]}</span>
        <span class="tag ${r.adm?"ok":"bad"}">${r.adm?"錄取":"未錄取"}</span>
        <span class="gpa">${r.gpa?`<small>GPA</small>${esc(r.gpa)}`:`<small>GPA 未填</small>`}</span>
      </div>
      ${sub}
      ${r.courses?`<p class="fld"><b>相關課程</b>${esc(r.courses)}</p>`:""}
      ${r.comment?`<p class="fld"><b>心得</b>${esc(r.comment)}</p>`:""}
    </article>`;
  }).join("");
  return `
    <button class="ghost back" type="button" data-go="dept,${state.sel}">回到 ${esc(nm(state.sel))}</button>
    <div class="dh"><h2>${esc(nm(s))} → ${esc(nm(t))}</h2>
      <span class="meta"><span>${TYPE_NAME[state.type]}</span><span>${byType.length} 筆紀錄，其中 ${nY} 筆錄取、${byType.length-nY} 筆未錄取</span></span></div>
    <div class="links">
      ${state.sel!==s?`<button class="ghost" type="button" data-go="dept,${s}">以 ${esc(nm(s))} 為中心</button>`:""}
      ${state.sel!==t?`<button class="ghost" type="button" data-go="dept,${t}">以 ${esc(nm(t))} 為中心</button>`:""}
      ${rev?`<button class="ghost" type="button" data-go="path,${t},${s}">看反方向：${esc(nm(t))} 到 ${esc(nm(s))}</button>`:""}
    </div>
    ${byType.length ? `<div class="rec-bar">
      <div class="seg" role="group" aria-label="錄取篩選">${segBtn("recAdm","all","全部",byType.length)}${segBtn("recAdm","adm","錄取",nY)}${segBtn("recAdm","rej","未錄取",byType.length-nY)}</div>
      <div class="seg" role="group" aria-label="年份排序">${segBtn("recOrder","desc","新到舊")}${segBtn("recOrder","asc","舊到新")}</div>
    </div>` : ""}
    <div class="recs">${cards || `<p class="empty">${byType.length ? "沒有符合篩選的紀錄。" : "這個類型下沒有紀錄，換「全部」看看。"}</p>`}</div>
    <p class="caveat">每一筆都是個人自願回報，GPA 為回報值（早期 PTT 多為百分制）。「?」表示沒有填學年。</p>`;
}

/* ---------- 深色模式 ---------- */
(function(){
  const btn = $("modeBtn"), root = document.documentElement;
  const mq = matchMedia("(prefers-color-scheme: dark)");
  const dark = () => root.dataset.mode ? root.dataset.mode === "dark" : mq.matches;
  const sync = () => {
    const d = dark();
    btn.textContent = d ? "淺色" : "深色";
    btn.setAttribute("aria-label", d ? "切換到淺色模式" : "切換到深色模式");
  };
  btn.addEventListener("click", ()=>{
    root.dataset.mode = dark() ? "light" : "dark";
    try { localStorage.setItem("ntu-mode", root.dataset.mode); } catch(e) {}
    sync();
  });
  mq.addEventListener("change", sync);
  sync();
})();

render();
</script>
</body>
</html>
'''


if __name__ == "__main__":
    main()
