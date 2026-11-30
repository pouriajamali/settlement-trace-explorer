using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace SettlementTrace;

public sealed class LabAdapterException(string code, string outcome) : Exception(code)
{
    public string Code { get; } = code;
    public string Outcome { get; } = outcome;
}

public sealed record LabCreditResult(string Profile, string Version, string Outcome, string Disposition,
    string IntentDigest, string NativeReceipt, string NativeReceiptSha256, int Sequence,
    string Reservation = "unsupported", string AggregateBudget = "notEnforced",
    string BalanceEligibility = "notChecked", string RefundEligibility = "notChecked",
    string OnChainTruth = "unchanged", string ServiceDelivery = "unchanged");

/// <summary>Optional wrapper of the unchanged, pinned LAB journal CLI; no storage engine.</summary>
public sealed class LabCreditAdapter
{
    public const string Profile = "lab-service-credit-journal-v1";
    public const long AmountLimit = 1_000_000_000_000;
    private const string ManifestHash = "92cb7b631b0575fb976df57126103a1a46dec51ee57d2d57b2b95a970b134a5e";
    private readonly string executable;

    public LabCreditAdapter(string preparedDirectory)
    {
        if (!OperatingSystem.IsWindows()) throw new LabAdapterException("LAB_HOST_UNSUPPORTED", "unknown");
        var root = Path.GetFullPath(preparedDirectory);
        var manifestPath = Path.Combine(root, "BUILD-MANIFEST.json");
        if (HashFile(manifestPath) != ManifestHash) throw new LabAdapterException("LAB_DEPENDENCY_CHANGED", "unknown");
        using var manifest = JsonDocument.Parse(File.ReadAllBytes(manifestPath));
        foreach (var file in manifest.RootElement.GetProperty("files").EnumerateArray())
        {
            var relative = file.GetProperty("path").GetString()!;
            var path = Path.GetFullPath(Path.Combine(root, relative.Replace('/', Path.DirectorySeparatorChar)));
            if (!path.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) ||
                new FileInfo(path).Length != file.GetProperty("bytes").GetInt64() ||
                HashFile(path) != file.GetProperty("sha256").GetString())
                throw new LabAdapterException("LAB_DEPENDENCY_CHANGED", "unknown");
        }
        executable = Path.Combine(root, "ledger.exe");
    }

    public string CreateBook(string newDirectory)
    {
        using var result = Call("init", Path.GetFullPath(newDirectory));
        var r = result.RootElement;
        if (Text(r,"schema") != "synthetic-ledger-init-v1" || Text(r,"profile") != "synthetic-ledger-v1" ||
            Text(r,"unit") != "LAB" || r.GetProperty("scale").GetInt32() != 2)
            throw new LabAdapterException("LAB_RESPONSE_INVALID", "unknown");
        var id=Text(r,"bookId");
        if (!Regex.IsMatch(id,"\\A[a-f0-9]{32}\\z")) throw new LabAdapterException("LAB_RESPONSE_INVALID", "unknown");
        return id;
    }

    public LabCreditResult Post(string bookDirectory, byte[] intentBytes, string scratchDirectory)
    {
        var submitted=false;
        if (intentBytes.Length > Replay.InputLimit) throw new TraceInputException("INPUT_LIMIT");
        try
        {
            using var doc=JsonDocument.Parse(intentBytes,new JsonDocumentOptions{MaxDepth=8});
            var i=doc.RootElement;
            if (i.ValueKind != JsonValueKind.Object) throw new TraceInputException("LAB_INTENT_SHAPE");
            var names=i.EnumerateObject().Select(p=>p.Name).ToArray();
            var expected=new[]{"profile","version","bookId","effectId","operation","unit","scale","amountMinor"};
            if (names.Length!=expected.Length || !names.ToHashSet(StringComparer.Ordinal).SetEquals(expected))
                throw new TraceInputException("LAB_INTENT_SHAPE");
            if (Text(i,"profile")!=Profile || Text(i,"version")!="1.0" || Text(i,"unit")!="LAB" || i.GetProperty("scale").GetRawText()!="2")
                throw new TraceInputException("LAB_PROFILE_UNIT_INVALID");
            var book=Text(i,"bookId"); var id=Text(i,"effectId"); var operation=Text(i,"operation");
            if (!Regex.IsMatch(book,"\\A[a-f0-9]{32}\\z") || !Regex.IsMatch(id,"\\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\\z"))
                throw new TraceInputException("LAB_ID_INVALID");
            if (operation is not ("charge" or "refund")) throw new TraceInputException("LAB_OPERATION_UNSUPPORTED");
            var raw=i.GetProperty("amountMinor").GetRawText();
            if (!Regex.IsMatch(raw,"\\A[1-9][0-9]{0,12}\\z") || !long.TryParse(raw,out var amount) || amount>AmountLimit)
                throw new TraceInputException("LAB_AMOUNT_INVALID");
            var native=JsonSerializer.Serialize(new {profile="synthetic-ledger-v1",bookId=book,requestId=id,unit="LAB",scale=2,
                splits=new[]{new {account="cash",debit=operation=="charge"?amount:0,credit=operation=="refund"?amount:0},
                new {account="clearing",debit=operation=="refund"?amount:0,credit=operation=="charge"?amount:0}}});
            // All accepted intent fields survive deterministically in the native request.
            var canonicalIntent=new SortedDictionary<string,object>(StringComparer.Ordinal)
            { ["profile"]=Profile,["version"]="1.0",["bookId"]=book,["effectId"]=id,["operation"]=operation,["unit"]="LAB",["scale"]=2,["amountMinor"]=amount };
            var digest=Hash(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(canonicalIntent)));
            Directory.CreateDirectory(scratchDirectory);
            var input=Path.Combine(Path.GetFullPath(scratchDirectory),"g2-lab-"+Guid.NewGuid().ToString("N")+".json");
            using (var stream=new FileStream(input,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                stream.Write(Encoding.UTF8.GetBytes(native));
            submitted=true;
            using var response=Call("post",Path.GetFullPath(bookDirectory),input);
            var r=response.RootElement.GetProperty("result");
            var disposition=Text(r,"disposition");
            if (disposition is not ("posted" or "replayed")) throw new LabAdapterException("LAB_RESPONSE_INVALID","unknown");
            var receipt=Text(r,"receipt"); var receiptHash=Text(r,"receiptSha256");
            if (receiptHash!=Hash(Encoding.UTF8.GetBytes(receipt))) throw new LabAdapterException("LAB_RECEIPT_HASH_INVALID","unknown");
            using var saved=JsonDocument.Parse(receipt);var s=saved.RootElement;
            if (Text(s,"schema")!="synthetic-post-receipt-v1" || Text(s,"profile")!="synthetic-ledger-v1" ||
                Text(s,"bookId")!=book || Text(s,"requestId")!=id || Text(s,"unit")!="LAB" || s.GetProperty("scale").GetInt32()!=2 ||
                s.GetProperty("totalDebitMinor").GetInt64()!=amount || Text(s,"requestSha256")!=Hash(Encoding.UTF8.GetBytes(native)) ||
                s.GetProperty("sequence").GetInt32() is <1 or >1000)
                throw new LabAdapterException("LAB_RECEIPT_BINDING_INVALID","unknown");
            return new(Profile,"1.0","syntheticJournalRecorded",disposition,digest,receipt,receiptHash,s.GetProperty("sequence").GetInt32());
        }
        catch (TraceInputException) {throw;}
        catch (LabAdapterException) {throw;}
        catch(Exception e) when(e is JsonException or InvalidOperationException or KeyNotFoundException or FormatException or OverflowException)
        {
            if(!submitted)throw new TraceInputException("LAB_INTENT_INVALID");
            throw new LabAdapterException("LAB_RESPONSE_INVALID","unknown");
        }
    }

    private JsonDocument Call(params string[] args)
    {
        var start=new ProcessStartInfo(executable){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
        foreach(var arg in args)start.ArgumentList.Add(arg);
        using var process=Process.Start(start)??throw new LabAdapterException("LAB_START_FAILED","unknown");
        var stdout=process.StandardOutput.ReadToEndAsync();var stderr=process.StandardError.ReadToEndAsync();
        if(!process.WaitForExit(15000))
        { process.Kill(entireProcessTree:true);process.WaitForExit();throw new LabAdapterException("LAB_RESPONSE_TIMEOUT","unknown"); }
        var output=stdout.GetAwaiter().GetResult();_ = stderr.GetAwaiter().GetResult();
        if(output.Length>Replay.InputLimit)throw new LabAdapterException("LAB_RESPONSE_LIMIT","unknown");
        JsonDocument document;
        try{document=JsonDocument.Parse(output,new JsonDocumentOptions{MaxDepth=16});}
        catch(JsonException){throw new LabAdapterException("LAB_RESPONSE_MISSING_OR_INVALID","unknown");}
        var r=document.RootElement;
        try
        {
            if(Text(r,"version")!="0.1.0-preview.3") throw new LabAdapterException("LAB_VERSION_MISMATCH","unknown");
            if(process.ExitCode==2 && r.GetProperty("complete").GetBoolean() && Text(r,"outcome")=="rejected")
                throw new LabAdapterException(Text(r,"reason"),"rejected");
            if(process.ExitCode!=0 || !r.GetProperty("complete").GetBoolean() || Text(r,"outcome")!="pass")
                throw new LabAdapterException("LAB_INCOMPLETE","unknown");
            return document;
        }
        catch{document.Dispose();throw;}
    }
    private static string Text(JsonElement e,string property)=>e.GetProperty(property).GetString()??throw new LabAdapterException("LAB_RESPONSE_INVALID","unknown");
    private static string Hash(byte[] bytes)=>Convert.ToHexStringLower(SHA256.HashData(bytes));
    private static string HashFile(string path){using var stream=File.OpenRead(path);return Convert.ToHexStringLower(SHA256.HashData(stream));}
}
