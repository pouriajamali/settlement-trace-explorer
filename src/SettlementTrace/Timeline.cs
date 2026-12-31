// Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
using System.Text.Json;

namespace SettlementTrace;

public sealed record TimelineDecision(string Value, string Knowledge, IReadOnlyList<string> EvidenceRefs,
    IReadOnlyList<string> GapRefs, string Reason);
public sealed record TimelineEvidence(string Ref, string EventId, string Kind, string ObservedAt,
    string SourcePointer, IReadOnlyList<int> Occurrences);
public sealed record TimelineGap(string Ref, string Explanation);
public sealed record TimelinePoint(int Index, string ObservedAt, string EventRef, bool Duplicate,
    IReadOnlyDictionary<string, TimelineDecision> Decisions);
public sealed record TimelineResult(string TimelineVersion, string TraceContractVersion, string Profile,
    string IntentDigest, string TraceDigest, IReadOnlyList<TimelinePoint> Points,
    IReadOnlyDictionary<string, TimelineDecision> Final,
    IReadOnlyList<TimelineEvidence> Evidence, IReadOnlyList<TimelineGap> Gaps,
    string Resend, int FinancialEffects, TraceResult LegacyResult, JsonElement OriginalTrace);

/// <summary>Read-only chronological projection over the unchanged trace1.0 authority.</summary>
public static class Timeline
{
    private static readonly string[] Axes = ["route", "delivery", "service", "freshness", "onChainTruth", "resend"];
    private static readonly TimelineGap[] Gaps = [
        new("gap-route", "No provider observation has been recorded."),
        new("gap-delivery", "No usable matching receiving report is available at this point. Absence is not proof of non-receipt."),
        new("gap-service", "No bound supported service outcome is available at this point."),
        new("gap-freshness", "Freshness has not been assessed by a recorded declaration."),
        new("gap-chain", "This profile has no independent chain receipt or finality verifier."),
        new("policy-resend", "Read-only evidence never grants sending, retry or financial authority.")];

    public static TimelineResult Run(byte[] utf8)
    {
        // Validate once before projecting: unchanged limits, identity conflicts and ordering.
        var legacy = Replay.Run(utf8);
        var root = legacy.OriginalTrace;
        var events = root.GetProperty("events").EnumerateArray().ToArray();
        var points = new List<TimelinePoint>();
        var seen = new Dictionary<string, int>(StringComparer.Ordinal);
        var occurrences = new Dictionary<int, List<int>>();
        var evidence = new List<TimelineEvidence>();
        var claims = new Dictionary<string, Dictionary<string, List<string>>>();
        foreach (var axis in new[] { "route", "delivery", "service" }) claims[axis] = [];
        var current = Decisions(Replay.Run(Prefix(root, [])), claims, []);
        for (var i = 0; i < events.Length; i++)
        {
            var e = events[i]; var id = e.GetProperty("id").GetString()!;
            var duplicate = seen.TryGetValue(id, out var first);
            if (!duplicate)
            {
                first = i; seen.Add(id, i); occurrences[i] = [];
                var single = Replay.Run(Prefix(root, [e]));
                AddClaim(claims["route"], single.Route, $"event-{i}", ["completed", "failed", "refunded"]);
                AddClaim(claims["delivery"], single.Delivery, $"event-{i}", ["reportedAtLeastMinimum", "reportedBelowMinimum", "reportedAssetMismatch"]);
                AddClaim(claims["service"], single.Service, $"event-{i}", ["reportedSucceeded", "reportedFailed"]);
            }
            occurrences[first].Add(i);
            var prefix = Replay.Run(Prefix(root, events.Take(i + 1)));
            var refs = seen.Values.Select(n => $"event-{n}").ToArray();
            current = Decisions(prefix, claims, refs);
            points.Add(new(i, e.GetProperty("observedAt").GetString()!, $"event-{first}", duplicate, current));
        }
        foreach (var i in seen.Values)
        {
            var e = events[i];
            evidence.Add(new($"event-{i}", e.GetProperty("id").GetString()!, e.GetProperty("kind").GetString()!,
                e.GetProperty("observedAt").GetString()!, $"/events/{i}", occurrences[i]));
        }
        return new("1.0", "1.0", Replay.Profile, legacy.IntentDigest, Replay.Digest(root), points, current, evidence, Gaps,
            "notAuthorized", 0, legacy, root);
    }

    private static byte[] Prefix(JsonElement root, IEnumerable<JsonElement> events) => JsonSerializer.SerializeToUtf8Bytes(new
    {
        traceVersion = "1.0", profile = Replay.Profile, intent = root.GetProperty("intent"), events = events.ToArray()
    });

    private static void AddClaim(Dictionary<string, List<string>> history, string value, string reference, string[] accepted)
    {
        if (!accepted.Contains(value)) return;
        if (!history.TryGetValue(value, out var refs)) history[value] = refs = [];
        refs.Add(reference);
    }

    private static Dictionary<string, TimelineDecision> Decisions(TraceResult r,
        Dictionary<string, Dictionary<string, List<string>>> claims, string[] allRefs)
    {
        var result = new Dictionary<string, TimelineDecision>();
        var values = new[] { r.Route, r.Delivery, r.Service, r.Freshness, r.OnChainTruth, r.Resend };
        var refs = r.OriginalTrace.GetProperty("events").EnumerateArray().ToArray();
        for (var a = 0; a < Axes.Length; a++)
        {
            var axis = Axes[a]; var value = values[a];
            string[] gap = []; string[] sources = [];
            if (r.Evidence.TryGetValue(axis, out var id) && id is not null)
            {
                var first = Array.FindIndex(refs, e => e.GetProperty("id").GetString() == id);
                sources = [$"event-{first}"];
                // A freshness declaration can suppress an otherwise reported delivery.
                if (axis == "delivery" && r.Freshness is not ("current" or "unassessed"))
                {
                    var fresh = Array.FindIndex(refs, e => e.GetProperty("id").GetString() == r.Evidence["freshness"]);
                    sources = sources.Concat(new[] { $"event-{fresh}" }).ToArray();
                }
            }
            var knowledge = value is "unknown" or "unassessed" or "notVerified" ? "unknown" : "reported";
            var reason = "Recorded profile declaration; no independent chain or execution verification.";
            if (axis == "route" && sources.Length == 0) gap = ["gap-route"];
            if (axis == "delivery" && value == "unknown") gap = ["gap-delivery"];
            if (axis == "service" && value is "unknown" or "bindingMismatch" or "unsupportedClaim") gap = ["gap-service"];
            if (axis == "freshness" && sources.Length == 0) gap = ["gap-freshness"];
            if (axis == "onChainTruth") { gap = ["gap-chain"]; reason = "Independent asset receipt is not verified by this profile."; }
            if (axis == "resend") { gap = ["policy-resend"]; sources = allRefs; knowledge = "policy"; reason = "Incomplete, failed or conflicting evidence cannot authorize resend."; }
            if (claims.TryGetValue(axis, out var history) && history.Count > 1)
            {
                value = "unknown"; knowledge = "conflicting"; gap = [];
                sources = history.Values.SelectMany(v => v).Distinct().ToArray();
                reason = "Contradictory reports retained. This profile has no conflict resolution authority; later reports do not erase them.";
            }
            if (sources.Length == 0 && gap.Length == 0) throw new InvalidOperationException("Unlinked timeline decision");
            result[axis] = new(value, knowledge, sources, gap, reason);
        }
        return result;
    }
}
