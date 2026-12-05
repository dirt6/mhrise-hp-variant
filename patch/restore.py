#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
还原 apply_patch.py 对差分管理器做的修改。

默认还原最近一次备份；也可以用 --stamp 指定某一次。
备份位置：<游戏目录>/reframework/patch_backup/<时间戳>/

用法：
  python restore.py
  python restore.py --game "E:/SteamLibrary/steamapps/common/MonsterHunterRise"
  python restore.py --stamp 20250101_120000
  python restore.py --list
"""

import argparse
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(ROOT)

AVM = "reframework/autorun/ArmorVariantManager.lua"
BACKUP_ROOT = "reframework/patch_backup"
COND_FILE = "reframework/autorun/ArmorVariantManager_Core/Conditions/Condition_PlayerHP.lua"
DATA_JSON = "reframework/data/ArmorVariantManager/f_body279.json"


def find_game_dir(cli_path):
    if cli_path:
        if os.path.isdir(cli_path):
            return os.path.normpath(cli_path)
        return None
    candidates = []
    for env in ("MHRISE_DIR", "STEAM_MHRISE", "MH_RISE_DIR"):
        if os.environ.get(env):
            candidates.append(os.environ[env])
    candidates += [
        r"E:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"D:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/Program Files (x86)/Steam/steamapps/common/MonsterHunterRise",
    ]
    for path in candidates:
        if os.path.isfile(os.path.join(path, "MonsterHunterRise.exe")):
            return os.path.normpath(path)
    return None


def list_stamps(game):
    root = os.path.join(game, BACKUP_ROOT)
    if not os.path.isdir(root):
        return []
    return sorted(d for d in os.listdir(root)
                  if os.path.isdir(os.path.join(root, d)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", help="游戏根目录")
    ap.add_argument("--stamp", help="指定备份时间戳")
    ap.add_argument("--list", action="store_true", help="只列出可用备份")
    args = ap.parse_args()

    game = find_game_dir(args.game)
    if not game:
        print("未找到游戏目录，请用 --game 指定。")
        return 2

    stamps = list_stamps(game)
    if not stamps:
        print("没有找到任何备份（%s）。" % os.path.join(game, BACKUP_ROOT))
        return 3

    if args.list:
        print("可用备份：")
        for s in stamps:
            print("  " + s)
        return 0

    stamp = args.stamp or stamps[-1]
    src_dir = os.path.join(game, BACKUP_ROOT, stamp)
    if not os.path.isdir(src_dir):
        print("备份不存在：%s" % src_dir)
        return 3

    print("使用备份：%s" % stamp)
    restored = 0
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            if name == "backup_meta.json":
                continue
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, src_dir)
            dst = os.path.join(game, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            print("  [还原] %s" % rel.replace(os.sep, "/"))
            restored += 1

    # 删掉新增的条件模块
    cond = os.path.join(game, COND_FILE)
    if os.path.isfile(cond):
        os.remove(cond)
        print("  [删除] %s" % COND_FILE)

    # 若规则合并时留过 .bak_hp，且用户希望完全回到装补丁前，可以手动恢复。
    print("")
    print("已还原 %d 个文件。" % restored)
    print("注意：%s 里合并进去的 player_hp_transform_rules 默认保留（不影响使用）。" % DATA_JSON)
    print("      如需彻底回滚，可用同目录的 f_body279.json.bak_hp 覆盖。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
