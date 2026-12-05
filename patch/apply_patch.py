#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
给「差分管理器（崛起版 / ArmorVariantManager）」打上「玩家血量」条件补丁。

做的事情：
  1. 自动定位游戏目录（也可用 --game 指定）
  2. 备份将被修改的文件到 patch_backup/<时间戳>/
  3. 对 4 个脚本做精确锚点替换（任何一个锚点对不上都会整体中止，不会写坏文件）
  4. 复制 Condition_PlayerHP.lua 到 Conditions 目录
  5. 把玩家血量规则合并进 mod 预设文件（保留已有字段和预设）

用法：
  python apply_patch.py                # 自动找游戏目录
  python apply_patch.py --game "E:/SteamLibrary/steamapps/common/MonsterHunterRise"
  python apply_patch.py --dry-run      # 只检查锚点，不写文件

还原：
  python restore.py
"""

import argparse
import json
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(ROOT)  # cr_hongyao_hp/
SRC = os.path.join(PROJECT, "src")

AVM = "reframework/autorun/ArmorVariantManager.lua"
TM = "reframework/autorun/ArmorVariantManager_Core/TransformManager.lua"
UI = "reframework/autorun/ArmorVariantManager_Core/UI/VariantManagerUI.lua"
LOC = "reframework/autorun/ArmorVariantManager_Core/Localization.lua"
COND_DIR = "reframework/autorun/ArmorVariantManager_Core/Conditions"
DATA_DIR = "reframework/data/ArmorVariantManager"


# ---------------------------------------------------------------------------
# 补丁定义
# ---------------------------------------------------------------------------

def P(file_key, old, new, count=1, regex=False):
    return dict(file=file_key, old=old, new=new, count=count, regex=regex)


PATCHES = []

# ---- TransformManager.lua -------------------------------------------------

PATCHES.append(P("tm", '''    monster_hp = require("ArmorVariantManager_Core.Conditions.Condition_MonsterHP")
}''', '''    monster_hp = require("ArmorVariantManager_Core.Conditions.Condition_MonsterHP"),
    player_hp = require("ArmorVariantManager_Core.Conditions.Condition_PlayerHP")
}'''))

PATCHES.append(P("tm", '''    bow = "bow_transform_rules", monster_hp = "monster_hp_transform_rules"
}''', '''    bow = "bow_transform_rules", monster_hp = "monster_hp_transform_rules",
    player_hp = "player_hp_transform_rules"
}'''))

PATCHES.append(P("tm", '''            elseif t_type == "monster_hp" then
                if state then
                    return string.format("%.1f%%", state)
                else
                    return T("no_monster_target")
                end
            else''', '''            elseif t_type == "monster_hp" then
                if state then
                    return string.format("%.1f%%", state)
                else
                    return T("no_monster_target")
                end
            elseif t_type == "player_hp" then
                if state then
                    return string.format("%.1f%%", state)
                else
                    return T("no_player_target")
                end
            else'''))

PATCHES.append(P("tm", '''function TransformManager.has_monster_hp_getter() return true end''', '''function TransformManager.has_monster_hp_getter() return true end
function TransformManager.has_player_hp_getter() return true end'''))

# ---- ArmorVariantManager.lua ---------------------------------------------

# parallel_settings 默认项（3 处：current_config / fix_parallel_settings / default_config）
PATCHES.append(P("avm",
    r'(?m)^(?P<indent>\s*)monster_hp = \{ enabled = false, priority = 3 \},$',
    r'\g<indent>monster_hp = { enabled = false, priority = 3 },\n\g<indent>player_hp = { enabled = false, priority = 11 },',
    count=4, regex=True))

PATCHES.append(P("avm", '''    if settings.monster_hp == nil then settings.monster_hp = { enabled = false, priority = 3 } end''', '''    if settings.monster_hp == nil then settings.monster_hp = { enabled = false, priority = 3 } end
    if settings.player_hp == nil then settings.player_hp = { enabled = false, priority = 11 } end'''))

PATCHES.append(P("avm", '''    monster_hp_transform_rules = {}
}''', '''    monster_hp_transform_rules = {},
    player_hp_transform_rules = {}
}'''))

PATCHES.append(P("avm", '''            monster_hp_transform_rules = {}
        }''', '''            monster_hp_transform_rules = {},
            player_hp_transform_rules = {}
        }'''))

PATCHES.append(P("avm", '''        if loaded_data.monster_hp_transform_rules == nil then
            loaded_data.monster_hp_transform_rules = {}
        end''', '''        if loaded_data.monster_hp_transform_rules == nil then
            loaded_data.monster_hp_transform_rules = {}
        end
        if loaded_data.player_hp_transform_rules == nil then
            loaded_data.player_hp_transform_rules = {}
        end'''))

PATCHES.append(P("avm", '''        fix_transform_rules(loaded_data.monster_hp_transform_rules)''', '''        fix_transform_rules(loaded_data.monster_hp_transform_rules)
        fix_transform_rules(loaded_data.player_hp_transform_rules)'''))

# 旧版 ImGui 面板：条件下拉框
PATCHES.append(P("avm", '''                                elseif current_config.transform_type == "bow" then c_type_idx = 10
                                end''', '''                                elseif current_config.transform_type == "player_hp" then c_type_idx = 11
                                elseif current_config.transform_type == "bow" then c_type_idx = 10
                                end'''))

PATCHES.append(P("avm", '''                                    T("condition_hammer"), T("condition_bow")
                                }''', '''                                    T("condition_hammer"), T("condition_bow"), T("condition_player_hp")
                                }'''))

PATCHES.append(P("avm", '''                                    elseif c_val == 9 then current_config.transform_type = "hammer"
                                    else current_config.transform_type = "bow" end''', '''                                    elseif c_val == 9 then current_config.transform_type = "hammer"
                                    elseif c_val == 10 then current_config.transform_type = "bow"
                                    else current_config.transform_type = "player_hp" end'''))

# 旧版 ImGui 面板：玩家血量规则 UI（插在「太刀气刃等级」之前）
PLAYER_HP_UI = '''                                -- 玩家血量
                                elseif current_config.transform_type == "player_hp" then
                                    local curHP = TransformManager.get_current_raw_state(current_config, primary)
                                    if curHP then
                                        imgui.text(string.format(T("player_current_hp"), curHP))
                                    else
                                        imgui.text_colored(T("no_player_target"), 0xFF808080)
                                    end
                                    imgui.separator()
                                    if imgui.button(T("add_hp_node") .. "##player_hp") then
                                        table.insert(current_config.player_hp_transform_rules, { threshold = 50, targets = {} })
                                        save_current_config_to_file(body_id)
                                    end
                                    for i, rule in ipairs(current_config.player_hp_transform_rules) do
                                        imgui.push_id("player_hp_rule_" .. i)
                                        imgui.set_next_item_width(120)
                                        local c_t, v_t_str = imgui.input_text(T("player_hp_threshold") .. "##" .. i, tostring(rule.threshold))
                                        if c_t then
                                            local num = tonumber(v_t_str)
                                            if num then
                                                if num < 0 then num = 0 end
                                                if num > 100 then num = 100 end
                                                rule.threshold = num
                                                save_current_config_to_file(body_id)
                                            end
                                        end
                                        imgui.same_line()
                                        if imgui.button(T("delete_node") .. "##" .. i) then
                                            table.remove(current_config.player_hp_transform_rules, i)
                                            save_current_config_to_file(body_id)
                                        end
                                        imgui.indent(20)
                                        draw_targets_ui(rule.targets, "player_hp", i, body_id, primary)
                                        if imgui.button("+ " .. T("add_condition") .. "##player_hp_add_" .. i) then
                                            local default_preset = current_config.default_preset or ""
                                            if default_preset == "" and next(current_config.presets) then
                                                for name, _ in pairs(current_config.presets) do
                                                    default_preset = name
                                                    break
                                                end
                                            end
                                            table.insert(rule.targets, { group = "", preset = default_preset })
                                            save_current_config_to_file(body_id)
                                            if current_config.enable_transform then
                                                local char_addr = tostring(primary)
                                                TransformManager.clear_cache(char_addr)
                                                local new_overrides, _, activated_targets, all_targeted_groups = TransformManager.apply_transform_rules(
                                                    char_addr, (is_weapon_mode and "weapon_" or "armor_") .. body_id, current_config, primary, active_overrides[body_id] or {}, merge_overrides
                                                )
                                                active_overrides[body_id] = new_overrides
                                                bump_overrides_version(body_id)
                                                if not active_group_presets[body_id] then active_group_presets[body_id] = {} end
                                                if current_config.groups then
                                                    for g_name, g_data in pairs(current_config.groups) do
                                                        if g_data.is_global then
                                                            if activated_targets and activated_targets[g_name] then
                                                                active_group_presets[body_id][g_name] = activated_targets[g_name]
                                                            elseif all_targeted_groups and all_targeted_groups[g_name] then
                                                                active_group_presets[body_id][g_name] = g_data.default_preset or ""
                                                            end
                                                        end
                                                    end
                                                end
                                                if is_weapon_mode then
                                                    local wp = get_cached_weapon_parts(primary)
                                                    if wp then apply_preset_to_weapon(wp, new_overrides, true) end
                                                else
                                                    apply_preset_to_character(primary, new_overrides, true)
                                                end
                                            end
                                        end
                                        imgui.unindent(20)
                                        imgui.separator()
                                        imgui.pop_id()
                                    end

                                -- 太刀气刃等级'''

PATCHES.append(P("avm", '''                                -- 太刀气刃等级''', PLAYER_HP_UI))

PATCHES.append(P("avm", '''                                draw_parallel_setting("monster_hp", T("condition_monster_hp"))''', '''                                draw_parallel_setting("monster_hp", T("condition_monster_hp"))
                                draw_parallel_setting("player_hp", T("condition_player_hp"))'''))

# ---- VariantManagerUI.lua -------------------------------------------------

PATCHES.append(P("ui", '''    { key = "monster_hp",       label = "condition_monster_hp",       field = "monster_hp_transform_rules" },''', '''    { key = "monster_hp",       label = "condition_monster_hp",       field = "monster_hp_transform_rules" },
    { key = "player_hp",        label = "condition_player_hp",        field = "player_hp_transform_rules" },'''))

PATCHES.append(P("ui", '''    if type_key == "monster_hp" then return self:T("monster_hp_threshold") end''', '''    if type_key == "player_hp" then return self:T("player_hp_threshold") end
    if type_key == "monster_hp" then return self:T("monster_hp_threshold") end'''))

PATCHES.append(P("ui", '''    if type_key == "monster_hp" then
        for index, rule in ipairs(rules) do''', '''    if type_key == "monster_hp" or type_key == "player_hp" then
        for index, rule in ipairs(rules) do'''))

PATCHES.append(P("ui", '''    if type_key == "monster_hp" then
        if visible(y, y + 26)''', '''    if type_key == "monster_hp" or type_key == "player_hp" then
        if visible(y, y + 26)'''))

PATCHES.append(P("ui", '''            if type_key == "monster_hp" then
                local label_width''', '''            if type_key == "monster_hp" or type_key == "player_hp" then
                local label_width'''))

PATCHES.append(P("ui", 'local removable = type_key == "monster_hp"',
                   'local removable = type_key == "monster_hp" or type_key == "player_hp"'))

# ---- Localization.lua -----------------------------------------------------

PATCHES.append(P("loc", '''        ["condition_monster_hp"] = "Monster HP (Percentage)",''', '''        ["condition_monster_hp"] = "Monster HP (Percentage)",
        ["condition_player_hp"] = "Player HP (Percentage)",'''))

PATCHES.append(P("loc", '''        ["monster_hp_threshold"] = "HP Threshold (%)",''', '''        ["monster_hp_threshold"] = "HP Threshold (%)",
        ["player_hp_threshold"] = "Player HP Threshold (%)",'''))

PATCHES.append(P("loc", '''        ["monster_current_hp"] = "Current Monster HP: %.1f%%",''', '''        ["monster_current_hp"] = "Current Monster HP: %.1f%%",
        ["player_current_hp"] = "Current Player HP: %.1f%%",'''))

PATCHES.append(P("loc", '''        ["no_monster_target"] = "No monster target",''', '''        ["no_monster_target"] = "No monster target",
        ["no_player_target"] = "No player",'''))

PATCHES.append(P("loc", '''        ["condition_monster_hp"] = "怪物血量 (百分比)",''', '''        ["condition_monster_hp"] = "怪物血量 (百分比)",
        ["condition_player_hp"] = "玩家血量 (百分比)",'''))

PATCHES.append(P("loc", '''        ["monster_hp_threshold"] = "血量阈值 (%)",''', '''        ["monster_hp_threshold"] = "血量阈值 (%)",
        ["player_hp_threshold"] = "玩家血量阈值 (%)",'''))

PATCHES.append(P("loc", '''        ["monster_current_hp"] = "当前怪物总血量: %.1f%%",''', '''        ["monster_current_hp"] = "当前怪物总血量: %.1f%%",
        ["player_current_hp"] = "当前玩家血量: %.1f%%",'''))

PATCHES.append(P("loc", '''        ["no_monster_target"] = "无怪物目标",''', '''        ["no_monster_target"] = "无怪物目标",
        ["no_player_target"] = "未找到玩家",'''))

# 补一个原版缺失的本地化 key（面板「当前状态」会显示成原始 key）
PATCHES.append(P("loc", '''        ["no_player_target"] = "No player",''', '''        ["no_player_target"] = "No player",
        ["default_preset_display"] = "Default preset: %s",'''))

PATCHES.append(P("loc", '''        ["no_player_target"] = "未找到玩家",''', '''        ["no_player_target"] = "未找到玩家",
        ["default_preset_display"] = "默认预设: %s",'''))


# ---------------------------------------------------------------------------
# 路径 / 工具
# ---------------------------------------------------------------------------

FILES = {"avm": AVM, "tm": TM, "ui": UI, "loc": LOC}

DEFAULT_RULES = [
    {"threshold": 70, "targets": [{"group": "", "preset": "CR_红谣(移除外套)"}]},
    {"threshold": 40, "targets": [{"group": "", "preset": "CR_红谣(移除衣服)"}]},
    {"threshold": 15, "targets": [{"group": "", "preset": "CR_红谣(移除衣服+饰品)"}]},
]


def find_game_dir(cli_path):
    candidates = []
    if cli_path:
        # 显式指定时只要目录里有差分管理器就接受，方便在副本上先演练
        if os.path.isdir(cli_path) and os.path.isfile(os.path.join(cli_path, AVM)):
            return os.path.normpath(cli_path)
        return None
    for env in ("MHRISE_DIR", "STEAM_MHRISE", "MH_RISE_DIR"):
        if os.environ.get(env):
            candidates.append(os.environ[env])
    candidates += [
        r"E:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"D:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/SteamLibrary/steamapps/common/MonsterHunterRise",
        r"C:/Program Files (x86)/Steam/steamapps/common/MonsterHunterRise",
        r"D:/Program Files (x86)/Steam/steamapps/common/MonsterHunterRise",
    ]
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, "MonsterHunterRise.exe")):
            return os.path.normpath(path)
    return None


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8").replace("\r\n", "\n")


def write_text(path, text):
    data = text.replace("\n", "\r\n").encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)


def backup(game, files, stamp):
    out_dir = os.path.join(game, "reframework", "patch_backup", stamp)
    os.makedirs(out_dir, exist_ok=True)
    for rel in files:
        src = os.path.join(game, rel)
        if not os.path.isfile(src):
            print("  [skip] 不存在：%s" % rel)
            continue
        dst = os.path.join(out_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        print("  [bak ] %s" % rel)
    # 记录本次版本信息，方便判断还原点
    meta = {
        "time": stamp,
        "game": game,
        "files": [f for f in files if os.path.isfile(os.path.join(game, f))],
    }
    with open(os.path.join(out_dir, "backup_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return out_dir


def load_texts(game):
    texts = {}
    for key, rel in FILES.items():
        path = os.path.join(game, rel)
        if not os.path.isfile(path):
            print("错误：找不到 %s" % path)
            return None
        texts[key] = read_text(path)
    return texts


def apply_patches(game, dry_run):
    texts = load_texts(game)
    if texts is None:
        return False

    # 先做全量校验，任何一条不满足就整体中止
    for idx, p in enumerate(PATCHES):
        text = texts[p["file"]]
        if p["regex"]:
            matches = re.findall(p["old"], text, flags=re.M)
            found = len(matches)
        else:
            found = text.count(p["old"])
        if found != p["count"]:
            print("错误：补丁 #%d 在 %s 中匹配到 %d 次，期望 %d 次。"
                  % (idx + 1, FILES[p["file"]], found, p["count"]))
            print("      锚点片段：%s" % p["old"].splitlines()[0][:90])
            print("      可能是差分管理器版本不同，或已经打过补丁。")
            return False

    print("锚点校验通过（共 %d 条）。" % len(PATCHES))
    if dry_run:
        return True
    return True


def write_patches(game, texts):
    for idx, p in enumerate(PATCHES):
        text = texts[p["file"]]
        if p["regex"]:
            text = re.sub(p["old"], p["new"], text, flags=re.M)
        else:
            text = text.replace(p["old"], p["new"], p["count"])
        texts[p["file"]] = text

    for key, rel in FILES.items():
        write_text(os.path.join(game, rel), texts[key])
        print("  [done] %s" % rel)
    return True


def install_condition(game):
    src = os.path.join(SRC, "reframework/autorun/ArmorVariantManager_Core/Conditions/Condition_PlayerHP.lua")
    dst = os.path.join(game, COND_DIR, "Condition_PlayerHP.lua")
    if not os.path.isfile(src):
        print("错误：缺少 Condition_PlayerHP.lua")
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print("  [done] %s" % os.path.relpath(dst, game))
    return True


def merge_rules(game):
    path = os.path.join(game, DATA_DIR, "f_body279.json")
    if not os.path.isfile(path):
        print("  [warn] 未找到 %s，跳过规则合并" % path)
        return True
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if data.get("player_hp_transform_rules"):
        print("  [skip] 已有玩家血量规则，保留原配置")
        return True
    data["player_hp_transform_rules"] = DEFAULT_RULES
    if "is_parallel" not in data:
        data["is_parallel"] = False
    if "transform_type" not in data:
        data["transform_type"] = "player_hp"
    if "enable_transform" not in data:
        data["enable_transform"] = False
    # 让默认行为直接是「玩家血量」条件
    backup_path = path + ".bak_hp"
    if not os.path.isfile(backup_path):
        shutil.copy2(path, backup_path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    print("  [done] 已写入玩家血量默认规则（%d 档）" % len(DEFAULT_RULES))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", help="游戏根目录（含 MonsterHunterRise.exe）")
    ap.add_argument("--dry-run", action="store_true", help="只校验锚点，不写文件")
    args = ap.parse_args()

    game = find_game_dir(args.game)
    if not game:
        print("未找到游戏目录，请用 --game 指定，例如：")
        print('  python apply_patch.py --game "E:/SteamLibrary/steamapps/common/MonsterHunterRise"')
        return 2
    print("游戏目录：%s" % game)

    if not os.path.isfile(os.path.join(game, AVM)):
        print("错误：目录里没有差分管理器（%s）" % AVM)
        return 3

    texts = load_texts(game)
    if texts is None:
        return 3

    if not apply_patches(game, args.dry_run):
        return 1

    if args.dry_run:
        print("dry-run 结束，未写入任何文件。")
        return 0

    stamp = time.strftime("%Y%m%d_%H%M%S")
    print("备份到 reframework/patch_backup/%s" % stamp)
    backup(game, list(FILES.values()), stamp)
    write_patches(game, texts)

    if not install_condition(game):
        return 1
    if not merge_rules(game):
        return 1

    print("")
    print("完成。进游戏后：")
    print("  1. 打开差分管理器面板（默认 Home）")
    print("  2. 变身页 → 条件类型选「玩家血量 (百分比)」")
    print("  3. 开启变身，按需增删节点、改阈值、选预设")
    return 0


if __name__ == "__main__":
    sys.exit(main())
