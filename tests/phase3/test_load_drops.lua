-- Runs the Fuse's Load Drops button script against stand-ins for Resolve's objects.
-- Run from the project folder: /opt/homebrew/bin/lua tests/phase3/test_load_drops.lua
FuRegisterClass = function() end
CT_Tool = 0
dofile("Program/resolve/DropReframer.fuse")

local failed, passed = 0, 0
local function check(name, cond, detail)
	if cond then passed = passed + 1 else
		failed = failed + 1
		print("FAIL " .. name .. (detail and ("  " .. tostring(detail)) or ""))
	end
end

-- Stand-ins: the group the button is given on the Edit page, the Fuse inside it, the comp.
-- accepts: the handle encoding this stand-in Resolve plays back straight ("offsets",
-- "positions" or "none"); curves with the other encoding play back like the real failure
-- (1.0041 mid-move, 2.1709 mid-hold). manual = true: no comp:BezierSpline at all.
-- old: a curve already connected to Position, from an earlier Load Drops.
local function setup(inputs, rate, accepts, manual, old)
	accepts = accepts or "offsets"
	local curves, indexed = {}, {}
	local fuse = { set = {}, connected = nil, undo = 0 }
	local function positionOf(curve)
		return setmetatable({
			GetConnectedOutput = function() return { GetTool = function() return curve end } end,
		}, { __newindex = function(_, f, v) indexed[f] = v end })
	end
	if old then fuse.Position = positionOf(old); fuse.connected = old end
	local function encoding(curve)
		local first, k = nil, nil
		for f, key in pairs(curve.frames or {}) do if first == nil or f < first then first, k = f, key end end
		if not (k and k.RH) then return "?" end
		return k.RH[1] > first and "positions" or "offsets"
	end
	local function evaluate(curve, t)
		local order = {}
		for f in pairs(curve.frames) do order[#order + 1] = f end
		table.sort(order)
		if encoding(curve) ~= accepts then
			return (t < order[2]) and 1.0041 or 2.1709
		end
		for i = 1, #order - 1 do
			local a, b = order[i], order[i + 1]
			if t >= a and t <= b then
				local va, vb = curve.frames[a][1], curve.frames[b][1]
				return va + (vb - va) * (t - a) / (b - a)
			end
		end
		return curve.frames[order[#order]][1]
	end
	fuse.GetAttrs = function() return { TOOLS_RegID = "Fuse.DropReframer" } end
	fuse.GetInput = function(_, id, t)
		if id == "Position" and t ~= nil then
			return fuse.connected and fuse.connected.frames and evaluate(fuse.connected, t) or nil
		end
		return inputs[id]
	end
	fuse.SetInput = function(self, id, v) self.set[id] = v end
	fuse.ConnectInput = function(self, id, v) self.connected = v; self.Position = v and positionOf(v) or nil end
	fuse.AddModifier = function(self, id, kind) self.Position = positionOf({}); return true end
	local group = { GetAttrs = function() return { TOOLS_RegID = "GroupOperator" } end }
	local comp = {
		FindTool = function(_, name) return name == "DropReframer1" and fuse or nil end,
		StartUndo = function() fuse.undo = fuse.undo + 1 end,
		EndUndo = function() fuse.undo = fuse.undo + 1 end,
		GetPrefs = function(_, key) return rate or 24 end,
	}
	if not manual then
		comp.BezierSpline = function()
			local c = { deleted = false }
			c.SetKeyFrames = function(self, kf, replace) self.frames, self.replaced = kf, replace end
			c.Delete = function(self) self.deleted = true end
			curves[#curves + 1] = c
			return c
		end
	end
	local printed = {}
	local env = setmetatable({ tool = group, comp = comp, print = function(s) printed[#printed + 1] = s end },
		{ __index = _G })
	local fn = assert(load(DR_LoadScript, "LoadDrops", "t", env))
	fn()
	local live = {}
	for _, c in ipairs(curves) do if not c.deleted and c.frames then live[#live + 1] = c end end
	return fuse, live, indexed, printed, curves
end

local GOOD = "DropReframer drops 1\nset HeTheySet\nvideo HeTheySet.mp4\nfps 24\nhold 15\n"
	.. "visits C,,D\nviews C,D\nkeys 1428 1; 1440 2; 1800 2; 1812 3\n"

-- Nothing chosen yet
local fuse = setup({ DropData = "", DropFile = "" })
check("no file: asks for one", fuse.set.Status and fuse.set.Status:find("Pick the set's") ~= nil, fuse.set.Status)
fuse = setup({ DropData = "", DropFile = "/x/set.drops" })
check("file not read yet: says so", fuse.set.Status:find("Couldn't read /x/set.drops") ~= nil, fuse.set.Status)
fuse = setup({ DropData = "time,accept\n", DropFile = "/x/drops.csv" })
check("wrong file refused", fuse.set.Status:find("wasn't made by make_drops") ~= nil, fuse.set.Status)
check("wrong file sets nothing", fuse.connected == nil)
fuse = setup({ DropData = "DropReframer drops 1\nkeys \n" })
check("no keyframes refused", fuse.set.Status:find("no keyframes") ~= nil, fuse.set.Status)

-- Resolve plays back handles given as offsets: the first try is kept
for _, text in ipairs({ GOOD, (GOOD:gsub("\n", "\r\n")) }) do
	local f, live, indexed, printed = setup({ DropData = text, DropFile = "/x/HeTheySet.drops" }, 24, "offsets")
	local kf = live[1] and live[1].frames
	check("one curve kept and connected", #live == 1 and f.connected == live[1], #live)
	check("no keyframes set one by one", next(indexed) == nil)
	check("4 keyframes", kf and kf[1428] and kf[1440] and kf[1800] and kf[1812])
	if kf then
		check("values", kf[1428][1] == 1 and kf[1440][1] == 2 and kf[1800][1] == 2 and kf[1812][1] == 3)
		check("ends have one handle", kf[1428].LH == nil and kf[1812].RH == nil)
		check("right handle as offset", kf[1428].RH[1] == 4 and math.abs(kf[1428].RH[2] - 1 / 3) < 1e-9)
		check("left handle as offset", kf[1440].LH[1] == -4 and math.abs(kf[1440].LH[2] + 1 / 3) < 1e-9)
		check("flat hold", kf[1440].RH[2] == 0 and kf[1800].LH[2] == 0)
	end
	check("visit views set", f.set.VisitViews == "C,,D", f.set.VisitViews)
	check("views switched on", f.set.UseViewC == 1 and f.set.UseViewD == 1 and f.set.UseViewE == nil)
	check("in one undo step", f.undo == 2)
	check("status", f.set.Status:find("^Loaded 4 keyframes for HeTheySet %(handles as offsets%)%.") ~= nil, f.set.Status)
	check("status shows the check", f.set.Status:find("mid%-move 1%.5000, mid%-hold 2%.0000") ~= nil, f.set.Status)
	check("printed to the Console", printed[1]:find("^%[DropReframer%] Loaded 4 keyframes") ~= nil, printed[1])
end

-- Resolve plays back handles given as positions: offsets fail, positions kept, failed curve deleted
local fp, livep, _, _, allp = setup({ DropData = GOOD }, 24, "positions")
check("positions kept", #livep == 1 and fp.connected == livep[1] and livep[1].frames[1428].RH[1] == 1432)
check("failed curve deleted", #allp == 2 and allp[1].deleted == true)
check("status names positions", fp.set.Status:find("%(handles as positions%)") ~= nil, fp.set.Status)
check("status shows both tries", fp.set.Status:find("handles as offsets: mid%-move 1%.0041, mid%-hold 2%.1709") ~= nil, fp.set.Status)

-- Neither plays back straight: says so, keeps one curve
local fn2, liven = setup({ DropData = GOOD }, 24, "none")
check("no match reported", fn2.set.Status:find("no encoding played back straight") ~= nil, fn2.set.Status)
check("no match keeps one curve", #liven == 1)

-- Frame rate check
fuse = setup({ DropData = GOOD }, 25)
check("rate mismatch warned", fuse.set.Status:find("Warning: the drops were timed at 24.000 fps") ~= nil, fuse.set.Status)
fuse = setup({ DropData = GOOD:gsub("fps 24", "fps 30000/1001") }, 29.97002997)
check("NTSC rate matches", fuse.set.Status:find("^Loaded 4 keyframes") ~= nil and not fuse.set.Status:find("Warning"), fuse.set.Status)

-- No comp:BezierSpline: keyframes one by one
local fb, _, indexed = setup({ DropData = GOOD }, 24, "offsets", true)
check("fallback sets each keyframe", indexed[1428] == 1 and indexed[1812] == 3)
check("fallback says so", fb.set.Status:find("one by one") ~= nil, fb.set.Status)

-- Loading again deletes the earlier curve
local oldCurve = { deleted = false, frames = nil }
oldCurve.Delete = function(self) self.deleted = true end
local again, livea = setup({ DropData = GOOD }, 24, "offsets", false, oldCurve)
check("reload connects the new curve", again.connected == livea[1])
check("reload deletes the earlier curve", oldCurve.deleted == true)

print(string.format("%d passed, %d failed", passed, failed))
os.exit(failed == 0 and 0 or 1)
