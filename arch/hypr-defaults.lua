-- qyksys Hyprland defaults. Managed by qyksys post-install.sh: this file is
-- replaced when the script runs again. Put personal changes in
-- ~/.config/hypr/hyprland.lua, after the line that loads this file.

-- Programs
local terminal    = "ghostty"
local fileManager = "nautilus --new-window"
local browser     = "brave-origin"
local function noctalia(args) return hl.dsp.exec_cmd("noctalia msg " .. args) end

------------------
---- MONITORS ----
------------------
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })

-------------------
---- ENVIRONMENT --
-------------------
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

-----------------------
---- LOOK AND FEEL ----
-----------------------
hl.config({
    general = {
        gaps_in     = 2,
        gaps_out    = 2,
        border_size = 2,
        resize_on_border = false,
        allow_tearing    = false,
        -- niri-like side-scrolling columns
        layout = "scrolling",
    },

    decoration = {
        rounding       = 12,
        rounding_power = 2,
        shadow = {
            enabled      = true,
            range        = 32,
            render_power = 3,
            color        = 0x59000000,
        },
        blur = {
            enabled  = true,
            size     = 3,
            passes   = 1,
            vibrancy = 0.1696,
        },
    },

    animations = { enabled = true },

    scrolling = {
        fullscreen_on_one_column = true,
    },

    misc = {
        force_default_wallpaper = 0,
        disable_hyprland_logo   = true,
    },

    input = {
        kb_layout    = "us",
        follow_mouse = 1,
        sensitivity  = 0,
        touchpad = { natural_scroll = false },
    },
})

-------------------------
---- THEME COLOURS -------
-------------------------
-- Two-tone gradient borders in the Noctalia theme's colours. Noctalia writes
-- ~/.config/hypr/colors.lua from the qyksys template on every theme change
-- (and reloads Hyprland); until it has, a fixed gradient is used.
local function rgb(hex) return "rgb(" .. (hex:gsub("^#", "")) .. ")" end
local ok, c = pcall(dofile, (os.getenv("HOME") or "") .. "/.config/hypr/colors.lua")
if ok and type(c) == "table" and c.primary then
    hl.config({
        general = {
            col = {
                active_border   = { colors = { rgb(c.primary), rgb(c.tertiary or c.secondary) }, angle = 45 },
                inactive_border = rgb(c.surface_variant or c.surface),
            },
        },
        group = {
            col = {
                border_active          = { colors = { rgb(c.secondary), rgb(c.tertiary or c.primary) }, angle = 45 },
                border_inactive        = rgb(c.surface),
                border_locked_active   = rgb(c.error),
                border_locked_inactive = rgb(c.surface),
            },
            groupbar = {
                col = {
                    active          = rgb(c.secondary),
                    inactive        = rgb(c.surface),
                    locked_active   = rgb(c.error),
                    locked_inactive = rgb(c.surface),
                },
                text_color                 = rgb(c.on_secondary),
                text_color_inactive        = rgb(c.on_surface),
                text_color_locked_active   = rgb(c.on_error),
                text_color_locked_inactive = rgb(c.on_surface),
            },
        },
    })
else
    hl.config({
        general = {
            col = {
                active_border   = { colors = { "rgba(33ccffee)", "rgba(00ff99ee)" }, angle = 45 },
                inactive_border = "rgba(595959aa)",
            },
        },
    })
end

hl.curve("easeOutQuint", { type = "bezier", points = { {0.23, 1},  {0.32, 1} } })
hl.curve("linear",       { type = "bezier", points = { {0, 0},     {1, 1}    } })
hl.curve("almostLinear", { type = "bezier", points = { {0.5, 0.5}, {0.75, 1} } })
hl.curve("quick",        { type = "bezier", points = { {0.15, 0},  {0.1, 1}  } })
hl.curve("easy",         { type = "spring", mass = 1, stiffness = 238.1191, dampening = 24.21279333 })

hl.animation({ leaf = "global",     enabled = true, speed = 10,   bezier = "default" })
hl.animation({ leaf = "border",     enabled = true, speed = 5.39, bezier = "easeOutQuint" })
hl.animation({ leaf = "windows",    enabled = true, speed = 4.79, spring = "easy" })
hl.animation({ leaf = "windowsIn",  enabled = true, speed = 4.1,  spring = "easy",   style = "popin 87%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.49, bezier = "linear", style = "popin 87%" })
hl.animation({ leaf = "fade",       enabled = true, speed = 3.03, bezier = "quick" })
hl.animation({ leaf = "layers",     enabled = true, speed = 3.81, bezier = "easeOutQuint" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 1.94, bezier = "almostLinear", style = "fade" })

hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

---------------------
---- KEYBINDINGS ----
---------------------
-- Noctalia handles the launcher, menus and on-screen displays.
local mod = "SUPER"
local function bind(keys, dsp, opts) hl.bind(mod .. " + " .. keys, dsp, opts) end

-- Apps
bind("RETURN",      hl.dsp.exec_cmd(terminal))
bind("SHIFT + F",   hl.dsp.exec_cmd(fileManager))
bind("SHIFT + B",   hl.dsp.exec_cmd(browser))

-- Noctalia
bind("SPACE",          noctalia("panel-toggle launcher"))
bind("CTRL + E",       noctalia("panel-toggle launcher /emo"))
bind("CTRL + V",       noctalia("panel-toggle clipboard"))
bind("ESCAPE",         noctalia("panel-toggle session"))
bind("CTRL + L",       noctalia("session lock"))
bind("SHIFT + SPACE",  noctalia("bar-toggle"))
bind("CTRL + I",       noctalia("caffeine-toggle"))
bind("CTRL + W",       noctalia("panel-toggle wallpaper"))
bind("CTRL + A",       noctalia("panel-toggle control-center audio"))
bind("CTRL + N",       noctalia("panel-toggle control-center"))
bind("COMMA",          noctalia("notification-invoke-latest"))
bind("SHIFT + COMMA",  noctalia("notification-clear-active"))
hl.bind("XF86PowerOff", noctalia("panel-toggle session"), { locked = true })

-- Windows
bind("W",        hl.dsp.window.close())
bind("T",        hl.dsp.window.float({ action = "toggle" }))
bind("F",        hl.dsp.window.fullscreen({ mode = "fullscreen" }))
bind("ALT + F",  hl.dsp.window.fullscreen({ mode = "maximized" }))
bind("P",        hl.dsp.window.pseudo())
bind("G",        hl.dsp.group.toggle())

for _, d in ipairs({ { "LEFT", "l" }, { "RIGHT", "r" }, { "UP", "u" }, { "DOWN", "d" } }) do
    bind(d[1],           hl.dsp.focus({ direction = d[2] }))
    bind("SHIFT + " .. d[1], hl.dsp.window.swap({ direction = d[2] }))
end

-- Scrolling layout: column width as a fraction of the screen ("=" grows, "-" shrinks).
local function colresize(delta) return hl.dsp.layout("colresize " .. delta) end
bind("code:21",        colresize("+0.05"))
bind("code:20",        colresize("-0.05"))
bind("ALT + code:21",  colresize("+0.02"))
bind("ALT + code:20",  colresize("-0.02"))
bind("CTRL + code:21", colresize("+0.15"))
bind("CTRL + code:20", colresize("-0.15"))

-- Workspaces: each monitor has its own block of 10 (first monitor 1-10, second
-- 11-20, ...). SUPER+1-0 shows that slot on every monitor at once, ending on
-- the monitor you were on; SUPER+SHIFT+1-0 moves the window to that slot on
-- the current monitor. Key codes, so any keyboard layout works.
local function monitor_list()
    local list = {}
    for _, m in ipairs(hl.get_monitors()) do
        if not m.is_mirror then list[#list + 1] = m end
    end
    table.sort(list, function(a, b) return a.id < b.id end)
    return list
end

local function slot_on(index, monitor, slot)
    local id = tostring((index - 1) * 10 + slot)
    local ws = hl.get_workspace(tonumber(id))
    -- Pull the workspace back if it was left on another monitor (e.g. after unplugging).
    if ws and ws.monitor and ws.monitor.name ~= monitor.name then
        hl.dispatch(hl.dsp.workspace.move({ workspace = id, monitor = monitor.name }))
    end
    hl.dispatch(hl.dsp.focus({ monitor = monitor.name }))
    hl.dispatch(hl.dsp.focus({ workspace = id }))
end

local function show_slot(slot)
    local active = hl.get_active_monitor()
    if not active then return end
    local active_index
    for i, m in ipairs(monitor_list()) do
        if m.name == active.name then active_index = i else slot_on(i, m, slot) end
    end
    if active_index then slot_on(active_index, active, slot) end
end

local function move_to_slot(slot)
    local active = hl.get_active_monitor()
    if not active then return end
    for i, m in ipairs(monitor_list()) do
        if m.name == active.name then
            hl.dispatch(hl.dsp.window.move({ workspace = tostring((i - 1) * 10 + slot) }))
        end
    end
end

for slot = 1, 10 do
    local key = "code:" .. tostring(slot + 9)
    bind(key,               function() show_slot(slot) end)
    bind("SHIFT + " .. key, function() move_to_slot(slot) end)
end
bind("TAB",          hl.dsp.focus({ workspace = "m+1" }))
bind("SHIFT + TAB",  hl.dsp.focus({ workspace = "m-1" }))
bind("S",            hl.dsp.workspace.toggle_special("scratchpad"))
bind("ALT + S",      hl.dsp.window.move({ workspace = "special:scratchpad", follow = false }))
bind("mouse_down",   hl.dsp.focus({ workspace = "m+1" }))
bind("mouse_up",     hl.dsp.focus({ workspace = "m-1" }))

-- Mouse: move / resize
bind("mouse:272", hl.dsp.window.drag(),   { mouse = true })
bind("mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Media keys (Noctalia shows the OSD)
local held = { locked = true, repeating = true }
hl.bind("XF86AudioRaiseVolume",  noctalia("volume-up"),       held)
hl.bind("XF86AudioLowerVolume",  noctalia("volume-down"),     held)
hl.bind("XF86AudioMute",         noctalia("volume-mute"),     { locked = true })
hl.bind("XF86AudioMicMute",      noctalia("mic-mute"),        { locked = true })
hl.bind("XF86MonBrightnessUp",   noctalia("brightness-up"),   held)
hl.bind("XF86MonBrightnessDown", noctalia("brightness-down"), held)
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd("playerctl next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd("playerctl previous"),   { locked = true })

------------------
---- WINDOWS -----
------------------
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})
hl.window_rule({
    name  = "fix-xwayland-drags",
    match = { class = "^$", title = "^$", xwayland = true, float = true, fullscreen = false, pin = false },
    no_focus = true,
})
