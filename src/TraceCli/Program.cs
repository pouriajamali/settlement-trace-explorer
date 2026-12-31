using System.Text.Json;
using SettlementTrace;

try
{
    if (args.Length==1 && args[0] is "replay-stdin" or "timeline-stdin")
    {
        using var input=Console.OpenStandardInput();
        using var bounded=new MemoryStream();
        var block=new byte[8192];
        int count;
        while((count=input.Read(block))>0)
        {
            if(bounded.Length+count>Replay.InputLimit)throw new TraceInputException("INPUT_LIMIT");
            bounded.Write(block,0,count);
        }
        Console.WriteLine(args[0]=="timeline-stdin" ? JsonSerializer.Serialize(Timeline.Run(bounded.ToArray()),Replay.Json) : Replay.ToJson(Replay.Run(bounded.ToArray())));
        return 0;
    }
    if (args.Length==2 && args[0]=="timeline")
    {
        if(new FileInfo(args[1]).Length>Replay.InputLimit)throw new TraceInputException("INPUT_LIMIT");
        Console.WriteLine(JsonSerializer.Serialize(Timeline.Run(File.ReadAllBytes(args[1])),Replay.Json));
        return 0;
    }
    if (args.Length==3 && args[0]=="lab-init")
    {
        var adapter=new LabCreditAdapter(args[1]);
        Console.WriteLine(JsonSerializer.Serialize(new {profile=LabCreditAdapter.Profile,version="1.0",bookId=adapter.CreateBook(args[2]),unit="LAB",scale=2}));
        return 0;
    }
    if (args.Length==5 && args[0]=="lab-post")
    {
        if(new FileInfo(args[3]).Length>Replay.InputLimit)throw new TraceInputException("INPUT_LIMIT");
        var adapter=new LabCreditAdapter(args[1]);
        Console.WriteLine(JsonSerializer.Serialize(adapter.Post(args[2],File.ReadAllBytes(args[3]),args[4]),Replay.Json));
        return 0;
    }
    if (args.Length is not (2 or 4) || args[0] != "replay" || (args.Length == 4 && args[2] != "--html"))
    { Console.Error.WriteLine("Usage: TraceCli replay trace.json [--html new-output.html]"); return 2; }
    var info = new FileInfo(args[1]);
    if (info.Length > Replay.InputLimit) throw new TraceInputException("INPUT_LIMIT");
    var result = Replay.Run(File.ReadAllBytes(args[1]));
    if (args.Length == 4)
    {
        using var stream = new FileStream(args[3], FileMode.CreateNew, FileAccess.Write, FileShare.None);
        using var writer = new StreamWriter(stream);
        writer.Write(Replay.ToHtml(result));
    }
    Console.WriteLine(Replay.ToJson(result));
    return 0;
}
catch (TraceInputException e) { Console.Error.WriteLine(JsonSerializer.Serialize(new { error = e.Code })); return 2; }
catch (LabAdapterException e) { Console.Error.WriteLine(JsonSerializer.Serialize(new {error=e.Code,outcome=e.Outcome}));return e.Outcome=="rejected"?4:5; }
catch (Exception e) when (e is IOException or UnauthorizedAccessException)
{
    if(args.Length>0 && args[0].StartsWith("lab-",StringComparison.Ordinal))
    {Console.Error.WriteLine("{\"error\":\"LAB_IO_UNKNOWN\",\"outcome\":\"unknown\"}");return 5;}
    Console.Error.WriteLine("{\"error\":\"FILE_IO\"}"); return 3;
}
