using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using SettlementTrace;

if(args.Length!=1){Console.Error.WriteLine("Usage: BudgetConsumerChecks positive-negative-transcript.json");return 2;}
using var doc=JsonDocument.Parse(File.ReadAllBytes(args[0]));var root=doc.RootElement;
int checks=0;
void Check(bool ok,string name){if(!ok)throw new Exception(name);checks++;}
string Sha(string s)=>Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(s)));
var states=new Dictionary<string,string>{{"reserve","RESERVED"},{"commit","COMMITTED"},{"rejectedRefund","REJECTED"},{"refund","REFUNDED"}};
foreach(var (name,status) in states)
{
    var response=root.GetProperty(name);var text=response.GetProperty("receipt").GetString()!;
    Check(Sha(text)==response.GetProperty("receiptSha256").GetString(),name+" exact receipt bytes");
    using var saved=JsonDocument.Parse(text);var r=saved.RootElement;
    Check(Replay.Digest(r)==Sha(text),name+" C#/Python canonical agreement");
    Check(r.GetProperty("profile").GetString()=="lab-budget-recovery-v1" && r.GetProperty("version").GetString()=="1.0",name+" version");
    Check(r.GetProperty("unit").GetString()=="LAB" && r.GetProperty("scale").GetInt32()==2,name+" units");
    Check(r.GetProperty("status").GetString()==status,name+" status");
    Check(r.GetProperty("bindingDigest").GetString()==new string('a',64),name+" supplied request binding");
    var quota=r.GetProperty("quotaAtDecision");
    Check(quota.GetProperty("usedMinor").GetInt64()<=quota.GetProperty("capMinor").GetInt64(),name+" quota");
    if(name is "commit" or "refund")
    {
        var nativeText=r.GetProperty("nativeReceipt").GetString()!;
        Check(Sha(nativeText)==r.GetProperty("nativeReceiptSha256").GetString(),name+" native bytes");
        using var nativeDoc=JsonDocument.Parse(nativeText);var n=nativeDoc.RootElement;
        Check(n.GetProperty("requestId").GetString()==r.GetProperty("nativeRequestId").GetString(),name+" native identity");
        Check(n.GetProperty("totalDebitMinor").GetInt64()==r.GetProperty("effectAmountMinor").GetInt64(),name+" effect amount");
        Check(r.GetProperty("chargeRequestId").GetString()=="commit",name+" eligible charge link");
    }
    else Check(r.GetProperty("nativeReceipt").ValueKind==JsonValueKind.Null,name+" no invented journal receipt");
    if(name is "reserve" or "commit")
    {
        var i=root.GetProperty(name=="reserve"?"reserveIntent":"commitIntent");
        Check(Replay.Digest(i)==r.GetProperty("requestDigest").GetString(),name+" independently consumed canonical digest");
    }
}
Check(root.GetProperty("finalQuota").GetProperty("usedMinor").GetInt64()==0,"final used0");
Check(root.GetProperty("compatibility").GetProperty("G3").GetString()=="not-adopted-or-tested","G3 adoption not fabricated");
Check(root.GetProperty("compatibility").GetProperty("G6").GetString()=="not-adopted-or-tested","G6 adoption not fabricated");
Console.WriteLine(JsonSerializer.Serialize(new{schema="cmp02-csharp-consumer-checks-v1",checks,failed=0,scope="G2-local C# consumer of Python contract; no G3/G6 repository integration"}));
return 0;
