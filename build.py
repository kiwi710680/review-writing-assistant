"""組裝「國科會計畫寫作與審閱助手」技能。

來源：
  src/core.md        核心指令（各平台共用）
  src/*.md           參考檔（架構對應矩陣、寫作模板、審查流程、語氣與格式、十大重點檢核表的外框）
  src/hints.yaml     每個細項的寫作提示
  nstc-review/config 十大重點、四位委員、語氣對照表、never 清單（與程式版共用同一份規則）

產出（安裝包/）：
  技能版/nstc-proposal-coach/      技能資料夾（Gemini 上傳資料夾用）
  技能版/nstc-proposal-coach.zip   同一個資料夾的壓縮檔（Claude、ChatGPT 上傳用）
  單檔版/國科會計畫助手.txt         全部內容合成一個檔（附加到任何對話或專案）
  單檔版/開場提示.txt、專案指令.txt  搭配單檔版使用的兩段文字

用法：python build.py [--config <nstc-review 的 config 資料夾>]
規則改了（checklist10.yaml、reviewers4.yaml）或 src/ 改了，就重跑一次。
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
OUT = ROOT / "安裝包"
NAME = "nstc-proposal-coach"          # 技能名稱：小寫英數與連字號，資料夾名稱必須相同
TITLE = "國科會計畫寫作與審閱助手"
SKILL_VERSION = "1.2.0"
# 上傳規則：name 最多 64 字、description 最多 200 字；為了三個平台都能上傳，兩者只用英數與標點。
DESCRIPTION = ("Co-write and review Taiwan NSTC research grant proposals in Traditional Chinese. Builds the structure "
               "matrix, drafts sections, and runs an on-request mock review with numbered revision suggestions.")
REFS = [("checklist", "十大重點檢核表"), ("matrix", "架構對應矩陣"), ("writing", "寫作模板"),
        ("review", "審查流程"), ("rules", "語氣與格式")]


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")


def cell(s) -> str:
    return str(s).replace("|", "／").replace("\n", " ").strip()


def checklist_tables(cl: dict, hints: dict) -> str:
    ids = [it["id"] for p in cl["points"] for it in p["items"]]
    missing, extra = [i for i in ids if i not in hints], [i for i in hints if i not in ids]
    if missing or extra:
        raise SystemExit(f"src/hints.yaml 與 checklist10.yaml 的細項不一致：缺 {missing}，多 {extra}")
    out = []
    for p in cl["points"]:
        total = sum(it["weight"] for it in p["items"])
        if total != 10:
            raise SystemExit(f"第 {p['no']} 點的權重加總是 {total}，不是 10")
        out.append(f"### {p['no']}. {p['name']}\n")
        out.append("| 細項 | 要求 | 權重 | 寫作時怎麼做到 |\n|---|---|---|---|")
        for it in p["items"]:
            star = " ★" if it.get("fatal") else ""
            out.append(f"| {it['id']}{star} | {cell(it['text'])} | {it['weight']} | {cell(hints[it['id']])} |")
        out.append("")
    fatal = [it["id"] for p in cl["points"] for it in p["items"] if it.get("fatal")]
    out.append(f"★ 致命細項共 {len(fatal)} 個：{'、'.join(fatal)}。")
    return "\n".join(out)


def reviewers_table(rv: dict, cl: dict) -> str:
    names = {p["no"]: p["name"] for p in cl["points"]}
    out = ["| 委員 | 背景 | 特別注意 | 典型會問 |", "|---|---|---|---|"]
    for r in rv["reviewers"]:
        pts = "、".join(f"第 {n} 點「{names[n]}」" for n in r["focus_points"])
        out.append(f"| {cell(r['name'])} | {cell(r['background'])} | {pts}：{cell(r['focus'])} | 「{cell(r['question'])}」 |")
    return "\n".join(out)


def tone_table(cl: dict) -> str:
    out = ["| 不要寫 | 改成 |", "|---|---|"]
    out += [f"| {cell(t['bad'])} | {cell(t['good'])} |" for t in cl["tone_table"]]
    return "\n".join(out)


def never_list(cl: dict) -> str:
    return "\n".join(f"- {x.strip()}" for x in str(cl["never_list"]).split("、") if x.strip())


def fill(text: str, mapping: dict) -> str:
    for k, v in mapping.items():
        text = text.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[^}]*\}\}", text)
    if left:
        raise SystemExit(f"還有沒填的欄位：{sorted(set(left))}")
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=str(ROOT.parent / "nstc-review" / "config"),
                    help="nstc-review 的 config 資料夾（預設 ../nstc-review/config）")
    args = ap.parse_args()
    cfg = Path(args.config)
    if not (cfg / "checklist10.yaml").exists():
        raise SystemExit(f"找不到 {cfg / 'checklist10.yaml'}；請用 --config 指到 nstc-review 的 config 資料夾")
    cl = yaml.safe_load(read(cfg / "checklist10.yaml"))
    rv = yaml.safe_load(read(cfg / "reviewers4.yaml"))
    ver = yaml.safe_load(read(cfg / "bot_version.yaml"))
    hints = {str(k): v for k, v in yaml.safe_load(read(SRC / "hints.yaml")).items()}

    data = {"CHECKLIST_TABLES": checklist_tables(cl, hints), "REVIEWERS_TABLE": reviewers_table(rv, cl),
            "TONE_TABLE": tone_table(cl), "NEVER_LIST": never_list(cl),
            "SKILL_VERSION": SKILL_VERSION, "RULES_VERSION": str(ver["version"])}
    refs = {key: fill(read(SRC / f"{key}.md"), data) for key, _ in REFS}
    core = read(SRC / "core.md")
    footer = f"\n\n---\n技能版本 {SKILL_VERSION}；規則來源：國科會計畫審查機器人（nstc-review）v{ver['version']}。"

    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", NAME) or len(NAME) > 64:
        raise SystemExit("技能名稱只能用小寫英數與連字號，最多 64 字")
    if len(DESCRIPTION) > 200 or not DESCRIPTION.isascii():
        raise SystemExit(f"description 要在 200 字以內且只用英數（目前 {len(DESCRIPTION)} 字）")

    # 1. 技能版：SKILL.md + references/
    skill_dir = OUT / "技能版" / NAME
    skill_core = fill(core, {k: f"`references/{k}.md`（{title}）" for k, title in REFS})
    skill_md = f"---\nname: {NAME}\ndescription: {DESCRIPTION}\n---\n\n{skill_core.rstrip()}{footer}"
    front = yaml.safe_load(skill_md.split("---")[1])  # frontmatter 必須是合法 YAML（例如值裡不能有「冒號＋空白」）
    if front != {"name": NAME, "description": DESCRIPTION}:
        raise SystemExit(f"SKILL.md 的 frontmatter 解析結果不對：{front}")
    files = {"SKILL.md": skill_md, **{f"references/{k}.md": refs[k] for k, _ in REFS}}
    for rel, text in files.items():
        write(skill_dir / rel, text)
    zpath = OUT / "技能版" / f"{NAME}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:  # 壓縮檔的根目錄就是技能資料夾
        for rel in files:
            z.write(skill_dir / rel, f"{NAME}/{rel}")

    # 2. 單檔版：核心指令 + 五個附錄
    letters = "ABCDE"
    single_core = fill(core, {k: f"附錄 {letters[i]}「{title}」" for i, (k, title) in enumerate(REFS)})
    parts = [single_core.rstrip(),
             "\n\n（以下五個附錄就是上面說的參考檔，都在這個檔案裡。）"]
    for i, (k, title) in enumerate(REFS):
        body = refs[k].split("\n", 1)[1] if refs[k].startswith("# ") else refs[k]
        parts.append(f"\n\n---\n\n# 附錄 {letters[i]}　{title}\n{body.rstrip()}")
    single = "".join(parts) + footer
    single_dir = OUT / "單檔版"
    write(single_dir / "國科會計畫助手.txt", single)
    write(single_dir / "開場提示.txt",
          "請先讀完我附上的〈國科會計畫助手.txt〉。之後這整個對話，都依照它的規則當我的國科會計畫寫作與審閱助手。\n"
          "讀完後照檔案裡「第一次回應」的說明開始。\n\n我的情況：（在這裡寫你目前有什麼、想做什麼；例如「我有題目和三個 Aim，想先整理架構」）")
    write(single_dir / "專案指令.txt",
          "這個專案的每一個對話，都依照專案檔案〈國科會計畫助手.txt〉的規則，當我的國科會計畫寫作與審閱助手。\n"
          "每個新對話開始時先讀那個檔案，照裡面「第一次回應」的說明開始；之後每一步都先查檔案裡對應的附錄再做。")

    n_items = sum(len(p["items"]) for p in cl["points"])
    print(f"技能 {NAME} v{SKILL_VERSION}（規則 v{ver['version']}：十大重點 {n_items} 個細項、委員 {len(rv['reviewers'])} 位）")
    print(f"  SKILL.md        {len(skill_md):>6} 字")
    for k, title in REFS:
        print(f"  references/{k + '.md':<13}{len(refs[k]):>6} 字  {title}")
    print(f"  單檔版           {len(single):>6} 字")
    print(f"  壓縮檔           {zpath.stat().st_size:>6} bytes  {zpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
