--[[
    RoNVoicePTBR - Command execution helpers for Ready or Not (UE 5.3.2 / UE4SS)
    Uses Ready or Not (Boiling Point) SWATManager UFunction signatures, team IDs,
    door/context resolution and grenade Blueprint class paths. Every UObject /
    UFunction call is wrapped in pcall with [RoNVoicePTBR] logging.

    Each handler below is named exactly like its entry id in voice_app/commands_ptbr.json
    and is bound in main.lua (50 keybinds).
]]

local M = {}

local ok_helpers, UEHelpers = pcall(require, "UEHelpers")
if not ok_helpers then
    UEHelpers = nil
end

-- Verified Ready or Not SWAT Team IDs
M.Team = {
    GOLD = 5,
    BLUE = 2,
    RED  = 1,
}

M.TeamNames = {
    [5] = "Gold",
    [2] = "Blue",
    [1] = "Red",
}

-- BreachType enum values for GiveBreachAndClearCommand
M.BreachType = {
    DEFAULT          = 1, -- Standard (used with nil grenade, CS Gas or Stinger)
    BREACH_FLASHBANG = 2, -- Breach + Flashbang
    KICK             = 3,
    SHOTGUN          = 4, -- Shotgun breach
    RAM              = 5, -- Battering ram
    C2               = 6, -- C2 explosive breach
    LEADER           = 7, -- Leader opens the door
}

-- GiveStackUpCommand style
M.StackStyle = {
    AUTO  = 0,
    SPLIT = 1,
    LEFT  = 2,
    RIGHT = 3,
}

-- GiveScanDoorCommand method (Optiwand)
M.ScanMethod = {
    SLIDE = 0,
    SLICE = 1,
    SNAP  = 2,
}

-- EItemCategory values for GiveDeployNonLethalItemAtTargetCommand & holster shield
M.ItemCategory = {
    NONE       = 0,
    PRIMARY    = 1,
    OC_SPRAY   = 6,
    BEANBAG    = 16,
    TASER      = 17,
    PEPPERBALL = 18,
}

-- Fall In formation argument (1 = default follow, others are best-effort)
M.Formation = {
    DEFAULT = 1,
    DIAMOND = 2,
    WEDGE   = 3,
}

-- Logical grenade identifiers mapped to Ready or Not Blueprint class paths
M.GrenadeType = {
    NONE      = "none",
    FLASHBANG = "flashbang",
    STINGER   = "stinger",
    CS_GAS    = "cs_gas",
}

M.GrenadeClassPaths = {
    flashbang = "/Game/Blueprints/Items/WeaponsRevised/Grenade_Flashbang_V2.Grenade_Flashbang_V2_C",
    cs_gas    = "/Game/Blueprints/Items/WeaponsRevised/Grenade_CSGas_V2.Grenade_CSGas_V2_C",
    stinger   = "/Game/Blueprints/Items/WeaponsRevised/Grenade_Stinger_V2.Grenade_Stinger_V2_C",
}

-- Currently selected SWAT team (defaults to Gold = 5)
M.active_team = M.Team.GOLD

-- Per-team queue arming timestamps and pending queued orders ("ao meu comando")
M.queue_armed_until = {}
M.queued_orders = {}
local executing_queue = false
local context_override = nil

-- Module-level caches (always revalidated with is_valid and world check before reuse)
local cached_manager = nil
local cached_widget = nil
local cached_world = nil
local last_widget_team = nil

function M.reset_caches()
    cached_manager = nil
    cached_widget = nil
    cached_world = nil
    last_widget_team = nil
end

local function log_info(msg)
    print(string.format("[RoNVoicePTBR] %s\n", tostring(msg)))
end

local function log_warn(msg)
    print(string.format("[RoNVoicePTBR] [WARN] %s\n", tostring(msg)))
end

local function log_err(msg)
    print(string.format("[RoNVoicePTBR] [ERROR] %s\n", tostring(msg)))
end

local function is_valid(obj)
    if obj == nil then
        return false
    end
    local ok, valid = pcall(function()
        if type(obj.IsValid) == "function" or obj.IsValid ~= nil then
            return obj:IsValid()
        end
        return true
    end)
    return ok and valid == true
end

local function safe_get(obj, prop)
    if not is_valid(obj) then
        return nil
    end
    local ok, val = pcall(function()
        return obj[prop]
    end)
    if ok then
        return val
    end
    return nil
end

local function find_first_valid(class_names)
    for _, name in ipairs(class_names) do
        local ok, obj = pcall(FindFirstOf, name)
        if ok and is_valid(obj) then
            return obj
        end
    end
    return nil
end

function M.get_player_controller()
    if UEHelpers and type(UEHelpers.GetPlayerController) == "function" then
        local ok, pc = pcall(UEHelpers.GetPlayerController)
        if ok and is_valid(pc) then
            return pc
        end
    end
    return find_first_valid({ "ReadyOrNotPlayerController", "PlayerController" })
end

function M.get_pawn(pc)
    pc = pc or M.get_player_controller()
    if not is_valid(pc) then
        return nil
    end
    local pawn = safe_get(pc, "AcknowledgedPawn")
    if is_valid(pawn) then
        return pawn
    end
    pawn = safe_get(pc, "Pawn")
    if is_valid(pawn) then
        return pawn
    end
    return nil
end

local function check_world_cache(obj)
    if not is_valid(obj) then
        return
    end
    local ok_w, world = pcall(function()
        return obj:GetWorld()
    end)
    if ok_w and is_valid(world) then
        if cached_world ~= nil and cached_world ~= world then
            M.reset_caches()
        end
        cached_world = world
    end
end

local function notify_hud(msg)
    -- No-op: PC Menu + LSPD Tablet handle visual confirmation without ClientMessage RPCs on UE5 GameThread
    return
end

function M.get_swat_command_widget(pawn)
    pawn = pawn or M.get_pawn()
    check_world_cache(pawn)
    if is_valid(pawn) then
        local widget = safe_get(pawn, "SwatCommandWidget")
        if is_valid(widget) then
            cached_widget = widget
            return widget
        end
    end
    if is_valid(cached_widget) then
        return cached_widget
    end
    cached_widget = find_first_valid({ "SwatCommandWidget", "UW_SwatCommand_C" })
    return cached_widget
end

function M.get_swat_manager()
    local pawn = M.get_pawn()
    check_world_cache(pawn)
    if is_valid(cached_manager) then
        return cached_manager
    end
    cached_manager = find_first_valid({ "SWATManager", "Class /Script/ReadyOrNot.SWATManager" })
    return cached_manager
end

local function is_door_actor(actor)
    if not is_valid(actor) then
        return false
    end
    local ok_isa, isa = pcall(function()
        return actor:IsA("/Script/ReadyOrNot.Door")
    end)
    if ok_isa and isa then
        return true
    end
    local ok_name, full_name = pcall(function()
        return actor:GetFullName()
    end)
    if ok_name and type(full_name) == "string" then
        -- Name fallback, excluding frames/jams/doorways that are not interactable doors
        if string.find(full_name, "DoorFrame") ~= nil then
            return false
        end
        if string.find(full_name, "DoorJam") ~= nil then
            return false
        end
        if string.find(full_name, "Doorway") ~= nil then
            return false
        end
        if string.find(full_name, "Outdoor") ~= nil then
            return false
        end
        return string.find(full_name, "Door") ~= nil
    end
    return false
end

local function resolve_grenade_class(grenade_type)
    if grenade_type == nil or grenade_type == M.GrenadeType.NONE then
        return nil
    end
    local path = M.GrenadeClassPaths[grenade_type]
    if not path then
        log_warn(string.format("Unknown grenade type: %s", tostring(grenade_type)))
        return nil
    end
    local ok, cls = pcall(StaticFindObject, path)
    if ok and is_valid(cls) then
        return cls
    end
    log_warn(string.format("Grenade class not loaded/found: %s", path))
    return nil
end

--- Reads ContextualData.Location, rejecting the {0,0,0} "unset" origin bug
--- (only rejected when X, Y and Z are all zero; axis-aligned points are valid).
local function location_from_struct(ctx_data)
    if ctx_data == nil then
        return nil
    end
    local ok_loc, loc = pcall(function()
        return ctx_data.Location
    end)
    if not ok_loc then
        return nil
    end
    if loc == nil then
        return nil
    end
    local ok_xyz, x, y, z = pcall(function()
        return loc.X, loc.Y, loc.Z
    end)
    if not ok_xyz then
        return nil
    end
    if x == nil then
        return nil
    end
    if x == 0 and y == 0 and z == 0 then
        return nil
    end
    return loc
end

--- Resolves LastContextActor, door actor and ContextualData.Location from
--- Pawn.SwatCommandWidget (with fallback to forward vector for grenades).
function M.resolve_context(widget, pawn)
    if context_override ~= nil then
        return context_override
    end
    pawn = pawn or M.get_pawn()
    widget = widget or M.get_swat_command_widget(pawn)

    local actor = nil
    local location = nil

    if is_valid(widget) then
        local candidate = safe_get(widget, "LastContextActor")
        if is_valid(candidate) then
            actor = candidate
        end

        -- ContextualData1 (Boiling Point) -> ContextualData -> ContextualData2 fallback
        for _, field_name in ipairs({ "ContextualData1", "ContextualData", "ContextualData2" }) do
            local loc = location_from_struct(safe_get(widget, field_name))
            if loc ~= nil then
                location = loc
                break
            end
        end
    end

    local fallback_location = location
    if fallback_location == nil and is_valid(pawn) then
        local ok_fb, fb = pcall(function()
            local origin = pawn:K2_GetActorLocation()
            local forward = pawn:GetActorForwardVector()
            return {
                X = origin.X + forward.X * 250.0,
                Y = origin.Y + forward.Y * 250.0,
                Z = origin.Z + forward.Z * 250.0,
            }
        end)
        if ok_fb and fb ~= nil then
            fallback_location = fb
        end
    end

    local door_ok = is_door_actor(actor)
    local door = nil
    if door_ok then
        door = actor
    end
    return {
        actor = actor,
        door = door,
        location = location,
        grenade_location = fallback_location,
        has_actor = is_valid(actor),
        has_door = door_ok,
        has_location = (location ~= nil),
        has_grenade_location = (fallback_location ~= nil),
    }
end

--- Safely invokes a UFunction on a UObject with pcall and clear logging.
local function safe_call(obj, fn_name, ...)
    if not is_valid(obj) then
        log_warn(string.format("Cannot call %s: target object is invalid or missing.", fn_name))
        return false
    end

    local fn = safe_get(obj, fn_name)
    if fn == nil then
        log_warn(string.format("Function %s not found on target object.", fn_name))
        return false
    end

    local n = select("#", ...)
    local args = { ... }
    local ok, err = pcall(function()
        return obj[fn_name](obj, table.unpack(args, 1, n))
    end)

    if not ok then
        log_err(string.format("Call to %s failed: %s", fn_name, tostring(err)))
        return false
    end

    return true
end

--- Calls fn_name trying each argument list in order (newest signature first).
local function call_variants(obj, fn_name, variants)
    for _, args in ipairs(variants) do
        if safe_call(obj, fn_name, table.unpack(args, 1, args.n)) then
            return true
        end
    end
    return false
end

local function get_mgr_and_pawn(cmd_name)
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        log_warn(string.format("%s skipped: SWATManager not found.", cmd_name))
        return nil, nil
    end
    local pawn = M.get_pawn()
    if not is_valid(pawn) then
        log_warn(string.format("%s skipped: AcknowledgedPawn not found.", cmd_name))
        return nil, nil
    end
    return mgr, pawn
end

local function pawn_vectors(pawn)
    local ok, origin, up, forward = pcall(function()
        return pawn:K2_GetActorLocation(), pawn:GetActorUpVector(), pawn:GetActorForwardVector()
    end)
    if not ok or origin == nil then
        return nil, nil, nil
    end
    return origin, up, forward
end

--- Keeps M.active_team in sync with the vanilla widget (Z+1/2/3 team switches)
--- only when ActiveTeamType actually changed since the last read.
local function sync_active_team()
    local widget = M.get_swat_command_widget()
    if is_valid(widget) then
        local team = safe_get(widget, "ActiveTeamType")
        if type(team) == "number" and M.TeamNames[team] ~= nil then
            if team ~= last_widget_team then
                last_widget_team = team
                M.active_team = team
            end
        end
    end
    return M.active_team
end

local function team_name()
    return M.TeamNames[M.active_team] or tostring(M.active_team)
end

--- If the active team was just armed via Hold ("ao meu comando"), snapshots the
--- current door/location/target context, optionally stacks the team on the door,
--- and enqueues `fn` to run when `M.execute_queued()` ("executa") is called.
local function maybe_enqueue(label, is_door_cmd, fn)
    if executing_queue then
        return false
    end
    sync_active_team()
    local team = M.active_team
    local armed_until = M.queue_armed_until[team]
    if armed_until == nil or os.clock() > armed_until then
        return false
    end
    M.queue_armed_until[team] = nil

    local pawn = M.get_pawn()
    local captured_ctx = M.resolve_context(nil, pawn)
    if is_door_cmd and not captured_ctx.has_door then
        log_warn(string.format("Queue %s skipped: valid Door context actor not found.", tostring(label)))
        return true
    end

    if is_door_cmd and captured_ctx.has_door then
        local mgr = M.get_swat_manager()
        local origin, up = pawn_vectors(pawn)
        if is_valid(mgr) and origin ~= nil and up ~= nil then
            safe_call(mgr, "GiveStackUpCommand", captured_ctx.door, team, origin, up, true, M.StackStyle.AUTO)
        end
    end

    M.queued_orders[team] = {
        team = team,
        label = label,
        ctx = captured_ctx,
        fn = fn,
    }
    log_info(string.format("Queued [%s] -> %s (aguardando 'Executa')", tostring(label), team_name()))
    notify_hud(string.format("Fila [%s] -> %s", tostring(label), team_name()))
    return true
end

---------------------------------------------------------------------------
-- Team selection (F13 - F15)
---------------------------------------------------------------------------

function M.select_team(team_id)
    if M.TeamNames[team_id] == nil then
        log_warn(string.format("Unknown team id: %s", tostring(team_id)))
        return false
    end

    M.active_team = team_id
    local name = M.TeamNames[team_id]

    local widget = M.get_swat_command_widget()
    if is_valid(widget) then
        pcall(function()
            widget.ActiveTeamType = team_id
        end)
        local w_team = safe_get(widget, "ActiveTeamType")
        if type(w_team) == "number" and M.TeamNames[w_team] ~= nil then
            last_widget_team = w_team
        else
            last_widget_team = team_id
        end
    else
        last_widget_team = team_id
    end

    log_info(string.format("Active SWAT team set to %s (%d)", name, team_id))
    notify_hud(string.format("Equipe: %s", name))
    return true
end

---------------------------------------------------------------------------
-- Generic door command: (door, team, location[, extra...])
---------------------------------------------------------------------------

local function safe_call_door(cmd_name, label, with_normal, extra)
    if maybe_enqueue(label, true, function()
        return safe_call_door(cmd_name, label, with_normal, extra)
    end) then
        return true
    end
    local mgr, pawn = get_mgr_and_pawn(cmd_name)
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_door then
        log_warn(string.format("%s skipped: valid Door context actor not found.", cmd_name))
        return false
    end
    local origin, up, forward = pawn_vectors(pawn)
    if origin == nil then
        log_warn(string.format("%s skipped: failed to read pawn location.", cmd_name))
        return false
    end
    sync_active_team()
    local ok
    if with_normal then
        ok = safe_call(mgr, cmd_name, ctx.door, M.active_team, origin, forward or up)
    elseif extra ~= nil then
        ok = safe_call(mgr, cmd_name, ctx.door, M.active_team, origin, extra)
    else
        ok = safe_call(mgr, cmd_name, ctx.door, M.active_team, origin)
    end
    if ok then log_info(string.format("%s -> %s", label, team_name())) end
    return ok
end

---------------------------------------------------------------------------
-- Movement
---------------------------------------------------------------------------

local function fall_in_with(formation, label)
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        log_warn("GiveFallInCommand skipped: SWATManager not found.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveFallInCommand", M.active_team, formation)
    if ok then log_info(string.format("%s -> %s", label, team_name())) end
    return ok
end

function M.fall_in()
    return fall_in_with(M.Formation.DEFAULT, "Fall In")
end

function M.fall_in_diamond()
    return fall_in_with(M.Formation.DIAMOND, "Fall In Diamond")
end

function M.fall_in_wedge()
    return fall_in_with(M.Formation.WEDGE, "Fall In Wedge")
end

function M.hold()
    local mgr = M.get_swat_manager()
    sync_active_team()
    M.queue_armed_until[M.active_team] = os.clock() + 0.35
    if not is_valid(mgr) then
        log_warn("GiveHoldCommand skipped: SWATManager not found.")
        return false
    end
    local ok = safe_call(mgr, "GiveHoldCommand", M.active_team)
    if ok then log_info(string.format("Hold -> %s", team_name())) end
    return ok
end

function M.move_to()
    if maybe_enqueue("Move To", false, function()
        return M.move_to()
    end) then
        return true
    end
    local mgr, pawn = get_mgr_and_pawn("GiveMoveCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_location then
        log_warn("GiveMoveCommand skipped: ContextualData.Location is missing or zero-origin.")
        return false
    end
    sync_active_team()
    local ok_rot, rotation = pcall(function() return pawn:K2_GetActorRotation() end)
    local ok, err = pcall(function()
        return mgr:GiveMoveCommand(M.active_team, ctx.location, rotation)
    end)
    if not ok then
        ok, err = pcall(function()
            return mgr:GiveMoveCommand(M.active_team, ctx.location, nil)
        end)
    end
    if not ok then
        log_err(string.format("Call to GiveMoveCommand failed (rotation_ok=%s): %s", tostring(ok_rot), tostring(err)))
    end
    if ok then log_info(string.format("Move To -> %s", team_name())) end
    return ok
end

function M.cover()
    if maybe_enqueue("Cover Area", false, function()
        return M.cover()
    end) then
        return true
    end
    local mgr, pawn = get_mgr_and_pawn("GiveCoverAreaCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_location then
        log_warn("GiveCoverAreaCommand skipped: ContextualData.Location is missing or zero-origin.")
        return false
    end
    sync_active_team()
    local ok, err = pcall(function()
        return mgr:GiveCoverAreaCommand(M.active_team, ctx.location)
    end)
    if not ok then
        log_err(string.format("Call to GiveCoverAreaCommand failed: %s", tostring(err)))
    end
    if ok then log_info(string.format("Cover Area -> %s", team_name())) end
    return ok
end

function M.turn_around()
    local mgr, pawn = get_mgr_and_pawn("GiveCoverAreaCommand")
    if not mgr then return false end
    local origin, _, forward = pawn_vectors(pawn)
    if origin == nil or forward == nil then
        log_warn("Turn Around skipped: failed to read pawn location/forward vector.")
        return false
    end
    local ok_back, behind = pcall(function()
        return {
            X = origin.X - forward.X * 300.0,
            Y = origin.Y - forward.Y * 300.0,
            Z = origin.Z,
        }
    end)
    if not ok_back or behind == nil then
        log_warn("Turn Around skipped: failed to compute rear location.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveCoverAreaCommand", M.active_team, behind)
    if ok then log_info(string.format("Turn Around (cover rear) -> %s", team_name())) end
    return ok
end

local function stack_up_with(style, label)
    local mgr, pawn = get_mgr_and_pawn("GiveStackUpCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_door then
        log_warn("GiveStackUpCommand skipped: valid Door context actor not found.")
        return false
    end
    local origin, up = pawn_vectors(pawn)
    if origin == nil or up == nil then
        log_warn("GiveStackUpCommand skipped: failed to read pawn location/up vector.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveStackUpCommand", ctx.door, M.active_team, origin, up, true, style)
    if ok then log_info(string.format("%s -> %s", label, team_name())) end
    return ok
end

function M.stack_up()
    return stack_up_with(M.StackStyle.AUTO, "Stack Up")
end

function M.stack_up_left()
    return stack_up_with(M.StackStyle.LEFT, "Stack Up Left")
end

function M.stack_up_right()
    return stack_up_with(M.StackStyle.RIGHT, "Stack Up Right")
end

function M.stack_up_split()
    return stack_up_with(M.StackStyle.SPLIT, "Stack Up Split")
end

---------------------------------------------------------------------------
-- Door utilities
---------------------------------------------------------------------------

function M.check_traps()
    local mgr, pawn = get_mgr_and_pawn("GiveCheckForTrapsCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_door then
        log_warn("GiveCheckForTrapsCommand skipped: valid Door context actor not found.")
        return false
    end
    local origin, up = pawn_vectors(pawn)
    if origin == nil or up == nil then
        log_warn("GiveCheckForTrapsCommand skipped: failed to read pawn location/up vector.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveCheckForTrapsCommand", ctx.door, M.active_team, origin, up)
    if ok then log_info(string.format("Check For Traps -> %s", team_name())) end
    return ok
end

function M.disarm_trap()
    return safe_call_door("GiveDisarmTrapOnDoorCommand", "Disarm Trap", false)
end

function M.pick_lock()
    return safe_call_door("GivePickLockCommand", "Pick Lock", false)
end

function M.wedge_door()
    local mgr, pawn = get_mgr_and_pawn("GiveWedgeDoorCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_door then
        log_warn("GiveWedgeDoorCommand skipped: valid Door context actor not found.")
        return false
    end
    local origin, up = pawn_vectors(pawn)
    if origin == nil or up == nil then
        log_warn("GiveWedgeDoorCommand skipped: failed to read pawn location/up vector.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveWedgeDoorCommand", ctx.door, M.active_team, origin, up)
    if ok then log_info(string.format("Wedge Door -> %s", team_name())) end
    return ok
end

function M.remove_wedge()
    return safe_call_door("GiveRemoveWedgeCommand", "Remove Wedge", true)
end

function M.open_door()
    return safe_call_door("GiveOpenDoorCommand", "Open Door", false)
end

function M.close_door()
    return safe_call_door("GiveCloseDoorCommand", "Close Door", false)
end

--- Mirror under the door (GiveCheckForContactsCommand: door, team, loc, normal).
function M.mirror_door()
    return safe_call_door("GiveCheckForContactsCommand", "Mirror Door", true)
end

--- Optiwand scan (GiveScanDoorCommand: door, team, loc, method Slide=0/Slice=1/Snap=2).
function M.check_contacts()
    return safe_call_door("GiveScanDoorCommand", "Check Contacts (Optiwand slide)", false, M.ScanMethod.SLIDE)
end

function M.scan_slice()
    return safe_call_door("GiveScanDoorCommand", "Scan Door (Slice)", false, M.ScanMethod.SLICE)
end

function M.scan_snap()
    return safe_call_door("GiveScanDoorCommand", "Scan Door (Snap)", false, M.ScanMethod.SNAP)
end

function M.disarm_standalone_trap()
    local mgr, pawn = get_mgr_and_pawn("GiveDisarmTrapCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("Disarm standalone trap skipped: LastContextActor is missing.")
        return false
    end
    local origin = pawn_vectors(pawn)
    if origin == nil then
        log_warn("Disarm standalone trap skipped: failed to read pawn location.")
        return false
    end
    sync_active_team()
    local ok = false
    if safe_get(mgr, "GiveDisarmTrapCommand") ~= nil then
        ok = safe_call(mgr, "GiveDisarmTrapCommand", ctx.actor, M.active_team, origin)
    end
    if not ok then
        ok = safe_call(mgr, "GiveDisarmTrapOnDoorCommand", ctx.actor, M.active_team, origin)
    end
    if ok then log_info(string.format("Disarm Standalone Trap -> %s", team_name())) end
    return ok
end

---------------------------------------------------------------------------
-- Breach & Clear
---------------------------------------------------------------------------

function M.breach_and_clear(breach_type, grenade_type, label)
    if maybe_enqueue("Breach & Clear (" .. tostring(label or "default") .. ")", true, function()
        return M.breach_and_clear(breach_type, grenade_type, label)
    end) then
        return true
    end
    local mgr, pawn = get_mgr_and_pawn("GiveBreachAndClearCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_door then
        log_warn("GiveBreachAndClearCommand skipped: valid Door context actor not found.")
        return false
    end
    local origin = pawn_vectors(pawn)
    if origin == nil then
        log_warn("GiveBreachAndClearCommand skipped: failed to read pawn location.")
        return false
    end
    sync_active_team()

    breach_type = breach_type or M.BreachType.DEFAULT
    if breach_type == M.BreachType.DEFAULT and grenade_type == M.GrenadeType.FLASHBANG then
        breach_type = M.BreachType.BREACH_FLASHBANG
    end

    local grenade_class = resolve_grenade_class(grenade_type)
    local with_leader = (breach_type == M.BreachType.LEADER)
    -- Boiling Point (March 2026) added 12th arg bIsSwatCommand (true)
    local ok, err = pcall(function()
        return mgr:GiveBreachAndClearCommand(
            ctx.door,
            breach_type,
            M.active_team,
            origin,
            grenade_class,
            nil,
            with_leader,
            false,
            false,
            false,
            0,
            true
        )
    end)
    -- Fallback to 11-arg signature for older Ready or Not builds
    if not ok then
        ok, err = pcall(function()
            return mgr:GiveBreachAndClearCommand(
                ctx.door,
                breach_type,
                M.active_team,
                origin,
                grenade_class,
                nil,
                with_leader,
                false,
                false,
                false,
                0
            )
        end)
    end
    if not ok and grenade_class == nil and type(CreateInvalidObject) == "function" then
        log_warn(string.format(
            "GiveBreachAndClearCommand with nil grenade_class failed (%s); retrying with CreateInvalidObject()",
            tostring(err)
        ))
        local invalid_obj = CreateInvalidObject()
        ok, err = pcall(function()
            return mgr:GiveBreachAndClearCommand(
                ctx.door,
                breach_type,
                M.active_team,
                origin,
                invalid_obj,
                invalid_obj,
                with_leader,
                false,
                false,
                false,
                0,
                true
            )
        end)
        if not ok then
            ok, err = pcall(function()
                return mgr:GiveBreachAndClearCommand(
                    ctx.door,
                    breach_type,
                    M.active_team,
                    origin,
                    invalid_obj,
                    invalid_obj,
                    with_leader,
                    false,
                    false,
                    false,
                    0
                )
            end)
        end
    end
    if ok then
        log_info(string.format("Breach & Clear (%s) -> %s", label or "default", team_name()))
    else
        log_err(string.format(
            "Call to GiveBreachAndClearCommand failed (breach_type=%s, grenade_class=%s): %s",
            tostring(breach_type),
            tostring(grenade_class),
            tostring(err)
        ))
    end
    return ok
end

local BT = M.BreachType
local GT = M.GrenadeType

function M.breach_clear()
    return M.breach_and_clear(BT.DEFAULT, GT.NONE, "Kick/default")
end

function M.breach_flash()
    return M.breach_and_clear(BT.DEFAULT, GT.FLASHBANG, "Flashbang")
end

function M.breach_gas()
    return M.breach_and_clear(BT.DEFAULT, GT.CS_GAS, "CS Gas")
end

function M.breach_stinger()
    return M.breach_and_clear(BT.DEFAULT, GT.STINGER, "Stinger")
end

function M.breach_c2_flash()
    return M.breach_and_clear(BT.C2, GT.FLASHBANG, "C2 + Flashbang")
end

function M.breach_c2()
    return M.breach_and_clear(BT.C2, GT.NONE, "C2")
end

function M.breach_c2_stinger()
    return M.breach_and_clear(BT.C2, GT.STINGER, "C2 + Stinger")
end

function M.breach_c2_gas()
    return M.breach_and_clear(BT.C2, GT.CS_GAS, "C2 + CS Gas")
end

function M.breach_shotgun()
    return M.breach_and_clear(BT.SHOTGUN, GT.NONE, "Shotgun")
end

function M.breach_shotgun_flash()
    return M.breach_and_clear(BT.SHOTGUN, GT.FLASHBANG, "Shotgun + Flashbang")
end

function M.breach_shotgun_stinger()
    return M.breach_and_clear(BT.SHOTGUN, GT.STINGER, "Shotgun + Stinger")
end

function M.breach_ram()
    return M.breach_and_clear(BT.RAM, GT.NONE, "Ram")
end

function M.breach_ram_flash()
    return M.breach_and_clear(BT.RAM, GT.FLASHBANG, "Ram + Flashbang")
end

function M.breach_ram_stinger()
    return M.breach_and_clear(BT.RAM, GT.STINGER, "Ram + Stinger")
end

function M.breach_ram_gas()
    return M.breach_and_clear(BT.RAM, GT.CS_GAS, "Ram + CS Gas")
end

function M.breach_shotgun_gas()
    return M.breach_and_clear(BT.SHOTGUN, GT.CS_GAS, "Shotgun + CS Gas")
end

function M.breach_kick()
    return M.breach_and_clear(BT.KICK, GT.NONE, "Kick")
end

function M.breach_kick_flash()
    return M.breach_and_clear(BT.KICK, GT.FLASHBANG, "Kick + Flashbang")
end

function M.breach_kick_stinger()
    return M.breach_and_clear(BT.KICK, GT.STINGER, "Kick + Stinger")
end

function M.breach_kick_gas()
    return M.breach_and_clear(BT.KICK, GT.CS_GAS, "Kick + CS Gas")
end

function M.breach_leader()
    return M.breach_and_clear(BT.LEADER, GT.NONE, "Leader opens")
end

function M.breach_open_flash()
    return M.breach_and_clear(BT.LEADER, GT.FLASHBANG, "Leader opens + Flashbang")
end

function M.breach_open_stinger()
    return M.breach_and_clear(BT.LEADER, GT.STINGER, "Leader opens + Stinger")
end

function M.breach_open_gas()
    return M.breach_and_clear(BT.LEADER, GT.CS_GAS, "Leader opens + CS Gas")
end

---------------------------------------------------------------------------
-- Grenades / deployables
---------------------------------------------------------------------------

function M.deploy_grenade(grenade_type, label)
    if maybe_enqueue("Deploy " .. tostring(label or "Grenade"), false, function()
        return M.deploy_grenade(grenade_type, label)
    end) then
        return true
    end
    local mgr, pawn = get_mgr_and_pawn("GiveDeployGrenadeAtLocation")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_grenade_location then
        log_warn("GiveDeployGrenadeAtLocation skipped: target location unavailable.")
        return false
    end
    local grenade_class = resolve_grenade_class(grenade_type or M.GrenadeType.FLASHBANG)
    if not is_valid(grenade_class) then
        log_warn("GiveDeployGrenadeAtLocation skipped: grenade Blueprint class not found.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveDeployGrenadeAtLocation", M.active_team, ctx.grenade_location, grenade_class)
    if ok then
        log_info(string.format("Deploy %s -> %s", label or "Grenade", team_name()))
    end
    return ok
end

function M.deploy_flash()
    return M.deploy_grenade(GT.FLASHBANG, "Flashbang")
end

function M.deploy_gas()
    return M.deploy_grenade(GT.CS_GAS, "CS Gas")
end

function M.deploy_stinger()
    if M.deploy_grenade(GT.STINGER, "Stinger") then
        return true
    end
    -- Fallback: non-lethal item deployed at the aimed target
    local mgr, pawn = get_mgr_and_pawn("GiveDeployNonLethalItemAtTargetCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("GiveDeployNonLethalItemAtTargetCommand skipped: LastContextActor is missing.")
        return false
    end
    sync_active_team()
    local grenade_class = resolve_grenade_class(GT.STINGER)
    local ok = call_variants(mgr, "GiveDeployNonLethalItemAtTargetCommand", {
        table.pack(ctx.actor, M.active_team, grenade_class),
        table.pack(M.active_team, ctx.actor, grenade_class),
        table.pack(M.active_team, ctx.grenade_location, grenade_class),
    })
    if ok then log_info(string.format("Deploy Stinger (non-lethal) -> %s", team_name())) end
    return ok
end

function M.drop_chemlight()
    local mgr, pawn = get_mgr_and_pawn("GiveDropChemlightAtLocation")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_grenade_location then
        log_warn("GiveDropChemlightAtLocation skipped: target location unavailable.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveDropChemlightAtLocation", M.active_team, ctx.grenade_location)
    if ok then log_info(string.format("Drop Chemlight -> %s", team_name())) end
    return ok
end

function M.deploy_shield()
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        log_warn("GiveDeployShield skipped: SWATManager not found.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveDeployShield", M.active_team)
    if ok then log_info(string.format("Deploy Shield -> %s", team_name())) end
    return ok
end

function M.holster_shield()
    local mgr, pawn = get_mgr_and_pawn("HolsterShield")
    if not mgr then return false end
    sync_active_team()
    local ok_any = false
    local ctx = M.resolve_context(nil, pawn)
    if ctx.has_actor then
        local inv = safe_get(ctx.actor, "InventoryComponent")
        if is_valid(inv) and safe_call(inv, "EquipItemOfType", M.ItemCategory.PRIMARY, false) then
            ok_any = true
        end
    end
    if not ok_any and safe_get(mgr, "GetSwatTeam") ~= nil then
        local ok_team, team_arr = pcall(function() return mgr:GetSwatTeam() end)
        if ok_team and team_arr ~= nil then
            pcall(function()
                for _, swat in ipairs(team_arr) do
                    if is_valid(swat) then
                        local inv = safe_get(swat, "InventoryComponent")
                        if is_valid(inv) and safe_call(inv, "EquipItemOfType", M.ItemCategory.PRIMARY, false) then
                            ok_any = true
                        end
                    end
                end
            end)
        end
    end
    if ok_any then
        log_info(string.format("Holster Shield -> %s", team_name()))
        notify_hud(string.format("Guardar escudo -> %s", team_name()))
    end
    return ok_any
end

local function deploy_nonlethal(item_cat, label)
    local mgr, pawn = get_mgr_and_pawn("GiveDeployNonLethalItemAtTargetCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn(string.format("%s skipped: LastContextActor is missing.", label))
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveDeployNonLethalItemAtTargetCommand", ctx.actor, M.active_team, item_cat)
    if ok then
        log_info(string.format("%s -> %s", label, team_name()))
        notify_hud(string.format("%s -> %s", label, team_name()))
    end
    return ok
end

function M.deploy_taser()
    return deploy_nonlethal(M.ItemCategory.TASER, "Deploy Taser")
end

function M.deploy_pepperspray()
    return deploy_nonlethal(M.ItemCategory.OC_SPRAY, "Deploy Pepper Spray")
end

function M.deploy_pepperball()
    return deploy_nonlethal(M.ItemCategory.PEPPERBALL, "Deploy Pepperball")
end

function M.deploy_beanbag()
    return deploy_nonlethal(M.ItemCategory.BEANBAG, "Deploy Beanbag")
end

function M.melee_target()
    return deploy_nonlethal(M.ItemCategory.NONE, "Melee Target")
end

---------------------------------------------------------------------------
-- Post-breach / target actions
---------------------------------------------------------------------------

function M.restrain()
    local mgr, pawn = get_mgr_and_pawn("GiveRestrainCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("GiveRestrainCommand skipped: LastContextActor is missing.")
        return false
    end
    local origin = pawn_vectors(pawn)
    if origin == nil then
        log_warn("GiveRestrainCommand skipped: failed to read pawn location.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveRestrainCommand", ctx.actor, M.active_team, origin)
    if ok then log_info(string.format("Restrain -> %s", team_name())) end
    return ok
end

function M.collect_evidence()
    local mgr, pawn = get_mgr_and_pawn("GiveCollectEvidenceCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("GiveCollectEvidenceCommand skipped: LastContextActor is missing.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveCollectEvidenceCommand", ctx.actor, M.active_team)
    if ok then log_info(string.format("Collect Evidence -> %s", team_name())) end
    return ok
end

function M.report_target()
    local mgr, pawn = get_mgr_and_pawn("GiveReportTargetCommand")
    if not mgr then return false end
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("GiveReportTargetCommand skipped: LastContextActor is missing.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveReportTargetCommand", ctx.actor, M.active_team)
    if ok then log_info(string.format("Report Target -> %s", team_name())) end
    return ok
end

function M.search_secure()
    local mgr, pawn = get_mgr_and_pawn("GiveSearchAndSecureCommand")
    if not mgr then return false end
    local origin = pawn_vectors(pawn)
    if origin == nil then
        log_warn("GiveSearchAndSecureCommand skipped: failed to read pawn location.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveSearchAndSecureCommand", M.active_team, origin, false)
    if ok then log_info(string.format("Search and Secure -> %s", team_name())) end
    return ok
end

function M.search_secure_room()
    local mgr, pawn = get_mgr_and_pawn("GiveSearchAndSecureCommand")
    if not mgr then return false end
    local origin = pawn_vectors(pawn)
    if origin == nil then
        log_warn("GiveSearchAndSecureCommand (room) skipped: failed to read pawn location.")
        return false
    end
    sync_active_team()
    local ok = safe_call(mgr, "GiveSearchAndSecureCommand", M.active_team, origin, true)
    if ok then
        log_info(string.format("Search and Secure Room -> %s", team_name()))
        notify_hud(string.format("Vasculhar sala -> %s", team_name()))
    end
    return ok
end

function M.move_to_exit()
    local pc = M.get_player_controller()
    if not is_valid(pc) then
        log_warn("Server_GiveAIMoveToExit skipped: PlayerController not found.")
        return false
    end
    local pawn = M.get_pawn(pc)
    local ctx = M.resolve_context(nil, pawn)
    if not ctx.has_actor then
        log_warn("Server_GiveAIMoveToExit skipped: LastContextActor is missing.")
        return false
    end
    local ok = safe_call(pc, "Server_GiveAIMoveToExit", ctx.actor)
    if ok then
        log_info("Move To Exit -> target")
        notify_hud("Mandar para saída")
    end
    return ok
end

function M.yell_compliance()
    local pawn = M.get_pawn()
    if not is_valid(pawn) then
        log_warn("OnYellExecute skipped: AcknowledgedPawn not found.")
        return false
    end
    -- Guard beyond is_valid: pawn must be a living character
    local ok_isa, is_char = pcall(function()
        return pawn:IsA("/Script/ReadyOrNot.ReadyOrNotCharacter")
    end)
    if ok_isa and not is_char then
        log_warn("OnYellExecute skipped: pawn is not a ReadyOrNotCharacter.")
        return false
    end
    local dead = safe_get(pawn, "IsDead")
    if dead == true then
        log_warn("OnYellExecute skipped: pawn is dead/incapacitated.")
        return false
    end
    local ok = safe_call(pawn, "OnYellExecute")
    if ok then log_info("Yell for Compliance") end
    return ok
end

---------------------------------------------------------------------------
-- Queue control
---------------------------------------------------------------------------

--- Releases held/queued orders for the active team (and executes any Lua-queued "ao meu comando" orders).
function M.execute_queued()
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        log_warn("RemoveHoldCommand skipped: SWATManager not found.")
        return false
    end
    sync_active_team()
    local saved_team = M.active_team
    local ran_any = false

    executing_queue = true
    for _, team_id in ipairs({ M.Team.RED, M.Team.BLUE, M.Team.GOLD }) do
        local order = M.queued_orders[team_id]
        if order ~= nil then
            M.queued_orders[team_id] = nil
            M.queue_armed_until[team_id] = nil
            local door_valid = (order.ctx == nil or order.ctx.door == nil or is_valid(order.ctx.door))
            local actor_valid = (order.ctx == nil or order.ctx.actor == nil or is_valid(order.ctx.actor))
            if not door_valid or not actor_valid then
                log_warn(string.format("Skipped stale queued [%s] -> %s (actor/door no longer valid)", tostring(order.label), M.TeamNames[team_id] or tostring(team_id)))
            else
                M.select_team(team_id)
                context_override = order.ctx
                local ok_run, res = pcall(order.fn)
                context_override = nil
                if ok_run and res then
                    ran_any = true
                    log_info(string.format("Executed queued [%s] -> %s", tostring(order.label), team_name()))
                    notify_hud(string.format("Executado [%s] -> %s", tostring(order.label), team_name()))
                end
            end
        end
    end
    executing_queue = false
    if M.active_team ~= saved_team then
        M.select_team(saved_team)
    end

    local ok = safe_call(mgr, "RemoveHoldCommand", M.active_team)
    if ok then
        log_info(string.format("Execute queued (RemoveHold) -> %s", team_name()))
        if not ran_any then
            notify_hud(string.format("Executar -> %s", team_name()))
        end
    end
    return ran_any or ok
end

--- Cancels queued orders (dedicated UFunction if present, else RemoveHoldCommand).
function M.clear_queued()
    M.queued_orders = {}
    M.queue_armed_until = {}
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        log_warn("Clear queued skipped: SWATManager not found.")
        return false
    end
    sync_active_team()
    local ok = false
    for _, fn_name in ipairs({ "ClearQueuedCommands", "ClearCommandQueue" }) do
        if not ok and safe_get(mgr, fn_name) ~= nil then
            ok = safe_call(mgr, fn_name, M.active_team)
        end
    end
    if not ok then
        ok = safe_call(mgr, "RemoveHoldCommand", M.active_team)
    end
    if ok then log_info(string.format("Clear queued -> %s", team_name())) end
    return ok
end

---------------------------------------------------------------------------
-- Live Squad Loadout Export (%TEMP%/ron_swat_status.json)
---------------------------------------------------------------------------

local last_squad_json = ""
local squad_callsigns = { [0] = "Alpha", [1] = "Beta", [2] = "Charlie", [3] = "Delta" }

local function json_escape(s)
    s = tostring(s or "")
    s = s:gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " "):gsub("\r", " ")
    return s
end

local function read_item_count(item)
    for _, prop in ipairs({ "RemainingUses", "CurrentAmmo", "AmmoCount", "Quantity", "Count" }) do
        local v = safe_get(item, prop)
        if type(v) == "number" and v >= 0 then
            return v
        end
    end
    return 1
end

local function collect_officer_items(inv)
    local items_out = {}
    local seen = {}
    if not is_valid(inv) then
        return items_out
    end
    for _, arr_name in ipairs({ "SpawnedItems", "InventoryItems", "Items" }) do
        local arr = safe_get(inv, arr_name)
        if arr ~= nil then
            pcall(function()
                for _, item in ipairs(arr) do
                    if is_valid(item) then
                        local ok_fn, full = pcall(function() return item:GetFullName() end)
                        if ok_fn and type(full) == "string" and not seen[full] then
                            seen[full] = true
                            local qty = read_item_count(item)
                            table.insert(items_out, string.format(
                                '{"name":"%s","qty":%d}',
                                json_escape(full),
                                qty
                            ))
                        end
                    end
                end
            end)
        end
    end
    return items_out
end

local function collect_queued_orders()
    local out = {}
    for _, t_id in ipairs({ M.Team.RED, M.Team.BLUE, M.Team.GOLD }) do
        local order = M.queued_orders[t_id]
        if order ~= nil then
            table.insert(out, string.format(
                '{"team":"%s","label":"%s"}',
                json_escape(M.TeamNames[t_id] or tostring(t_id)),
                json_escape(order.label or "Ordem")
            ))
        end
    end
    return out
end

local function collect_mission_objectives()
    local out = {}
    local gs = find_first_valid({ "ReadyOrNotGameState", "GameStateBase" })
    if not is_valid(gs) then
        return out
    end
    for _, prop in ipairs({ "MissionObjectives", "Objectives" }) do
        local arr = safe_get(gs, prop)
        if arr ~= nil then
            pcall(function()
                for _, obj in ipairs(arr) do
                    if is_valid(obj) then
                        local name = safe_get(obj, "ObjectiveName") or safe_get(obj, "Description")
                        if name == nil and safe_get(obj, "GetObjectiveName") ~= nil then
                            local ok_n, n_val = pcall(function() return obj:GetObjectiveName() end)
                            if ok_n then name = n_val end
                        end
                        if name ~= nil then
                            local done = (safe_get(obj, "bCompleted") == true) or (safe_get(obj, "bIsCompleted") == true)
                            if not done and safe_get(obj, "IsObjectiveCompleted") ~= nil then
                                local ok_c, c_val = pcall(function() return obj:IsObjectiveCompleted() end)
                                if ok_c then done = (c_val == true) end
                            end
                            table.insert(out, string.format(
                                '{"name":"%s","completed":%s}',
                                json_escape(tostring(name)),
                                done and "true" or "false"
                            ))
                        end
                    end
                end
            end)
            if #out > 0 then
                break
            end
        end
    end
    return out
end

local function read_officer_meta(swat)
    local name_str = ""
    local trait_str = ""
    local primary_str = ""
    pcall(function()
        local ch_name = safe_get(swat, "CharacterName") or safe_get(swat, "OfficerName")
        if ch_name ~= nil then
            name_str = tostring(ch_name)
        end
        local roster = safe_get(swat, "RosterCharacter")
        if roster ~= nil then
            local tr = safe_get(roster, "Trait") or safe_get(roster, "TraitName")
            if tr ~= nil then trait_str = tostring(tr) end
        end
        if trait_str == "" then
            local tr2 = safe_get(swat, "Trait") or safe_get(swat, "SWATTrait")
            if tr2 ~= nil then trait_str = tostring(tr2) end
        end
        local eq = safe_get(swat, "EquippedItem") or safe_get(swat, "PrimaryWeapon")
        if is_valid(eq) then
            local ok_fn, full = pcall(function() return eq:GetFullName() end)
            if ok_fn and type(full) == "string" then
                primary_str = full
            end
        end
    end)
    return name_str, trait_str, primary_str
end

function M.export_squad_loadout()
    local mgr = M.get_swat_manager()
    if not is_valid(mgr) then
        return false
    end
    if safe_get(mgr, "GetSwatTeam") == nil then
        return false
    end
    local ok_team, team_arr = pcall(function() return mgr:GetSwatTeam() end)
    if not ok_team or team_arr == nil then
        return false
    end

    local officer_jsons = {}
    pcall(function()
        for idx, swat in ipairs(team_arr) do
            if is_valid(swat) then
                local pos = safe_get(swat, "SquadPosition")
                local callsign = squad_callsigns[pos] or string.format("Bot %d", idx)
                local t_id = safe_get(swat, "TeamType")
                if t_id == nil then
                    if pos == 0 or pos == 1 then t_id = 2 else t_id = 1 end
                end
                local t_name = M.TeamNames[t_id] or (t_id == 2 and "Blue" or "Red")
                local dead = safe_get(swat, "IsDead") == true
                local inv = safe_get(swat, "InventoryComponent")
                local items = collect_officer_items(inv)
                local off_name, trait_str, primary_str = read_officer_meta(swat)
                table.insert(officer_jsons, string.format(
                    '{"callsign":"%s","name":"%s","trait":"%s","primary":"%s","team":"%s","dead":%s,"items":[%s]}',
                    json_escape(callsign),
                    json_escape(off_name),
                    json_escape(trait_str),
                    json_escape(primary_str),
                    json_escape(t_name),
                    dead and "true" or "false",
                    table.concat(items, ",")
                ))
            end
        end
    end)

    local queued_jsons = collect_queued_orders()
    local obj_jsons = collect_mission_objectives()
    local payload = string.format(
        '{"active_team":"%s","officers":[%s],"queued":[%s],"objectives":[%s]}',
        json_escape(team_name()),
        table.concat(officer_jsons, ","),
        table.concat(queued_jsons, ","),
        table.concat(obj_jsons, ",")
    )
    if payload == last_squad_json then
        return true
    end
    last_squad_json = payload

    local tmp_dir = os.getenv("TEMP") or os.getenv("TMP") or "."
    local out_path = tmp_dir .. "\\ron_swat_status.json"
    local f = io.open(out_path, "w")
    if f ~= nil then
        f:write(payload)
        f:close()
    end
    return true
end

---------------------------------------------------------------------------
-- Direct IPC Command Polling (%TEMP%/ron_voice_cmd.txt)
---------------------------------------------------------------------------

local direct_team_map = {
    gold = M.Team.GOLD,
    blue = M.Team.BLUE,
    red  = M.Team.RED,
}

--- Pure Lua file read/delete (safe to call on LoopAsync thread with zero UE calls).
function M.consume_direct_commands()
    local tmp_dir = os.getenv("TEMP") or os.getenv("TMP") or "."
    local cmd_path = tmp_dir .. "\\ron_voice_cmd.txt"
    local f = io.open(cmd_path, "r")
    if f == nil then
        return nil
    end
    local content = f:read("*a")
    f:close()
    pcall(os.remove, cmd_path)
    if type(content) ~= "string" or content == "" then
        return nil
    end
    return content
end

function M.execute_direct_commands(content)
    if type(content) ~= "string" or content == "" then
        return false
    end

    local ran = false
    for line in string.gmatch(content, "[^\r\n]+") do
        local team_str, q_str, action = string.match(line, "^([^|]+)|([^|]+)|(.+)$")
        if action ~= nil then
            action = string.match(action, "^%s*(.-)%s*$")
            if direct_team_map[team_str] ~= nil then
                M.select_team(direct_team_map[team_str])
            end
            if q_str == "1" and action ~= "hold" then
                M.hold()
            end
            if action ~= "select_team" and type(M[action]) == "function" then
                local ok_fn, err_fn = pcall(M[action])
                if not ok_fn then
                    log_err(string.format("Direct IPC %s failed: %s", tostring(action), tostring(err_fn)))
                end
                ran = true
            elseif action == "select_team" then
                ran = true
            else
                log_warn(string.format("Direct IPC unknown action: %s", tostring(action)))
            end
        end
    end
    return ran
end

function M.poll_direct_commands()
    local content = M.consume_direct_commands()
    if content == nil then
        return false
    end
    return M.execute_direct_commands(content)
end

return M
