--[[
    RoNVoicePTBR - Main UE4SS entry point
    Registers 70 virtual keybinds (F13-F24 with none/Shift/Ctrl/Alt/Ctrl+Shift/Alt+Shift modifiers)
    for Brazilian Portuguese voice commands sent by the external Python app.
    Keymap contract: voice_app/commands_ptbr.json (checked by tests/test_keymap_sync.py).
]]

local commands = require("commands")

local function run_safe(fn)
    if type(ExecuteInGameThread) == "function" then
        ExecuteInGameThread(function()
            local ok, err = pcall(fn)
            if not ok then
                print(string.format("[RoNVoicePTBR] [ERROR] %s\n", tostring(err)))
            end
        end)
    else
        local ok, err = pcall(fn)
        if not ok then
            print(string.format("[RoNVoicePTBR] [ERROR] %s\n", tostring(err)))
        end
    end
end

-- Team selection
RegisterKeyBind(Key.F13, function() run_safe(function() commands.select_team(commands.Team.GOLD) end) end) -- F13
RegisterKeyBind(Key.F14, function() run_safe(function() commands.select_team(commands.Team.BLUE) end) end) -- F14
RegisterKeyBind(Key.F15, function() run_safe(function() commands.select_team(commands.Team.RED) end) end) -- F15

-- Commands (entry id == handler name in the commands module)
RegisterKeyBind(Key.F16, function() run_safe(commands.fall_in) end) -- F16
RegisterKeyBind(Key.F17, function() run_safe(commands.hold) end) -- F17
RegisterKeyBind(Key.F18, function() run_safe(commands.move_to) end) -- F18
RegisterKeyBind(Key.F19, function() run_safe(commands.cover) end) -- F19
RegisterKeyBind(Key.F20, function() run_safe(commands.stack_up) end) -- F20
RegisterKeyBind(Key.F21, function() run_safe(commands.check_traps) end) -- F21
RegisterKeyBind(Key.F22, function() run_safe(commands.disarm_trap) end) -- F22
RegisterKeyBind(Key.F23, function() run_safe(commands.pick_lock) end) -- F23
RegisterKeyBind(Key.F24, function() run_safe(commands.wedge_door) end) -- F24
RegisterKeyBind(Key.F13, { ModifierKey.SHIFT }, function() run_safe(commands.breach_clear) end) -- Shift+F13
RegisterKeyBind(Key.F14, { ModifierKey.SHIFT }, function() run_safe(commands.breach_flash) end) -- Shift+F14
RegisterKeyBind(Key.F15, { ModifierKey.SHIFT }, function() run_safe(commands.breach_gas) end) -- Shift+F15
RegisterKeyBind(Key.F16, { ModifierKey.SHIFT }, function() run_safe(commands.breach_c2_flash) end) -- Shift+F16
RegisterKeyBind(Key.F17, { ModifierKey.SHIFT }, function() run_safe(commands.breach_shotgun_flash) end) -- Shift+F17
RegisterKeyBind(Key.F18, { ModifierKey.SHIFT }, function() run_safe(commands.deploy_flash) end) -- Shift+F18
RegisterKeyBind(Key.F19, { ModifierKey.SHIFT }, function() run_safe(commands.deploy_gas) end) -- Shift+F19
RegisterKeyBind(Key.F20, { ModifierKey.SHIFT }, function() run_safe(commands.deploy_stinger) end) -- Shift+F20
RegisterKeyBind(Key.F21, { ModifierKey.SHIFT }, function() run_safe(commands.restrain) end) -- Shift+F21
RegisterKeyBind(Key.F22, { ModifierKey.SHIFT }, function() run_safe(commands.search_secure) end) -- Shift+F22
RegisterKeyBind(Key.F23, { ModifierKey.SHIFT }, function() run_safe(commands.breach_stinger) end) -- Shift+F23
RegisterKeyBind(Key.F24, { ModifierKey.SHIFT }, function() run_safe(commands.yell_compliance) end) -- Shift+F24
RegisterKeyBind(Key.F13, { ModifierKey.CONTROL }, function() run_safe(commands.open_door) end) -- Ctrl+F13
RegisterKeyBind(Key.F14, { ModifierKey.CONTROL }, function() run_safe(commands.close_door) end) -- Ctrl+F14
RegisterKeyBind(Key.F15, { ModifierKey.CONTROL }, function() run_safe(commands.mirror_door) end) -- Ctrl+F15
RegisterKeyBind(Key.F16, { ModifierKey.CONTROL }, function() run_safe(commands.check_contacts) end) -- Ctrl+F16
RegisterKeyBind(Key.F17, { ModifierKey.CONTROL }, function() run_safe(commands.remove_wedge) end) -- Ctrl+F17
RegisterKeyBind(Key.F18, { ModifierKey.CONTROL }, function() run_safe(commands.disarm_standalone_trap) end) -- Ctrl+F18
RegisterKeyBind(Key.F19, { ModifierKey.CONTROL }, function() run_safe(commands.breach_ram) end) -- Ctrl+F19
RegisterKeyBind(Key.F20, { ModifierKey.CONTROL }, function() run_safe(commands.breach_ram_flash) end) -- Ctrl+F20
RegisterKeyBind(Key.F21, { ModifierKey.CONTROL }, function() run_safe(commands.breach_c2) end) -- Ctrl+F21
RegisterKeyBind(Key.F22, { ModifierKey.CONTROL }, function() run_safe(commands.breach_c2_stinger) end) -- Ctrl+F22
RegisterKeyBind(Key.F23, { ModifierKey.CONTROL }, function() run_safe(commands.breach_c2_gas) end) -- Ctrl+F23
RegisterKeyBind(Key.F24, { ModifierKey.CONTROL }, function() run_safe(commands.breach_shotgun) end) -- Ctrl+F24
RegisterKeyBind(Key.F13, { ModifierKey.ALT }, function() run_safe(commands.breach_shotgun_stinger) end) -- Alt+F13
RegisterKeyBind(Key.F14, { ModifierKey.ALT }, function() run_safe(commands.breach_open_flash) end) -- Alt+F14
RegisterKeyBind(Key.F15, { ModifierKey.ALT }, function() run_safe(commands.stack_up_left) end) -- Alt+F15
RegisterKeyBind(Key.F16, { ModifierKey.ALT }, function() run_safe(commands.stack_up_right) end) -- Alt+F16
RegisterKeyBind(Key.F17, { ModifierKey.ALT }, function() run_safe(commands.stack_up_split) end) -- Alt+F17
RegisterKeyBind(Key.F18, { ModifierKey.ALT }, function() run_safe(commands.fall_in_diamond) end) -- Alt+F18
RegisterKeyBind(Key.F19, { ModifierKey.ALT }, function() run_safe(commands.fall_in_wedge) end) -- Alt+F19
RegisterKeyBind(Key.F20, { ModifierKey.ALT }, function() run_safe(commands.collect_evidence) end) -- Alt+F20
RegisterKeyBind(Key.F21, { ModifierKey.ALT }, function() run_safe(commands.report_target) end) -- Alt+F21
RegisterKeyBind(Key.F22, { ModifierKey.ALT }, function() run_safe(commands.drop_chemlight) end) -- Alt+F22
RegisterKeyBind(Key.F23, { ModifierKey.ALT }, function() run_safe(commands.deploy_shield) end) -- Alt+F23
RegisterKeyBind(Key.F24, { ModifierKey.ALT }, function() run_safe(commands.turn_around) end) -- Alt+F24
RegisterKeyBind(Key.F13, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.execute_queued) end) -- Ctrl+Shift+F13
RegisterKeyBind(Key.F14, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.clear_queued) end) -- Ctrl+Shift+F14
RegisterKeyBind(Key.F15, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.deploy_taser) end) -- Ctrl+Shift+F15
RegisterKeyBind(Key.F16, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.deploy_pepperspray) end) -- Ctrl+Shift+F16
RegisterKeyBind(Key.F17, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.deploy_pepperball) end) -- Ctrl+Shift+F17
RegisterKeyBind(Key.F18, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.deploy_beanbag) end) -- Ctrl+Shift+F18
RegisterKeyBind(Key.F19, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.melee_target) end) -- Ctrl+Shift+F19
RegisterKeyBind(Key.F20, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.scan_slice) end) -- Ctrl+Shift+F20
RegisterKeyBind(Key.F21, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.scan_snap) end) -- Ctrl+Shift+F21
RegisterKeyBind(Key.F22, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.holster_shield) end) -- Ctrl+Shift+F22
RegisterKeyBind(Key.F23, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.search_secure_room) end) -- Ctrl+Shift+F23
RegisterKeyBind(Key.F24, { ModifierKey.CONTROL, ModifierKey.SHIFT }, function() run_safe(commands.move_to_exit) end) -- Ctrl+Shift+F24
RegisterKeyBind(Key.F13, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_kick) end) -- Alt+Shift+F13
RegisterKeyBind(Key.F14, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_kick_flash) end) -- Alt+Shift+F14
RegisterKeyBind(Key.F15, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_kick_stinger) end) -- Alt+Shift+F15
RegisterKeyBind(Key.F16, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_kick_gas) end) -- Alt+Shift+F16
RegisterKeyBind(Key.F17, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_ram_stinger) end) -- Alt+Shift+F17
RegisterKeyBind(Key.F18, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_ram_gas) end) -- Alt+Shift+F18
RegisterKeyBind(Key.F19, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_shotgun_gas) end) -- Alt+Shift+F19
RegisterKeyBind(Key.F20, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_leader) end) -- Alt+Shift+F20
RegisterKeyBind(Key.F21, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_open_stinger) end) -- Alt+Shift+F21
RegisterKeyBind(Key.F22, { ModifierKey.ALT, ModifierKey.SHIFT }, function() run_safe(commands.breach_open_gas) end) -- Alt+Shift+F22

-- Crash-safe direct IPC poller (%TEMP%\ron_voice_cmd.txt):
-- Never uses NotifyOnNewObject or ExecuteInGameThread during UE4SS early boot.
-- Waits ~3s (60 ticks * 50ms) before polling, and only calls ExecuteInGameThread
-- when ron_voice_cmd.txt actually exists and is consumed.
if type(LoopAsync) == "function" then
    local boot_ticks = 0
    local armed_logged = false
    LoopAsync(50, function()
        if boot_ticks < 60 then
            boot_ticks = boot_ticks + 1
            return false
        end
        if not armed_logged then
            armed_logged = true
            print("[RoNVoicePTBR] Direct IPC poller armed.\n")
        end
        local ok_read, content = pcall(commands.consume_direct_commands)
        if ok_read and content ~= nil then
            run_safe(function()
                commands.execute_direct_commands(content)
            end)
        end
        return false
    end)
end

print("[RoNVoicePTBR] Loaded 70 voice-command keybinds (F13-F24 + Shift/Ctrl/Alt/Ctrl+Shift/Alt+Shift) + crash-safe direct IPC.\n")
