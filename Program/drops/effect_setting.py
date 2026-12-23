"""Writes the DropReframer Edit page effect (.setting): the Fuse wrapped in a group, with every
control shown in the Edit page Inspector and, optionally, Position keyframes."""
import re

LETTERS = "ABCDEFGH"

# Every control of resolve/DropReframer.fuse, in Inspector order (tests check they match).
CONTROLS = (["DropFile", "LoadDrops", "Status",
             "EditView", "Position", "HomeView", "DropViews", "VisitViews", "TurnDirection"]
            + [x for i, l in enumerate(LETTERS)
               for x in ([f"UseView{l}"] if i >= 2 else []) + [f"{l}{c}" for c in ("FieldOfView", "Pitch", "Yaw", "Roll")]]
            + ["RectilinearProjection", "TinyPlanet", "AutoResolution", "Width", "Height",
               "OutputSTMap", "Edges"])

# Controls of the Fuse that the Edit page Inspector doesn't show.
HIDDEN = ["DropData"]

# Starting values that differ from the Fuse's defaults: View B looks behind the camera,
# so a move is visible before any view has been aimed.
STARTING_VALUES = {"BYaw": 180}


def _num(x):
    if isinstance(x, str):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return f"{x:g}" if isinstance(x, float) else str(x)


def spline(keys):
    """Fusion BezierSpline keyframes with straight (linear) segments: easing is done in the Fuse."""
    lines = []
    for i, (f, v) in enumerate(keys):
        parts = [_num(v)]
        if i > 0:
            pf, pv = keys[i - 1]
            parts.append(f"LH = {{ {_num(f - (f - pf) / 3)}, {_num(v - (v - pv) / 3)} }}")
        if i < len(keys) - 1:
            nf, nv = keys[i + 1]
            parts.append(f"RH = {{ {_num(f + (nf - f) / 3)}, {_num(v + (nv - v) / 3)} }}")
        lines.append(f"\t\t\t\t\t\t[{f}] = {{ {', '.join(parts)} }},")
    return "\n".join(lines)


def build(name, keys=None, values=None):
    """Text of a .setting file. name: shown in Resolve's Effects list (also the file name).
    values: extra starting values for the Fuse's controls, by control ID."""
    group = re.sub(r"\W", "_", name)
    if not group or group[0].isdigit():
        group = "DR_" + group
    inputs = ['\t\t\t\tMainInput1 = InstanceInput { SourceOp = "DropReframer1", Source = "Image", },']
    for i, c in enumerate(CONTROLS, start=1):
        inputs.append(f'\t\t\t\tInput{i} = InstanceInput {{ SourceOp = "DropReframer1", Source = "{c}", }},')
    start = {**STARTING_VALUES, **(values or {})}
    unknown = set(start) - set(CONTROLS)
    if unknown:
        raise ValueError(f"not controls of the Fuse: {sorted(unknown)}")
    values = [f"\t\t\t\t\t\t{k} = Input {{ Value = {_num(v)}, }}," for k, v in start.items()]
    tools = ""
    if keys:
        values.append('\t\t\t\t\t\tPosition = Input { SourceOp = "DropReframerPosition", Source = "Value", },')
        tools = ("\t\t\t\tDropReframerPosition = BezierSpline {\n"
                 "\t\t\t\t\tSplineColor = { Red = 250, Green = 128, Blue = 20 },\n"
                 "\t\t\t\t\tNameSet = true,\n"
                 "\t\t\t\t\tKeyFrames = {\n" + spline(keys) + "\n\t\t\t\t\t}\n"
                 "\t\t\t\t},\n")
    return f"""{{
	Tools = ordered() {{
		{group} = GroupOperator {{
			Inputs = ordered() {{
{chr(10).join(inputs)}
			}},
			Outputs = {{
				MainOutput1 = InstanceOutput {{ SourceOp = "DropReframer1", Source = "Output", }}
			}},
			ViewInfo = GroupInfo {{ Pos = {{ 0, 0 }} }},
			Tools = ordered() {{
				DropReframer1 = Fuse.DropReframer {{
					Inputs = {{
{chr(10).join(values)}
					}},
					ViewInfo = OperatorInfo {{ Pos = {{ 0, 0 }} }},
				}},
{tools}			}},
		}}
	}},
	ActiveTool = "{group}"
}}
"""
