using System.Text.Json.Nodes;

namespace AcrRef;

/// fork extension (IR stages): the objects' parts of Visuals.Build that upstream does not have: the game meshes a
/// template's acr_render names (read from the player's game), placed by reference or copied, the decor's room in the
/// visuals export, the object classes' own textures, and the export's 2 GiB limit said before writing.
internal static partial class Visuals
{
    /// VisualObjects.Build with the game meshes (acr_render, read from the player's game through CUE4Parse only when a
    /// template asks for one; IR stages: textured, no DR2 textures), [objects] game_mesh_by_reference (accepted game
    /// meshes placed as components that reference them, GameMeshInstances, written into the cell) and the decor's room:
    /// what the visuals export has left after the sections so far and the vista (ExportRoom). acrMatClass: a game mesh
    /// section's material -> its class. gameGates: the start / finish gates placed by reference as the game's gantry
    /// ([markers] gate_game_mesh, Visuals.GameGates.cs; with variants, the full stage's). With variants, each drive's own
    /// objects are taken here too (Visuals.DriveObjects.cs), for its gameplay cell.
    static (Dictionary<string, ProcMesh.Section> secs, JsonObject rep, Dictionary<string, string> acrMatClass, bool gameGates) BuildObjects(
        LegacyPackage cell, int e, StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg, Options opt, ObjectColliders.Result objects,
        Func<Splines.V3, bool> inPhysicsBounds, Func<string, bool>? dr2Materials, Func<CUE4Parse.FileProvider.DefaultFileProvider>? openGame,
        List<ProcMesh.Section> sections, ProcMesh.Section? vista)
    {
        long room = ExportRoom(cell, e);
        CUE4Parse.FileProvider.DefaultFileProvider? provider = null;
        var acrMatClass = new Dictionary<string, string>();
        CUE4Parse.FileProvider.DefaultFileProvider Game() => provider ??= (openGame ?? throw new InvalidOperationException("acr_render needs the game files")).Invoke();
        Func<string, int, GameMesh.Data>? gameMesh = opt.Textured && !opt.Dr2 ? (path, lod) =>
        {
            var d = GameMesh.Load(Game(), path, lod);
            foreach (var ms in d.Sections) if (ms.Material is { } mp) acrMatClass[mp] = ms.MaterialClass;
            return d;
        } : null;
        // by reference only for IRs from other producers (Ir.FromProducer): a DR2 stage (mods/stage/build.ps1) keeps its
        // copies and its posts and banner, whatever config/visuals.toml says
        var byRef = gameMesh is not null && ir.FromProducer && GameMeshInstances.Enabled(cfg) ? new GameMeshInstances(Game) : null;
        if (byRef is not null) byRef.Cull = GameMeshInstances.CoverCull(cfg);   // fork extension: GameMeshInstances.Cull.cs
        byRef?.KnockOver(ir.Objects);   // fork extension: GameMeshInstances.KnockOver.cs
        byRef?.CustomData(ir.Objects);   // fork extension: GameMeshInstances.CustomData.cs
        try
        {
            VisualObjects.RoadRefusal? road = null;   // fork extension: Visuals.DriveObjects.cs
            long before = sections.Sum(ProcMesh.SectionBytes) + (vista is not null ? ProcMesh.SectionBytes(vista) : 0);
            var (objSecs, objRep) = VisualObjects.Build(ir, pl, cfg, objects, inPhysicsBounds, opt.Vegetation, opt.Canopies,
                                                        dr2Materials, gameMesh, byRef, decorRoom: room - before, roadRefusal: r => road = r);
            // the ground under the gantries' legs: the sections so far but the dummy, posts and gates (Visuals.Build:
            // dummy, terrain, road, posts, gates, then the ground tiles and road looks)
            bool gameGates = byRef is not null && GameGatesOn(cfg) &&
                             (ir.Drives is { } drives ? AddDriveGates(drives, () => new GameMeshInstances(Game) { Cull = byRef.Cull }, pl, cfg, sections.Where((_, i) => i is 1 or 2 or >= 5).ToList()) :   // fork extension: Variants.cs
                             AddGameGates(byRef, ir, pl, cfg, objRep, sections.Where((_, i) => i is 1 or 2 or >= 5).ToList()));
            if (ir.Drives is { } own)   // fork extension: Visuals.DriveObjects.cs
            {
                AddDriveObjects(own, byRef is null ? null : () => new GameMeshInstances(Game) { Cull = byRef.Cull },
                                "nothing is placed by reference ([objects] game_mesh_by_reference off, or no game meshes in this build)",
                                pl, inPhysicsBounds, road!, sections.Where((_, i) => i is 1 or 2 or >= 5).ToList());
                if (own.Any(d => d.ObjectsReport is not null))
                    objRep["drive_objects"] = new JsonObject(own.Where(d => d.ObjectsReport is not null)
                        .Select(d => KeyValuePair.Create(d.Name, (JsonNode?)$"{d.ObjectsReport!["placed"]} of {d.ObjectsReport["listed"]} placed, in its own cell")));
            }
            if (byRef is { Count: > 0 } && objRep["by_reference"] is JsonObject brep)
                foreach (var (k, v) in byRef.Write(cell, Game().MappingsForGame!)) brep[k] = v?.DeepClone();
            if (byRef?.WriteKnockOver(cell, Game().MappingsForGame!, sections.Where((_, i) => i is 1 or 2 or >= 5).ToList()) is { } knocked) objRep["knock_over"] = knocked;   // fork extension: GameMeshInstances.KnockOver.cs
            ServiceParkObjects.Report(objRep);   // fork extension: ServiceParkObjects.cs
            return (objSecs, objRep, acrMatClass, gameGates);
        }
        finally { provider?.Dispose(); }
    }

    /// An object class's material: with [textured] object_<class>_texture (a game texture; IR stages) that texture through
    /// a generated MIC, box-projected every object_<class>_tile_m, instead of the flat class colour (needs the MIC writer,
    /// i.e. a ground bake); e.g. ACRMapGenerator's procedural guardrails (metal) and walls (rock). Else flat.
    static int IrObjectMaterial(Toml cfg, Options opt, string cls, ProcMesh.Section s, JsonObject objRep, Dr2Materials? dr2,
                                Func<string, string, int> matPath, int flat)
    {
        if (IrObjectTexture(cfg, opt, cls) is not { } tex || dr2 is null) return flat;
        objRep[$"textured_{cls}"] = $"{tex}: " + BoxUv(s, (float)(cfg.Num("textured", $"object_{cls}_tile_m") * 100));
        return matPath(dr2.Mic("obj_" + cls, tex), "MaterialInstanceConstant");
    }

    /// IR stages (textured, no DR2 textures): the game texture for an object class's section, from [textured]
    /// object_<class>_texture, or null (the flat [object_materials] colour).
    static string? IrObjectTexture(Toml cfg, Options opt, string cls) =>
        opt.Textured && !opt.Dr2 && cfg["textured"].ContainsKey($"object_{cls}_texture") ? cfg.Str("textured", $"object_{cls}_texture") : null;

    /// The acr_render sections (VisualObjects.AcrPrefix), each with its game material (of its own class: a game mesh's
    /// own Material or a MaterialInstanceConstant).
    static void AddGameMeshSections(Dictionary<string, ProcMesh.Section> objSecs, Dictionary<string, string> acrMatClass,
                                    List<ProcMesh.Section> sections, List<int> mats, JsonArray sectionNames, Func<string, string, int> matPath)
    {
        foreach (var (key, s) in objSecs.Where(kv => kv.Key.StartsWith(VisualObjects.AcrPrefix) && kv.Value.Idx.Count > 0).OrderBy(kv => kv.Key))
        {
            var mp = key[VisualObjects.AcrPrefix.Length..];
            sections.Add(s); mats.Add(matPath(mp, acrMatClass.GetValueOrDefault(mp, "MaterialInstanceConstant"))); sectionNames.Add($"objects:{key}");
        }
    }

    /// The cell's exports are written into one array (LegacyPackage.Save), so together they stay under 2 GiB: said here
    /// with what takes the room, instead of an out-of-memory error while writing. Measured after the objects, as
    /// components placed by reference are exports of the cell too.
    static void CheckExportRoom(LegacyPackage cell, int e, List<ProcMesh.Section> sections, JsonArray sectionNames)
    {
        long need = sections.Sum(ProcMesh.SectionBytes);
        long room = ExportRoom(cell, e);
        if (need > room)
            throw new InvalidOperationException($"visuals: the mesh would take {need / 1e6:0} MB, over the {room / 1e6:0} MB the gameplay cell has left " +
                $"(its exports together under 2 GiB); largest sections: {string.Join(", ", sections.Select((s, i) => (s, i)).OrderByDescending(x => ProcMesh.SectionBytes(x.s)).Take(4).Select(x => $"{sectionNames[x.i]} {ProcMesh.SectionBytes(x.s) / 1e6:0} MB"))}. " +
                "Fewer objects (an IR stage's trees, houses, decor: [objects] max_decor_bytes), or a shorter stage");
    }

    /// Bytes the visuals component may take: LegacyPackage.Save writes every export of the cell into one array (at most
    /// Array.MaxLength bytes), so the other exports and a margin for the component's own properties come off.
    static long ExportRoom(LegacyPackage cell, int e)
    {
        long others = Enumerable.Range(0, cell.ExportCount).Where(i => i != e).Sum(i => (long)cell.GetExportData(i).Length);
        return Array.MaxLength - others - 4 - (16 << 20);
    }

    /// The decor objects' line and their share of the visuals export (dataLength bytes), if any were reported.
    static void ReportDecor(JsonObject r, int dataLength)
    {
        if (r["objects"] is not JsonObject dor || dor["decor_export_bytes"] is not JsonValue dbv) return;
        long db = dbv.GetValue<long>();
        dor["decor_export_share"] = Math.Round((double)db / dataLength, 3);
        Console.WriteLine($"visuals: decor {dor["decor"]}: {dor["decor_instances"]} instances, {dor["decor_triangles"]} triangles, {db} export bytes " +
                          $"({100.0 * db / dataLength:0.0} % of the visuals export); dropped {dor["decor_dropped_road"]} on the road, " +
                          $"{dor["decor_dropped_budget"]} over the decor budget, {dor["decor_dropped_too_heavy"]} over max_game_mesh_triangles");
    }
}
