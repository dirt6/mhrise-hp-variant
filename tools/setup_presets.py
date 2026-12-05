# -*- coding: utf-8 -*-
"""
红谣血量差分：预设与档位配置脚本（可重复运行，幂等）

作用：
  1. 补齐预设里没有的差分配置（13 个）
  2. 写入 6 档血量规则
  3. 同步写主配置和 backup，避免差分管理器的备份比对把改动回滚

用法：
  python tools/setup_presets.py
  python tools/setup_presets.py --game "E:/SteamLibrary/steamapps/common/MonsterHunterRise"
"""
import argparse
import io
import json
import os
import sys

DATA_REL = "reframework/data/ArmorVariantManager"
CFG = "f_body279.json"
BASE_PRESET = "CR_红谣"

JACKETS = ["CR_10_Jacket", "CR_11_Jacket", "CR_4_Jacket"]
SKIRTS = ["CR_10_Pleated_skirt", "CR_11_Pleated_skirt", "CR_4_Pleated_skirt"]
JEWELRY = ["CR_13_Necklace", "CR_13_Garter", "CR_13_Thigh_ring"]
STOCKINGS = ["CR_12_Stockings", "CR_4_Sock_decoration"]
SHOE = ["CR_4_Shoes"]

RULES = [
    (85, "CR_红谣(半脱·上衣)"),
    (70, "CR_红谣(无外套·半脱上衣)"),
    (55, "CR_红谣(无外套·无衣·无鞋)"),
    (35, "CR_红谣(无外套·无衣·无鞋·无帽)"),
    (15, "CR_红谣(仅内衣+配饰)"),
]


def find_game(cli):
    if cli:
        return os.path.normpath(cli)
    candidates = [
        r"E:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"D:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/Program Files (x86)/Steam/steamapps/common/MonsterHunterRise",
    ]
    for path in candidates:
        if os.path.isfile(os.path.join(path, "MonsterHunterRise.exe")):
            return os.path.normpath(path)
    return None


def build_presets(base):
    def clone():
        return json.loads(json.dumps(base))

    def off(p, names):
        for n in names:
            if n in p["3"]["materials"]:
                p["3"]["materials"][n] = False

    def goff(p, idx):
        p[str(idx)]["mesh_enabled"] = False

    out = {}

    p = clone(); off(p, JEWELRY)
    out["CR_红谣(无饰品)"] = p

    p = clone(); off(p, STOCKINGS)
    out["CR_红谣(无丝袜)"] = p

    p = clone(); off(p, SHOE + STOCKINGS)
    out["CR_红谣(无鞋袜)"] = p

    p = clone(); off(p, JACKETS)
    out["CR_红谣(半脱·上衣)"] = p

    p = clone(); off(p, SKIRTS)
    out["CR_红谣(半脱·裙子)"] = p

    p = clone(); goff(p, 1); goff(p, 2); off(p, JACKETS + SKIRTS + JEWELRY + SHOE)
    out["CR_红谣(仅内衣)"] = p

    p = clone(); goff(p, 2); off(p, JACKETS + SKIRTS + JEWELRY + SHOE)
    out["CR_红谣(仅内衣+帽)"] = p

    p = clone(); goff(p, 2); off(p, JACKETS)
    out["CR_红谣(无外套·半脱上衣)"] = p

    p = clone(); goff(p, 2); off(p, SKIRTS)
    out["CR_红谣(无外套·半脱裙子)"] = p

    p = clone(); goff(p, 2); off(p, JACKETS + SKIRTS)
    out["CR_红谣(无外套·无衣)"] = p

    p = clone(); goff(p, 2); off(p, JACKETS + SKIRTS + SHOE)
    out["CR_红谣(无外套·无衣·无鞋)"] = p

    p = clone(); goff(p, 1); goff(p, 2); off(p, JACKETS + SKIRTS + SHOE)
    out["CR_红谣(无外套·无衣·无鞋·无帽)"] = p

    p = clone(); goff(p, 1); goff(p, 2); off(p, JACKETS + SKIRTS + SHOE + STOCKINGS)
    out["CR_红谣(仅内衣+配饰)"] = p

    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", help="游戏根目录")
    args = ap.parse_args()

    game = find_game(args.game)
    if not game:
        print("未找到游戏目录，请用 --game 指定。")
        return 2

    root = os.path.join(game, DATA_REL)
    path = os.path.join(root, CFG)
    backup = os.path.join(root, "backup", CFG)
    if not os.path.isfile(path):
        print("找不到 %s" % path)
        return 3

    with io.open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    if BASE_PRESET not in data.get("presets", {}):
        print("找不到基线预设 %s" % BASE_PRESET)
        return 3

    added = []
    for name, preset in build_presets(data["presets"][BASE_PRESET]).items():
        if name not in data["presets"]:
            added.append(name)
        data["presets"][name] = preset

    order = data.get("preset_order") or []
    for name in data["presets"]:
        if name not in order:
            order.append(name)
    data["preset_order"] = order

    data["default_preset"] = BASE_PRESET
    data["player_hp_transform_rules"] = [
        {"threshold": t, "targets": [{"group": "", "preset": name}]}
        for t, name in RULES
    ]

    payload = json.dumps(data, ensure_ascii=False, indent=4)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(payload)
    os.makedirs(os.path.dirname(backup), exist_ok=True)
    with io.open(backup, "w", encoding="utf-8") as f:
        f.write(payload)

    print("新增预设 %d 个，总计 %d 个" % (len(added), len(data["presets"])))
    for name in added:
        print("  " + name)
    print("血量档位：")
    for t, name in RULES:
        print("  <=%d%%  %s" % (t, name))
    print("主配置与备份已同步。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
