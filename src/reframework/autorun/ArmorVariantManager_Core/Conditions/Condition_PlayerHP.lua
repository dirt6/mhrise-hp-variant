-- Condition_PlayerHP.lua
-- 玩家血量条件（本地玩家）
-- 与 Condition_MonsterHP 保持完全一致的模块接口，供 TransformManager 调用。
--
-- 语义：get_state() 返回当前生命值百分比（0~100），无玩家 / 场景未就绪时返回 nil。
--       evaluate() 按阈值升序取第一个满足的节点（HP <= threshold），
--       回血高于最高阈值时返回 nil，由差分管理器自动回退到基础预设。
--
-- 说明：死亡（HP = 0）不特判，会命中最低档并保持，符合「死亡保持最低档」的需求。

local M = {}
M.id = "player_hp"

-- 读取缓存：只缓存最近一次读到的原始值，供面板显示，不做时间节流。
-- 玩家血量是单对象反射读取，成本远低于怪物血量的逐怪 hook，每帧读没有问题。
local cached_raw = nil

-- ---------------------------------------------------------------------------
-- 底层工具
-- ---------------------------------------------------------------------------
local function safe_field(obj, name)
    if not obj then return nil end
    local ok, v = pcall(obj.get_field, obj, name)
    if ok then return v end
    return nil
end

local function safe_call(obj, name, ...)
    if not obj then return nil end
    local ok, v = pcall(obj.call, obj, name, ...)
    if ok then return v end
    return nil
end

-- float / int / enum -> number
local function as_number(v)
    if type(v) == "number" then return v end
    if v == nil then return nil end
    local n = safe_field(v, "value__")
    if type(n) == "number" then return n end
    return nil
end

-- 在一组常见字段名里找 (current, max)
-- 探针确认后，把真正命中的字段放到列表最前面即可（也可只留一个）。
-- 注意：字段名区分大小写，且必须与游戏内的反射名一致。
local CURRENT_NAMES = {
    "_Health", "Health", "<Health>k__BackingField",
    "_CurrentHealth", "CurrentHealth", "_Hp", "Hp", "HP",
    "_Vital", "HealthValue", "_HealthValue"
}
local MAX_NAMES = {
    "_MaxHealth", "MaxHealth", "<MaxHealth>k__BackingField",
    "_MaxHp", "MaxHp", "MaxHP", "_HealthMax",
    "_MaxVital", "MaxHealthValue", "_MaxHealthValue"
}
-- player 上可能挂着真正存血量的子对象
local CONTAINER_NAMES = {
    "_CharacterContext", "_Context", "_PlayerStatus", "_HunterStatus",
    "_Vital", "_VitalInfo", "_Health", "_Status"
}

local function read_pair(obj)
    if not obj then return nil, nil end
    local cur, max
    for _, name in ipairs(CURRENT_NAMES) do
        cur = as_number(safe_field(obj, name))
        if cur ~= nil then break end
    end
    if cur == nil then return nil, nil end
    for _, name in ipairs(MAX_NAMES) do
        max = as_number(safe_field(obj, name))
        if max ~= nil then break end
    end
    return cur, max
end

local function read_player_hp()
    local pm = sdk.get_managed_singleton("snow.player.PlayerManager")
    if not pm then return nil end

    local player = safe_call(pm, "findMasterPlayer")
    if not player then player = safe_call(pm, "findMasterPlayer()") end
    if not player then
        local list = safe_field(pm, "PlayerList")
        if list then
            player = safe_call(list, "get_Item", 0)
            if not player then
                local ok, first = pcall(function()
                    for _, p in ipairs(list) do return p end
                end)
                if ok then player = first end
            end
        end
    end
    if not player then return nil end

    -- 崛起实机确认的路径（hp_probe 日志）：
    --   当前血量 = player._refPlayerData._r_Vital   （Int32，150 -> 57 -> 0 -> 166 实测）
    --   最大血量 = player:getVitalMax()             （据点 100，任务中 158）
    local data = safe_field(player, "_refPlayerData")
    local cur = as_number(safe_field(data, "_r_Vital"))
    if cur == nil then cur = as_number(safe_field(player, "_r_Vital")) end

    if cur ~= nil then
        local max = as_number(safe_call(player, "getVitalMax"))
        if max == nil or max <= 0 then
            max = as_number(safe_field(data, "_vitalMax"))
        end
        if max == nil or max <= 0 then
            max = as_number(safe_field(data, "_vitalKeep"))
        end
        if max == nil or max <= 0 then
            return cur, math.max(cur, 100)
        end
        return cur, max
    end

    -- 兜底：旧候选字段（万一以后版本改了结构）
    local cur2, max2 = read_pair(player)
    if cur2 == nil then
        for _, name in ipairs(CONTAINER_NAMES) do
            local sub = safe_field(player, name)
            if sub ~= nil and type(sub) == "userdata" then
                cur2, max2 = read_pair(sub)
                if cur2 ~= nil then break end
            end
        end
    end
    if cur2 == nil then return nil end
    if max2 == nil or max2 <= 0 then
        return cur2, math.max(cur2, 100)
    end
    return cur2, max2
end

-- ---------------------------------------------------------------------------
-- 对外接口（与 Condition_MonsterHP 一致）
-- ---------------------------------------------------------------------------

-- 玩家血量不需要 hook 任何高频 update，保留空实现只为接口对称
function M.set_tracking(_) end
function M.is_tracking() return true end

function M.get_state()
    local cur, max = read_player_hp()
    if cur == nil or not max or max <= 0 then
        cached_raw = nil
        return nil
    end
    cached_raw = { current = cur, max = max }
    local percent = (cur / max) * 100
    if percent < 0 then percent = 0 end
    if percent > 100 then percent = 100 end
    return percent
end

function M.get_raw()
    M.get_state()
    return cached_raw
end

function M.evaluate(config, _character, _char_addr, _player)
    local percent = M.get_state()
    if percent == nil then return nil, nil end

    local rules = config.player_hp_transform_rules
    if not rules or #rules == 0 then return nil, percent end

    -- 与怪物血量条件一致：阈值升序，取第一个满足的节点（最严格的一档）
    local sorted = {}
    for _, r in ipairs(rules) do table.insert(sorted, r) end
    table.sort(sorted, function(a, b)
        return (tonumber(a.threshold) or 0) < (tonumber(b.threshold) or 0)
    end)
    for _, r in ipairs(sorted) do
        local threshold = tonumber(r.threshold)
        if threshold and percent <= threshold then
            return r, percent
        end
    end
    return nil, percent
end

function M.has_getter() return true end

return M
