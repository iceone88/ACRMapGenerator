using System.Numerics;
using System.Text.Json.Nodes;

namespace AcrRef;

/// fork extension (IR stages): the ground in the game's own tiling textures (NativeGround.cs) instead of the ground
/// bake's aerial imagery: the sections Visuals.Build draws the terrain with, and their check.
internal static partial class Visuals
{
    /// Whether the build writes its own textures / MICs (Dr2Materials): DR2 textures, the ground bake, or the native ground.
    internal static bool MicWriter(Options opt) => opt.Dr2 || opt.GroundBake is not null || opt.NativeGround is not null;

    /// The terrain (collision ground drawn as terrain, triangles over no road) and the ground looks' sections in native
    /// textures: returns section 1 (the first part) and its material; the other parts go to extra, named
    /// terrain:native_<class>_<variant> or terrain:lining_<name> (the [textured] ground looks, as with the ground bake).
    static (ProcMesh.Section terrain, int mat) NativeGroundSections(Options opt, Toml cfg,
        SortedDictionary<(string cls, int variant), ProcMesh.Section> parts, Dictionary<string, GroundLooks.Lining> looks, Dr2Materials? dr2, Func<string, string, int> matPath,
        List<(string name, ProcMesh.Section s, int mat)> extra, JsonObject r,
        Func<CUE4Parse.FileProvider.DefaultFileProvider>? openGame = null,   // openGame: the relief's maps
        JsonObject? landCover = null,   // landCover: NativeParts' report of the map
        NativeGround.Cover? cover = null, IEnumerable<RoadEdges.Strip>? edges = null)   // the map itself and the road edge's strips, for ground_blend
    {
        if (!opt.Textured || opt.Dr2) throw new ArgumentException("--visuals-native-ground needs --visuals-textured 1 without --visuals-dr2 (IR stages)");
        if (opt.Ground != "collision") throw new ArgumentException("--visuals-native-ground draws the collision ground (--visuals-ground collision)");
        if (dr2 is null) throw new ArgumentException("--visuals-native-ground needs the MIC writer");
        var ng = NativeGround.Load(opt.NativeGround!);
        var used = GroundLooks.Used(looks);   // normals normalised
        var secs = new List<(string name, ProcMesh.Section s, int mat)>();
        var rep = new JsonObject { ["config"] = ng.Path, ["default"] = ng.Default, ["tile_scale"] = ng.TileScale, ["seed"] = ng.Seed, ["patch_m"] = ng.PatchM };
        if (landCover is not null) rep["land_cover"] = landCover;
        var relief = NativeRelief.Find(ng, parts.Keys.Select(k => k.cls), used.Where(l => !l.Name.StartsWith(NativeGround.LiningPrefix)), dr2, openGame, rep);   // Visuals.NativeGroundRelief.cs
        var list = new JsonArray();
        var counts = new JsonObject();
        foreach (var g in parts.GroupBy(p => p.Key.cls)) counts[g.Key] = g.Sum(p => p.Value.Idx.Count / 3);
        MixedSections(ng, parts, cover, edges ?? [], relief, dr2, matPath, secs, list, rep);   // Visuals.NativeGroundBlend.cs
        foreach (var ((cls, v), s) in parts.Where(p => p.Value.Idx.Count > 0))   // none left: all of it in the road's edge (RoadEdges)
        {
            var c = ng.Classes[cls];
            double tile = ng.Repeat(c);
            var uv = BoxUv(s, (float)(tile * 100));
            string look = c.Look(v);
            int mat = c.Material is not null ? matPath(c.Material, "MaterialInstanceConstant") : matPath(relief.Mic($"native_{cls}_{v}", look, s), "MaterialInstanceConstant");
            string name = $"{NativeGround.SectionPrefix}{cls}_{v}";
            secs.Add((name, s, mat));
            list.Add(new JsonObject { ["name"] = name, ["class"] = cls, ["look"] = look, ["tile_m"] = tile, ["triangles"] = s.Idx.Count / 3, ["uv"] = uv,
                                      ["relief"] = c.Material is null && relief.On(look) });
        }
        foreach (var l in used.Where(l => !l.Name.StartsWith(NativeGround.LiningPrefix)))   // [textured] ground looks, as with the bake
        {
            string name = GroundLooks.SectionPrefix + l.Name;
            var uv = BoxUv(l.Section, (float)(l.TileM * 100));
            secs.Add((name, l.Section, matPath(relief.Mic("lining_" + l.Name, l.Texture, l.Section), "MaterialInstanceConstant")));
            list.Add(new JsonObject { ["name"] = name, ["class"] = "lining_" + l.Name, ["look"] = l.Texture, ["tile_m"] = l.TileM, ["triangles"] = l.Section.Idx.Count / 3, ["uv"] = uv,
                                      ["relief"] = relief.On(l.Texture) });
        }
        if (secs.Count == 0) throw new InvalidDataException("--visuals-native-ground: no terrain triangles to draw");
        rep["terrain"] = secs[0].name;   // drawn as section 1 ("terrain")
        rep["sections"] = list;
        rep["triangles_by_class"] = counts;
        r["native_ground"] = rep;
        Console.WriteLine($"visuals: native ground: {string.Join(", ", counts.Select(x => $"{x.Key} {x.Value}"))} triangles in {secs.Count} sections " +
                          $"(tile scale {ng.TileScale}, seed {ng.Seed}); no aerial imagery; relief: {rep["relief"]!["summary"]}");
        extra.AddRange(secs.Skip(1));
        return (secs[0].s, secs[0].mat);
    }

    /// The IR's land cover map (NativeGround.Cover.cs) when the config asks for it, and its report; null without one.
    static NativeGround.Cover? LandCover(NativeGround.Config ng, StageBuild.Ir ir, StageBuild.Placement pl, out JsonObject? rep)
    {
        rep = null;
        if (!ng.LandCover && !ng.TreeFloor) return null;
        string manifest = NativeGround.Cover.ManifestIn(ir.Dir);
        if (!File.Exists(manifest))
        {
            string what = ng.TreeFloor && !ng.LandCover ? "tree_floor" : "land_cover";
            Console.WriteLine($"WARNING: visuals: native ground: {what} is on but the IR has no ground-cover map ({manifest}): drawn without one");
            rep = new JsonObject { ["manifest"] = null };
            return null;
        }
        var cover = NativeGround.Cover.Load(manifest, p => GroundLod.ToIr(pl, p));
        var unknown = cover.Unknown(ng);
        if (unknown.Length > 0)
            Console.WriteLine($"WARNING: visuals: native ground: land cover classes {ng.Path} does not have, drawn as {ng.Default}: {string.Join(", ", unknown)}");
        JsonArray List(IEnumerable<string> names) => new([.. names.Select(n => (JsonNode?)n)]);
        rep = new JsonObject { ["manifest"] = manifest, ["width"] = cover.W, ["height"] = cover.H, ["cell_m"] = cover.CellM,
                               ["classes"] = List(cover.Names.Where(n => n.Length > 0)), ["unknown"] = List(unknown) };
        return cover;
    }

    /// The ground in the native ground's classes and variants: the terrain by slope and land cover, the classes' own codes
    /// as they are.
    static SortedDictionary<(string cls, int variant), ProcMesh.Section> NativeParts(Options opt, ProcMesh.Section terrain,
        Dictionary<string, GroundLooks.Lining> looks, StageBuild.Ir ir, StageBuild.Placement pl, out JsonObject? landCover, out NativeGround.Cover? cover)
    {
        var ng = NativeGround.Load(opt.NativeGround!);
        var parts = NativeGround.Classify(ng, terrain, cover = LandCover(ng, ir, pl, out landCover));
        foreach (var l in GroundLooks.Used(looks).Where(l => l.Name.StartsWith(NativeGround.LiningPrefix)))
            foreach (var (k, s) in NativeGround.ByVariant(ng, ng.Classes[l.Name[NativeGround.LiningPrefix.Length..]], l.Section))
            {
                if (!parts.TryGetValue(k, out var into)) { parts[k] = s; continue; }
                Append(into, s);
            }
        return parts;
    }

    static void Append(ProcMesh.Section into, ProcMesh.Section s)
    {
        uint o = (uint)into.Pos.Count;
        into.Pos.AddRange(s.Pos); into.Nrm.AddRange(s.Nrm); into.Uv.AddRange(s.Uv);
        into.Idx.AddRange(s.Idx.Select(i => i + o));
    }

    /// The native ground's sections (from the build report) in the built cell: each there, no aerial imagery tiles
    /// anywhere, and every triangle's UVs at least 1/sqrt 3 of its true area at the section's repeat (box projection:
    /// none stretched, also on steep faces).
    static int CheckNativeGround(LegacyPackage cell, TextWriter w, JsonNode? visualsReport, string? root = null)
    {
        if (visualsReport?["native_ground"] is not JsonObject ng) return 0;
        int failures = 0;
        void C(bool ok, string what) { w.WriteLine($"{Advisory.Verdict(ok, what, out var bad)} {what}"); if (bad) failures++; }
        var pmcs = Enumerable.Range(0, cell.ExportCount).Where(i => cell.ExportClass(i) == "ProceduralMeshComponent").ToList();
        int e = pmcs.MaxBy(i => cell.GetExportData(i).Length);
        var c = ProcMesh.Parse(cell.GetExportData(e), e);
        int p = c.Slots[3].at; int n = BitConverter.ToInt32(c.Data, p); p += 4;
        var secs = new List<ProcMesh.Section>();
        for (int i = 0; i < n; i++) secs.Add(ProcMesh.ReadSection(c.Data, ref p, out _));
        var names = (visualsReport["sections"] as JsonArray)?.Select(x => x!.GetValue<string>()).ToList() ?? [];
        string first = ng["terrain"]!.GetValue<string>();
        var listed = (ng["sections"] as JsonArray ?? []).OfType<JsonObject>().ToList();
        int missing = 0, nTri = 0, stretched = 0, slivers = 0; double minRatio = double.MaxValue;
        var relief = new ReliefTally();   // Visuals.NativeGroundRelief.cs
        var seen = new List<(JsonObject, ProcMesh.Section, string)>();
        string Mic(int i) => BitConverter.ToInt32(c.Data, c.Slots[7].at + 4 + 4 * i) is var m and < 0 ? cell.ImportName(-cell.ImportOuter(-m - 1) - 1) : "";
        foreach (var s in listed)
        {
            string name = s["name"]!.GetValue<string>();
            int idx = name == first ? 1 : names.IndexOf(name);
            if (idx < 1 || idx >= secs.Count) { missing++; continue; }
            var tr = secs[idx];
            relief.Add(s, tr); seen.Add((s, tr, Mic(idx)));
            double rep = s["tile_m"]!.GetValue<double>() * 100;
            for (int t = 0; t + 2 < tr.Idx.Count; t += 3)
            {
                var (a, b, d) = ((int)tr.Idx[t], (int)tr.Idx[t + 1], (int)tr.Idx[t + 2]);
                double area = Vector3.Cross(tr.Pos[b] - tr.Pos[a], tr.Pos[d] - tr.Pos[a]).Length();
                if (area < 1) continue;
                var du = tr.Uv[b] - tr.Uv[a]; var dv = tr.Uv[d] - tr.Uv[a];
                double ratio = Math.Abs(du.X * dv.Y - du.Y * dv.X) * rep * rep / area;
                nTri++;
                if (ratio < 0.57)
                {
                    // a sliver far from the origin: its corners are 32-bit floats (1/32 cm at 3.5 km), which alone can take this much off
                    double edge = Math.Max((tr.Pos[b] - tr.Pos[a]).Length(), Math.Max((tr.Pos[d] - tr.Pos[a]).Length(), (tr.Pos[d] - tr.Pos[b]).Length()));
                    var far = Vector3.Max(Vector3.Abs(tr.Pos[a]), Vector3.Max(Vector3.Abs(tr.Pos[b]), Vector3.Abs(tr.Pos[d])));
                    double step = MathF.BitIncrement(Math.Max(far.X, Math.Max(far.Y, far.Z))) - Math.Max(far.X, Math.Max(far.Y, far.Z));
                    if (ratio * area + edge * step >= 0.57 * area) { slivers++; continue; }
                    stretched++;
                }
                minRatio = Math.Min(minRatio, ratio);
            }
        }
        C(missing == 0 && listed.Count > 0, $"visuals: native ground: {listed.Count} sections in the cell ({missing} missing), section 1 = {first}");
        C(visualsReport["ground_bake"] is null && !names.Any(x => x.StartsWith("terrain:") && !x.StartsWith(NativeGround.SectionPrefix)
                                                               && !x.StartsWith(GroundLooks.SectionPrefix)),
          "visuals: native ground: no aerial imagery tile sections");
        C(stretched == 0 && nTri > 0, $"visuals: native ground box UVs: UV / true area at least {(nTri > 0 ? minRatio : 0):0.000} on all {nTri} triangles " +
                                      $"(1/sqrt 3 = 0.577; {stretched} stretched{(slivers > 0 ? $"; {slivers} too thin to tell at this distance from the origin" : "")})");
        relief.Check(C);
        CheckMixed(ng["mixed"], seen, root, C);   // Visuals.NativeGroundBlend.cs
        return failures;
    }
}
