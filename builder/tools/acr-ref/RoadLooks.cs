using System.Numerics;
using System.Text.Json.Nodes;

namespace AcrRef;

/// fork extension, IR stages: a road of several surface kinds (a tarmac stage with a gravel stretch) drawn with each
/// kind's own look. stage-build --visuals-road-styles "Gravel=gravel_elatia,Tarmac=tarmac_alsace_dark" (build.ps1 passes
/// the spec's VisualStyles, gen-ir-spec.ps1 -VisualStyles): the road's triangles whose surface code is of a kind with a
/// style other than the stage's (--visuals-style) go to a section of their own, "road:<style>", with that style's
/// [textured.<style>] road material, UV scales and vertex colour. Without the option, or with one kind, the road is one
/// section as before.
/// A Stage IR with a look per stretch (ACRMapGenerator: each surface_segments entry's "style", null for its kind's own)
/// is drawn by stretch instead: each road triangle takes the style of the stretch it lies along (its centroid projected
/// on the centreline), a stretch without one its kind's (--visuals-road-styles, or the stage's for the main kind).
/// Where the surface changes along the road, the looks meet on one line across it, as on the game's stages (Elatia's four
/// changes: one cut, 0.1-0.3 m off a straight line, nothing mixed): up to 8.5 degrees oblique, wandering by [textured]
/// road_look_wander_m (default 0.3 m) with a finer fray. Only the triangles the line crosses are cut up, into pieces of about
/// road_look_detail_m (default 0.15 m), and those along it (marching triangles), so it is not the triangles' saw-teeth. Only how it is
/// drawn: the car drives on each triangle's own surface code.
/// road_look_wander_m = 0: each triangle the look of the stretch its middle lies on.
internal static class RoadLooks
{
    internal sealed record Styled(string Style, Toml Cfg, ProcMesh.Section Section, string Codes);

    /// "Gravel=gravel_elatia,Tarmac=tarmac_alsace_dark" -> {Gravel: gravel_elatia, Tarmac: tarmac_alsace_dark}.
    public static Dictionary<string, string> Parse(string? spec)
    {
        var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var part in (spec ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            int eq = part.IndexOf('=');
            if (eq <= 0 || eq == part.Length - 1) throw new ArgumentException($"--visuals-road-styles: {part}: expected <kind>=<style>, e.g. Gravel=gravel_hard");
            d[part[..eq].Trim()] = part[(eq + 1)..].Trim().ToLowerInvariant();
        }
        return d;
    }

    /// The surface kind of an ACR physical material, as ACRMapGenerator's surfaces (core/surfaces.py): tarmac, concrete,
    /// cobblestones -> Tarmac; gravel, sand, rock, grass -> Gravel; snow, ice -> Snow; null for the others (walls).
    public static string? KindOf(string? physicalMaterial)
    {
        var m = physicalMaterial ?? "";
        bool Has(params string[] words) => words.Any(w => m.Contains(w, StringComparison.OrdinalIgnoreCase));
        if (Has("Wall")) return null;
        if (Has("Tarmac", "Concrete", "Cobble")) return "Tarmac";
        if (Has("Snow", "Ice")) return "Snow";
        if (Has("Gravel", "Sand", "Rock", "Grass")) return "Gravel";
        return null;
    }

    /// The road split by look: `road` keeps the triangles of the stage's own style (or of no styled kind); each other
    /// style gets a section. triCodes: the surface code of each road triangle, in the order of road.Idx. Empty (road
    /// untouched) when the option is not given, the road is DR2-textured, or every triangle keeps the stage's style.
    public static List<Styled> Split(StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg, Visuals.Options opt, ref ProcMesh.Section road,
                                     IReadOnlyList<string> triCodes)
    {
        var styles = Parse(opt.RoadStyles);
        if (!opt.Textured || opt.Dr2On("road") || opt.ConfigPath is null) return [];
        if (triCodes.Count * 3 != road.Idx.Count)
        {
            Console.WriteLine($"visuals: road looks by surface skipped: {triCodes.Count} surface codes for {road.Idx.Count / 3} road triangles");
            return [];
        }
        // surface code -> physical material, from the Stage IR's surfaces
        var pm = new Dictionary<string, string>();
        JsonNode? stage = ir.Json;
        foreach (var s in stage?["surfaces"] as JsonArray ?? [])
            if (s?["code"]?.GetValue<string>() is { } code && s["acr_physical_material"]?.GetValue<string>() is { } mat) pm[code] = mat;
        // the road's stretches along it (gates[].distance scale): where the look changes
        var segs = (stage?["surface_segments"] as JsonArray ?? []).Where(x => x is not null)
            .Select(x => (from: x!["from"]!.GetValue<double>(), to: x["to"]!.GetValue<double>(), surface: x["surface"]?.GetValue<string>() ?? "",
                          style: x["style"]?.GetValue<string>()?.ToLowerInvariant(), hasStyle: x is JsonObject o && o.ContainsKey("style"))).ToList();
        // a look per stretch: the IR says each stretch's style (fork extension, ACRMapGenerator)
        bool perStretch = segs.Count > 0 && segs.Any(x => x.hasStyle);
        if (styles.Count == 0 && !perStretch && !ir.FromProducer) return [];

        var cfgs = new Dictionary<string, Toml?>();
        Toml? CfgOf(string style)
        {
            if (cfgs.TryGetValue(style, out var known)) return known;
            var c = Toml.Load(opt.ConfigPath);
            if (!c.Overlay("textured", "textured." + style) || !c["textured"].ContainsKey("road"))
            {
                Console.WriteLine($"visuals: road look {style}: no [textured.{style}] road in {opt.ConfigPath}; its stretches keep the stage's look");
                c = null;
            }
            return cfgs[style] = c;
        }

        // a style as drawn: null = the stage's look (the stage's own style, or one with no config)
        string? Drawn(string? st) => st is null || st == opt.Style || CfgOf(st) is null ? null : st;
        // a kind's style: its own (--visuals-road-styles), unless that is the stage's
        string? StyleOfKind(string? kind) => kind is null || !styles.TryGetValue(kind, out var st) ? null : Drawn(st);
        // a stretch's style: its own when the IR gives one, else its kind's
        string? StyleOfSeg(int i) => perStretch && segs[i].style is { } own ? Drawn(own) : StyleOfKind(KindOf(segs[i].surface));

        // each triangle's style: its stretch's (the stretch it lies along), or its kind's
        var along = perStretch || ir.FromProducer ? AlongCentre(ir, pl, road, triCodes.Count) : null;
        int SegAt(double a)
        {
            for (int i = 0; i < segs.Count; i++) if (a < segs[i].to) return i;
            return segs.Count - 1;
        }
        var styleOf = new string?[triCodes.Count];
        var codesOf = new Dictionary<string, SortedSet<string>>();
        // a side road of another kind than the route beside it (not within 10 m of a change along the route, where the
        // route's own triangles may project onto the next stretch): drawn in its own kind's look
        var side = new bool[triCodes.Count];
        bool OtherKind(string? kind, double a)
        {
            if (!ir.FromProducer || kind is null || segs.Count == 0 || double.IsNaN(a)) return false;
            int i = SegAt(a);
            return kind != KindOf(segs[i].surface) && (i == 0 || a - segs[i].from > 10) && (i == segs.Count - 1 || segs[i].to - a > 10);
        }
        string? SideStyle(string kind) => StyleOfKind(kind) ?? Drawn(kind switch { "Gravel" => "gravel_hard", "Tarmac" => "tarmac_montecarlo", "Snow" => "snow_vargasen", _ => null });
        for (int t = 0; t < triCodes.Count; t++)
        {
            var kind = KindOf(pm.GetValueOrDefault(triCodes[t]));
            side[t] = along is not null && OtherKind(kind, along[t]);
            var st = side[t] ? SideStyle(kind!) : along is not null && !double.IsNaN(along[t]) ? StyleOfSeg(SegAt(along[t])) : StyleOfKind(kind);
            if (st is null) continue;
            styleOf[t] = st;
            (codesOf.TryGetValue(st, out var set) ? set : codesOf[st] = new SortedSet<string>()).Add(triCodes[t]);
        }
        if (codesOf.Count == 0) return [];
        var mix = Zones(ir, pl, cfg, road, segs.Select((x, i) => (x.from, x.to, StyleOfSeg(i))).ToList(), styleOf.Length);
        var segOf = mix.SegOf;
        for (int t = 0; t < side.Length && t < segOf.Length; t++) if (side[t]) segOf[t] = -1;   // not cut where the route's look changes

        var src = road;
        var main = New(src);
        var parts = codesOf.Keys.ToDictionary(st => st, _ => New(src));
        var maps = parts.Keys.Append("").ToDictionary(k => k, _ => new Dictionary<uint, uint>());
        bool tan = src.Tan.Count == src.Pos.Count;
        ProcMesh.Section Dst(string? style) => style is null || !parts.TryGetValue(style, out var p) ? main : p;
        int pieces = 0, other = 0, cut = 0;
        for (int t = 0; t < triCodes.Count; t++)
        {
            int a = (int)src.Idx[t * 3], b = (int)src.Idx[t * 3 + 1], c = (int)src.Idx[t * 3 + 2];
            var key = styleOf[t] ?? "";
            if (segOf[t] >= 0)
            {
                // near a change: an n x n grid over the triangle (barycentric, same winding) and the side each point is on.
                // Wholly on one side it goes to that look uncut (the road's edge there keeps its worn strip, RoadEdges); else
                // in pieces, those the line crosses cut along it
                double edge = Math.Max((src.Pos[a] - src.Pos[b]).Length(), Math.Max((src.Pos[b] - src.Pos[c]).Length(), (src.Pos[c] - src.Pos[a]).Length())) / 100;
                int n = Math.Clamp((int)Math.Ceiling(edge / mix.Detail), 1, 24);
                int change = mix.ChangeOf((src.Pos[a] + src.Pos[b] + src.Pos[c]) / 3, segOf[t]);
                var (before, after) = mix.Looks(change);
                var grid = new Dictionary<(int, int), (V v, double f)>();
                (V v, double f) At(int i, int j)
                {
                    if (grid.TryGetValue((i, j), out var known)) return known;
                    float u = (float)i / n, w = (float)j / n, v0 = 1 - u - w;
                    var v = new V(src.Pos[a] * v0 + src.Pos[b] * u + src.Pos[c] * w,
                                  src.Nrm[a] * v0 + src.Nrm[b] * u + src.Nrm[c] * w,
                                  src.Uv[a] * v0 + src.Uv[b] * u + src.Uv[c] * w,
                                  tan ? src.Tan[a] * v0 + src.Tan[b] * u + src.Tan[c] * w : default);
                    return grid[(i, j)] = (v, mix.Field(v.P, segOf[t], change));
                }
                int sides = 0;
                for (int i = 0; i <= n; i++) for (int j = 0; i + j <= n; j++) sides |= At(i, j).f > 0 ? 1 : 2;
                if (sides != 3) { key = (sides == 1 ? after : before) ?? ""; if (key != (styleOf[t] ?? "")) other++; goto whole; }
                void Emit(string? style, V p0, V p1, V p2)
                {
                    if (style != styleOf[t]) other++;
                    var dst = Dst(style);
                    foreach (var x in new[] { p0, p1, p2 })
                    {
                        dst.Idx.Add((uint)dst.Pos.Count);
                        dst.Pos.Add(x.P); dst.Nrm.Add(Vector3.Normalize(x.N)); dst.Uv.Add(x.Uv);
                        if (tan) dst.Tan.Add(Vector3.Normalize(x.T));
                    }
                    pieces++;
                }
                void Piece((int i, int j) p0, (int i, int j) p1, (int i, int j) p2)
                {
                    var q = new[] { At(p0.i, p0.j), At(p1.i, p1.j), At(p2.i, p2.j) };
                    bool[] on = [q[0].f > 0, q[1].f > 0, q[2].f > 0];
                    if (on[0] == on[1] && on[1] == on[2]) { Emit(on[0] ? after : before, q[0].v, q[1].v, q[2].v); return; }
                    // the corner alone on its side, k, and the crossings on its two edges (same winding as the piece)
                    int k = on[0] != on[1] && on[0] != on[2] ? 0 : on[1] != on[0] && on[1] != on[2] ? 1 : 2;
                    var (qk, q1, q2) = (q[k], q[(k + 1) % 3], q[(k + 2) % 3]);
                    V Cross((V v, double f) x, (V v, double f) y) => V.Lerp(x.v, y.v, (float)(x.f / (x.f - y.f)));
                    V c1 = Cross(qk, q1), c2 = Cross(qk, q2);
                    string? lone = on[k] ? after : before, rest = on[k] ? before : after;
                    Emit(lone, qk.v, c1, c2);
                    Emit(rest, c1, q1.v, q2.v);
                    Emit(rest, c1, q2.v, c2);
                    cut++;
                }
                for (int i = 0; i < n; i++)
                    for (int j = 0; i + j < n; j++)
                    {
                        Piece((i, j), (i + 1, j), (i, j + 1));
                        if (i + j < n - 1) Piece((i + 1, j), (i + 1, j + 1), (i, j + 1));
                    }
                continue;
            }
        whole:
            var to = key.Length == 0 ? main : parts[key];
            var map = maps[key];
            foreach (var v in new[] { (uint)a, (uint)b, (uint)c })
            {
                if (!map.TryGetValue(v, out var nv))
                {
                    map[v] = nv = (uint)to.Pos.Count;
                    to.Pos.Add(src.Pos[(int)v]); to.Nrm.Add(src.Nrm[(int)v]); to.Uv.Add(src.Uv[(int)v]);
                    if (tan) to.Tan.Add(src.Tan[(int)v]);
                }
                to.Idx.Add(nv);
            }
        }
        road = main;
        var outList = parts.Select(kv => new Styled(kv.Key, cfgs[kv.Key]!, kv.Value, string.Join(", ", codesOf[kv.Key]))).ToList();
        Console.WriteLine($"visuals: road looks by {(perStretch ? "stretch" : "surface")}: {opt.Style ?? "[textured]"} {main.Idx.Count / 3} triangles; " +
                          string.Join("; ", outList.Select(x => $"{x.Style} {x.Section.Idx.Count / 3} triangles (codes {x.Codes})")) +
                          $"; where the surface changes {pieces} pieces ({cut} cut along the line), {other} triangles and pieces in the other look than their stretch's");
        return outList;
    }

    static ProcMesh.Section New(ProcMesh.Section like) => new() { Color = like.Color, Collision = like.Collision };

    /// Per road triangle: how far along the road it lies (m, the gates[].distance scale), its centroid projected on
    /// the nearest centreline segment; NaN when the IR has no centreline to project on.
    static double[] AlongCentre(StageBuild.Ir ir, StageBuild.Placement pl, ProcMesh.Section road, int triangles)
    {
        var outp = Enumerable.Repeat(double.NaN, triangles).ToArray();
        if (ir.Gates.Count != ir.Centre.Count || ir.Centre.Count < 2) return outp;
        var cl = ir.Centre.Select(pl.ToUe).Select(q => new Vector2((float)q.X, (float)q.Y)).ToArray();
        var gd = ir.Gates.Select(g => g.distance).ToArray();
        for (int t = 0; t < triangles; t++)
        {
            var g = (road.Pos[(int)road.Idx[t * 3]] + road.Pos[(int)road.Idx[t * 3 + 1]] + road.Pos[(int)road.Idx[t * 3 + 2]]) / 3;
            var v = new Vector2(g.X, g.Y);
            double best = double.MaxValue;
            for (int k = 0; k < cl.Length - 1; k++)
            {
                var seg = cl[k + 1] - cl[k]; float len = seg.Length();
                if (len < 1e-3f) continue;
                var dir = seg / len;
                double f = Math.Clamp(Vector2.Dot(v - cl[k], dir), 0, len);
                double d = (v - (cl[k] + dir * (float)f)).LengthSquared();
                if (d < best) { best = d; outp[t] = gd[k] + (gd[k + 1] - gd[k]) * f / len; }
            }
        }
        return outp;
    }

    /// A vertex of a piece: position, normal, UV0, tangent (normal and tangent normalised when written).
    readonly record struct V(Vector3 P, Vector3 N, Vector2 Uv, Vector3 T)
    {
        public static V Lerp(V a, V b, float s) => new(Vector3.Lerp(a.P, b.P, s), Vector3.Lerp(a.N, b.N, s), Vector2.Lerp(a.Uv, b.Uv, s), Vector3.Lerp(a.T, b.T, s));
    }

    /// The transitions: SegOf, per road triangle, its nearest centreline segment when it is in a transition (else -1);
    /// ChangeOf(point, segment): the change a triangle there belongs to (the nearest); Looks(change): (before, after);
    /// Field(point, segment, change): above 0 where the look after the change shows, else the look before; Detail: the
    /// pieces' size (m).
    internal sealed record Mix(int[] SegOf, Func<Vector3, int, int> ChangeOf, Func<int, (string? before, string? after)> Looks,
                               Func<Vector3, int, int, double> Field, double Detail);

    /// Where the looks change along the road (Mix). A triangle is near a change when it is within 6 m of it along the
    /// centreline (less when the next change is nearer), its centroid within road_follow_max_m of it. The field there is the
    /// distance past the line (m). stretches: (from, to, style) on the gates[].distance scale.
    static Mix Zones(StageBuild.Ir ir, StageBuild.Placement pl,
        Toml cfg, ProcMesh.Section road, List<(double from, double to, string? style)> stretches, int triangles)
    {
        double Opt(string key, double fallback) => cfg["textured"].TryGetValue(key, out var v) && v is double d ? d : fallback;
        double wander = Opt("road_look_wander_m", 0.3);
        double detail = Math.Max(0.05, Opt("road_look_detail_m", 0.15)), follow = Opt("road_follow_max_m", 15);
        var segOf = Enumerable.Repeat(-1, triangles).ToArray();
        var none = new Mix(segOf, (_, _) => -1, _ => (null, null), (_, _, _) => 0, detail);
        if (wander <= 0 || stretches.Count < 2 || ir.Gates.Count != ir.Centre.Count || ir.Centre.Count < 2) return none;

        // the changes: (at, before, after), each reaching at most half way to the next one
        var changes = new List<(double at, string? before, string? after)>();
        for (int i = 1; i < stretches.Count; i++)
            if (stretches[i].style != stretches[i - 1].style) changes.Add((stretches[i].from, stretches[i - 1].style, stretches[i].style));
        if (changes.Count == 0) return none;
        var half = changes.Select((c, i) => Math.Min(3, Math.Min(
            i > 0 ? (c.at - changes[i - 1].at) / 2 : double.MaxValue,
            i + 1 < changes.Count ? (changes[i + 1].at - c.at) / 2 : double.MaxValue))).ToArray();

        var cl = ir.Centre.Select(pl.ToUe).Select(q => new Vector2((float)q.X, (float)q.Y)).ToArray();
        var gd = ir.Gates.Select(g => g.distance).ToArray();
        // a point on the centreline segments lo..hi: distance along (m, gates scale), across (m), off it (m), nearest segment
        (double along, double across, double off, int seg) Project(Vector3 p, int lo, int hi)
        {
            var v = new Vector2(p.X, p.Y);
            var best = (along: 0.0, across: 0.0, off: double.MaxValue, seg: -1);
            for (int k = Math.Max(0, lo); k < Math.Min(cl.Length - 1, hi); k++)
            {
                var seg = cl[k + 1] - cl[k]; float len = seg.Length();
                if (len < 1e-3f) continue;
                var dir = seg / len; var rel = v - cl[k];
                double f = Math.Clamp(Vector2.Dot(rel, dir), 0, len);
                double d = (v - (cl[k] + dir * (float)f)).Length() / 100;
                if (d < best.off) best = (gd[k] + (gd[k + 1] - gd[k]) * f / len, (dir.X * rel.Y - dir.Y * rel.X) / 100, d, k);
            }
            return best;
        }
        for (int t = 0; t < triangles; t++)
        {
            var g = (road.Pos[(int)road.Idx[t * 3]] + road.Pos[(int)road.Idx[t * 3 + 1]] + road.Pos[(int)road.Idx[t * 3 + 2]]) / 3;
            var pr = Project(g, 0, cl.Length);
            // a large triangle's centroid may lie up to 3 m outside
            if (pr.off <= follow && changes.Select((c, i) => Math.Abs(pr.along - c.at) < half[i] + 3).Any(x => x)) segOf[t] = pr.seg;
        }
        int ChangeOf(Vector3 p, int k)
        {
            var pr = Project(p, k - 3, k + 4);
            int c = 0;
            for (int i = 1; i < changes.Count; i++) if (Math.Abs(pr.along - changes[i].at) < Math.Abs(pr.along - changes[c].at)) c = i;
            return c;
        }
        double Noise(double x, int c, int salt)   // -1..1, smooth
        {
            long i = (long)Math.Floor(x); double s = x - i; s = s * s * (3 - 2 * s);
            return 2 * (Hash(i, 0, c, salt) * (1 - s) + Hash(i + 1, 0, c, salt) * s) - 1;
        }
        double Field(Vector3 p, int k, int c)
        {
            var pr = Project(p, k - 3, k + 4);
            double line = 0.15 * (2 * Hash(0, 0, c, 1) - 1) * pr.across
                          + wander * (0.6 * Noise(pr.across / 2.5, c, 2) + 0.3 * Noise(pr.across / 0.7, c, 3) + 0.15 * Noise(pr.across / 0.25, c, 4));
            return pr.along - changes[c].at - Math.Clamp(line, -half[c], half[c]);
        }
        return new Mix(segOf, ChangeOf, c => (changes[c].before, changes[c].after), Field, detail);
    }

    /// A random value in 0..1 for a lattice cell, the same for a given seed and salt.
    static double Hash(long i, long j, int seed, int salt)
    {
        ulong h = (ulong)(i * 73856093 ^ j * 19349663 ^ (long)seed * 83492791 ^ (long)salt * 2654435761) * 0x9E3779B97F4A7C15UL;
        h ^= h >> 29; h *= 0xBF58476D1CE4E5B9UL; h ^= h >> 32;
        return (h >> 11) / (double)(1UL << 53);
    }
}
