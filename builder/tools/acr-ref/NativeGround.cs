using System.Numerics;

namespace AcrRef;

/// fork extension (IR stages, ACRMapGenerator): the ground drawn with the game's own tiling textures instead of the
/// top-down aerial imagery (the ground bake). Switched on by stage-build --visuals-native-ground <config.toml>
/// (config/native-ground.toml, plus the stage's own [stage] values over [native_ground]); without it nothing changes.
///
/// Only how the ground is drawn: positions, heights, triangles and every triangle's surface code (what the car drives
/// on) stay as the Stage IR has them. Each terrain triangle gets a class:
///   - by its surface code (codes_<class> = [...]: e.g. the verge, DB0+), taken as the collision mesh is read,
///   - else by its slope (slope_<class>_deg: the steepest threshold it reaches; degrees from level, of its vertices'
///     smooth normals together: by each face's own normal a bank near a threshold was a patchwork of single triangles),
///   - else by the stage's land cover map (land_cover = true and a map in the IR: NativeGround.Cover.cs),
///   - else the default class;
/// then one of the class's textures (class_<class> = [...], "variants") by patches about patch_m across (seeded value
/// noise on the triangle's plan centroid), so one texture does not repeat over the whole stage. Each class and variant
/// is a section of its own with box-projected UVs (Visuals.BoxUv: each triangle on the axis plane its normal points
/// along most), one texture repeat every tile_<class>_m x tile_scale metres: no stretching on banks and cuttings.
/// A class may name a game material instance instead (material_<class>): drawn with that material's own shader.
/// With ground_blend most classes are mixed into each other in one material instead (NativeGround.Blend.cs).
/// The visuals' Visuals.NativeGround.cs builds and checks the sections.
internal static partial class NativeGround   // partial: NativeGround.Relief.cs, .Borders.cs, .Cover.cs, .Blend.cs
{
    public const string SectionPrefix = "terrain:native_";
    public const string LiningPrefix = "native_";

    /// What a class is drawn with: game textures (one MIC each, the MIC writer's M_Simple) or one game material.
    internal sealed record Class(string Name, string[] Textures, string? Material, double TileM, double? SlopeDeg, string[] Codes,
                                 string[]? Mixed = null)   // Mixed: the textures mixed into the ground around it, NativeGround.Blend.cs
    {
        public int Variants => Material is not null ? 1 : Textures.Length;
        public string Look(int variant) => Material ?? Textures[variant];
    }

    internal sealed record Config(string Path, string Default, double TileScale, int Seed, double PatchM, Dictionary<string, Class> Classes,
                                  bool LandCover = false, bool TreeFloor = false, Blend? Blend = null)   // Cover: NativeGround.Cover.cs; Blend: NativeGround.Blend.cs
    {
        /// Classes with a slope threshold, steepest first.
        public IEnumerable<Class> BySlope => Classes.Values.Where(c => c.SlopeDeg is not null).OrderByDescending(c => c.SlopeDeg);
        public double Repeat(Class c) => c.TileM * TileScale;
    }

    static readonly Dictionary<string, Config> _loaded = new();

    /// The config: [native_ground], with the stage's own [stage] keys over it (build.ps1 writes them from the spec).
    public static Config Load(string path)
    {
        if (_loaded.TryGetValue(path, out var known)) return known;
        var t = Toml.Load(path);
        t.Overlay("native_ground", "stage");
        var s = t["native_ground"];
        string[] Strs(string key) => s.TryGetValue(key, out var v)
            ? v switch { object[] a => a.OfType<string>().Where(x => x.Length > 0).ToArray(), string one when one.Length > 0 => [one], _ => [] }
            : [];
        double? Num(string key) => s.TryGetValue(key, out var v) && v is double d ? d : null;
        var names = s.Keys.Where(k => k.StartsWith("class_") || k.StartsWith("material_"))
            .Select(k => k[(k.IndexOf('_') + 1)..]).Distinct().Order().ToList();
        var classes = new Dictionary<string, Class>();
        foreach (var n in names)
        {
            var material = s.TryGetValue("material_" + n, out var m) && m is string ms && ms.Length > 0 ? ms : null;
            var tex = Strs("class_" + n);
            if (material is null && tex.Length == 0) throw new ArgumentException($"{path}: class {n} has neither class_{n} textures nor material_{n}");
            foreach (var p in tex.Append(material).OfType<string>())
                if (!p.StartsWith("/Game/")) throw new ArgumentException($"{path}: class {n}: {p} is not a /Game/ package path");
            double tile = Num($"tile_{n}_m") ?? throw new ArgumentException($"{path}: class {n} has no tile_{n}_m");
            if (tile <= 0) throw new ArgumentException($"{path}: tile_{n}_m must be over 0");
            classes[n] = new Class(n, tex, material, tile, Num($"slope_{n}_deg"), Strs("codes_" + n));
        }
        var def = s.TryGetValue("default", out var dv) && dv is string ds ? ds : throw new ArgumentException($"{path}: [native_ground] default (a class) missing");
        if (!classes.ContainsKey(def)) throw new ArgumentException($"{path}: default class {def} is not defined (class_{def} or material_{def})");
        var code = classes.Values.SelectMany(c => c.Codes.Select(x => (x, c.Name))).GroupBy(x => x.x).FirstOrDefault(g => g.Count() > 1);
        if (code is not null) throw new ArgumentException($"{path}: code {code.Key} is in more than one class ({string.Join(", ", code.Select(x => x.Name))})");
        double scale = Num("tile_scale") ?? 1;
        if (scale <= 0) throw new ArgumentException($"{path}: tile_scale must be over 0");
        // a default class that cannot mix (a game material): nothing to mix the others into
        var blend = BlendOf(t) is { } b && classes[def] is { Material: null, Codes.Length: 0, SlopeDeg: null } ? b : null;
        if (blend is not null) MarkMixed(classes, blend, Num("blend_steepest_deg") ?? 60);
        return _loaded[path] = new Config(path, def, scale, (int)(Num("seed") ?? 1), Math.Max(1, Num("patch_m") ?? 20), classes,
                                          CoverOn(path, s.GetValueOrDefault("land_cover")),
                                          CoverOn(path, s.GetValueOrDefault("tree_floor")), blend);
    }

    /// Adds the classes' surface codes to the ground looks (GroundLooks.Target sends a code's triangles to its lining's
    /// section as the collision mesh is read): a class's code wins over a [textured] ground_look_<code>. Road codes are
    /// left to the road. Called from Visuals.Build next to GroundLooks.For.
    public static void AddCodeLooks(Dictionary<string, GroundLooks.Lining> looks, Visuals.Options opt, ICollection<string> roadCodes)
    {
        if (opt.NativeGround is not { } path) return;
        var cfg = Load(path);
        foreach (var c in cfg.Classes.Values.Where(c => c.Codes.Length > 0))
        {
            var lining = new GroundLooks.Lining(LiningPrefix + c.Name, new ProcMesh.Section(), c.Look(0), cfg.Repeat(c));
            foreach (var code in c.Codes.Where(x => !roadCodes.Contains(x))) looks[code] = lining;
        }
    }

    /// A terrain triangle's class by slope (normal: any length, UE: Z up), else the default.
    public static Class BySlope(Config cfg, Vector3 normal)
    {
        float len = normal.Length();
        if (len > 0)
        {
            double deg = Math.Acos(Math.Clamp(Math.Abs(normal.Z) / len, 0, 1)) * 180 / Math.PI;
            foreach (var c in cfg.BySlope) if (deg >= c.SlopeDeg) return c;
        }
        return cfg.Classes[cfg.Default];
    }

    /// The variant of a class at a plan point (UE cm): seeded value noise over a patch_m grid, smoothed, in 0..n-1.
    public static int Variant(Config cfg, Class c, float xCm, float yCm)
    {
        int n = c.Variants;
        if (n <= 1) return 0;
        double gx = xCm / (cfg.PatchM * 100), gy = yCm / (cfg.PatchM * 100);
        int ix = (int)Math.Floor(gx), iy = (int)Math.Floor(gy);
        double fx = Smooth(gx - ix), fy = Smooth(gy - iy);
        int salt = cfg.Seed * 7919 + c.Name.Aggregate(17, (h, ch) => h * 31 + ch);
        double v = Lerp(Lerp(Hash(ix, iy, salt), Hash(ix + 1, iy, salt), fx), Lerp(Hash(ix, iy + 1, salt), Hash(ix + 1, iy + 1, salt), fx), fy);
        return Math.Clamp((int)(v * n), 0, n - 1);
    }

    static double Smooth(double t) => t * t * (3 - 2 * t);
    static double Lerp(double a, double b, double t) => a + (b - a) * t;

    /// 0..1 from a grid cell and a salt (integer hash; the same everywhere for the same seed).
    static double Hash(int x, int y, int salt)
    {
        unchecked
        {
            uint h = (uint)(x * 374761393 + y * 668265263 + salt * 1442695041);
            h = (h ^ (h >> 13)) * 1274126177u;
            h ^= h >> 16;
            return (h & 0xFFFFFF) / (double)0x1000000;
        }
    }

    /// Splits a section by a key per triangle, from its three vertex indices (positions, normals and UV0 copied;
    /// indices renumbered per part).
    public static SortedDictionary<(string cls, int variant), ProcMesh.Section> Split(ProcMesh.Section s,
        Func<int, int, int, (string cls, int variant)> key)
    {
        var parts = new SortedDictionary<(string, int), ProcMesh.Section>();
        var maps = new Dictionary<(string, int), Dictionary<uint, uint>>();
        for (int t = 0; t + 2 < s.Idx.Count; t += 3)
        {
            var k = key((int)s.Idx[t], (int)s.Idx[t + 1], (int)s.Idx[t + 2]);
            if (!parts.TryGetValue(k, out var dst)) { parts[k] = dst = new ProcMesh.Section(); maps[k] = new(); }
            var map = maps[k];
            for (int j = 0; j < 3; j++)
            {
                uint v = s.Idx[t + j];
                if (!map.TryGetValue(v, out var nv))
                {
                    map[v] = nv = (uint)dst.Pos.Count;
                    dst.Pos.Add(s.Pos[(int)v]); dst.Nrm.Add(s.Nrm[(int)v]); dst.Uv.Add(v < s.Uv.Count ? s.Uv[(int)v] : Vector2.Zero);
                }
                dst.Idx.Add(nv);
            }
        }
        return parts;
    }

    /// Splits a section into its class's variants (all triangles in class c).
    public static SortedDictionary<(string cls, int variant), ProcMesh.Section> ByVariant(Config cfg, Class c, ProcMesh.Section s) =>
        Split(s, (a, b, d) => (c.Name, VariantAt(cfg, c, s, a, b, d)));

    static int VariantAt(Config cfg, Class c, ProcMesh.Section s, int a, int b, int d)
    {
        var sum = s.Pos[a] + s.Pos[b] + s.Pos[d];
        return Variant(cfg, c, sum.X / 3, sum.Y / 3);
    }

    /// Splits terrain triangles into class (by the slope of their vertices' normals: the section's, smooth and
    /// normalised; what that leaves to the default by the land cover map, if any: NativeGround.Cover.cs) and variant.
    public static SortedDictionary<(string cls, int variant), ProcMesh.Section> Classify(Config cfg, ProcMesh.Section s, Cover? cover = null)
    {
        if (BordersOf(cfg) is { } smooth) return ClassifySmooth(cfg, s, smooth, cover);   // NativeGround.Borders.cs
        var w = s; var cls = new List<Class>(s.Idx.Count / 3);
        for (int t = 0; t + 2 < s.Idx.Count; t += 3)
            cls.Add(BySlope(cfg, s.Nrm[(int)s.Idx[t]] + s.Nrm[(int)s.Idx[t + 1]] + s.Nrm[(int)s.Idx[t + 2]]));
        if (cover is not null)
        {
            w = new ProcMesh.Section(); w.Pos.AddRange(s.Pos); w.Nrm.AddRange(s.Nrm); w.Uv.AddRange(s.Uv); w.Idx.AddRange(s.Idx);
            ApplyCover(cfg, cover, w, cls);
        }
        int tri = 0;
        return Split(w, (a, b, d) => { var c = cls[tri++]; return (c.Name, VariantAt(cfg, c, w, a, b, d)); });
    }
}
