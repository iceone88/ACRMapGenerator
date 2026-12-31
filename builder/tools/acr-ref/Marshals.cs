using System.Numerics;
using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;
using CUE4Parse.MappingsProvider.Usmap;
using static AcrRef.Splines;

namespace AcrRef;

/// (fork extension, prototype) The marshals at the start and at the stop zone (`stage-build --marshals-legacy <root>`, the spec's
/// Marshals): Hafren South's own, moved to the stage's road.
/// - Hafren's forward variant has them in two World Partition cells: the start's (the marshal who calls the car to the
///   line and sends it off, BC_StopMarshalStartSequence_C, 3 marshals at the line, 2 and a seated one with a clipboard
///   where the car starts) and the stop's (BC_StopMarshalEndSequence_C, 5 marshals, a seated one with a laptop). Those
///   cells are streamed by distance to their place in Hafren's grid, not to this stage's road, and scenery.toml leaves
///   them out, so a copy of each is saved as a level of its own below the stage's level (relocated with it) and
///   streamed in always loaded, as the service park is (ServicePark.AddStreamingLevel).
/// - In the copy each marshal keeps its distance along the road to the marker it belongs to (car start, start line or
///   stop trigger), its side and its distance to the road's edge (to the centre line for those standing on the road),
///   with its feet on this stage's collision, beside the road at most BesideM from its edge: the ground is level that far
///   at the start (ACRMapGenerator digs no ditch there when it makes the roadside); where it is not, within LevelM of
///   the road, the marshal stands nearer, on the road's rim at last. The one who starts the car walks WalkM into the road in front of
///   it and back, by his animation, at the height he is placed at: he always stands WalkM from the centre line, so that he stops
///   in the middle of the road, at the road's height and not that of lower ground beside it (he sank in to his ankles). At the stop the group stands on the road (#233): the one who stops the
///   car at the middle of it, as the start's stands at its line, and the rest spread across the road, their place on
///   each side in Hafren compressed into it (Hafren's stop is an open place 30 to 45 m wide); one that would stand
///   within GapM of another stands further along the road instead. The marshal's animation
///   triggers (SplineEventTrigger, the child actors of the ChildActorComponents ComeCloser and Start) keep their
///   distance along the road too.
/// - The rest of those cells (gantries, spectators and their sounds) is taken out of the copies' actor lists: StageBuild
///   has its own gantries, and the spectators' baked places are fitted to Hafren's ground.
internal static class Marshals
{
    const string Cells = @"acr\Content\Levels\WalesS4HafrenSouth\_Generated_\";
    const string World = "WalesS4HafrenSouth";   // the level's package (/Game/Levels/<World>) and its World object, in the cells too
    /// The copies' names and, per copy, its host cell, the gameplay cell's markers its actors can belong to, and whether
    /// it is the stop's: its marshals stand on the road, the one who stops the car at the middle of it and the rest
    /// spread across it (Hafren's stop is an open place 30 to 45 m wide where they stand ahead of the car).
    static readonly (string name, string cell, string[] markers, bool stop)[] Groups =
    [
        ("MarshalsStart", "A0I1JHQ2458PSST2XD0UTWQ2I", ["BC_CompleStartTargetPoint_C", "BC_StartSequenceTrigger_C"], false),
        ("MarshalsStop", "0QY7AIYF1F7BYQ1BH0V2NX22R", ["BC_EndSequenceTrigger_C"], true),
    ];
    /// The groups' host cells (Variants.SpareCells leaves them out).
    internal static IEnumerable<string> HostCells => Groups.Select(g => g.cell);

    const double CarM = 1.9;          // nearest a marshal stands to the centre line
    const double BesideM = 0.9;       // a marshal beside the road: at most this far from its edge
    const double OnEdgeM = 0.3;       // a marshal of the start with no level ground beside the road: this far inside its edge
    const double WalkM = 3;           // how far he walks into the road (DA_StopMarshal_StSq_3mt_Left_Config, his class's own)
    const double SinkM = 0.03;        // his feet at most this far below or above the road where he stops
    const double InsideM = 0.5;       // a marshal on the road: this far inside its edge at most
    const double GapM = 0.8;          // nearest two marshals of the stop stand to each other
    const double StepM = 1.2;         // ground further than this above or below the road: the marshal stands nearer to the road
    const double LevelM = 0.15;       // ... at the start, where they stand beside the road
    const double MaxTiltDeg = 2;       // people stand upright, whatever the ground's slope (Hafren's lean up to 5.7)
    const double EndMarginM = 3;      // no actor or trigger nearer than this to the ends of the road's line

    static string LevelFile(string name) => $@"acr\Content\Levels\{World}\{name}";
    static bool IsStopper(string cls) => cls.StartsWith("BC_StopMarshal");   // the one who stops the car at the stop
    static bool IsMarshal(string cls) => cls.StartsWith("BC_Marshal") || IsStopper(cls);

    /// A road to place along, UE cm: Hafren's (its gameplay cell's splines) or the stage's.
    sealed class RoadOf(IReadOnlyList<V3> centre, RoadCorridor edges, List<BakedEdit.Collider> ground)
    {
        public readonly StageBuild.Polyline Line = new([.. centre]);

        public static RoadOf Hafren(string legacy)
        {
            var cell = new LegacyPackage(HostPaths.Resolve(legacy, HostPaths.Cell));
            List<V3> Points(string spline) =>
                [.. Splines.SplitComponent(cell.GetExportData(cell.FindExport(spline, "DMSplineComponent"))).Curves.Position.Points.Select(p => V3.From(p.Out))];
            var centre = Points("CenterSpline");
            return new(centre, new(centre, Points("LeftBorderSpline"), Points("RightBorderSpline")), []);
        }

        /// Highest collision surface (cm) at a place.
        public double? Ground(V3 p) => BakedEdit.GroundHeight(ground, new Vector2((float)(p.X / 100), (float)(p.Y / 100))) is { } z ? z * 100 : null;

        /// Half the road's width (cm) on the side of `lateral` at s.
        public double HalfWidth(double s, double lateral)
        {
            double far = Math.Max(Math.Abs(lateral), 50) * (lateral < 0 ? -1 : 1);
            var p = Line.At(s, far, 0, out _);
            return Math.Abs(far) - edges.Query(p.X, p.Y).clearance;
        }
    }

    static V3 Turn(double[] pyr, V3 v)
    {
        var (x, y, z) = ObjectColliders.RotationAxes(pyr[0], pyr[1], pyr[2]);
        return x * v.X + y * v.Y + z * v.Z;
    }
    static V3 TurnBack(double[] pyr, V3 v)
    {
        var (x, y, z) = ObjectColliders.RotationAxes(pyr[0], pyr[1], pyr[2]);
        double Dot(V3 a) => a.X * v.X + a.Y * v.Y + a.Z * v.Z;
        return new(Dot(x), Dot(y), Dot(z));
    }
    static string M(double cm) => (cm / 100).ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);

    static TypeMappings? _mappings;   // one usmap per run, read once for Build and Check
    static TypeMappings Mappings(string usmap) =>
        _mappings ??= new FileUsmapTypeMappingsProvider(usmap, StringComparer.OrdinalIgnoreCase).MappingsForGame ?? throw new InvalidDataException("the marshals need the usmap (--usmap)");

    /// Writes the two levels under outRoot and streams them in from its persistent level. Runs after the gameplay cell,
    /// the collision and the persistent level's other edits. fullLegacy: a legacy root with all of Hafren's cells; stage,
    /// edges: the stage's road as StageBuild made it (its written cell is not read back: 225 MB on an 11 km stage).
    public static JsonObject Build(Options o, string fullLegacy, string outRoot, StageBuild.CellInfo stage, RoadCorridor edges)
    {
        var clock = System.Diagnostics.Stopwatch.StartNew();
        var mappings = Mappings(o.Usmap);
        var host = RoadOf.Hafren(fullLegacy);
        var road = new RoadOf(stage.CentreUe, edges, Ground(outRoot));
        var levels = new JsonObject();
        var persistentPath = HostPaths.Resolve(outRoot, Scenery.Persistent);
        var persistent = new LegacyPackage(persistentPath);
        foreach (var (name, cell, pkg, marshals, left) in MoveGroups(fullLegacy, stage, host, road, mappings))
        {
            AsLevel(pkg, name, cell, mappings);
            var removed = RemoveActors(pkg, left);
            pkg.SaveTo(Path.Combine(outRoot, LevelFile(name) + ".umap"));
            ServicePark.AddStreamingLevel(persistent, $"/Game/Levels/{World}/{name}", World, name + "Streaming", 0, 0, 0, 0);
            levels[name] = new JsonObject { ["host_cell"] = cell, ["marshals"] = marshals, ["left_out"] = LeftOut(removed) };
            Console.WriteLine($"marshals: {name}, {marshals.Count} placed");
            foreach (var m in marshals) Console.WriteLine($"  {m!["what"]}");
        }
        persistent.SaveTo(persistentPath);
        Console.WriteLine($"marshals: {clock.Elapsed.TotalSeconds:0.0} s");
        return levels;
    }

    static List<BakedEdit.Collider> Ground(string outRoot) =>
        BakedEdit.ParseColliders(File.ReadAllBytes(Path.ChangeExtension(HostPaths.Resolve(outRoot, HostPaths.Baked), ".uexp"))).Item1;

    static JsonObject LeftOut(List<string> removed) =>
        new(removed.GroupBy(x => x).OrderBy(g => g.Key).Select(g => KeyValuePair.Create(g.Key, (JsonNode?)g.Count())));

    /// Each group's cell copied from Hafren with its marshals moved to the road (their report), and the actors to take out of it.
    static IEnumerable<(string name, string cell, LegacyPackage pkg, JsonArray marshals, List<int> left)> MoveGroups(
        string fullLegacy, StageBuild.CellInfo stage, RoadOf host, RoadOf road, TypeMappings mappings)
    {
        foreach (var (name, cell, markers, stop) in Groups)
        {
            var pkg = new LegacyPackage(HostPaths.Resolve(fullLegacy, Cells + cell));
            var marshals = new JsonArray();
            var left = new List<int>();   // actors taken out of the level
            var actors = Scenery.LevelActors(pkg).ToList();
            // the stop's group on the road (#233): how far from the centre line the marshals of each side (true: left)
            // stand in Hafren, to compress their place on each side into the road
            var sides = !stop ? null : actors.Where(a => IsMarshal(pkg.ExportClass(a.actor)) && !IsStopper(pkg.ExportClass(a.actor)))
                .Select(a => host.Line.Project(Body(pkg, a.actor, a.comps, mappings).loc).lateral).ToLookup(l => l < 0, Math.Abs);
            var taken = !stop ? null : new List<(double s, double lat)>();   // where the stop's marshals stand so far
            foreach (var (actor, comps) in actors)
            {
                var cls = pkg.ExportClass(actor);
                if (cls is "WorldSettings" or "SplineEventTrigger") continue;
                if (IsMarshal(cls) && Move(pkg, actor, comps, markers.ToDictionary(m => m, m => stage.Moved[m]), sides, taken, host, road, mappings) is { } moved) marshals.Add(moved);
                else if (cls != "Model") left.Add(actor);   // a Model is in the level but not an actor; not in its list
            }
            yield return (name, cell, pkg, marshals, left);
        }
    }

    // ---------------- a stage with variants (Variants.cs) ----------------

    /// m around the marshals: their cell's content bounds.
    const double BoundsM = 10;

    /// A stage with variants: each one's marshals, at its own start and stop, moved as Build moves them, in cells that load
    /// with that variant's layer alone instead of always-loaded levels (those would stand in the road of the other
    /// variants). A group takes one of Hafren's cells (none of which a stage with variants loads): the copy is saved as that
    /// cell's package, Scenery gives the cell the variant's layer, and Variants.Stream takes it off Hafren's grid
    /// (Variants.Drive.MarshalCells). legacy: the root with the persistent level. Runs before Scenery.Build.
    public static JsonObject BuildDrives(Options o, string fullLegacy, string legacy, string outRoot, List<Variants.Drive> drives)
    {
        var clock = System.Diagnostics.Stopwatch.StartNew();
        var mappings = Mappings(o.Usmap);
        var host = RoadOf.Hafren(fullLegacy);
        var ground = Ground(outRoot);
        var spare = new Queue<string>(Variants.MarshalCells(legacy, drives));
        var report = new JsonObject();
        foreach (var d in drives)
        {
            var road = new RoadOf(d.Info!.CentreUe, d.Road!, ground);
            var groups = new JsonObject();
            foreach (var (name, cell, pkg, marshals, left) in MoveGroups(fullLegacy, d.Info, host, road, mappings))
            {
                var at = marshals.Select(m => m!["location"]!.AsArray().Select(v => v!.GetValue<double>()).ToArray()).Select(v => new V3(v[0], v[1], v[2])).ToList();
                if (at.Count == 0) { groups[name] = new JsonObject { ["left_out"] = "no marshal on the road" }; Console.WriteLine($"marshals: {d.Name} {name}: none on the road"); continue; }
                double b = BoundsM * 100;
                V3 lo = new(at.Min(p => p.X) - b, at.Min(p => p.Y) - b, at.Min(p => p.Z) - b), hi = new(at.Max(p => p.X) + b, at.Max(p => p.Y) + b, at.Max(p => p.Z) + b);
                string taken = spare.Dequeue();
                Variants.RenameCell(pkg, cell, taken);
                var removed = RemoveActors(pkg, left);
                pkg.SaveTo(Path.Combine(outRoot, Cells + taken + ".umap"));
                d.MarshalCells[taken] = (lo, hi);
                groups[name] = new JsonObject
                {
                    ["host_cell"] = cell, ["cell"] = taken, ["layer"] = d.Layer,
                    ["marshals"] = marshals, ["left_out"] = LeftOut(removed),
                };
                Console.WriteLine($"marshals: {d.Name} {name}, {marshals.Count} placed, in cell {taken}");
                foreach (var m in marshals) Console.WriteLine($"  {m!["what"]}");
            }
            report[d.Name] = groups;
        }
        Console.WriteLine($"marshals: {clock.Elapsed.TotalSeconds:0.0} s");
        return new JsonObject { ["drives"] = report };
    }

    /// The cells a stage with variants has its marshals in, and the layer each loads with (BuildDrives' report); null without variants.
    public static Dictionary<string, string>? CellLayers(JsonNode? report) =>
        report?["drives"] is JsonObject drives
            ? drives.SelectMany(d => d.Value!.AsObject()).Where(g => g.Value?["cell"] is not null)
                .ToDictionary(g => g.Value!["cell"]!.GetValue<string>(), g => g.Value!["layer"]!.GetValue<string>())
            : null;

    /// The marshal's root component and its place (world, cm).
    static (int comp, V3 loc) Body(LegacyPackage pkg, int actor, List<int> comps, TypeMappings mappings)
    {
        int body = comps.Single(c => pkg.ExportName(c) == "BodySkeletalMesh" && pkg.ExportOuter(c) == actor + 1);
        return (body, V3.From(UnvEdit.Triple(pkg.GetExportData(body), mappings, pkg.ExportClass(body), "RelativeLocation")));
    }

    /// Moves one marshal and its triggers to the stage's road; null when its place is past the ends of the road.
    static JsonObject? Move(LegacyPackage pkg, int actor, List<int> comps, Dictionary<string, (double host, double here)> markers, ILookup<bool, double>? sides, List<(double s, double lat)>? taken, RoadOf host, RoadOf road, TypeMappings mappings)
    {
        double[] Read(int c, string prop) => UnvEdit.Triple(pkg.GetExportData(c), mappings, pkg.ExportClass(c), prop);
        void Write(int c, string prop, double[] v) => pkg.SetExportData(c, UnvEdit.WithTriple(pkg.GetExportData(c), mappings, pkg.ExportClass(c), prop, v));

        var (body, loc) = Body(pkg, actor, comps, mappings);
        var rot = Read(body, "RelativeRotation");
        var (hs, hLat, _, hHead) = host.Line.Project(loc);
        var (marker, (markerHost, markerS)) = markers.MinBy(m => Math.Abs(m.Value.host - hs));
        double S(double hostS) => markerS + hostS - markerHost;
        double lo = EndMarginM * 100, hi = road.Line.Length - EndMarginM * 100, s = S(hs);
        if (s < lo || s > hi) return null;

        // sideways: on the road as far from its centre, beside it as far from its edge, on ground a person can stand on
        double hostHalf = host.HalfWidth(hs, hLat), half = road.HalfWidth(s, hLat), side = hLat < 0 ? -1 : 1, off = Math.Abs(hLat);
        double want, nearest, step = StepM * 100;
        if (sides is null)   // the start's: as Hafren had it, on the road or beside it
        {
            want = Math.Max(CarM * 100, off <= hostHalf ? Math.Min(off, half + BesideM * 100) : half + Math.Min(off - hostHalf, BesideM * 100));
            nearest = Math.Min(want, Math.Max(half - OnEdgeM * 100, CarM * 100));
            if (IsStopper(pkg.ExportClass(actor))) want = nearest = WalkM * 100;   // always: his walk ends in the middle of the road
            step = LevelM * 100;
        }
        else if (IsStopper(pkg.ExportClass(actor)))
        {
            want = nearest = 0;   // the stop's sequence marshal: the middle of the road, as the start's stands at its line (#233)
        }
        else
        {
            // the stop's others on the road: Hafren's place on the side compressed into it, the nearest at CarM from the centre
            var offs = sides[hLat < 0];
            double sideLo = offs.Min(), sideHi = offs.Max(), span = Math.Max(half - InsideM * 100 - CarM * 100, 0);
            want = CarM * 100 + (sideHi > sideLo ? (off - sideLo) / (sideHi - sideLo) * span : 0);
            nearest = CarM * 100;
        }
        double lat, roadZ, head;
        while (true)
        {
            lat = want;
            roadZ = road.Line.At(s, 0, 0, out head).Z;
            double? Step(double l) => road.Ground(road.Line.At(s, side * l, 0, out _)) - roadZ;
            while (lat > nearest && !(Math.Abs(Step(lat) ?? double.MaxValue) <= step)) lat = Math.Max(nearest, lat - 25);
            // the stop's sides, compressed into the road, can bring two together: the later one stands further along it
            if (taken is null || s + 25 > hi || !taken.Any(t => double.Hypot(s - t.s, side * lat - t.lat) < GapM * 100)) break;
            s += 25;
        }
        taken?.Add((s, side * lat));
        var at = road.Line.At(s, side * lat, 0, out _);
        // on the ground, whatever their height over Hafren's: there all stand on it but the one who starts the car, whose
        // place is on top of a START sign 0.7 m high (he floated here)
        double z = road.Ground(at) ?? roadZ;
        // the one who starts the car keeps this height on his walk into the road: that of the road where he stops
        if (sides is null && IsStopper(pkg.ExportClass(actor)))
        {
            double end = road.Ground(road.Line.At(s, side * (lat - WalkM * 100), 0, out _)) ?? roadZ;
            z = Math.Clamp(z, end - SinkM * 100, end + SinkM * 100);
        }
        var newLoc = at with { Z = z };

        // facing as it did relative to the road; tilted with the ground as Hafren's are, the sequence marshals upright
        double yaw = StageBuild.NormDeg(rot[1] + (head - hHead) * 180 / Math.PI);
        double[] newRot = [0, yaw, 0];
        var triggers = comps.Where(c => pkg.ExportClass(c) == "ChildActorComponent").ToList();
        if (triggers.Count == 0)
        {
            double Slope(double deg)
            {
                double r = deg * Math.PI / 180;
                V3 d = new(40 * Math.Cos(r), 40 * Math.Sin(r), 0);
                return road.Ground(at + d) is { } a && road.Ground(at - d) is { } b ? Math.Clamp(Math.Atan2(a - b, 80) * 180 / Math.PI, -MaxTiltDeg, MaxTiltDeg) : 0;
            }
            newRot = [Slope(yaw), yaw, -Slope(yaw + 90)];
        }
        Write(body, "RelativeLocation", newLoc.ToArray());
        Write(body, "RelativeRotation", newRot);

        // the triggers are attached to the marshal: their places on the road, back in the marshal's frame
        var notes = new List<string>();
        foreach (var c in triggers)
        {
            var (ts, tLat, tUp, _) = host.Line.Project(loc + Turn(rot, V3.From(Read(c, "RelativeLocation"))));
            double ns = Math.Clamp(S(ts), lo, hi);
            var p = road.Line.At(ns, tLat, tUp, out _);
            Write(c, "RelativeLocation", TurnBack(newRot, p - newLoc).ToArray());
            notes.Add($"{pkg.ExportName(c)} {M(ns)} m ({M(ns - s)} from it)");
        }
        return new JsonObject
        {
            ["actor"] = pkg.ExportName(actor), ["location"] = new JsonArray(newLoc.X, newLoc.Y, newLoc.Z), ["yaw"] = yaw,
            ["what"] = $"{pkg.ExportClass(actor)}: s {M(s)} m ({M(s - markerS)} from {marker}), {M(side * lat)} m right of the centre" +
                       (lat < want ? $" (wanted {M(side * want)}: the ground there is not level with the road)" : "") +
                       $", road half {M(half)} m (Hafren {M(side * off)} of {M(hostHalf)}), Z {M(z - roadZ)} m over the road, yaw {yaw:0}" +
                       (notes.Count > 0 ? "; triggers " + string.Join(", ", notes) : ""),
        };
    }

    /// The copied cell under its own name and no longer a World Partition cell: an ordinary level.
    internal static void AsLevel(LegacyPackage pkg, string name, string cell, TypeMappings mappings)
    {
        string from = $"/Game/Levels/{World}/_Generated_/{cell}", to = $"/Game/Levels/{World}/{name}";
        if (pkg.PackageName != from) throw new InvalidDataException($"{pkg.PackageName}, expected {from}");
        if (pkg.FindName(from) is >= 0 and var i) pkg.RenameName(i, to);
        pkg.SetPackageName(to);
        int level = Level(pkg);
        pkg.SetExportData(level, UnvEdit.Without(pkg.GetExportData(level), mappings, "Level", "Level", "WorldPartitionRuntimeCell"));
    }

    internal static int Level(LegacyPackage pkg) => Enumerable.Range(0, pkg.ExportCount).Single(e => pkg.ExportName(e) == "PersistentLevel" && pkg.ExportClass(e) == "Level");

    /// Empties the actors' entries in the level's actor list (null, as a deleted actor's), so the level never registers
    /// or starts them. Returns their classes.
    internal static List<string> RemoveActors(LegacyPackage pkg, List<int> actors)
    {
        int level = Level(pkg);
        var d = (byte[])pkg.GetExportData(level).Clone();
        var (at, count) = RaceSectors.ActorList(pkg, level, [.. actors], pkg.ExportCount);
        var gone = actors.Select(a => a + 1).ToHashSet();
        for (int k = 0; k < count; k++)
            if (gone.Contains(BitConverter.ToInt32(d, at + 4 + 4 * k))) BitConverter.GetBytes(0).CopyTo(d, at + 4 + 4 * k);
        pkg.SetExportData(level, d);
        return [.. actors.Select(pkg.ExportClass)];
    }

    /// stage-check: the written levels hold the report's marshals where it says, nothing else but their triggers, and
    /// the persistent level streams both in. With variants (BuildDrives): each group's cell holds them, under its own name,
    /// and the persistent level has it load by its layer, with bounds around them.
    public static int Check(string root, JsonNode report, string usmap, TextWriter w)
    {
        int fail = 0;
        void C(bool ok, string msg) { w.WriteLine($"{(ok ? "PASS" : "FAIL")} {msg}"); if (!ok) fail++; }
        var mappings = Mappings(usmap);
        var persistent = new LegacyPackage(HostPaths.Resolve(root, Scenery.Persistent));
        if (report["drives"] is JsonObject drives)
        {
            foreach (var (drive, groups) in drives)
                foreach (var (name, g) in groups!.AsObject())
                {
                    if (g?["cell"]?.GetValue<string>() is not { } cell) { w.WriteLine($"NOTE marshals: {drive} {name} left out: {g?["left_out"]}"); continue; }
                    var pkg = new LegacyPackage(HostPaths.Resolve(root, Cells + cell));
                    var wanted = g["marshals"]!.AsArray();
                    C(pkg.PackageName == $"/Game/Levels/{World}/_Generated_/{cell}" && pkg.GetExportData(Level(pkg)).AsSpan().IndexOf(System.Text.Encoding.ASCII.GetBytes(cell)) >= 0,
                      $"marshals: {drive} {name} in cell {cell}, which names itself so");
                    CheckPlaced(pkg, wanted, mappings, $"{drive} {name}", C);
                    var box = Variants.ContentBounds(persistent, cell);
                    bool inside = box is var (lo, hi) && wanted.All(m => m!["location"]!.AsArray().Select(v => v!.GetValue<double>()).ToArray() is var p
                        && p[0] >= lo.X && p[0] <= hi.X && p[1] >= lo.Y && p[1] <= hi.Y && p[2] >= lo.Z && p[2] <= hi.Z);
                    C(inside, $"marshals: {drive} {name}: the persistent level's bounds of {cell} hold them");
                    C(Variants.IsUnspatial(persistent, cell), $"marshals: {drive} {name}: {cell} loads by its layer alone, wherever the car is");
                }
            return fail;
        }
        foreach (var (name, _, _, _) in Groups)
        {
            var pkg = new LegacyPackage(HostPaths.Resolve(root, LevelFile(name)));
            var wanted = report[name]!["marshals"]!.AsArray();
            CheckPlaced(pkg, wanted, mappings, name, C);
            int streams = Enumerable.Range(0, persistent.ExportCount).Count(e => persistent.ExportName(e) == name + "Streaming" && persistent.ExportClass(e) == "LevelStreamingAlwaysLoaded");
            C(streams == 1, $"marshals: {name} streamed in by the persistent level");
        }
        return fail;
    }

    /// The report's marshals are in the level where it says, and nothing else but their triggers.
    static void CheckPlaced(LegacyPackage pkg, JsonArray wanted, TypeMappings mappings, string name, Action<bool, string> C)
    {
        int level = Level(pkg);
        var actors = Scenery.LevelActors(pkg).ToDictionary(a => pkg.ExportName(a.actor), a => a);
        var must = wanted.Select(m => actors[m!["actor"]!.GetValue<string>()].actor).ToArray();
        var strange = RaceSectors.Actors(pkg, level, must).Except(must).Select(pkg.ExportClass).Where(c => c is not ("WorldSettings" or "SplineEventTrigger")).ToList();
        int placed = wanted.Count(m =>
        {
            int body = actors[m!["actor"]!.GetValue<string>()].comps.Single(c => pkg.ExportName(c) == "BodySkeletalMesh");
            return UnvEdit.Triple(pkg.GetExportData(body), mappings, pkg.ExportClass(body), "RelativeLocation").SequenceEqual(m["location"]!.AsArray().Select(v => v!.GetValue<double>()));
        });
        C(placed == wanted.Count && strange.Count == 0, $"marshals: {name} has {placed} of {wanted.Count} marshals in place{(strange.Count > 0 ? " and " + string.Join(", ", strange) : "")}");
    }
}
