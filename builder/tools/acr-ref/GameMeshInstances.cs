using System.Buffers.Binary;
using System.Numerics;
using System.Text.Json.Nodes;
using CUE4Parse.FileProvider;
using CUE4Parse.MappingsProvider;
using CUE4Parse.UE4.Assets.Exports.Material;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using static AcrRef.Splines;

namespace AcrRef;

/// (fork extension, IR stages, [objects] game_mesh_by_reference = true) The game's own meshes that VisualObjects accepts
/// for an acr_render template (trees, decor, houses, guardrails) placed BY REFERENCE instead of copying their vertices
/// into the merged visuals mesh: the gameplay cell gets components that name the game's /Game/... mesh, as the game's own
/// stages place them (Hafren's PCG and foliage cells: HierarchicalInstancedStaticMeshComponent).
///   - one HierarchicalInstancedStaticMeshComponent per (mesh, material override) when every material it renders with
///     (each slot's, or the override) has bUsedWithInstancedStaticMeshes along its parent chain (M_SpeedTree, M_GrassNew,
///     M_Simple); else (M_MasterBuildings, M_MasterGlassSimple: no instancing shaders cooked) one StaticMeshComponent per
///     instance, whose transform must be location / rotator / scale (no shear)
///   - owned by the cell's SplinesActor, attached to its Root (no properties: identity), listed in its InstanceComponents
///     and in its dependencies; CreationMethod Instance; collision off (bDisableCollision; StaticMeshComponents the
///     NoCollision profile); mobility as the class default (Movable, as Hafren's PCG components)
///   - property blocks written by field name from the usmap; native data as in every vanilla instanced export (Hafren's
///     219 HISMs, 747 StaticMeshComponents): a fixed 20 (StaticMeshComponent) or 28-byte block, then (ISM) the instances
///     as 128-byte double 4x4 matrices, the custom-data array (empty but for GameMeshInstances.CustomData.cs), int32 0, and (HISM) the cluster tree of 64-byte nodes,
///     built as UE's FClusterBuilder: instances per leaf clamp(16384 / LOD0 vertices, 1, 1024), 16 children per node.
///     Instances are written in tree order, so SortedInstances and InstanceReorderTable are the identity
/// Instance matrices are UE row vectors (rows X, Y, Z axes, translation) taking the mesh's own vertices (cm) to the
/// stage: the same map as VisualObjects' copy (IR template frame, acr_render.transform, instance transform, placement),
/// with a positive determinant (a mirroring instance stays in the merged mesh, which fixes its triangle order).
/// Everything VisualObjects checks before drawing a game mesh (triangle limit, road corridor, decor budget, tree
/// fallback to trunk shapes) is unchanged; trunk colliders stay in BakedData.
internal sealed partial class GameMeshInstances   // partial: GameMeshInstances.Cull.cs (fork extension)
{
    public const string HismPrefix = "AcrMgHISM_", SmcPrefix = "AcrMgSM_";
    const string HismClass = "HierarchicalInstancedStaticMeshComponent", SmcClass = "StaticMeshComponent";

    // The tree families used by the user's stage. Enable the CastShadow master flag on these meshes only;
    // bCastDynamicShadow is deliberately left at the Unreal component default.
    static readonly string[] ShadowTreeFolders =
    [
        "/Game/Foliage/Trees/Blackpine/",
        "/Game/Foliage/Trees/Silverbirch/",
        "/Game/Foliage/Trees/SpruceWales/",
        "/Game/Foliage/Trees/SpruceMonteCarlo/",
        "/Game/Foliage/Trees/CypressWildMonteCarlo/",
        "/Game/Foliage/Trees/Boxthorn/",
    ];

    static bool TreeCastsShadow(string mesh) =>
        ShadowTreeFolders.Any(folder => mesh.StartsWith(folder, StringComparison.OrdinalIgnoreCase));

    /// The fixed native blocks after the properties (constant in all vanilla exports of these classes).
    static readonly byte[] SmcNative = Convert.FromHexString("000000000000000000000000" + "01000000" + "00000000");
    static readonly byte[] IsmNative = Convert.FromHexString("000000000000000000000000" + "01000000" + "00000000" + "01000000" + "01000000");

    public static bool Enabled(Toml cfg) => cfg["objects"].TryGetValue("game_mesh_by_reference", out var v) && (v is true || v is double d && d != 0);

    public sealed record Instance(string Template, string Id, double[] M);

    /// What the components need to know of a mesh (read once from the game).
    public sealed class MeshInfo
    {
        public required string Path;
        public int Lod0Vertices, Lod0Triangles, LodCount;
        public double[] Origin = [0, 0, 0], Extent = [0, 0, 0];
        public double Radius;
        public string?[] Slots = [];   // StaticMaterials paths (null: none)
        public readonly Dictionary<string, (bool ok, string why)> Instancing = new();
    }

    readonly Func<DefaultFileProvider> _game;
    readonly Dictionary<string, MeshInfo> _meshes = new();
    readonly Dictionary<string, (bool ok, string cls, string why)> _materials = new();
    readonly SortedDictionary<(string mesh, string material), List<Instance>> _groups = new();
    readonly SortedDictionary<string, int> _refused = new();
    public double MaxVertexDeviationCm;   // VisualObjects: copied vertices vs matrix x mesh vertices
    public int Count => _groups.Values.Sum(g => g.Count);

    public GameMeshInstances(Func<DefaultFileProvider> game) => _game = game;

    /// UE matrix of a game-mesh instance: mesh vertex v (UE cm) -> ue(placeThenInstance(IR template frame of v)), the
    /// IR template frame being GameMesh's (x = X, y = Z, z = Y, metres).
    public static double[] UeMatrix(Matrix4x4 placeThenInstance, Func<Vector3, V3> ue)
    {
        var mm = placeThenInstance;
        V3 F(double x, double y, double z) => ue(new Vector3(
            (float)(x * mm.M11 + y * mm.M21 + z * mm.M31 + mm.M41), (float)(x * mm.M12 + y * mm.M22 + z * mm.M32 + mm.M42), (float)(x * mm.M13 + y * mm.M23 + z * mm.M33 + mm.M43)));
        var o = F(0, 0, 0);
        // mesh X (100 cm) -> template (1, 0, 0); mesh Y -> (0, 0, 1); mesh Z -> (0, 1, 0)
        var ax = (F(1, 0, 0) - o) * 0.01; var ay = (F(0, 0, 1) - o) * 0.01; var az = (F(0, 1, 0) - o) * 0.01;
        return [ax.X, ax.Y, ax.Z, 0, ay.X, ay.Y, ay.Z, 0, az.X, az.Y, az.Z, 0, o.X, o.Y, o.Z, 1];
    }

    public static V3 Apply(double[] m, double x, double y, double z) =>
        new(x * m[0] + y * m[4] + z * m[8] + m[12], x * m[1] + y * m[5] + z * m[9] + m[13], x * m[2] + y * m[6] + z * m[10] + m[14]);

    public static double Det(double[] m) =>
        m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8]);

    /// Takes an instance by reference, or says why not (the caller then copies it into the visuals mesh as before).
    public bool TryAdd(string mesh, string? material, string template, string id, double[] m, out string why)
    {
        why = Refusal(mesh, material, m);
        if (why.Length > 0) { _refused[why] = _refused.GetValueOrDefault(why) + 1; return false; }
        if (TakeKnockOver(mesh, material, template, id, m)) return true;   // fork extension: GameMeshInstances.KnockOver.cs
        var key = (mesh, material ?? "");
        if (!_groups.TryGetValue(key, out var list)) _groups[key] = list = new();
        list.Add(new Instance(template, id, m));
        return true;
    }

    /// Why the instance cannot be placed by reference ("" if it can), without placing it: TryAdd's checks, so a caller
    /// can check several instances before placing any (the start and finish gantries, Visuals.GameGates.cs).
    public string Refusal(string mesh, string? material, double[] m)
    {
        if (Det(m) <= 0) return "mirrored (determinant <= 0)";
        var (inst, iwhy) = Instanced(mesh, material);
        if (!inst && Trs(m) is null) return $"no instancing ({iwhy}) and a zero scale";
        if (!inst && TrsError(m, Trs(m)!.Value, Info(mesh)) > 0.5) return $"no instancing ({iwhy}) and the transform is not location / rotation / scale (shear)";
        return "";
    }

    public MeshInfo Info(string path)
    {
        if (_meshes.TryGetValue(path, out var known)) return known;
        var mesh = _game().LoadPackage(GameMesh.PackagePath(path)).GetExports().OfType<UStaticMesh>().FirstOrDefault()
                   ?? throw new InvalidDataException($"no StaticMesh in {path}");
        var lods = mesh.RenderData?.LODs ?? throw new InvalidDataException($"{path}: no render data");
        var l0 = lods[0];
        var b = mesh.TryGetValue(out CUE4Parse.UE4.Objects.Core.Math.FBoxSphereBounds eb, "ExtendedBounds") ? eb : mesh.RenderData!.Bounds;
        var info = new MeshInfo
        {
            Path = path, LodCount = lods.Length,
            Lod0Vertices = l0.PositionVertexBuffer?.Verts.Length ?? 0, Lod0Triangles = (l0.IndexBuffer?.Length ?? 0) / 3,
            Origin = [b!.Origin.X, b.Origin.Y, b.Origin.Z], Extent = [b.BoxExtent.X, b.BoxExtent.Y, b.BoxExtent.Z], Radius = b.SphereRadius,
            Slots = (mesh.StaticMaterials ?? []).Select(s => s.MaterialInterface?.ResolvedObject?.GetPathName()?.Split('.')[0]).ToArray(),
        };
        if (info.Lod0Vertices == 0) throw new InvalidDataException($"{path}: LOD0 has no vertex data in the cooked package");
        return _meshes[path] = info;
    }

    /// Whether every material the mesh renders with (the override in every slot, else each slot's own) can be drawn
    /// instanced: bUsedWithInstancedStaticMeshes on the base Material at the end of its parent chain.
    (bool ok, string why) Instanced(string mesh, string? material)
    {
        var info = Info(mesh);
        if (info.Instancing.TryGetValue(material ?? "", out var known)) return known;
        var mats = SlotMaterials(material, info.Slots).Distinct().ToArray();   // fork extension: slot by slot
        var bad = new List<string>();
        foreach (var mp in mats)
        {
            if (mp is null) { bad.Add("a slot without material"); continue; }
            var (ok, _, why) = Material(mp);
            if (!ok) bad.Add($"{mp[(mp.LastIndexOf('/') + 1)..]}: {why}");
        }
        return info.Instancing[material ?? ""] = (bad.Count == 0, bad.Count == 0 ? "" : string.Join("; ", bad));
    }

    (bool ok, string cls, string why) Material(string path)
    {
        if (_materials.TryGetValue(path, out var known)) return known;
        UMaterialInterface? cur = _game().LoadPackage(GameMesh.PackagePath(path)).GetExports().OfType<UMaterialInterface>().FirstOrDefault();
        string cls = cur?.Class?.Name.Text ?? "MaterialInstanceConstant";
        var chain = new List<string>();
        for (int guard = 0; cur is UMaterialInstance mi && guard < 16; guard++)
        {
            chain.Add(mi.Name);
            cur = mi.Parent?.Load<UMaterialInterface>();
        }
        (bool, string, string) r = cur is UMaterial m
            ? (m.GetOrDefault<bool>("bUsedWithInstancedStaticMeshes"), cls, m.GetOrDefault<bool>("bUsedWithInstancedStaticMeshes") ? "" : $"{m.Name} is not used with instanced static meshes")
            : (false, cls, $"parent chain {string.Join(" -> ", chain)} does not end in a Material");
        return _materials[path] = r;
    }

    public string MaterialClass(string path) => Material(path).cls;

    // ---------------- writing ----------------

    /// Writes the components into the gameplay cell; returns the report (per component: mesh, instances, bytes, and the
    /// IR instance ids in the order written, which stage-check compares with stage.json).
    public JsonObject Write(LegacyPackage cell, TypeMappings mappings)
    {
        var rep = new JsonObject();
        var (actor, actorCls) = Owner(cell);   // fork extension: GameMeshInstances.StageActor.cs
        int root = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportOuter(e) == actor + 1 && cell.ExportName(e) == "Root");
        { int p = 0; if (Unv.ReadHeader(cell.GetExportData(root), ref p).Count != 0) throw new NotSupportedException($"{cell.ExportName(actor)}.Root has properties (not at the origin)"); }
        int engine = cell.FindImport("/Script/CoreUObject", "Package", 0, "/Script/Engine");
        if (engine == 0) throw new InvalidDataException("the cell does not import /Script/Engine");
        int Cls(string c) => cell.FindOrAddImport("/Script/CoreUObject", "Class", engine, c);
        int Cdo(string c) => cell.FindOrAddImport("/Script/Engine", c, engine, "Default__" + c);
        int Obj(string path, string cls)
        {
            int pkg = cell.FindOrAddImport("/Script/CoreUObject", "Package", 0, path);
            return cell.FindOrAddImport("/Script/Engine", cls, pkg, path[(path.LastIndexOf('/') + 1)..]);
        }
        var props = new Props(mappings);
        var comps = new List<int>();
        var list = new JsonArray();
        var perMesh = new JsonObject();
        var names = new Dictionary<string, int>();
        var taken = Enumerable.Range(0, cell.ExportCount).Where(e => cell.ExportOuter(e) == actor + 1).Select(cell.ExportName).ToHashSet();   // fork extension
        long totalBytes = 0;
        foreach (var ((mesh, matKey), inst) in _groups)
        {
            var info = Info(mesh);
            string? mat = matKey.Length > 0 ? matKey : null;
            var (instanced, why) = Instanced(mesh, mat);
            int meshImp = Obj(mesh, "StaticMesh");
            var over = Overrides(mat, info, m => Obj(m, MaterialClass(m)));   // fork extension: slot by slot (GameMeshInstances.Slots.cs)
            string shortName = mesh[(mesh.LastIndexOf('/') + 1)..];
            var cbs = new List<int> { meshImp };
            if (over is not null) cbs.AddRange(over.Where(x => x != 0).Distinct());   // fork extension: each slot's
            cbs.Add(root + 1);
            long bytes = 0;
            var made = new List<(string name, string cls, int n, int bytes, List<string> ids)>();
            int Add(string cls, string prefix, byte[] data)
            {
                string bn = prefix + shortName;
                int number = names.TryGetValue(bn, out var c) ? c + 1 : 0;   // FName number: Name, Name_0, Name_1, ...
                // fork extension: past another placer's in the same cell (a drive's gantries and its own objects, Variants.Drive.Finish)
                while (taken.Contains(number == 0 ? bn : $"{bn}_{number - 1}")) number++;
                names[bn] = number;
                int idx = cell.AddExport(Cls(cls), Cdo(cls), actor + 1, bn, number, 0, true, data);
                cell.SetExportDeps(idx - 1, [], cbs, [Cls(cls), Cdo(cls)], [actor + 1]);
                comps.Add(idx);
                bytes += data.Length;
                return idx;
            }
            if (instanced)
            {
                int perLeaf = Math.Clamp(16384 / info.Lod0Vertices, 1, 1024);
                var tree = Tree.Build(inst.Select(i => i.M).ToList(), info, perLeaf);
                var ordered = tree.Order.Select(k => inst[k]).ToList();
                var data = props.Hism(meshImp, over, root + 1, ordered.Select(i => i.M).ToList(), tree, info, Seed(mesh + matKey), Cull(mesh), custom: CustomRows(ordered.ConvertAll(i => _custom.GetValueOrDefault(i.Id))), castShadow: TreeCastsShadow(mesh));   // fork extension: Cull, CustomRows
                int idx = Add(HismClass, HismPrefix, data);
                made.Add((cell.ExportName(idx - 1), HismClass, ordered.Count, data.Length, ordered.Select(i => i.Id).ToList()));
            }
            else
                foreach (var i in inst)
                {
                    var data = props.Smc(cell, meshImp, over, root + 1, Trs(i.M)!.Value, TreeCastsShadow(mesh));
                    int idx = Add(SmcClass, SmcPrefix, data);
                    made.Add((cell.ExportName(idx - 1), SmcClass, 1, data.Length, [i.Id]));
                }
            totalBytes += bytes;
            foreach (var (name, cls, n, b, ids) in made)
                list.Add(new JsonObject
                {
                    ["export"] = name, ["class"] = cls, ["mesh"] = mesh, ["material"] = mat, ["instances"] = n, ["bytes"] = b,
                    ["templates"] = new JsonArray(inst.Where(x => ids.Count > 1 || x.Id == ids[0]).Select(x => x.Template).Distinct().Select(t => (JsonNode)t).ToArray()),
                    ["ids"] = new JsonArray(ids.Select(x => (JsonNode)x).ToArray()),
                });
            perMesh[mesh + (mat is null ? "" : $" ({mat})")] = $"{inst.Count} instances, {bytes} bytes ({bytes / Math.Max(1, inst.Count)} per instance) in "
                + (instanced ? $"one {HismClass} (LOD0 {info.Lod0Vertices} vertices / {info.Lod0Triangles} triangles, {info.LodCount} LODs)"
                             : $"{inst.Count} {SmcClass}s (no instancing: {why})") + (instanced && Cull(mesh) is { } cull ? $", fading out {cull.start / 100}-{cull.end / 100} m away" : "");   // fork extension
        }
        // the actor lists its new components (InstanceComponents) and creates them before it is serialized (CBS)
        cell.SetExportData(actor, props.AppendInstanceComponents(cell.GetExportData(actor), actorCls, comps));
        var deps = cell.ExportDeps(actor);
        int[] Of(string k) => deps.Where(d => d.kind == k).Select(d => d.index).ToArray();
        cell.SetExportDeps(actor, Of("SBS"), [.. Of("CBS"), .. comps], Of("SBC"), Of("CBC"));

        rep["components"] = list.Count;
        rep["instances"] = Count;
        rep["bytes"] = totalBytes;
        rep["owner"] = $"{cell.ExportName(actor)}, attached to its Root";
        rep["meshes"] = perMesh;
        rep["component_list"] = list;
        Console.WriteLine($"visuals: game meshes by reference: {Count} instances in {list.Count} components ({totalBytes} bytes), {perMesh.Count} meshes");
        return rep;
    }

    /// The VisualObjects side of the report: what was taken, what stayed in the merged mesh and why.
    public JsonObject Summary() => new()
    {
        ["instances"] = Count,
        ["refused_kept_in_visuals_mesh"] = new JsonObject(_refused.Select(kv => KeyValuePair.Create(kv.Key, (JsonNode?)kv.Value))),
        ["max_vertex_deviation_cm"] = Math.Round(MaxVertexDeviationCm, 3),
    };

    static int Seed(string s)
    {
        uint h = 2166136261;
        foreach (char c in s) h = (h ^ c) * 16777619;
        return (int)(h & 0x7fffffff) | 1;
    }

    // ---------------- transforms ----------------

    public readonly record struct TrsValue(V3 Location, double Pitch, double Yaw, double Roll, V3 Scale);

    /// Location / FRotator / scale of a matrix (UE's FMatrix::Rotator on the unit axes), null with a zero axis.
    public static TrsValue? Trs(double[] m)
    {
        double sx = Len(m, 0), sy = Len(m, 4), sz = Len(m, 8);
        if (sx < 1e-9 || sy < 1e-9 || sz < 1e-9) return null;
        var X = new V3(m[0] / sx, m[1] / sx, m[2] / sx); var Y = new V3(m[4] / sy, m[5] / sy, m[6] / sy); var Z = new V3(m[8] / sz, m[9] / sz, m[10] / sz);
        const double D = 180 / Math.PI;
        double pitch = Math.Atan2(X.Z, Math.Sqrt(X.X * X.X + X.Y * X.Y)) * D, yaw = Math.Atan2(X.Y, X.X) * D;
        var r0 = RotMatrix(pitch, yaw, 0);
        var sy0 = new V3(r0[4], r0[5], r0[6]);
        double roll = Math.Atan2(Dot(Z, sy0), Dot(Y, sy0)) * D;
        return new TrsValue(new V3(m[12], m[13], m[14]), pitch, yaw, roll, new V3(sx, sy, sz));
        static double Len(double[] a, int o) => Math.Sqrt(a[o] * a[o] + a[o + 1] * a[o + 1] + a[o + 2] * a[o + 2]);
        static double Dot(V3 a, V3 b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;
    }

    /// FRotationMatrix(pitch, yaw, roll) (degrees), rows X, Y, Z axes (as double[16] without translation).
    public static double[] RotMatrix(double pitch, double yaw, double roll)
    {
        const double R = Math.PI / 180;
        double sp = Math.Sin(pitch * R), cp = Math.Cos(pitch * R), sy = Math.Sin(yaw * R), cy = Math.Cos(yaw * R), sr = Math.Sin(roll * R), cr = Math.Cos(roll * R);
        return [cp * cy, cp * sy, sp, 0,
                sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp, 0,
                -(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp, 0,
                0, 0, 0, 1];
    }

    public static double[] Compose(TrsValue t)
    {
        var r = RotMatrix(t.Pitch, t.Yaw, t.Roll);
        double[] s = [t.Scale.X, t.Scale.Y, t.Scale.Z];
        for (int row = 0; row < 3; row++) for (int c = 0; c < 3; c++) r[row * 4 + c] *= s[row];
        r[12] = t.Location.X; r[13] = t.Location.Y; r[14] = t.Location.Z;
        return r;
    }

    /// Largest distance (cm) between the mesh's bounds corners placed by m and by its location / rotator / scale.
    static double TrsError(double[] m, TrsValue t, MeshInfo info)
    {
        var c = Compose(t);
        double worst = 0;
        foreach (var p in Corners(info))
        {
            var a = Apply(m, p.X, p.Y, p.Z); var b = Apply(c, p.X, p.Y, p.Z);
            worst = Math.Max(worst, (a - b).Length);
        }
        return worst;
    }

    static IEnumerable<V3> Corners(MeshInfo info)
    {
        for (int k = 0; k < 8; k++)
            yield return new V3(info.Origin[0] + ((k & 1) != 0 ? 1 : -1) * info.Extent[0], info.Origin[1] + ((k & 2) != 0 ? 1 : -1) * info.Extent[1],
                                info.Origin[2] + ((k & 4) != 0 ? 1 : -1) * info.Extent[2]);
    }

    // ---------------- cluster tree (UE FClusterBuilder) ----------------

    public sealed record Node(Vector3 Min, Vector3 Max, int FirstChild, int LastChild, int FirstInstance, int LastInstance, Vector3 MinScale, Vector3 MaxScale);

    public sealed class Tree
    {
        public required List<Node> Nodes;
        public required int[] Order;   // tree position -> input index

        /// Leaves of at most perLeaf instances, parents of at most 16 children, each level split along the longest axis of
        /// its points (instance origins, then node centres) at the median, as UE's FClusterBuilder; root first, each
        /// level's nodes in order, children contiguous; instances renumbered in leaf order.
        public static Tree Build(List<double[]> m, MeshInfo info, int perLeaf, int branching = 16)
        {
            int n = m.Count;
            var pts = m.Select(x => new V3(x[12], x[13], x[14])).ToList();
            var idx = Enumerable.Range(0, n).ToArray();
            var leaves = new List<(int start, int num)>();
            Split(idx, pts, 0, n - 1, perLeaf, leaves);
            // per instance: placed bounds box and scale
            var boxes = m.Select(x =>
            {
                var lo = new V3(double.MaxValue, double.MaxValue, double.MaxValue); var hi = new V3(double.MinValue, double.MinValue, double.MinValue);
                foreach (var c in Corners(info)) { var p = Apply(x, c.X, c.Y, c.Z); lo = Min(lo, p); hi = Max(hi, p); }
                return (lo, hi, scale: new V3(Math.Sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]), Math.Sqrt(x[4] * x[4] + x[5] * x[5] + x[6] * x[6]), Math.Sqrt(x[8] * x[8] + x[9] * x[9] + x[10] * x[10])));
            }).ToList();
            // a level is a list of groups of input instances (leaves) or of lower nodes
            var level = leaves.Select(l => new Group(idx.Skip(l.start).Take(l.num).ToList(), null)).ToList();
            foreach (var g in level) g.Fit(boxes);
            var levels = new List<List<Group>> { level };
            while (level.Count > 1)
            {
                var centres = level.Select(g => (g.Lo + g.Hi) * 0.5).ToList();
                var li = Enumerable.Range(0, level.Count).ToArray();
                var parts = new List<(int start, int num)>();
                Split(li, centres, 0, level.Count - 1, branching, parts);
                var up = parts.Select(p => new Group(null, li.Skip(p.start).Take(p.num).Select(i => level[i]).ToList())).ToList();
                foreach (var g in up) g.FitChildren();
                levels.Add(up);
                level = up;
            }
            // flatten top-down: each level in its parents' child order
            levels.Reverse();
            var order = new List<Group> { levels[0][0] };
            var flat = new List<List<Group>> { order };
            for (int d = 1; d < levels.Count; d++) flat.Add(flat[d - 1].SelectMany(g => g.Children!).ToList());
            var leafOrder = flat[^1];
            var instOrder = new List<int>();
            var range = new Dictionary<Group, (int first, int last)>();
            foreach (var g in leafOrder) { int f = instOrder.Count; instOrder.AddRange(g.Instances!); range[g] = (f, instOrder.Count - 1); }
            for (int d = flat.Count - 2; d >= 0; d--)
                foreach (var g in flat[d]) range[g] = (range[g.Children![0]].first, range[g.Children[^1]].last);
            var at = new Dictionary<Group, int>();
            int k = 0;
            foreach (var lvl in flat) foreach (var g in lvl) at[g] = k++;
            var nodes = new List<Node>();
            foreach (var lvl in flat)
                foreach (var g in lvl)
                {
                    var (f, l) = range[g];
                    nodes.Add(new Node(F(g.Lo), F(g.Hi), g.Children is null ? -1 : at[g.Children[0]], g.Children is null ? -1 : at[g.Children[^1]], f, l, F(g.SLo), F(g.SHi)));
                }
            return new Tree { Nodes = nodes, Order = instOrder.ToArray() };
        }

        sealed class Group(List<int>? instances, List<Group>? children)
        {
            public List<int>? Instances = instances;
            public List<Group>? Children = children;
            public V3 Lo, Hi, SLo, SHi;
            public void Fit(List<(V3 lo, V3 hi, V3 scale)> boxes)
            {
                Lo = SLo = new V3(double.MaxValue, double.MaxValue, double.MaxValue); Hi = SHi = new V3(double.MinValue, double.MinValue, double.MinValue);
                foreach (var i in Instances!) { Lo = Min(Lo, boxes[i].lo); Hi = Max(Hi, boxes[i].hi); SLo = Min(SLo, boxes[i].scale); SHi = Max(SHi, boxes[i].scale); }
            }
            public void FitChildren()
            {
                Lo = SLo = new V3(double.MaxValue, double.MaxValue, double.MaxValue); Hi = SHi = new V3(double.MinValue, double.MinValue, double.MinValue);
                foreach (var c in Children!) { Lo = Min(Lo, c.Lo); Hi = Max(Hi, c.Hi); SLo = Min(SLo, c.SLo); SHi = Max(SHi, c.SHi); }
            }
        }

        static Vector3 F(V3 v) => new((float)v.X, (float)v.Y, (float)v.Z);

        /// FClusterBuilder::Split: ranges of at most max points, halving along the longest axis of the range's points.
        static void Split(int[] index, List<V3> pts, int start, int end, int max, List<(int start, int num)> outRanges)
        {
            int num = end - start + 1;
            if (num <= max) { outRanges.Add((start, num)); return; }
            var lo = new V3(double.MaxValue, double.MaxValue, double.MaxValue); var hi = new V3(double.MinValue, double.MinValue, double.MinValue);
            for (int i = start; i <= end; i++) { lo = Min(lo, pts[index[i]]); hi = Max(hi, pts[index[i]]); }
            double[] ext = [hi.X - lo.X, hi.Y - lo.Y, hi.Z - lo.Z];
            int axis = 0;
            for (int a = 1; a < 3; a++) if (ext[a] > ext[axis]) axis = a;
            double Key(int i) => axis == 0 ? pts[i].X : axis == 1 ? pts[i].Y : pts[i].Z;
            var sorted = index.Skip(start).Take(num).OrderBy(Key).ToArray();   // stable, as UE's sort of (d, index) pairs
            Array.Copy(sorted, 0, index, start, num);
            int half = num / 2, endLeft = start + half - 1, startRight = 1 + end - half;
            if ((num & 1) != 0)
            {
                if (Key(sorted[half]) - Key(sorted[half - 1]) < Key(sorted[half + 1]) - Key(sorted[half])) endLeft++;
                else startRight--;
            }
            Split(index, pts, start, endLeft, max, outRanges);
            Split(index, pts, startRight, end, max, outRanges);
        }
    }

    static V3 Min(V3 a, V3 b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y), Math.Min(a.Z, b.Z));
    static V3 Max(V3 a, V3 b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y), Math.Max(a.Z, b.Z));

    // ---------------- property blocks ----------------

    /// Unversioned property blocks, each property found by name in the usmap (class chain), its type checked.
    sealed partial class Props(TypeMappings mappings)   // partial: GameMeshInstances.KnockOver.cs (fork extension)
    {
        /// Slot of a property by name on cls or its supers, -1 if none.
        public int SlotAny(string cls, string prop) => UnvSlots.Find(mappings, cls, prop) ?? -1;

        public (int slot, CUE4Parse.MappingsProvider.PropertyType type) Slot(string cls, string prop, string type)
        {
            if (!mappings.Types.ContainsKey(cls)) throw new InvalidDataException($"{cls} not in the mappings");
            var hit = UnvSlots.Of(mappings, cls).FirstOrDefault(x => x.prop.Name == prop);
            if (hit.prop is null) throw new InvalidDataException($"{cls}.{prop} not in the mappings");
            if (hit.prop.MappingType.Type != type) throw new InvalidDataException($"{cls}.{prop} is {hit.prop.MappingType.Type} in the mappings, expected {type}");
            return (hit.slot, hit.prop.MappingType);
        }

        sealed class Block(Props owner, string cls)
        {
            readonly SortedDictionary<int, byte[]?> _v = new();
            public Block Set(string prop, string type, byte[]? value) { _v[owner.Slot(cls, prop, type).slot] = value; return this; }
            public byte[] Bytes()
            {
                using var ms = new MemoryStream();
                using var w = new BinaryWriter(ms);
                Unv.WriteHeader(w, _v.Select(kv => new Unv.Slot(kv.Key, kv.Value is null)).ToList());
                foreach (var v in _v.Values) if (v is not null) w.Write(v);
                return ms.ToArray();
            }
        }

        static byte[] I32(int v) => BitConverter.GetBytes(v);
        static byte[] Ints(IEnumerable<int> v) { var a = v.ToArray(); return [.. I32(a.Length), .. a.SelectMany(BitConverter.GetBytes)]; }
        static byte[] Doubles(params double[] v) => v.SelectMany(BitConverter.GetBytes).ToArray();

        public byte[] Hism(int mesh, int[]? over, int attach, List<double[]> m, Tree tree, MeshInfo info, int seed, (int start, int end)? cull = null, bool solid = false, uint[]? custom = null, bool castShadow = false)   // fork extension: cull, solid, custom, CastShadow
        {
            int n = m.Count;
            var root = tree.Nodes[0];
            var b = new Block(this, HismClass)
                .Set("SortedInstances", "ArrayProperty", Ints(Enumerable.Range(0, n)))
                .Set("NumBuiltInstances", "IntProperty", I32(n))
                .Set("BuiltInstanceBounds", "StructProperty", [.. Doubles(root.Min.X, root.Min.Y, root.Min.Z, root.Max.X, root.Max.Y, root.Max.Z), 1])
                .Set("CacheMeshExtendedBounds", "StructProperty", new Block(this, "BoxSphereBounds")
                    .Set("Origin", "StructProperty", Doubles(info.Origin)).Set("BoxExtent", "StructProperty", Doubles(info.Extent))
                    .Set("SphereRadius", "DoubleProperty", Doubles(info.Radius)).Bytes())
                .Set("InstanceCountToRender", "IntProperty", I32(n))
                .Set("InstancingRandomSeed", "IntProperty", I32(seed))
                .Set("bDisableCollision", "BoolProperty", [1])
                .Set("InstanceReorderTable", "ArrayProperty", Ints(Enumerable.Range(0, n)))
                .Set("StaticMesh", "ObjectProperty", I32(mesh))
                .Set("AttachParent", "ObjectProperty", I32(attach))
                .Set("CreationMethod", "EnumProperty", [3]);   // EComponentCreationMethod::Instance
            if (castShadow) b.Set("CastShadow", "BoolProperty", [1]);
            if (cull is { } c) { b.Set("InstanceStartCullDistance", "IntProperty", I32(c.start)).Set("InstanceEndCullDistance", "IntProperty", I32(c.end)); }   // fork extension: GameMeshInstances.Cull.cs
            if (solid) b.Set("bDisableCollision", "BoolProperty", null).Set("bVisible", "BoolProperty", null).Set("Mobility", "EnumProperty", null);   // fork extension: GameMeshInstances.KnockOver.cs (the ground under them: collision, not drawn, static)
            if (custom is { Length: > 0 }) b.Set("NumCustomDataFloats", "IntProperty", I32(custom.Length / n));   // fork extension: GameMeshInstances.CustomData.cs
            if (over is not null) b.Set("OverrideMaterials", "ArrayProperty", Ints(over));
            using var ms = new MemoryStream();
            using var w = new BinaryWriter(ms);
            w.Write(b.Bytes());
            w.Write(IsmNative);
            w.Write(128); w.Write(n);
            foreach (var x in m) foreach (var v in x) w.Write(v);
            WriteCustom(w, custom ?? []);   // fork extension: GameMeshInstances.CustomData.cs (none: an empty array)
            w.Write(0);
            w.Write(64); w.Write(tree.Nodes.Count);
            foreach (var nd in tree.Nodes)
            {
                w.Write(nd.Min.X); w.Write(nd.Min.Y); w.Write(nd.Min.Z); w.Write(nd.FirstChild);
                w.Write(nd.Max.X); w.Write(nd.Max.Y); w.Write(nd.Max.Z); w.Write(nd.LastChild);
                w.Write(nd.FirstInstance); w.Write(nd.LastInstance);
                w.Write(nd.MinScale.X); w.Write(nd.MinScale.Y); w.Write(nd.MinScale.Z);
                w.Write(nd.MaxScale.X); w.Write(nd.MaxScale.Y); w.Write(nd.MaxScale.Z);
            }
            return ms.ToArray();
        }

        public byte[] Smc(LegacyPackage cell, int mesh, int[]? over, int attach, TrsValue t, bool castShadow = false)
        {
            var body = new Block(this, "BodyInstance")
                .Set("CollisionEnabled", "EnumProperty", null)   // ECollisionEnabled::NoCollision
                .Set("CollisionProfileName", "NameProperty", [.. I32(cell.AddExportName("NoCollision")), .. I32(0)]);
            var b = new Block(this, SmcClass)
                .Set("StaticMesh", "ObjectProperty", I32(mesh))
                .Set("BodyInstance", "StructProperty", body.Bytes())
                .Set("AttachParent", "ObjectProperty", I32(attach))
                .Set("RelativeLocation", "StructProperty", Doubles(t.Location.X, t.Location.Y, t.Location.Z))
                .Set("RelativeRotation", "StructProperty", Doubles(t.Pitch, t.Yaw, t.Roll))
                .Set("RelativeScale3D", "StructProperty", Doubles(t.Scale.X, t.Scale.Y, t.Scale.Z))
                .Set("Mobility", "EnumProperty", [2])            // Movable: the Root it is attached to is Movable
                .Set("CreationMethod", "EnumProperty", [3]);
            if (castShadow) b.Set("CastShadow", "BoolProperty", [1]);
            if (over is not null) b.Set("OverrideMaterials", "ArrayProperty", Ints(over));
            return [.. b.Bytes(), .. SmcNative];
        }

        /// The actor's data with comps appended to its InstanceComponents (added when absent): values are located by
        /// the sizes of the properties before it (fixed-size types and arrays of 4-byte elements).
        public byte[] AppendInstanceComponents(byte[] d, string cls, List<int> comps)
        {
            var (slot, _) = Slot(cls, "InstanceComponents", "ArrayProperty");
            int p = 0;
            var slots = Unv.ReadHeader(d, ref p);
            int at = p, oldLen = 0;
            var have = new List<int>();
            foreach (var s in slots.Where(s => !s.Zero && s.Index <= slot))
            {
                int size = ValueSize(cls, s.Index, d, at);
                if (s.Index == slot)
                {
                    int n = BitConverter.ToInt32(d, at);
                    for (int i = 0; i < n; i++) have.Add(BitConverter.ToInt32(d, at + 4 + 4 * i));
                    oldLen = size;
                    break;
                }
                at += size;
            }
            var value = Ints(have.Concat(comps));
            using var ms = new MemoryStream();
            using var w = new BinaryWriter(ms);
            Unv.WriteHeader(w, slots.Where(s => s.Index != slot).Append(new Unv.Slot(slot, false)).OrderBy(s => s.Index).ToList());
            w.Write(d, p, at - p);
            w.Write(value);
            w.Write(d, at + oldLen, d.Length - at - oldLen);
            return ms.ToArray();
        }

        public int ValueSize(string cls, int slot, byte[] d, int at)
        {
            if (!mappings.Types.ContainsKey(cls)) throw new InvalidDataException($"{cls} not in the mappings");
            if (UnvSlots.Locate(mappings, cls, slot) is not var (cur, rel)) throw new InvalidDataException($"{cls}: slot {slot} not in the mappings");
            var p = cur.Properties.Where(kv => kv.Key <= rel).OrderBy(kv => kv.Key).Last().Value;
            var t = p.MappingType;
            if (UnvSlots.FixedSize(t) is { } f) return f;
            if (t.Type == "ArrayProperty" && t.InnerType is { } inner && UnvSlots.FixedSize(inner) is { } e) return 4 + e * BitConverter.ToInt32(d, at);
            throw new NotSupportedException($"{cls}: property {p.Name} ({t.Type}) before InstanceComponents has no fixed size here");
        }
    }

    // ---------------- offline check (stage-check) ----------------

    /// Reads the components back from the built (or round-tripped) cell: every reported component is there, owned by the
    /// SplinesActor, listed in its InstanceComponents and attached to its Root, names its mesh; HISM data parses to its
    /// end (fixed block, instances, tree), the tree covers every instance once and bounds each placed mesh; each
    /// instance matrix is the one the IR gives (stage.json transform, acr_render.transform, placement; the start / finish
    /// gantries: the IR's gates, Visuals.GameGates.cs, without the corridor test), the mesh's LOD0
    /// vertices placed by it land where the merged mesh would put them (handedness), positive determinant; origins inside
    /// the physics bounds; LOD0 placed by the read-back matrix stays out of the road corridor as a drawn game mesh must
    /// (a tree's branches may reach over it: VisualObjects.cs).
    /// fork extension: holds, the instances the cell holds (default the IR's objects.instances; a drive's own: its
    /// drive_objects, with the main's templates); what, said before each line.
    public static int Check(LegacyPackage cell, StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg, RoadProbe? probe, JsonNode? report,
                            Func<V3, bool> inPhysicsBounds, Func<DefaultFileProvider> openGame, TextWriter w, JsonArray? holds = null, string what = "")
    {
        int failures = 0;
        void C(bool ok, string line) { line = what + line; w.WriteLine($"{Advisory.Verdict(ok, line, out var bad)} {line}"); if (bad) failures++; }
        var listed = report?["component_list"] as JsonArray;
        if (listed is null) { C(false, "game meshes by reference: no component list in the report"); return failures; }
        DefaultFileProvider? game = null;
        try
        {
            game = openGame();
            var props = new Props(game.MappingsForGame!);
            var (actor, actorCls) = Owner(cell);   // fork extension: GameMeshInstances.StageActor.cs
            int root = Enumerable.Range(0, cell.ExportCount).Single(e => cell.ExportOuter(e) == actor + 1 && cell.ExportName(e) == "Root");
            var instComps = ReadInstanceComponents(props, actorCls, cell.GetExportData(actor));
            var actorCbs = cell.ExportDeps(actor).Where(d => d.kind == "CBS").Select(d => d.index).ToHashSet();

            var stage = ir.Objects;
            var templates = stage["templates"]!.AsObject();
            var byId = (holds ?? stage["instances"]!.AsArray()).ToDictionary(i => i!["id"]!.GetValue<string>(), i => i!);   // fork extension: holds
            V3 Ue(Vector3 v) => pl.ToUe([v.X, v.Y, v.Z]);
            double meshPenLimit = (probe?.MaxPen ?? 0) + cfg.Num("objects", "road_overlap_tolerance_m") * 100, overhang = cfg.Num("objects", "overhang_height_m") * 100;

            int found = 0, owned = 0, parsed = 0, instances = 0, treeOk = 0, irOk = 0, mirrored = 0, outside = 0, roadOver = 0, cullOk = 0, culled = 0, onSurface = 0, branches = 0, customOk = 0, customised = 0;   // fork extension: cullOk, culled, onSurface, branches, customOk, customised
            var treeClasses = cfg.Arr("objects", "tree_shape_classes").Cast<string>().ToHashSet();
            var cullWant = CoverCull(cfg);   // fork extension: GameMeshInstances.Cull.cs
            var parkPad = ServiceParkObjects.FromJson(report?["service_park_pad"]);   // fork extension: ServiceParkObjects.cs
            double worstIr = 0, worstVert = 0, worstRoad = 0;
            var problems = new List<string>();
            var lod0 = new Dictionary<string, GameMesh.Data>();
            var infos = new GameMeshInstances(() => game!);
            List<Visuals.GameGate>? gates = null;
            foreach (var cn in listed)
            {
                string name = cn!["export"]!.GetValue<string>(), cls = cn["class"]!.GetValue<string>(), mesh = cn["mesh"]!.GetValue<string>();
                var ids = cn["ids"]!.AsArray().Select(x => x!.GetValue<string>()).ToList();
                var hits = Enumerable.Range(0, cell.ExportCount).Where(e => cell.ExportName(e) == name && cell.ExportOuter(e) == actor + 1).ToList();
                if (hits.Count != 1) { problems.Add($"{name}: {hits.Count} exports"); continue; }
                found++;
                int e = hits[0];
                if (cell.ExportClass(e) == cls && instComps.Contains(e + 1) && actorCbs.Contains(e + 1)) owned++;
                else problems.Add($"{name}: class {cell.ExportClass(e)}, in InstanceComponents {instComps.Contains(e + 1)}, actor dependency {actorCbs.Contains(e + 1)}");
                var r = Parse(props, cls, cell.GetExportData(e));
                if (r.Error is not null) { problems.Add($"{name}: {r.Error}"); continue; }
                bool wantTreeShadow = TreeCastsShadow(mesh);
                if (r.CastShadow != wantTreeShadow)
                    problems.Add($"{name}: CastShadow {r.CastShadow}, expected {wantTreeShadow}");
                string meshPath = r.Mesh < 0 ? cell.ImportName(-cell.ImportOuter(-r.Mesh - 1) - 1) : "";
                if (meshPath != mesh || r.Attach != root + 1 || r.Creation != 3 || r.Matrices.Count != ids.Count)
                {
                    problems.Add($"{name}: mesh {meshPath}, attached to export {r.Attach - 1}, creation method {r.Creation}, {r.Matrices.Count} instances for {ids.Count} ids");
                    continue;
                }
                parsed++;
                instances += ids.Count;
                var info = infos.Info(mesh);
                if (cls == HismClass)
                {
                    if (TreeProblem(r, info) is { } tp) problems.Add($"{name}: {tp}"); else treeOk++;
                    if (CullProblem(r, mesh, cullWant) is { } cp) problems.Add($"{name}: {cp}"); else { cullOk++; if (r.CullEnd > 0) culled++; }   // fork extension
                    if (CustomProblem(r, ids.ConvertAll(id => CustomOf(byId.GetValueOrDefault(id)))) is { } up) problems.Add($"{name}: {up}"); else { customOk++; if (r.CustomFloats > 0) customised += ids.Count; }   // fork extension: GameMeshInstances.CustomData.cs
                }
                if (!lod0.TryGetValue(mesh, out var d)) lod0[mesh] = d = GameMesh.Load(game, mesh, 0);
                for (int k = 0; k < ids.Count; k++)
                {
                    var m = r.Matrices[k];
                    if (Det(m) <= 0) mirrored++;
                    if (!inPhysicsBounds(new V3(m[12] / 100, m[14] / 100, m[13] / 100))) outside++;   // UE cm -> physics metres (x, y up, z)
                    // the start / finish gantries (Visuals.GameGates.cs): placed on the IR's gates, not stage.json; they
                    // span the road by design, so no corridor test
                    if (ids[k].StartsWith(Visuals.GatePrefix))
                    {
                        var gate = (gates ??= Visuals.GameGates(ir, pl, cfg)).FirstOrDefault(g => g.Id == ids[k]);
                        if (gate is null || gate.Mesh != mesh) { problems.Add($"{name}: gate {ids[k]} is not the {gate?.Mesh ?? "gantry"} the IR's gates give"); continue; }
                        // its feet: lowered to the ground under its lower leg (measured on the visuals ground, in the
                        // report), between the gate's lower edge and gate_game_max_sink_m below it
                        double foot = report?["gates"]?[ids[k]]?["foot_z_cm"]?.GetValue<double>() ?? double.NaN;
                        if (!(foot <= gate.EdgeZ + 1 && foot >= gate.EdgeZ - Visuals.MaxSinkCm(cfg) - 1))
                        { problems.Add($"{name}: gate {ids[k]} feet at {foot:0.#} cm, not within {Visuals.MaxSinkCm(cfg):0} cm below its lower edge {gate.EdgeZ:0.#} cm"); continue; }
                        var gm = Visuals.AtFoot(gate, foot);
                        double gdev = Corners(info).Max(c => (Apply(m, c.X, c.Y, c.Z) - Apply(gm, c.X, c.Y, c.Z)).Length);
                        worstIr = Math.Max(worstIr, gdev);
                        if (gdev <= 1) irOk++;
                        continue;
                    }
                    // expected from the IR: instance transform x template acr_render.transform
                    if (!byId.TryGetValue(ids[k], out var inst)) { problems.Add($"{name}: id {ids[k]} not in stage.json"); continue; }
                    var tname = inst["template"]!.GetValue<string>();
                    var place = ObjectColliders.Trs(templates[tname]?["acr_render"]?["transform"]);
                    var mi = ObjectColliders.Trs(inst["transform"]);
                    ServiceParkObjects.Settle(parkPad, ref mi, Ue);   // fork extension: ServiceParkObjects.cs
                    var exp = UeMatrix(place * mi, Ue);
                    double dev = Corners(info).Max(c => (Apply(m, c.X, c.Y, c.Z) - Apply(exp, c.X, c.Y, c.Z)).Length);
                    worstIr = Math.Max(worstIr, dev);
                    if (dev <= 1) irOk++;
                    // handedness: LOD0 vertices copied as VisualObjects would vs placed by the read-back matrix
                    var w3 = new V3[d.Pos.Length];
                    for (int i = 0; i < d.Pos.Length; i++)
                    {
                        var p = d.Pos[i];
                        var copied = Ue(Vector3.Transform(Vector3.Transform(p, place), mi));
                        w3[i] = Apply(m, p.X * 100, p.Z * 100, p.Y * 100);
                        worstVert = Math.Max(worstVert, (copied - w3[i]).Length);
                    }
                    var pm = place * mi;   // fork extension: on_surface (OnSurface.cs), on_road (OnRoad.cs)
                    bool lies = OnSurface.Template(templates[tname])
                        && OnSurface.Low(d.Pos.Max(p => p.Y) - d.Pos.Min(p => p.Y), new Vector3(pm.M21, pm.M22, pm.M23));
                    if (lies) onSurface++;
                    if (probe is not null && !lies && !OnRoad.Template(templates[tname]))
                    {
                        var lo = w3.Aggregate(Min); var hi = w3.Aggregate(Max);
                        var bc = (lo + hi) * 0.5;
                        if (probe.Road.QueryNear(bc.X, bc.Y).clearance > Math.Sqrt(Math.Pow(hi.X - lo.X, 2) + Math.Pow(hi.Y - lo.Y, 2)) / 2) continue;
                        double depth = 0;
                        for (int t = 0; t + 2 < d.Idx.Length; t += 3)
                            depth = Math.Max(depth, probe.TriangleDepth(w3[d.Idx[t]], w3[d.Idx[t + 1]], w3[d.Idx[t + 2]], 50, probe.HMin, overhang));
                        if (depth > meshPenLimit + 0.5 && VisualObjects.TreeTemplate(templates[tname], treeClasses)) { branches++; continue; }   // fork extension
                        worstRoad = Math.Max(worstRoad, depth);
                        if (depth > meshPenLimit + 0.5) roadOver++;
                    }
                }
            }
            int hismCount = listed.Count(c => c!["class"]!.GetValue<string>() == HismClass);
            C(found == listed.Count && owned == found && parsed == found,
              $"game meshes by reference: {found} of {listed.Count} reported components in the cell, {owned} owned by {cell.ExportName(actor)} (InstanceComponents, created before it), " +
              $"{parsed} parse to their end with their mesh, attached to its Root, CreationMethod Instance" + (problems.Count > 0 ? $"; {string.Join("; ", problems.Take(5))}" : ""));
            C(treeOk == hismCount, $"game meshes by reference: {treeOk} of {hismCount} instanced components' cluster trees cover every instance once and bound each placed mesh");
            C(cullOk == hismCount, $"game meshes by reference: {cullOk} of {hismCount} instanced components with the cull distances [objects] cover_cull_m gives their mesh ({culled} fading out)");   // fork extension
            C(customOk == hismCount, $"game meshes by reference: {customOk} of {hismCount} instanced components with the custom data the IR gives their instances ({customised} instances with some, of the IR's {byId.Values.Count(i => i["custom_data"] is not null)})");   // fork extension
            C(irOk == instances && mirrored == 0,
              $"game meshes by reference: {irOk} of {instances} instance matrices as the IR places them (max {worstIr:0.###} cm at the mesh bounds corners), {mirrored} mirrored");
            C(worstVert <= 1, $"game meshes by reference: LOD0 vertices placed by the matrices vs copied into the merged mesh: max {worstVert:0.###} cm apart (handedness)");
            C(outside == 0, $"game meshes by reference: {outside} instance origins outside the physics bounds");
            if (probe is not null)
                C(roadOver == 0, $"game meshes by reference: LOD0 placed by the read-back matrices reaches at most {worstRoad / 100:0.00} m into the road corridor " +
                                 $"(car height {probe.HMin / 100:0.#} m .. {overhang / 100:0.#} m, limit {meshPenLimit / 100:0.00} m): {roadOver} over" + (onSurface > 0 ? $"; {onSurface} more lie on it (on_surface)" : "") + (branches > 0 ? $"; {branches} trees with branches over it" : ""));
        }
        catch (Exception ex) when (ex is not OutOfMemoryException)
        {
            C(false, $"game meshes by reference: {ex.GetType().Name}: {ex.Message}");
        }
        finally { game?.Dispose(); }
        return failures;
    }

    static HashSet<int> ReadInstanceComponents(Props props, string cls, byte[] d)
    {
        var (slot, _) = props.Slot(cls, "InstanceComponents", "ArrayProperty");
        int p = 0;
        var slots = Unv.ReadHeader(d, ref p);
        foreach (var s in slots.Where(s => !s.Zero && s.Index <= slot))
        {
            if (s.Index == slot) { int n = BitConverter.ToInt32(d, p); return Enumerable.Range(0, n).Select(i => BitConverter.ToInt32(d, p + 4 + 4 * i)).ToHashSet(); }
            p += props.ValueSize(cls, s.Index, d, p);
        }
        return [];
    }

    sealed class Parsed
    {
        public string? Error;
        public int Mesh, Attach, Creation, Built, ToRender, CullStart, CullEnd;   // fork extension: CullStart, CullEnd
        public int[] Sorted = [], Reorder = [];
        public double[] BuiltBounds = [];
        public int CustomFloats;   // fork extension: GameMeshInstances.CustomData.cs
        public uint[] Custom = [];   // fork extension
        public List<double[]> Matrices = new();
        public List<Node> Nodes = new();
        public double MassKg;   // fork extension: GameMeshInstances.KnockOver.cs (mass_kg)
        public bool OverrideMass;
        public bool CastShadow;
    }

    /// Our own components' layout (the properties Write sets, then the native data).
    static Parsed Parse(Props props, string cls, byte[] d)
    {
        var r = new Parsed();
        try
        {
            int p = 0;
            var slots = Unv.ReadHeader(d, ref p);
            string Name(int slot) => SlotName(props, cls, slot);
            foreach (var s in slots)
            {
                if (s.Zero) continue;
                switch (Name(s.Index))
                {
                    case "StaticMesh": r.Mesh = BitConverter.ToInt32(d, p); p += 4; break;
                    case "AttachParent": r.Attach = BitConverter.ToInt32(d, p); p += 4; break;
                    case "CreationMethod": r.Creation = d[p]; p += 1; break;
                    case "CastShadow": r.CastShadow = d[p] != 0; p += 1; break;
                    case "Mobility" or "bDisableCollision": p += 1; break;
                    case "NumBuiltInstances": r.Built = BitConverter.ToInt32(d, p); p += 4; break;
                    case "InstanceCountToRender": r.ToRender = BitConverter.ToInt32(d, p); p += 4; break;
                    case "InstancingRandomSeed": p += 4; break;
                    case "InstanceStartCullDistance": r.CullStart = BitConverter.ToInt32(d, p); p += 4; break;   // fork extension
                    case "InstanceEndCullDistance": r.CullEnd = BitConverter.ToInt32(d, p); p += 4; break;   // fork extension
                    case "NumCustomDataFloats": r.CustomFloats = BitConverter.ToInt32(d, p); p += 4; break;   // fork extension
                    case "SortedInstances": r.Sorted = IntArray(d, ref p); break;
                    case "InstanceReorderTable": r.Reorder = IntArray(d, ref p); break;
                    case "OverrideMaterials": IntArray(d, ref p); break;
                    case "BuiltInstanceBounds": r.BuiltBounds = Enumerable.Range(0, 6).Select(i => BitConverter.ToDouble(d, p + 8 * i)).ToArray(); p += 49; break;
                    case "CacheMeshExtendedBounds":
                        {
                            var bs = Unv.ReadHeader(d, ref p);
                            foreach (var x in bs.Where(x => !x.Zero)) p += SlotName(props, "BoxSphereBounds", x.Index) == "SphereRadius" ? 8 : 24;
                            break;
                        }
                    case "BodyInstance":
                        {
                            var bs = Unv.ReadHeader(d, ref p);
                            foreach (var x in bs.Where(x => !x.Zero))
                            {
                                string o = SlotName(props, "BodyInstance", x.Index);
                                if (o == "MassInKgOverride") r.MassKg = BitConverter.ToSingle(d, p);   // fork extension: GameMeshInstances.KnockOver.cs
                                if (o == "bOverrideMass") r.OverrideMass = d[p] != 0;
                                p += BodyValueSize(o);
                            }
                            break;
                        }
                    case "RelativeLocation" or "RelativeRotation" or "RelativeScale3D": p += 24; break;
                    case var o: throw new InvalidDataException($"unexpected property {o}");
                }
            }
            if (cls == SmcClass)
            {
                if (!d.AsSpan(p).SequenceEqual(SmcNative)) throw new InvalidDataException("native block differs");
                // RelativeLocation / Rotation / Scale3D back to a matrix
                var t = ReadTrs(props, d);
                r.Matrices.Add(Compose(t));
                return r;
            }
            if (!d.AsSpan(p, IsmNative.Length).SequenceEqual(IsmNative)) throw new InvalidDataException("fixed native block differs");
            p += IsmNative.Length;
            if (BitConverter.ToInt32(d, p) != 128) throw new InvalidDataException("instance element size");
            int n = BitConverter.ToInt32(d, p + 4); p += 8;
            for (int k = 0; k < n; k++, p += 128) r.Matrices.Add(Enumerable.Range(0, 16).Select(i => BitConverter.ToDouble(d, p + 8 * i)).ToArray());
            r.Custom = ReadCustom(d, ref p);   // fork extension: GameMeshInstances.CustomData.cs
            if (BitConverter.ToInt32(d, p) != 0) throw new InvalidDataException("flag after the custom data");
            p += 4;
            if (BitConverter.ToInt32(d, p) != 64) throw new InvalidDataException("tree node size");
            int nn = BitConverter.ToInt32(d, p + 4); p += 8;
            for (int k = 0; k < nn; k++, p += 64)
            {
                float Fl(int o) => BitConverter.ToSingle(d, p + o);
                int In(int o) => BitConverter.ToInt32(d, p + o);
                r.Nodes.Add(new Node(new(Fl(0), Fl(4), Fl(8)), new(Fl(16), Fl(20), Fl(24)), In(12), In(28), In(32), In(36), new(Fl(40), Fl(44), Fl(48)), new(Fl(52), Fl(56), Fl(60))));
            }
            if (p != d.Length) throw new InvalidDataException($"{d.Length - p} bytes after the tree");
        }
        catch (Exception ex) when (ex is InvalidDataException or ArgumentException or IndexOutOfRangeException)
        {
            r.Error = ex.Message;
        }
        return r;
    }

    static TrsValue ReadTrs(Props props, byte[] d)
    {
        int p = 0;
        var slots = Unv.ReadHeader(d, ref p);
        double[] loc = [0, 0, 0], rot = [0, 0, 0], scale = [1, 1, 1];
        foreach (var s in slots.Where(s => !s.Zero))
        {
            string name = SlotName(props, SmcClass, s.Index);
            double[] V() => [BitConverter.ToDouble(d, p), BitConverter.ToDouble(d, p + 8), BitConverter.ToDouble(d, p + 16)];
            switch (name)
            {
                case "RelativeLocation": loc = V(); p += 24; break;
                case "RelativeRotation": rot = V(); p += 24; break;
                case "RelativeScale3D": scale = V(); p += 24; break;
                case "CastShadow": p += 1; break;
                case "BodyInstance": { var bs = Unv.ReadHeader(d, ref p); foreach (var x in bs.Where(x => !x.Zero)) p += BodyValueSize(SlotName(props, "BodyInstance", x.Index)); break; }
                case "OverrideMaterials": IntArray(d, ref p); break;
                case "Mobility" or "CreationMethod": p += 1; break;
                default: p += 4; break;   // StaticMesh, AttachParent
            }
        }
        return new TrsValue(new V3(loc[0], loc[1], loc[2]), rot[0], rot[1], rot[2], new V3(scale[0], scale[1], scale[2]));
    }

    /// The size of a value of a BodyInstance we write (fork extension: MassInKgOverride, bOverrideMass).
    static int BodyValueSize(string prop) => prop switch
    {
        "CollisionProfileName" => 8, "CollisionEnabled" or "bOverrideMass" => 1, "MassInKgOverride" => 4,
        var o => throw new InvalidDataException($"BodyInstance.{o}"),
    };

    static int[] IntArray(byte[] d, ref int p)
    {
        int n = BitConverter.ToInt32(d, p), at = p;
        var a = Enumerable.Range(0, n).Select(i => BitConverter.ToInt32(d, at + 4 + 4 * i)).ToArray();
        p += 4 + 4 * n;
        return a;
    }

    static string SlotName(Props props, string cls, int slot)
    {
        foreach (var name in new[] { "StaticMesh", "AttachParent", "CreationMethod", "Mobility", "bDisableCollision", "NumBuiltInstances", "InstanceCountToRender",
                                     "InstancingRandomSeed", "InstanceStartCullDistance", "InstanceEndCullDistance",   /* fork extension: the cull distances */ "SortedInstances", "InstanceReorderTable", "OverrideMaterials", "BuiltInstanceBounds",
                                     "CacheMeshExtendedBounds", "BodyInstance", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "CastShadow",
                                     "Origin", "BoxExtent", "SphereRadius", "CollisionProfileName", "CollisionEnabled", "MassInKgOverride", "bOverrideMass", "NumCustomDataFloats" /* fork extension: GameMeshInstances.KnockOver.cs, CustomData.cs */ })
        {
            if (props.SlotAny(cls, name) == slot) return name;
        }
        return $"#{slot}";
    }

    /// The tree's nodes cover instances 0..n-1, leaves once each in order, parents' ranges and bounds span their
    /// children, each placed mesh bounds inside its leaf; counts and tables consistent.
    static string? TreeProblem(Parsed r, MeshInfo info)
    {
        int n = r.Matrices.Count;
        if (r.Built != n || r.ToRender != n) return $"NumBuiltInstances {r.Built}, InstanceCountToRender {r.ToRender} for {n} instances";
        if (!r.Sorted.SequenceEqual(Enumerable.Range(0, n)) || !r.Reorder.SequenceEqual(Enumerable.Range(0, n))) return "SortedInstances / InstanceReorderTable not the identity";
        if (r.Nodes.Count == 0) return "no tree";
        var covered = new int[n];
        for (int k = 0; k < r.Nodes.Count; k++)
        {
            var nd = r.Nodes[k];
            if (nd.FirstInstance < 0 || nd.LastInstance >= n || nd.FirstInstance > nd.LastInstance) return $"node {k}: instances {nd.FirstInstance}..{nd.LastInstance}";
            if (nd.FirstChild < 0)
            {
                for (int i = nd.FirstInstance; i <= nd.LastInstance; i++)
                {
                    covered[i]++;
                    foreach (var c in Corners(info))
                    {
                        var p = Apply(r.Matrices[i], c.X, c.Y, c.Z);
                        if (p.X < nd.Min.X - 1 || p.Y < nd.Min.Y - 1 || p.Z < nd.Min.Z - 1 || p.X > nd.Max.X + 1 || p.Y > nd.Max.Y + 1 || p.Z > nd.Max.Z + 1)
                            return $"instance {i} outside leaf {k}";
                    }
                }
                continue;
            }
            if (nd.FirstChild <= k || nd.LastChild >= r.Nodes.Count || nd.LastChild < nd.FirstChild) return $"node {k}: children {nd.FirstChild}..{nd.LastChild}";
            var a = r.Nodes[nd.FirstChild]; var b = r.Nodes[nd.LastChild];
            if (a.FirstInstance != nd.FirstInstance || b.LastInstance != nd.LastInstance) return $"node {k}: instance range is not its children's";
            for (int c = nd.FirstChild; c <= nd.LastChild; c++)
            {
                var ch = r.Nodes[c];
                if (ch.Min.X < nd.Min.X || ch.Min.Y < nd.Min.Y || ch.Min.Z < nd.Min.Z || ch.Max.X > nd.Max.X || ch.Max.Y > nd.Max.Y || ch.Max.Z > nd.Max.Z) return $"child {c} outside node {k}";
            }
        }
        if (covered.Any(c => c != 1)) return "leaves do not cover every instance exactly once";
        var root = r.Nodes[0];
        if (r.BuiltBounds.Length != 6 || Math.Abs(r.BuiltBounds[0] - root.Min.X) > 0.01 || Math.Abs(r.BuiltBounds[5] - root.Max.Z) > 0.01) return "BuiltInstanceBounds is not the root's";
        return null;
    }

    /// stage-selftest: a tree over n random instances (random yaw, scale 0.8..1.3, spread over 2 km) with perLeaf
    /// instances per leaf passes the stage-check tree checks; also says how many nodes and levels it has.
    public static (string? problem, int nodes) SelfTestTree(int n, int perLeaf, int seed)
    {
        var rnd = new Random(seed);
        var info = new MeshInfo { Path = "selftest", Origin = [0, 0, 500], Extent = [300, 300, 500], Radius = 700, Lod0Vertices = 16384 / perLeaf };
        var m = Enumerable.Range(0, n).Select(_ =>
        {
            double yaw = rnd.NextDouble() * 360, s = 0.8 + rnd.NextDouble() * 0.5;
            var r = RotMatrix(0, yaw, 0);
            for (int i = 0; i < 11; i++) if (i % 4 != 3) r[i] *= s;
            r[12] = rnd.NextDouble() * 200000; r[13] = rnd.NextDouble() * 200000; r[14] = rnd.NextDouble() * 5000;
            return r;
        }).ToList();
        var tree = Tree.Build(m, info, perLeaf);
        var p = new Parsed
        {
            Built = n, ToRender = n, Sorted = Enumerable.Range(0, n).ToArray(), Reorder = Enumerable.Range(0, n).ToArray(),
            Matrices = tree.Order.Select(k => m[k]).ToList(), Nodes = tree.Nodes,
            BuiltBounds = [tree.Nodes[0].Min.X, tree.Nodes[0].Min.Y, tree.Nodes[0].Min.Z, tree.Nodes[0].Max.X, tree.Nodes[0].Max.Y, tree.Nodes[0].Max.Z],
        };
        if (!tree.Order.OrderBy(x => x).SequenceEqual(Enumerable.Range(0, n))) return ("tree order is not a permutation", tree.Nodes.Count);
        if (tree.Nodes.Where(x => x.FirstChild < 0).Any(x => x.LastInstance - x.FirstInstance + 1 > perLeaf)) return ("a leaf holds too many instances", tree.Nodes.Count);
        if (tree.Nodes.Where(x => x.FirstChild >= 0).Any(x => x.LastChild - x.FirstChild + 1 > 16)) return ("a node has more than 16 children", tree.Nodes.Count);
        return (TreeProblem(p, info), tree.Nodes.Count);
    }

    // ---------------- CUE4Parse read-back (stage-verify, game-mesh-verify) ----------------

    /// The game's reader on the built container: our components load, their meshes and materials (hard imports into the
    /// game's containers) resolve, the instance counts and trees are what was written.
    public static int Verify(DefaultFileProvider p, string cellPath, TextWriter w)
    {
        int failures = 0;
        void C(bool ok, string what) { w.WriteLine($"{(ok ? "PASS" : "FAIL")} {what}"); if (!ok) failures++; }
        var exports = p.LoadPackage(cellPath).GetExports().ToList();
        var comps = exports.Where(e => e.Name.StartsWith(HismPrefix) || e.Name.StartsWith(SmcPrefix)).ToList();
        if (comps.Count == 0) { w.WriteLine($"     no game-mesh components (by reference) in {cellPath}"); return 0; }
        int hism = 0, smc = 0, meshOk = 0, matOk = 0, attachOk = 0, instances = 0, treeOk = 0, customOk = 0, treeShadowComponents = 0, treeShadowOk = 0;   // fork extension: customOk, tree CastShadow verification
        var meshes = new SortedDictionary<string, int>();
        var bad = new List<string>();
        foreach (var c in comps)
        {
            var sm = c as CUE4Parse.UE4.Assets.Exports.Component.StaticMesh.UStaticMeshComponent;
            var meshRef = c.GetOrDefault<CUE4Parse.UE4.Objects.UObject.FPackageIndex>("StaticMesh");   // a hard import into the game's containers
            var mesh = meshRef?.Load<UStaticMesh>();
            if (mesh is not null)
            {
                meshOk++;
                var meshPath = mesh.GetPathName().Split('.')[0];
                meshes[meshPath] = meshes.GetValueOrDefault(meshPath);
                if (TreeCastsShadow(meshPath))
                {
                    treeShadowComponents++;
                    if (c.GetOrDefault<bool>("CastShadow")) treeShadowOk++;
                    else bad.Add($"{c.Name}: CastShadow is off for target tree mesh {meshPath}");
                }
            }
            else bad.Add($"{c.Name}: mesh {meshRef?.ResolvedObject?.GetPathName() ?? "unresolved"}");
            var over = sm?.OverrideMaterials ?? [];
            if (over.All(o => o?.Load<UMaterialInterface>() is not null)) matOk++; else bad.Add($"{c.Name}: an override material does not resolve");
            var parent = c.GetOrDefault<CUE4Parse.UE4.Objects.UObject.FPackageIndex>("AttachParent")?.ResolvedObject;
            if (parent?.Name.Text == "Root" && parent.Outer?.Name.Text.StartsWith("SplinesActor") == true) attachOk++;
            if (c is CUE4Parse.UE4.Assets.Exports.Component.StaticMesh.UHierarchicalInstancedStaticMeshComponent h)
            {
                hism++;
                int n = h.PerInstanceSMData?.Length ?? 0;
                instances += n;
                if (mesh is not null) meshes[mesh.GetPathName().Split('.')[0]] += n;
                int floats = h.GetOrDefault<int>("NumCustomDataFloats"), values = h.PerInstanceSMCustomData?.Length ?? 0;   // fork extension: GameMeshInstances.CustomData.cs
                if (values == n * floats) customOk++; else bad.Add($"{c.Name}: {values} custom data values for {n} instances of {floats}");   // fork extension
                if (n > 0 && h.ClusterTree is { Length: > 0 } && h.GetOrDefault<int>("NumBuiltInstances") == n) treeOk++;
                else bad.Add($"{c.Name}: {n} instances, {h.ClusterTree?.Length ?? 0} tree nodes, NumBuiltInstances {h.GetOrDefault<int>("NumBuiltInstances")}");
            }
            else if (sm is not null) { smc++; instances++; if (mesh is not null) meshes[mesh.GetPathName().Split('.')[0]]++; }
        }
        C(meshOk == comps.Count && matOk == comps.Count && attachOk == comps.Count && treeOk == hism && customOk == hism && hism + smc == comps.Count && treeShadowOk == treeShadowComponents,
          $"game meshes by reference via CUE4Parse: {comps.Count} components ({hism} HierarchicalInstancedStaticMeshComponent, {smc} StaticMeshComponent), {instances} instances; " +
          $"{meshOk} meshes and {matOk} override material lists resolve in the game's containers, {attachOk} attached to SplinesActor.Root, {treeOk} trees and {customOk} custom data read, {treeShadowOk}/{treeShadowComponents} target tree components have CastShadow" +
          (bad.Count > 0 ? $"; {string.Join("; ", bad.Take(5))}" : ""));
        foreach (var (k, v) in meshes) w.WriteLine($"     {k}: {v} instances");
        return failures;
    }

    /// `game-mesh-verify --game <dir with the vanilla containers + the built one> --cell <acr/Content/...umap> [--out f]`
    public static int RunVerify(Options o)
    {
        var cell = o.Named.GetValueOrDefault("cell") ?? throw new ArgumentException("--cell <package path> is required");
        using var w = o.Out is null ? Console.Out : new StreamWriter(o.Out);
        using var p = Program.Open(o);
        int f = Verify(p, cell, w);
        w.WriteLine(f == 0 ? "ALL PASS" : $"{f} FAILURES");
        return f == 0 ? 0 : 5;
    }
}
