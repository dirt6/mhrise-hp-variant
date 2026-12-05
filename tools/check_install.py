# -*- coding: utf-8 -*-
"""
安装自检：确认游戏里有红瑶本体、差分管理器和本补丁。

红瑶本体是付费内容，不随本仓库分发。这个脚本只做检查，不下载任何东西。

用法：
  python tools/check_install.py
  python tools/check_install.py --game "E:/SteamLibrary/steamapps/common/MonsterHunterRise"
"""
import argparse
import glob
import json
import os
import sys

CHECKS = []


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


def check(name, ok, detail=""):
    CHECKS.append((name, ok, detail))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game")
    args = ap.parse_args()

    game = find_game(args.game)
    if not game:
        print("未找到游戏目录，请用 --game 指定。")
        return 2
    print("游戏目录：%s\n" % game)

    ref = os.path.join(game, "reframework")

    # 1. REFramework
    check("REFramework (dinput8.dll)", os.path.isfile(os.path.join(game, "dinput8.dll")))
    check("reframework/autorun 目录", os.path.isdir(os.path.join(ref, "autorun")))

    # 2. 差分管理器
    avm = os.path.join(ref, "autorun", "ArmorVariantManager.lua")
    check("差分管理器 ArmorVariantManager.lua", os.path.isfile(avm))

    # 3. 玩家血量条件（本补丁）
    cond = os.path.join(ref, "autorun", "ArmorVariantManager_Core", "Conditions",
                        "Condition_PlayerHP.lua")
    check("玩家血量条件 Condition_PlayerHP.lua", os.path.isfile(cond))

    # 4. 红瑶本体（付费，用户自备）
    body_files = glob.glob(os.path.join(game, "natives", "stm", "player", "mod", "f", "pl279",
                                        "f_body279.mesh.*"))
    check("红瑶本体 mesh (f_body279)", len(body_files) > 0,
          body_files[0] if body_files else "未找到，请先安装红瑶本体")

    # 5. 预设与规则
    cfg_path = os.path.join(ref, "data", "ArmorVariantManager", "f_body279.json")
    preset_count = 0
    rule_count = 0
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            preset_count = len(data.get("presets", {}))
            rule_count = len(data.get("player_hp_transform_rules", []))
            has_base = "CR_红谣" in data.get("presets", {})
            check("红瑶预设文件 f_body279.json", True, "%d 个预设" % preset_count)
            check("预设包含 CR_红谣", has_base)
            check("玩家血量规则", rule_count > 0, "%d 档" % rule_count)
        except Exception as exc:
            check("红瑶预设文件 f_body279.json", False, str(exc))
    else:
        check("红瑶预设文件 f_body279.json", False, "未找到，请先安装红瑶本体")

    print("检查结果：")
    failed = 0
    for name, ok, detail in CHECKS:
        mark = "OK  " if ok else "FAIL"
        if not ok:
            failed += 1
        print("  [%s] %s%s" % (mark, name, ("  (" + detail + ")") if detail else ""))

    print("")
    if failed == 0:
        print("全部通过。进游戏打开差分管理器 → 变身，即可看到「玩家血量 (百分比)」。")
        return 0
    print("有 %d 项未通过。红瑶本体缺失时，请先自行安装（本仓库不包含本体）。" % failed)
    return 1


if __name__ == "__main__":
    sys.exit(main())
