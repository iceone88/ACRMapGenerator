using System.Globalization;
using System.Numerics;
using System.Text.Json.Nodes;

namespace AcrRef;

/// fork extension (IR stages, [objects] game_mesh_by_reference, [markers] gate_game_mesh): the start and finish gates as
/// the game's own rally gantry, placed by reference (GameMeshInstances) as the game's stages place theirs (BC_Gantry*: a
/// StaticMeshComponent of SM_RallyGantry6m..9m, the clear width between its legs, drawn with the location's
/// MI_RallyGantry*), instead of the 2 posts and banner drawn into the visuals mesh. Render only, as those were.
internal static partial class Visuals
{
    /// Template and id prefix of the gantries among the instances placed by reference (stage-check knows them by it).
    public const string GatePrefix = "gate:";

    /// Width (mesh X, cm) and depth (mesh Y, cm) of each leg of SM_RallyGantry*m outside its clear width, as measured on
    /// the game's meshes (6m: legs at |x| 3..4 m, |y| <= 0.25 m; 9m: 4.5..5.5 m).
    const double LegWidthCm = 100, LegDepthCm = 25;

    // The stock rally gantry beam is about 4 m above its feet. The requested fly banner is lower,
    // so scale only mesh Z; the road-spanning width and both leg footprints stay unchanged.
    const double NativeHeightM = 4.0;

    /// EdgeZ: the gate's lower edge (cm); M's origin starts there, AddGameGates lowers it to the ground under the legs.
    /// Clear: half the clear width in mesh X (cm).
    public sealed record GameGate(string Id, string Mesh, string Material, double[] M, string Fit, double EdgeZ, double Clear);

    public static bool GameGatesOn(Toml cfg) => cfg["markers"].ContainsKey("gate_game_mesh");

    /// Desired height of the stock ACR start/finish gantry. Old configs without this key keep its native height.
    public static double GameGateHeightM(Toml cfg)
    {
        double height = cfg["markers"].ContainsKey("gate_game_height_m") ? cfg.Num("markers", "gate_game_height_m") : NativeHeightM;
        if (double.IsNaN(height) || double.IsInfinity(height) || height < 1.5 || height > NativeHeightM)
            throw new InvalidDataException("[markers] gate_game_height_m must be between 1.5 and 4.0 m");
        return height;
    }

    public static double GameGateHeightScale(Toml cfg) => GameGateHeightM(cfg) / NativeHeightM;

    /// How far below the gate's lower edge the feet may go to reach the ground under the lower leg ([markers]
    /// gate_game_max_sink_m, cm): the beam stays that much less above the road; its height uses gate_game_height_m.
    public static double MaxSinkCm(Toml cfg) => cfg["markers"].ContainsKey("gate_game_max_sink_m") ? cfg.Num("markers", "gate_game_max_sink_m") * 100 : 0;

    /// The gantry at the start and at the finish gate: the narrowest [markers] gate_game_widths_m whose clear width takes
    /// the gate (left to right edge) plus gate_game_margin_m on each side (wider gates: the widest, stretched across the
    /// road only); mesh X along the gate from its left edge to its right, Z up, centred on the gate, its feet at the
    /// lower edge's height. M: the UE instance matrix (rows: the mesh's X, Y, Z axes, then its origin; cm).
    public static List<GameGate> GameGates(StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg)
    {
        string pattern = cfg.Str("markers", "gate_game_mesh"), mat = cfg.Str("markers", "gate_game_material");
        var widths = cfg.Arr("markers", "gate_game_widths_m").Select(x => Convert.ToDouble(x, CultureInfo.InvariantCulture)).OrderBy(x => x).ToArray();
        double margin = cfg.Num("markers", "gate_game_margin_m");
        var list = new List<GameGate>();
        foreach (var type in new[] { "start", "finish" })
        {
            var g = ir.Gates[ir.Timing.First(t => t.type == type).gate];
            var L = pl.ToUe(g.left); var R = pl.ToUe(g.right);
            double dx = R.X - L.X, dy = R.Y - L.Y, len = Math.Sqrt(dx * dx + dy * dy);
            if (len < 1) throw new InvalidDataException($"{type} gate: its edges are {len:0.##} cm apart");
            double need = len / 100 + 2 * margin;
            double w = widths.FirstOrDefault(x => x >= need, widths[^1]);
            double sx = Math.Max(1, need / w), ux = dx / len, uy = dy / len, edge = Math.Min(L.Z, R.Z);
            double zScale = GameGateHeightScale(cfg), height = GameGateHeightM(cfg);
            // Y = Z x X keeps the determinant positive (the placer takes no mirrored instance).
            // Scale only Z: the gate width, orientation, leg spacing and ground-footprint stay unchanged.
            double[] m = [sx * ux, sx * uy, 0, 0, -uy, ux, 0, 0, 0, 0, zScale, 0, (L.X + R.X) / 2, (L.Y + R.Y) / 2, edge, 1];
            list.Add(new(GatePrefix + type, string.Format(CultureInfo.InvariantCulture, pattern, w), mat, m,
                         $"gate {len / 100:0.0} m + 2 x {margin:0.0} m -> {w:0} m gantry; {height:0.0} m high (Z x{zScale:0.000})" +
                         (sx > 1 ? $" stretched X x{sx:0.00}" : ""), edge, w * 50));
        }
        return list;
    }

    /// The gantry with its feet at foot (cm): M with that origin height.
    public static double[] AtFoot(GameGate gate, double foot)
    {
        var m = (double[])gate.M.Clone();
        m[14] = foot;
        return m;
    }

    /// Places the gantries by reference, both or neither: true if both were (the visuals mesh then draws no gate posts or
    /// banner); one the placer refuses leaves both gates to the posts and banner, so no gate shows a gantry and posts.
    /// The feet go down to the ground under the lower leg (the other leg stands in its higher ground), at most
    /// gate_game_max_sink_m below the gate's lower edge. ground: the visuals sections the car drives over and beside
    /// (terrain, road, ground tiles, road looks). Reported in objects.by_reference.gates (created when no object was
    /// placed by reference); stage-check reads foot_z_cm there.
    static bool AddGameGates(GameMeshInstances byRef, StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg, JsonObject objRep,
                             IReadOnlyList<ProcMesh.Section> ground)
    {
        var rep = new JsonObject();
        int placed = 0;
        double maxSink = MaxSinkCm(cfg);
        var gates = GameGates(ir, pl, cfg);
        // checked before either is placed: both or neither
        var refused = gates.Select(g => (g.Id, why: byRef.Refusal(g.Mesh, g.Material, g.M))).Where(x => x.why.Length > 0).ToList();
        foreach (var gate in gates)
        {
            // the ground under each leg: its lowest point among the corners and centre of the leg's footprint
            var sides = new[] { -1, 1 }.Select(s => LegFootprint(gate, s)).ToArray();
            var z = GroundZ(ground, sides.SelectMany(p => p).ToList());
            double?[] under = sides.Select((p, k) => z.Skip(k * p.Count).Take(p.Count).Where(h => h is not null).Select(h => h!.Value).DefaultIfEmpty(double.NaN).Min())
                                   .Select(h => double.IsNaN(h) ? (double?)null : h).ToArray();
            double low = under.Where(h => h is not null).Select(h => h!.Value).DefaultIfEmpty(gate.EdgeZ).Min();
            double foot = Math.Max(Math.Min(gate.EdgeZ, low), gate.EdgeZ - maxSink);
            var m = AtFoot(gate, foot);
            // (the matrix differs from the one checked only in its height)
            string why = $"the {string.Join(" and ", refused.Select(x => $"{x.Id[GatePrefix.Length..]} gantry: {x.why}"))}; neither placed";
            bool ok = refused.Count == 0 && byRef.TryAdd(gate.Mesh, gate.Material, GatePrefix.TrimEnd(':'), gate.Id, m, out why);
            if (ok) placed++;
            string Leg(double? h) => h is { } v ? (v >= foot ? $"{(v - foot) / 100:0.00} m into the ground" : $"{(foot - v) / 100:0.00} m above it") : "no ground found";
            rep[gate.Id] = new JsonObject
            {
                ["mesh"] = gate.Mesh, ["material"] = gate.Material, ["fit"] = gate.Fit,
                ["height_m"] = Math.Round(gate.M[10] * NativeHeightM, 2), ["vertical_scale"] = Math.Round(gate.M[10], 3),
                ["foot_z_cm"] = Math.Round(foot, 1),
                ["feet"] = $"{(gate.EdgeZ - foot) / 100:0.00} m below the gate's lower edge (at most {maxSink / 100:0.0}); left leg {Leg(under[0])}, right leg {Leg(under[1])}",
                ["placed"] = ok ? "by reference" : $"NOT placed: {why}",
            };
        }
        if (objRep["by_reference"] is not JsonObject brep) objRep["by_reference"] = brep = new JsonObject();
        brep["placed"] = byRef.Summary();
        brep["gates"] = rep;
        return placed == 2;
    }

    /// A stage with variants (Variants.cs): each one's own gantries, kept in its Drive until its gameplay cell is written,
    /// both or neither for each drive alone. One the placer refuses keeps no gantries (its GatesReport says why), as
    /// with gate_game_mesh off; the others keep theirs. True if the full stage's were placed: the shared visuals then
    /// draw no posts or banner, which stand at the full stage's gates only.
    static bool AddDriveGates(List<Variants.Drive> drives, Func<GameMeshInstances> make, StageBuild.Placement pl, Toml cfg, IReadOnlyList<ProcMesh.Section> ground)
    {
        foreach (var d in drives)
        {
            d.Gates = make();
            d.GatesReport = new JsonObject();
            if (!AddGameGates(d.Gates, d.Ir, pl, cfg, d.GatesReport, ground)) d.Gates = null;
        }
        // the full stage's refused: its posts and banner stand in the shared visuals, seen in every drive, so no variant
        // stands a gantry of its own beside them (a reverse one starts at the full stage's finish)
        if (drives[0].Gates is null)
            foreach (var d in drives.Skip(1).Where(d => d.Gates is not null))
            {
                d.Gates = null;
                foreach (var (_, g) in d.GatesReport?["by_reference"]?["gates"] as JsonObject ?? [])
                    if (g is JsonObject o) o["placed"] = "NOT placed: the full stage's gantries were refused, and its posts stand in every drive";
            }
        return drives[0].Gates is not null;
    }

    /// Corners and centre of a leg's footprint in plan (UE cm), side -1 the left leg, +1 the right one.
    static List<Vector2> LegFootprint(GameGate gate, int side)
    {
        var pts = new List<Vector2>();
        foreach (var (x, y) in new[] { (gate.Clear, -LegDepthCm), (gate.Clear, LegDepthCm), (gate.Clear + LegWidthCm, -LegDepthCm),
                                       (gate.Clear + LegWidthCm, LegDepthCm), (gate.Clear + LegWidthCm / 2, 0) })
        {
            var q = GameMeshInstances.Apply(gate.M, side * x, y, 0);
            pts.Add(new Vector2((float)q.X, (float)q.Y));
        }
        return pts;
    }

    /// Height (UE cm) of the highest triangle of the sections above each plan point, null where none is.
    static double?[] GroundZ(IReadOnlyList<ProcMesh.Section> sections, List<Vector2> pts)
    {
        var best = new double?[pts.Count];
        foreach (var s in sections)
            for (int t = 0; t + 2 < s.Idx.Count; t += 3)
            {
                Vector3 a = s.Pos[(int)s.Idx[t]], b = s.Pos[(int)s.Idx[t + 1]], c = s.Pos[(int)s.Idx[t + 2]];
                float minX = MathF.Min(a.X, MathF.Min(b.X, c.X)), maxX = MathF.Max(a.X, MathF.Max(b.X, c.X));
                float minY = MathF.Min(a.Y, MathF.Min(b.Y, c.Y)), maxY = MathF.Max(a.Y, MathF.Max(b.Y, c.Y));
                for (int i = 0; i < pts.Count; i++)
                {
                    var p = pts[i];
                    if (p.X < minX || p.X > maxX || p.Y < minY || p.Y > maxY) continue;
                    double d = (b.Y - c.Y) * (a.X - c.X) + (c.X - b.X) * (a.Y - c.Y);
                    if (Math.Abs(d) < 1e-6) continue;
                    double u = ((b.Y - c.Y) * (p.X - c.X) + (c.X - b.X) * (p.Y - c.Y)) / d;
                    double v = ((c.Y - a.Y) * (p.X - c.X) + (a.X - c.X) * (p.Y - c.Y)) / d;
                    if (u < -1e-6 || v < -1e-6 || u + v > 1 + 1e-6) continue;
                    double h = u * a.Z + v * b.Z + (1 - u - v) * c.Z;
                    if (best[i] is not { } known || h > known) best[i] = h;
                }
            }
        return best;
    }

    /// The gates section once the gantries stand in for it: one tiny triangle 50 m below the start gate (as the dummy
    /// section), so the section and its material slot stay where they are.
    static void HideGates(ProcMesh.Section gates, Vector3 below)
    {
        gates.Pos.Clear(); gates.Nrm.Clear(); gates.Uv.Clear(); gates.Idx.Clear();
        foreach (var off in new[] { Vector3.Zero, new Vector3(1, 0, 0), new Vector3(0, 1, 0) }) { gates.Pos.Add(below + off); gates.Nrm.Add(Vector3.UnitZ); gates.Uv.Add(Vector2.Zero); }
        gates.Idx.AddRange([0u, 2u, 1u]);
    }
}
