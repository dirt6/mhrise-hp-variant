--[[
    hp_probe.lua  --  玩家血量探针 v5（怪物猎人崛起 / REFramework）

    v5：改成按 F8 手动记录，不用站着等。
        - 后台仍然分帧扫描全部数值字段（几帧内完成，不影响战斗）
        - 按 F8 立刻打一张快照，并对比上一张，列出变化的字段
        - 按键用 reframework:is_key_down（差分管理器自己也用这个，最可靠）

    使用：
      1. 覆盖 游戏目录/reframework/autorun/hp_probe.lua
      2. 启动游戏，接任务出发
      3. 进任务后等 3 秒（等扫描完成），满血按一次 F8
      4. 被怪打掉一截血，按 F8
      5. 吃药回血，按 F8
      6. 退出游戏，把 游戏目录/reframework/data/hp_probe.log 发我
    ]]

local LOG_PATH = "hp_probe.log"
local MAX_LINES = 6000
local SCAN_PER_FRAME = 10

local lines = {}
local last_addr = nil
local scan = nil
local field_values = {}
local last_values = nil
local last_tag = nil
local snap_count = 0
local f8_was_down = false

local function log(s)
    lines[#lines + 1] = s
    if #lines > MAX_LINES then table.remove(lines, 1) end
end

local function flush()
    local ok, f = pcall(io.open, LOG_PATH, "w")
    if not ok or not f then return end
    pcall(function()
        f:write(table.concat(lines, "\n"))
        f:write("\n")
        f:close()
    end)
end

-- ---------------------------------------------------------------- helpers

local function safe_call(obj, name, ...)
    if not obj then return nil end
    local ok, v = pcall(obj.call, obj, name, ...)
    if ok then return v end
    return nil
end

local function safe_field(obj, name)
    if not obj then return nil end
    local ok, v = pcall(obj.get_field, obj, name)
    if ok then return v end
    return nil
end

local function as_number(v)
    if type(v) == "number" then return v end
    if v == nil then return nil end
    local n = safe_field(v, "value__")
    if type(n) == "number" then return n end
    return nil
end

local function type_name_of(obj)
    if not obj then return "nil" end
    local ok, td = pcall(function() return obj:get_type_definition() end)
    if ok and td then
        local ok2, n = pcall(function() return td:get_full_name() end)
        if ok2 and n then return n end
    end
    return tostring(obj)
end

local function list_items(list)
    local out = {}
    if not list then return out end
    local ok = pcall(function()
        for _, item in ipairs(list) do out[#out + 1] = item end
    end)
    if ok and #out > 0 then return out end
    local n = 0
    local oks, size = pcall(function() return list:get_Size() end)
    if oks and type(size) == "number" then n = size end
    if n == 0 then
        local okc, c = pcall(function() return list:get_Count() end)
        if okc and type(c) == "number" then n = c end
    end
    for i = 0, n - 1 do
        local oki, item = pcall(function() return list:get_Item(i) end)
        if oki and item then out[#out + 1] = item end
    end
    return out
end

local function get_player()
    local pm = sdk.get_managed_singleton("snow.player.PlayerManager")
    if not pm then return nil end
    local player = safe_call(pm, "findMasterPlayer")
    if not player then player = safe_call(pm, "findMasterPlayer()") end
    if not player then
        local list = safe_field(pm, "PlayerList")
        if list then
            player = safe_call(list, "get_Item", 0)
            if not player then
                pcall(function()
                    for _, p in ipairs(list) do player = p; break end
                end)
            end
        end
    end
    return player
end

-- ---------------------------------------------------------------- 扫描

local SUB_OBJECTS = {
    "_RefDamageReceiver", "_commonParam", "_refPlayerData", "_PlayerUserDataCommon",
    "_PlayerUserDataLobbyCommon", "_RefPlayerMaterialCtrl", "_RefPlayerMotionCtrl",
    "_RefPlayerAction", "_RefAngleCtrl", "_RefPosCtrl"
}

local function collect_field_names(obj, prefix, entries)
    local ok, td = pcall(function() return obj:get_type_definition() end)
    if not ok or not td then return end
    local seen = {}
    local cur = td
    for _level = 0, 6 do
        if not cur then break end
        local okf, fields = pcall(function() return cur:get_fields() end)
        if okf then
            for _, f in ipairs(list_items(fields)) do
                local okn, name = pcall(function() return f:get_name() end)
                if okn and name and not seen[name] then
                    seen[name] = true
                    entries[#entries + 1] = { obj = obj, key = prefix .. name }
                end
            end
        end
        local okp, parent = pcall(function() return cur:get_parent_type() end)
        if not okp then break end
        cur = parent
    end
end

local function build_scan(player)
    local entries = {}
    collect_field_names(player, "", entries)
    local subs = {}
    for _, cname in ipairs(SUB_OBJECTS) do
        local sub = safe_field(player, cname)
        if sub ~= nil and type(sub) == "userdata" then
            subs[#subs + 1] = cname
            collect_field_names(sub, cname .. ".", entries)
        end
    end
    return { entries = entries, idx = 1, numeric = {}, index = {}, done = false, subs = subs }
end

local function tick_scan(player)
    for _ = 1, SCAN_PER_FRAME do
        local entry = scan.entries[scan.idx]
        if not entry then break end
        scan.idx = scan.idx + 1
        local field_name = entry.key:match("[^.]+$")
        local v = as_number(safe_field(entry.obj, field_name))
        if v ~= nil then
            scan.numeric[#scan.numeric + 1] = entry.key
            scan.index[entry.key] = { obj = entry.obj, name = field_name }
            field_values[entry.key] = v
        end
    end

    if scan.idx > #scan.entries then
        scan.done = true
        log("")
        log(string.format("### SCAN DONE: %d fields, %d numeric ###", #scan.entries, #scan.numeric))
        if #scan.subs > 0 then
            log("sub objects: " .. table.concat(scan.subs, ", "))
        end
        local keys = {}
        for k in pairs(field_values) do keys[#keys + 1] = k end
        table.sort(keys)
        log("--- ALL NUMERIC FIELDS ---")
        for _, k in ipairs(keys) do
            log(string.format("  %-52s = %s", k, tostring(field_values[k])))
        end
        log(">>> 扫描完成，现在可以按 F8 记录快照 <<<")
        last_values = {}
        for k, v in pairs(field_values) do last_values[k] = v end
        last_tag = "SCAN"
        flush()
    end
end

local function read_all(player)
    if not scan or not scan.done then return end
    for _, key in ipairs(scan.numeric) do
        local entry = scan.index[key]
        if entry then
            local v = as_number(safe_field(entry.obj, entry.name))
            if v ~= nil then field_values[key] = v end
        end
    end
end

-- ---------------------------------------------------------------- 快照

local function emit_snapshot(player)
    snap_count = snap_count + 1
    local tag = string.format("F8_%d@%s", snap_count, os.date("%H:%M:%S"))
    log("")
    log(string.format("=== SNAPSHOT %s  player=%s ===", tag, type_name_of(player)))

    if last_values then
        local changed = {}
        for k, v in pairs(field_values) do
            local old = last_values[k]
            if old == nil then
                changed[#changed + 1] = string.format("  NEW  %-52s = %s", k, tostring(v))
            elseif math.abs(v - old) > 1e-6 then
                changed[#changed + 1] = string.format("  %s %-52s %s -> %s",
                    v > old and "UP  " or "DOWN", k, tostring(old), tostring(v))
            end
        end
        table.sort(changed)
        log(string.format("--- CHANGED since %s (%d) ---", last_tag or "?", #changed))
        for _, line in ipairs(changed) do log(line) end
    end

    last_values = {}
    for k, v in pairs(field_values) do last_values[k] = v end
    last_tag = tag
    flush()
end

-- ---------------------------------------------------------------- main loop

re.on_frame(function()
    local ok, err = pcall(function()
        local player = get_player()
        if not player then return end

        local addr = tostring(player)
        if addr ~= last_addr then
            last_addr = addr
            log(string.format("[%s] player: %s  type=%s", os.date("%H:%M:%S"), addr, type_name_of(player)))
            scan = build_scan(player)
            field_values = {}
            last_values = nil
            last_tag = nil
            log(string.format("  scan entries: %d", #scan.entries))
            flush()
        end

        if not scan then return end
        if not scan.done then
            tick_scan(player)
            return
        end

        -- F8 = 0x77，边沿触发，按住不会连发
        local down_ok, down = pcall(function() return reframework:is_key_down(0x77) end)
        down = down_ok and down == true
        if down and not f8_was_down then
            read_all(player)
            emit_snapshot(player)
        end
        f8_was_down = down
    end)
    if not ok then
        log("frame error: " .. tostring(err))
        flush()
    end
end)
