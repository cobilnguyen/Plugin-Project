-- Tests the Fuse's pure logic (views, Position, turn direction) without Resolve.
-- Run from the project folder: /opt/homebrew/bin/lua tests/phase3/test_motion.lua
FuRegisterClass = function() end
CT_Tool = 0
dofile("Program/resolve/DropReframer.fuse")

local failed, passed = 0, 0
local function check(name, cond, detail)
	if cond then passed = passed + 1 else
		failed = failed + 1
		print("FAIL " .. name .. (detail and ("  " .. detail) or ""))
	end
end
local function near(a, b, tol) return math.abs(a - b) <= (tol or 1e-9) end
local function same(a, b)
	if #a ~= #b then return false end
	for i = 1, #a do if a[i] ~= b[i] then return false end end
	return true
end

-- Drop views
check("drops B", same(DR_parseDropViews("B"), { 2 }))
check("drops b, c,D", same(DR_parseDropViews("b, c,D"), { 2, 3, 4 }))
check("drops empty -> B", same(DR_parseDropViews(""), { 2 }))
check("drops nil -> B", same(DR_parseDropViews(nil), { 2 }))
check("drops unknown -> B", same(DR_parseDropViews("Z"), { 2 }))
local en = { true, true, true, false, false, false, false, false } -- C on, D-H off
check("drops skip views switched off", same(DR_parseDropViews("B,C,D", en), { 2, 3 }))
check("drops all off -> B", same(DR_parseDropViews("D,E", en), { 2 }))
check("home on", DR_homeView(3, en) == 3)
check("home switched off -> A", DR_homeView(4, en) == 1)
check("home out of range -> A", DR_homeView(9, en) == 1)

-- Position -> view index: odd is home, even takes turns through the drop views
local d3 = { 2, 3, 4 }
local expect = { 1, 2, 1, 3, 1, 4, 1, 2, 1, 3 }
for k = 1, 10 do check("viewAt " .. k, DR_viewAt(k, 1, d3) == expect[k]) end
check("viewAt home C", DR_viewAt(5, 3, { 2 }) == 3)

-- Visit Views: a chosen view per visit; blank, "-", unknown or switched off -> rotation
local en2 = { true, true, true, true, false, false, false, false } -- C, D on
local vv = DR_parseVisitViews("C, ,-,d,E,Z", en2)
check("visit views parse", same(vv, { 3, 0, 0, 4, 0, 0 }), table.concat(vv, ","))
check("visit views empty", same(DR_parseVisitViews("", en2), { 0 }))
check("visit 1 chosen", DR_viewAt(2, 1, { 2 }, vv) == 3)
check("visit 2 blank -> rotation", DR_viewAt(4, 1, { 2, 3 }, vv) == 3)
check("visit 4 chosen", DR_viewAt(8, 1, { 2 }, vv) == 4)
check("visit past the list -> rotation", DR_viewAt(20, 1, { 2 }, vv) == 2)
check("odd still home", DR_viewAt(3, 1, { 2 }, vv) == 1)

-- Turn direction (right = +yaw)
local cases = {
	{ 170, -170, 0, 20 }, { -170, 170, 0, -20 }, { 0, 90, 0, 90 }, { 0, -90, 0, -90 },
	{ 0, 180, 0, 180 }, { 0, -180, 0, 180 }, { 0, -178, 0, 182 }, { 0, 178, 0, 178 },
	{ 0, -176, 0, 184 }, { 0, -174, 0, -174 }, { 0, 174, 0, 174 },
	{ 0, 90, 1, -270 }, { 0, -90, 1, -90 }, { 0, 0, 1, 0 },
	{ 0, -90, 2, 270 }, { 0, 90, 2, 90 }, { 0, 0, 2, 0 },
	{ 350, 10, 0, 20 }, { 10, 350, 0, -20 }, { 720, 90, 0, 90 },
}
for _, c in ipairs(cases) do
	local got = DR_yawDelta(c[1], c[2], c[3])
	check(string.format("yawDelta %g->%g turn %d", c[1], c[2], c[3]), near(got, c[4]), "got " .. got)
end

-- Resolving views along Position
local A = { fov = 1.0, pitch = 0, yaw = 170, roll = 0 }
local B = { fov = 0.6, pitch = -10, yaw = -170, roll = 0 }
local C = { fov = 1.2, pitch = 5, yaw = 90, roll = 0 }
local views = { A, B, C }
local function at(p, turn, drops) return DR_resolveView(views, 1, drops or { 2 }, turn or 0, p) end

check("p=1 home", at(1) == A)
check("p<1 home", at(0) == A)
check("p=2 drop", at(2) == B)
check("p=3 home", at(3) == A)
check("p=4 second drop view", at(4, 0, { 2, 3 }) == C)
check("p=1.5 halfway yaw", near(at(1.5).yaw, 180), "got " .. at(1.5).yaw)
check("p=1.5 halfway fov", near(at(1.5).fov, 0.8))
check("return goes back the same way", near(at(2.5).yaw, at(1.5).yaw))
check("p=1.25 eased", near(at(1.25).yaw, 170 + 20 * DR_smooth(0.25)))
check("return eased", near(at(2.25).yaw, 170 + 20 * (1 - DR_smooth(0.25))))
check("Left takes the long way", near(at(1.5, 1).yaw, 170 - 170), "got " .. at(1.5, 1).yaw)
check("move heads for the visit's chosen view", near(DR_resolveView(views, 1, { 2 }, 0, 1.5, { 3 }).yaw, 130),
	"got " .. DR_resolveView(views, 1, { 2 }, 0, 1.5, { 3 }).yaw)
check("chosen view reached", DR_resolveView(views, 1, { 2 }, 0, 2, { 3 }) == C)

-- Smooth and level along a whole cycle, every turn direction
for turn = 0, 2 do
	local prev = at(1, turn)
	local worst, level = 0, true
	for i = 1, 4000 do
		local v = at(1 + i / 1000, turn, { 2, 3 })
		worst = math.max(worst, math.abs(DR_wrap180(v.yaw - prev.yaw)), math.abs(v.pitch - prev.pitch))
		if v.roll ~= 0 then level = false end
		prev = v
	end
	check("no jumps, turn " .. turn, worst < 1.0, "largest step " .. worst)
	check("horizon level, turn " .. turn, level)
	check("cycle ends home, turn " .. turn, near(at(4.999999, turn, { 2, 3 }).yaw % 360, 170, 1e-3))
end

-- Roll takes the short way and stays continuous
local R1 = { fov = 1, pitch = 0, yaw = 0, roll = 170 }
local R2 = { fov = 1, pitch = 0, yaw = 0, roll = -170 }
check("roll short way", near(DR_resolveView({ R1, R2 }, 1, { 2 }, 0, 1.5).roll, 180))

-- Rotation: identity view looks along KartaVR's forward axis; matrices are orthonormal
for _, v in ipairs({ { 0, 0, 0 }, { 37, -20, 11 }, { -170, 80, -45 } }) do
	local m = DR_rotation(v[1], v[2], v[3])
	local ok = true
	for i = 0, 2 do
		for j = 0, 2 do
			local dot = m[i * 3 + 1] * m[j * 3 + 1] + m[i * 3 + 2] * m[j * 3 + 2] + m[i * 3 + 3] * m[j * 3 + 3]
			if not near(dot, i == j and 1 or 0, 1e-12) then ok = false end
		end
	end
	check(string.format("orthonormal %g,%g,%g", v[1], v[2], v[3]), ok)
end

-- Auto Edit View from drawing: a view whose values changed since the last frame
local v0 = { { fov = 1, pitch = 0, yaw = 0, roll = 0 }, { fov = 1, pitch = 0, yaw = 180, roll = 0 } }
local v1 = { v0[1], { fov = 1, pitch = 0, yaw = 170, roll = 0 } }
check("first frame is not a change", DR_changedView(nil, v0) == nil)
check("same values: no change", DR_changedView(v0, { v0[1], { fov = 1, pitch = 0, yaw = 180, roll = 0 } }) == nil)
check("B's yaw changed", DR_changedView(v0, v1) == 2)
check("A's fov changed", DR_changedView(v0, { { fov = 0.9, pitch = 0, yaw = 0, roll = 0 }, v0[2] }) == 1)

-- Position moved by hand: same frame, different value. Playback changes the frame too.
check("first frame: no edit", not DR_positionEdited(nil, 10, 1))
check("playback: no edit", not DR_positionEdited({ time = 10, value = 1 }, 11, 1.2))
check("same frame, same value: no edit", not DR_positionEdited({ time = 10, value = 1 }, 10, 1))
check("same frame, new value: edit", DR_positionEdited({ time = 10, value = 1 }, 10, 1.5))

-- Use View shows and hides an optional view's controls (NotifyChanged)
local function control() return { SetAttrs = function(self, a) self.attrs = a end } end
InViews, InUseView = {}, {}
for i = 1, 8 do
	InViews[i] = { fov = control(), pitch = control(), yaw = control(), roll = control() }
	if i > 2 then InUseView[i] = control() end
end
NotifyChanged(InUseView[3], { Value = 1 }, 0)
check("ticking Use View C shows its controls", InViews[3].yaw.attrs.IC_Visible == true)
NotifyChanged(InUseView[3], { Value = 0 }, 0)
check("unticking hides them", InViews[3].fov.attrs.IC_Visible == false)
NotifyChanged(InViews[2].yaw, { Value = 5 }, 0)
check("other controls change nothing", InViews[2].yaw.attrs == nil)

print(string.format("%d passed, %d failed", passed, failed))
os.exit(failed == 0 and 0 or 1)
