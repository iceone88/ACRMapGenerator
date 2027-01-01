using System.Buffers.Binary;
using System.Numerics;
using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;
using CUE4Parse.MappingsProvider.Usmap;
using static AcrRef.Splines;

namespace AcrRef;

/// (fork extension) The replay's TV cameras beside the stage's road (#2; `stage-build --replay-cameras 1`, the spec's
/// ReplayCameras). Hafren South's gameplay cell has them all in one actor (BC_ReplayCamerasActor_C, 37 TvCameraComponents,
/// listed in its InstanceComponents). Left as they are they stand where Hafren's road is: some hundred metres from the
/// stage's, below its ground.
/// - A camera is in use from its StartSplineDist (cm along CenterSpline) to the next one's. It follows the car
///   (TrackingSettings) and zooms with it (ZoomSettings: from one focal length to another between two distances).
/// - The road is shared out in equal stretches of about EveryM, a camera beside each. The numbers below are those of the
///   game's own ten stages (1250 cameras): a camera per 151 m of road, 5.8 m from the centre line, 2 m over the road, 40 % into its stretch.
/// - Where they stand is the Stage IR's `replay/cameras.json` (its producer knows what stands beside the road, and places them
///   where they see the car). An IR without it has them placed here, by the ground alone (near the road's height, clear of every
///   part of the road): trees, buildings and banks between camera and car are not looked at.
/// - Every camera is the data of one of Hafren's with its own place, stretch and zoom. A longer stage gets more components; on a
///   stage too short for 37 the ones left over start after the road's end, so they are never in use.
internal static class ReplayCameras
{
    const string ActorClass = "BC_ReplayCamerasActor_C", Camera = "TvCameraComponent", Schema = "replay_cameras/1";
    const double EveryM = 150;        // m of road per camera, about
    const double FromCentreM = 6;     // m from the centre line, when the road is narrow enough for ClearM
    const double ClearM = 2;          // m beyond the edge of any part of the road, at least
    const double FarthestM = 60;      // m beyond it, at most (one set by hand; export/replay_cameras.py)
    const double OverRoadM = 2, OverGroundM = 1.5;   // the lens: this high over the road, and over the ground it stands on
    const double StepM = 3;           // ground further than this above or below the road: no camera there
    const double CarM = 0.75;         // the point of the car it looks at, over the road (the game's cameras: 0.5 to 0.85)
    const double FrameM = 8;          // m across the picture at the car: the unchanged default
    const double MaxFrameM = 20;     // widest per-camera frame offered by 5 · Cameras
    const double SensorMm = 23.76;    // the filmback's width: FieldOfView = 2 atan(SensorMm / 2 / focal length)
    const double MinMm = 24, MaxMm = 260;   // focal lengths (the game's, but for a few)
    const double NearM = 8;           // m of road before and after the camera where the zoom rests: the car is passing
    const double ZoomMinM = 10;       // no zoom over less road than this
    const double ParkedM = 100_000;   // m after the road's end: where a camera left over starts
    static readonly double[] Along = [0.4, 0.5, 0.3, 0.6, 0.2, 0.7];   // places tried, as parts of the stretch
    static readonly double[] Out = [0, 1.5, 3, 5];                     // ... and m further out

    /// A camera: the stretch of the road it is in use on and the point it stands at (cm along the line), its lens, the side
    /// (1: right) and how high over the ground it is (cm; null: not known, or no level ground there).
    readonly record struct Cam(double From, double To, double S, V3 At, int Side, double? Over, double FrameWidthM = FrameM);

    /// Puts the cell's cameras along the road. line: the road's centre (UE cm); edges: its edges; outRoot: where the collision
    /// is written; toSpline: cm along line -> cm along the CenterSpline written.
    public static JsonObject Place(LegacyPackage cell, TypeMappings mappings, StageBuild.Ir ir, StageBuild.Placement pl, StageBuild.Polyline line, RoadCorridor edges, string outRoot, Func<double, double> toSpline)
    {
        int actor = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportClass(e) == ActorClass);
        var root = Root(cell, actor, mappings);
        var cams = Cameras(cell, actor);
        int host = cams.Count;
        var template = cell.GetExportData(cams[0]);
        var given = FromIr(ir, pl, line);
        var places = given ?? ByGround(line, edges, Ground(outRoot));
        int count = places.Count;
        Grow(cell, actor, cams, count);

        var list = new JsonArray();
        foreach (var (c, e) in places.Zip(cams))
        {
            cell.SetExportData(e, Data(template, mappings, c, c.At - root, line, toSpline));
            list.Add(new JsonObject
            {
                ["name"] = cell.ExportName(e), ["from_m"] = toSpline(c.From) / 100, ["at_m"] = c.S / 100, ["side"] = c.Side > 0 ? "right" : "left",
                ["location"] = new JsonArray(c.At.X, c.At.Y, c.At.Z), ["over_ground_m"] = c.Over / 100,
                ["frame_width_m"] = c.FrameWidthM,
            });
        }
        // left over: at the last camera's place, after the road's end
        for (int i = count; i < cams.Count; i++)
            cell.SetExportData(cams[i], UnvEdit.With(cell.GetExportData(cams[count - 1]), mappings, Camera, Camera, "StartSplineDist",
                                                     F32(toSpline(line.Length) + (ParkedM + i) * 100)));
        int forced = given is null ? places.Count(c => c.Over is null) : 0;
        Console.WriteLine($"replay cameras: {count} along {line.Length / 100:0} m of road, {(given is null ? "by the ground alone" : "where the Stage IR has them")} (host {host}; {cams.Count - count} left over)" +
                          (forced > 0 ? $"; {forced} with no level ground beside the road" : ""));
        return new JsonObject { ["host"] = host, ["count"] = count, ["left_over"] = cams.Count - count, ["from_ir"] = given is not null, ["no_level_ground"] = forced, ["cameras"] = list };
    }

    /// The Stage IR's cameras (replay/cameras.json, a variant's own: variants/<name>/replay/cameras.json; docs/stage-ir.md); null when it has none.
    static List<Cam>? FromIr(StageBuild.Ir ir, StageBuild.Placement pl, StageBuild.Polyline line)
    {
        var path = Path.Combine(ir.DriveDir, "replay", "cameras.json");
        if (!File.Exists(path)) return null;
        var j = JsonNode.Parse(File.ReadAllText(path))!;
        if (j["schema"]?.GetValue<string>() != Schema) throw new InvalidDataException($"{path}: schema {j["schema"]}, expected {Schema}");
        var cameras = j["cameras"]!.AsArray();
        if (cameras.Count == 0) return null;
        // gates[].distance -> cm along the line through the gates
        double Cm(double m)
        {
            int i = Math.Max(1, ir.Gates.FindIndex(g => g.distance >= m) is var n and >= 0 ? n : ir.Gates.Count - 1);
            double a = ir.Gates[i - 1].distance, b = ir.Gates[i].distance;
            return line.S[i - 1] + Math.Clamp((m - a) / Math.Max(b - a, 1e-6), 0, 1) * (line.S[i] - line.S[i - 1]);
        }
        var from = cameras.Select(c => c!["from_m"]!.GetValue<double>()).ToList();
        if (from[0] != 0 || from.Zip(from.Skip(1)).Any(p => p.First >= p.Second) || from[^1] >= ir.TotalM)
            throw new InvalidDataException($"{path}: the cameras' from_m are to start at 0 and go up to the end of the road");
        return [.. cameras.Select((c, i) =>
        {
            double width = c!["frame_width_m"]?.GetValue<double>() ?? FrameM;
            if (width < FrameM || width > MaxFrameM)
                throw new InvalidDataException(path + ": camera " + (i + 1) + " frame_width_m " + width + " is outside " + FrameM + " to " + MaxFrameM + " m");
            return new Cam(Cm(from[i]), i + 1 < from.Count ? Cm(from[i + 1]) : line.Length, Cm(c["at_m"]!.GetValue<double>()),
                             pl.ToUe([.. c["position"]!.AsArray().Select(v => v!.GetValue<double>())]), c["side"]!.GetValue<string>() == "right" ? 1 : -1, null, width);
        })];
    }

    /// Cameras on equal stretches of about EveryM. ground: the highest collision surface (cm) at a place.
    static List<Cam> ByGround(StageBuild.Polyline line, RoadCorridor edges, Func<V3, double?> ground)
    {
        int count = Math.Max(1, (int)Math.Round(line.Length / (EveryM * 100)));
        double step = line.Length / count;
        return [.. Enumerable.Range(0, count).Select(i => Spot(line, edges, ground, i * step, (i + 1) * step, i))];
    }

    /// The camera of the stretch a..b (cm). Nowhere level beside the road: over the road's edge at the stretch's usual place.
    static Cam Spot(StageBuild.Polyline line, RoadCorridor edges, Func<V3, double?> ground, double a, double b, int nth)
    {
        // inside a bend the car stays in view longest; else the sides take turns
        double bend = Bend(line, a, b);
        int first = Math.Abs(bend) > 15 * Math.PI / 180 ? Math.Sign(bend) : nth % 2 == 0 ? 1 : -1;
        (double cost, V3 at, double s, int side, double over)? best = null;
        foreach (int side in new[] { first, -first })
            for (int k = 0; k < Along.Length; k++)
                foreach (double further in Out)
                {
                    double s = a + Along[k] * (b - a);
                    var road = line.At(s, 0, 0, out _);
                    double off = Beside(line, edges, s, side) + further * 100;
                    var p = line.At(s, side * off, 0, out _);
                    if (edges.Query(p.X, p.Y).clearance < ClearM * 100 - 1) continue;   // another part of the road, a hairpin's
                    if (ground(p) is not { } z || Math.Abs(z - road.Z) > StepM * 100) continue;
                    double lens = Math.Max(road.Z + OverRoadM * 100, z + OverGroundM * 100);
                    // ground higher than the road hides the car's way to the camera; then the place, the side and the distance
                    double cost = Math.Max(0, z - road.Z) / 100 + 0.3 * Math.Max(0, road.Z - z) / 100 + 0.25 * k + 0.2 * further + (side == first ? 0 : 0.5);
                    if (best is null || cost < best.Value.cost) best = (cost, p with { Z = lens }, s, side, lens - z);
                }
        if (best is { } f) return new(a, b, f.s, f.at, f.side, f.over);
        double usual = a + Along[0] * (b - a);
        var q = line.At(usual, first * Beside(line, edges, usual, first), (OverRoadM + 1) * 100, out _);
        return new(a, b, usual, q, first, null);
    }

    /// How far (cm) from the centre line a camera stands at s: FromCentreM, or ClearM beyond the edge of a wider road.
    static double Beside(StageBuild.Polyline line, RoadCorridor edges, double s, int side)
    {
        var p = line.At(s, side * FromCentreM * 100, 0, out _);
        return FromCentreM * 100 + Math.Max(0, ClearM * 100 - edges.Query(p.X, p.Y).clearance);
    }

    /// How much the road turns from a to b (radians, right positive: UE's yaw).
    static double Bend(StageBuild.Polyline line, double a, double b)
    {
        double sum = 0, step = 500;
        line.At(a, 0, 0, out double h);
        for (double s = a + step; s < b; s += step)
        {
            line.At(s, 0, 0, out double n);
            sum += StageBuild.NormDeg((n - h) * 180 / Math.PI) * Math.PI / 180;
            h = n;
        }
        return sum;
    }

    // ---------------- the component ----------------

    /// A camera's data: the template's with its place (rel: in the actor's frame), its stretch of the road and its zoom.
    static byte[] Data(byte[] template, TypeMappings mappings, Cam cam, V3 rel, StageBuild.Polyline line, Func<double, double> toSpline)
    {
        var (a, b, s, at, _, _, _) = cam;
        V3 Car(double d) => line.At(d, 0, CarM * 100, out _);
        double Focal(double d) => Math.Clamp(SensorMm * (Car(d) - at).Length / (FrameM * 100), MinMm, MaxMm) * FrameM / cam.FrameWidthM;
        double[] Look(double d)
        {
            var v = Car(d) - at;
            return [Math.Atan2(v.Z, Math.Sqrt(v.X * v.X + v.Y * v.Y)) * 180 / Math.PI, Math.Atan2(v.Y, v.X) * 180 / Math.PI, 0];
        }
        var zooms = new List<byte[]>();
        void Zoom(double from, double to)
        {
            if (to - from < ZoomMinM * 100) return;
            zooms.Add(UnvEdit.Struct(mappings, "CameraZoomSettings",
                ("StartSplineDist", F32(toSpline(from))), ("EndSplineDist", F32(toSpline(to))),
                ("StartFocalLength", F32(Focal(from))), ("EndFocalLength", F32(Focal(to))), ("InterpExp", F32(2))));
        }
        Zoom(a, s - NearM * 100);
        Zoom(s + NearM * 100, b);
        byte[] start = F64(Look(a)), end = F64(Look(b));
        var tracking = UnvEdit.Struct(mappings, "CameraTrackingSettings",
            ("bEnableTracking", [1]), ("RelativeOffset", F64(0, 0, CarM * 100)), ("StartingRotation", start), ("EndingRotation", end));
        double mm = Focal(a);
        var d = template;
        void Set(string owner, string property, byte[] value) => d = UnvEdit.With(d, mappings, Camera, owner, property, value);
        if (cam.FrameWidthM > FrameM)
        {
            // CurrentFocalLength is constrained by LensSettings.MinFocalLength. Lower that bound only for this
            // camera, far enough to permit its requested wider frame; retain the lens' other existing settings.
            var lensBytes = UnvEdit.Value(d, mappings, Camera, "CineCameraComponent", "LensSettings");
            var lensFields = lensBytes is null
                ? new Dictionary<string, byte[]?>()
                : UnvEdit.Fields(lensBytes, mappings, "CameraLensSettings");
            lensFields["MinFocalLength"] = F32(MinMm * FrameM / cam.FrameWidthM);
            Set("CineCameraComponent", "LensSettings",
                UnvEdit.Struct(mappings, "CameraLensSettings", [.. lensFields.Select(x => (x.Key, x.Value))]));
        }
        Set(Camera, "StartSplineDist", F32(toSpline(a)));
        Set(Camera, "TrackingSettings", tracking);
        Set(Camera, "DefaultFocalLength", F32(mm));
        Set(Camera, "ZoomSettings", [.. BitConverter.GetBytes(zooms.Count), .. zooms.SelectMany(z => z)]);
        Set("CineCameraComponent", "CurrentFocalLength", F32(mm));
        Set("CineCameraComponent", "CurrentFocusDistance", F32((Car(a) - at).Length));
        Set("CameraComponent", "FieldOfView", F32(2 * Math.Atan(SensorMm / 2 / mm) * 180 / Math.PI));
        Set("SceneComponent", "RelativeLocation", F64(rel.ToArray()));
        Set("SceneComponent", "RelativeRotation", start);
        return d;
    }

    static byte[] F32(double v) => BitConverter.GetBytes((float)v);
    static byte[] F64(params double[] v) => [.. v.SelectMany(BitConverter.GetBytes)];

    // ---------------- the actor ----------------

    /// The world place of the actor's root, which the cameras are attached to (it is not turned or scaled).
    static V3 Root(LegacyPackage cell, int actor, TypeMappings mappings)
    {
        int root = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportOuter(e) == actor + 1 && cell.ExportName(e) == "DefaultSceneRoot");
        var d = cell.GetExportData(root);
        if (UnvEdit.Triple(d, mappings, cell.ExportClass(root), "RelativeRotation").Any(v => v != 0)) throw new InvalidDataException("the replay cameras' actor is turned");
        return V3.From(UnvEdit.Triple(d, mappings, cell.ExportClass(root), "RelativeLocation"));
    }

    /// The actor's cameras in the order of its InstanceComponents: the game's own are in the order of the road there, and so are these.
    static List<int> Cameras(LegacyPackage cell, int actor)
    {
        var cams = Enumerable.Range(0, cell.ExportCount).Where(e => cell.ExportOuter(e) == actor + 1 && cell.ExportClass(e) == Camera).ToList();
        var d = cell.GetExportData(actor);
        int at = InstanceComponents(d, cams);
        return [.. Enumerable.Range(0, cams.Count).Select(k => BitConverter.ToInt32(d, at + 4 + 4 * k) - 1)];
    }

    /// Adds components (copies of the first camera's export) until the actor has `want`, in its InstanceComponents too.
    static void Grow(LegacyPackage cell, int actor, List<int> cams, int want)
    {
        if (want <= cams.Count) return;
        var d = cell.GetExportData(actor);
        int at = InstanceComponents(d, cams), old = cams.Count;
        var entry = cell.ExportEntry(cams[0]);
        int I(int o) => BinaryPrimitives.ReadInt32LittleEndian(entry.AsSpan(o));
        var deps = cell.ExportDeps(cams[0]);
        int[] Of(string kind) => deps.Where(x => x.kind == kind).Select(x => x.index).ToArray();
        var taken = cams.Select(cell.ExportName).ToHashSet();
        for (int n = 1; cams.Count < want; n++)
        {
            string name = $"TvCamera{n}";
            if (!taken.Add(name)) continue;
            int e = cell.AddExport(I(0), I(8), actor + 1, name, 0, BinaryPrimitives.ReadUInt32LittleEndian(entry.AsSpan(24)), I(52) != 0, cell.GetExportData(cams[0])) - 1;
            cell.SetExportDeps(e, Of("SBS"), Of("CBS"), Of("SBC"), Of("CBC"));
            cams.Add(e);
        }
        var added = cams.Skip(old).Select(e => e + 1).ToList();
        cell.AddExportDeps(actor, "CBS", added);
        int end = at + 4 + 4 * old;
        cell.SetExportData(actor, [.. d[..at], .. BitConverter.GetBytes(cams.Count), .. d[(at + 4)..end], .. added.SelectMany(BitConverter.GetBytes), .. d[end..]]);
    }

    /// Where the actor's data lists the cameras (InstanceComponents: their count, then their package indices in any order). The
    /// actor's class is a blueprint's, not in the mappings, so the list is found by what it holds.
    static int InstanceComponents(byte[] d, List<int> cams)
    {
        var want = cams.Select(e => e + 1).ToHashSet();
        var found = Enumerable.Range(0, Math.Max(0, d.Length - 4 - 4 * cams.Count + 1))
            .Where(p => BitConverter.ToInt32(d, p) == cams.Count && Enumerable.Range(0, cams.Count).Select(k => BitConverter.ToInt32(d, p + 4 + 4 * k)).ToHashSet().SetEquals(want)).ToList();
        return found.Count == 1 ? found[0] : throw new InvalidDataException($"the replay cameras' actor lists its {cams.Count} cameras {found.Count} times, expected once");
    }

    // ---------------- checks ----------------

    /// stage-check: the cell as written has the report's cameras, in the order of the road, beside it.
    public static int Check(LegacyPackage cell, JsonNode report, RoadCorridor edges, string usmap, TextWriter w)
    {
        int fail = 0;
        void C(bool ok, string msg) { w.WriteLine($"{(ok ? "PASS" : "FAIL")} {msg}"); if (!ok) fail++; }
        var mappings = Mappings(usmap);
        int actor = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportClass(e) == ActorClass);
        var cams = Cameras(cell, actor);
        var root = Root(cell, actor, mappings);
        var read = cams.Select(e => (name: cell.ExportName(e), from: StartOf(cell.GetExportData(e), mappings),
                                     at: root + V3.From(UnvEdit.Triple(cell.GetExportData(e), mappings, Camera, "RelativeLocation")))).ToDictionary(c => c.name);
        var wanted = report["cameras"]!.AsArray();
        if (wanted.FirstOrDefault(c => !read.ContainsKey(c!["name"]!.GetValue<string>())) is { } lost)
        {
            C(false, $"replay cameras: {lost["name"]} is not in the actor's list");
            return fail;
        }
        var used = wanted.Select(c => read[c!["name"]!.GetValue<string>()]).ToList();
        int placed = wanted.Zip(used).Count(x => Math.Abs(x.Second.from / 100 - x.First!["from_m"]!.GetValue<double>()) < 0.05
            && (x.Second.at - V3.From([.. x.First["location"]!.AsArray().Select(v => v!.GetValue<double>())])).Length < 0.1);
        C(placed == wanted.Count && cams.Count == wanted.Count + report["left_over"]!.GetValue<int>(),
          $"replay cameras: {placed} of {wanted.Count} in place, {cams.Count} in the actor's list");
        C(used[0].from == 0 && used.Select(c => c.name).SequenceEqual(cams.Take(used.Count).Select(cell.ExportName)) && used.Zip(used.Skip(1)).All(p => p.First.from < p.Second.from) && read.Values.Except(used).All(p => p.from > used[^1].from + ParkedM * 50),
          "replay cameras: from the start of the road on, one after the other; those left over after its end");
        var clear = used.Select(c => edges.Query(c.at.X, c.at.Y).clearance / 100).ToList();
        double farthest = report["from_ir"]!.GetValue<bool>() ? FarthestM : 15;   // one set by hand can be well away
        // a failure names the rule and the cameras off it, by their number from the start (as the app's 5 · Cameras counts
        // them) and where along the road they take over (the app shows the line: install/jobs.py)
        var off = clear.Select((c, i) => (c, i)).Where(x => x.c < ClearM - 0.1 || x.c >= farthest).ToList();
        string which = off.Count == 0 ? "" : $" (needs {ClearM - 0.1:0.0} to {farthest:0} m: "
            + string.Join(", ", off.Take(3).Select(x => $"camera {x.i + 1} at {x.c:0.0} m, from {used[x.i].from / 100:0} m"))
            + (off.Count > 3 ? $" and {off.Count - 3} more" : "") + ")";
        C(off.Count == 0, $"replay cameras: {clear.Min():0.0} to {clear.Max():0.0} m from the road's edge{which}");
        return fail;
    }

    /// stage-selftest: the host's own values written back give its bytes again (its 37 cameras have all the forms the game
    /// writes), and a list grown to `want` saves and reads back with the host's cameras first, as they were. Null when all is well.
    public static string? SelfTest(string path, string usmap, int want = 80)
    {
        var mappings = Mappings(usmap);
        var cell = new LegacyPackage(path);
        int actor = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportClass(e) == ActorClass);
        var cams = Cameras(cell, actor);
        var before = cams.Select(e => (name: cell.ExportName(e), data: cell.GetExportData(e))).ToList();
        foreach (var (name, data) in before)
            foreach (var (owner, property) in new[] { (Camera, "StartSplineDist"), (Camera, "TrackingSettings"), (Camera, "ZoomSettings"), ("CameraComponent", "FieldOfView"), ("CineCameraComponent", "LensSettings"), ("SceneComponent", "RelativeRotation") })
                if (UnvEdit.Value(data, mappings, Camera, owner, property) is { } v && !UnvEdit.With(data, mappings, Camera, owner, property, v).AsSpan().SequenceEqual(data))
                    return $"{name}: its own {property} written back changes its data";
        Grow(cell, actor, cams, want);
        var tmp = Directory.CreateTempSubdirectory("acrref-selftest-");
        try
        {
            var file = Path.Combine(tmp.FullName, Path.GetFileName(path));
            cell.SaveTo(file);
            var back = new LegacyPackage(file);
            var read = Cameras(back, actor);
            if (read.Count != want || read.Select(back.ExportName).Distinct().Count() != want) return $"{read.Count} cameras read back, expected {want} with a name each";
            if (!read.Take(before.Count).Select(e => (back.ExportName(e), Convert.ToHexString(back.GetExportData(e)))).SequenceEqual(before.Select(b => (b.name, Convert.ToHexString(b.data)))))
                return "the host's cameras changed";
            if (read.Any(e => !back.ExportDeps(e).Select(x => (x.kind, x.index)).SequenceEqual(back.ExportDeps(read[0]).Select(x => (x.kind, x.index))))) return "a camera added does not depend on what the host's do";
            return null;
        }
        finally { tmp.Delete(true); }
    }

    static double StartOf(byte[] d, TypeMappings mappings) => UnvEdit.Value(d, mappings, Camera, Camera, "StartSplineDist") is { } v ? BitConverter.ToSingle(v) : 0;

    static TypeMappings? _mappings;   // one usmap per run, read once for Place and Check
    public static TypeMappings Mappings(string usmap) =>
        _mappings ??= new FileUsmapTypeMappingsProvider(usmap, StringComparer.OrdinalIgnoreCase).MappingsForGame ?? throw new InvalidDataException("the replay cameras need the usmap (--usmap)");

    /// The collision written to outRoot as a height lookup (cm).
    static Func<V3, double?> Ground(string outRoot)
    {
        var (colliders, _, _) = BakedEdit.ParseColliders(File.ReadAllBytes(Path.ChangeExtension(HostPaths.Resolve(outRoot, HostPaths.Baked), ".uexp")));
        return p => BakedEdit.GroundHeight(colliders, new Vector2((float)(p.X / 100), (float)(p.Y / 100))) is { } z ? z * 100 : null;
    }
}
