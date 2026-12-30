using System.Text.Json.Nodes;

namespace AcrRef;

/// fork extension: per-instance custom data of the game meshes placed by reference (an instance's `custom_data` in the
/// IR): the values a material reads for each instance, which the game sets while it runs and a built stage has to carry.
///
/// Without them the game's crowd is drawn in black clothes (#353). What each value means is the producer's business
/// (docs/stage-ir.md, custom_data): here they are 32 bits each, as the IR has them. They are never made floats on the
/// way: one could be a NaN, or flushed to 0.
///
/// Instances without any build as before; one without in a component where others have some gets zeros.
internal sealed partial class GameMeshInstances
{
    Dictionary<string, uint[]> _custom = new();

    /// The IR's instances with custom data, by id.
    public void CustomData(JsonNode? objects) =>
        _custom = (objects?["instances"] as JsonArray ?? []).Select(i => (i, v: CustomOf(i)))
            .Where(x => x.v is not null).ToDictionary(x => x.i!["id"]!.GetValue<string>(), x => x.v!);

    /// An IR instance's custom_data, null without any.
    static uint[]? CustomOf(JsonNode? instance)
    {
        if (instance?["custom_data"] is not { } node) return null;
        if (node is not JsonArray a || a.Any(x => x is not JsonValue v || !v.TryGetValue<uint>(out _)))
            throw new InvalidDataException($"instance {instance["id"]}: custom_data is not a list of integers from 0 to {uint.MaxValue}");
        return a.Count == 0 ? null : a.Select(x => x!.GetValue<uint>()).ToArray();
    }

    /// The instances' values one after the other, in their order, each as many as the one with the most has.
    static uint[] CustomRows(IReadOnlyList<uint[]?> instances)
    {
        int floats = instances.Max(r => r?.Length ?? 0);
        var values = new uint[floats * instances.Count];
        for (int k = 0; floats > 0 && k < instances.Count; k++) instances[k]?.CopyTo(values, k * floats);
        return values;
    }

    /// PerInstanceSMCustomData: the size of an element, their number, the elements.
    static void WriteCustom(BinaryWriter w, uint[] values)
    {
        w.Write(4); w.Write(values.Length);
        foreach (var v in values) w.Write(v);
    }

    static uint[] ReadCustom(byte[] d, ref int p)
    {
        if (BitConverter.ToInt32(d, p) != 4) throw new InvalidDataException("custom data element size");
        p += 4;
        return Array.ConvertAll(IntArray(d, ref p), v => unchecked((uint)v));
    }

    /// stage-check: the component read back has the values the IR gives its instances, in their order.
    static string? CustomProblem(Parsed r, IReadOnlyList<uint[]?> instances)
    {
        var values = CustomRows(instances);
        if (r.CustomFloats * instances.Count != values.Length) return $"{r.CustomFloats} custom data values per instance, the IR gives {values.Length / instances.Count}";
        return r.Custom.SequenceEqual(values) ? null : "custom data is not the IR's";
    }

    /// stage-selftest: values written and read back bit by bit (a NaN's, a denormal's and the largest among them), in the
    /// instances' order, zeros where an instance has fewer; and a swapped one is found.
    public static string? SelfTestCustomData()
    {
        static uint[]? Of(string data) => CustomOf(JsonNode.Parse($$"""{ "id": "x", "custom_data": {{data}} }"""));
        uint[]?[] inst = [Of("[0, 1846084866, 253371904]"), Of("null"), Of("[2143289345, 1, 4294967295]")];
        var values = CustomRows(inst);
        if (!values.SequenceEqual(new uint[] { 0, 0x6E090502, 0x0F1A2600, 0, 0, 0, 0x7FC00001, 1, uint.MaxValue })) return string.Join(", ", values);
        using var ms = new MemoryStream();
        using (var w = new BinaryWriter(ms, System.Text.Encoding.UTF8, true)) WriteCustom(w, values);
        int p = 0;
        var read = new Parsed { CustomFloats = 3, Custom = ReadCustom(ms.ToArray(), ref p) };
        if (p != ms.Length) return $"{p} of {ms.Length} bytes read";
        if (CustomProblem(read, inst) is { } problem) return problem;
        if (CustomProblem(read, [.. inst.Reverse()]) is null) return "instances in another order not found";
        if (CustomRows([null, null]).Length > 0) return "values for instances without any";
        foreach (var wrong in new[] { "[-1]", "[0.5]", "[4294967296]", "7" })
            try { Of(wrong); return $"{wrong} accepted"; }
            catch (InvalidDataException) { }
        return null;
    }
}
