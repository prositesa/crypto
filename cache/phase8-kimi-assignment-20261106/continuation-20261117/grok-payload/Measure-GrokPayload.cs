using System;
using System.Buffers;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

public static class GrokPayloadMeasurement
{
    private const int Chunk = 1024 * 1024;
    private const long ArchiveSize = 48810712;
    private const long TarSize = 48850944;
    private const int PayloadSize = 48838260;
    private const long OutputCap = 512L * 1024 * 1024;
    private const string ArchiveHash = "8b8c85cf7439c35e3271ce927e2b92a8d19ca8a24eedde1b834636aefd630a06";
    private const string PayloadHash = "727735de8615b3f96b0499c37d2b4ad9f0b803ff1bc8da71e856955570ec4f1c";
    private const long DecodedSize = 160670952;
    private const string DecodedHash = "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d";
    private const string DecodedHeader = "7f454c460201010000000000000000000200b70001000000006b3a02000000004000000000000000a89f93090000000000000000400038000a00400015001400";
    private const string Root = "C:/Users/NSDAA/CRYPTO";
    private const string Archive = Root + "/.cache/p8-cli-artifacts/grok-1.0.52/grok-linux-arm64-1.0.52.tgz";
    private const string Output = Root + "/.cache/p8-cli-artifacts/grok-1.0.52/grok-linux-arm64.decoded.data";

    private static FileStream CreateData()
    {
        // The fixed DATA destination is exclusively created and never overwritten.
        // Any failure leaves INVALID_PARTIAL evidence; no path deletion is performed.
        return new FileStream(Output, FileMode.CreateNew, FileAccess.Write, FileShare.None, Chunk, FileOptions.SequentialScan);
    }

    private static readonly string[] Names = {"package/bin/grok.br", "package/package.json", "package/README.md", "package/THIRD_PARTY_NOTICES.md"};
    private static readonly int[] Sizes = {PayloadSize, 383, 377, 7995};

    private static string Hex(byte[] bytes) => Convert.ToHexString(bytes).ToLowerInvariant();
    private static void Require(bool condition, string code)
    {
        if (!condition) throw new InvalidDataException(code);
    }
    private static void Deadline(Stopwatch watch)
    {
        Require(watch.Elapsed.TotalSeconds <= 180, "DEADLINE");
    }
    private static string HashStream(Stream stream, long expected, Stopwatch watch)
    {
        using (IncrementalHash hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256))
        {
            byte[] chunk = new byte[Chunk];
            long count = 0;
            int read;
            while ((read = stream.Read(chunk, 0, chunk.Length)) > 0)
            {
                Deadline(watch);
                count += read;
                Require(count <= expected, "ARCHIVE_SIZE");
                hash.AppendData(chunk, 0, read);
            }
            Require(count == expected, "ARCHIVE_SIZE");
            return Hex(hash.GetHashAndReset());
        }
    }
    private static byte[] Exact(Stream stream, int length, ref long tarCount, Stopwatch watch)
    {
        byte[] data = new byte[length];
        int pos = 0;
        while (pos < length)
        {
            Deadline(watch);
            int n = stream.Read(data, pos, Math.Min(Chunk, length - pos));
            Require(n > 0, "TAR_TRUNCATED");
            pos += n;
            tarCount += n;
            Require(tarCount <= TarSize, "TAR_SIZE");
        }
        return data;
    }
    private static long Octal(byte[] data, int start, int count)
    {
        long value = 0;
        bool ended = false;
        bool any = false;
        for (int i = start; i < start + count; i++)
        {
            byte c = data[i];
            if (c == 0 || c == 32) { ended = true; continue; }
            Require(!ended && c >= 48 && c <= 55, "TAR_OCTAL");
            any = true;
            value = checked(value * 8 + c - 48);
        }
        Require(any, "TAR_OCTAL");
        return value;
    }
    private static string Text(byte[] data, int start, int count)
    {
        int end = start;
        while (end < start + count && data[end] != 0) end++;
        for (int i = start; i < end; i++) Require(data[i] < 128, "TAR_TEXT");
        for (int i = end; i < start + count; i++) Require(data[i] == 0, "TAR_TEXT");
        return Encoding.ASCII.GetString(data, start, end - start);
    }
    private static void Zeros(byte[] data, string code)
    {
        foreach (byte b in data) Require(b == 0, code);
    }
    private static byte[] ReadPayload(FileStream stream, Stopwatch watch)
    {
        long tarCount = 0;
        byte[] payload = null;
        using (GZipStream gzip = new GZipStream(stream, CompressionMode.Decompress, true))
        {
            for (int row = 0; row < Names.Length; row++)
            {
                byte[] header = Exact(gzip, 512, ref tarCount, watch);
                long checksum = 0;
                for (int i = 0; i < 512; i++) checksum += (i >= 148 && i < 156) ? 32 : header[i];
                Require(Octal(header, 148, 8) == checksum, "TAR_CHECKSUM");
                Require(Text(header, 0, 100) == Names[row], "TAR_MEMBER_NAME");
                Require(header[156] == (byte)'0', "TAR_MEMBER_TYPE");
                Require(Encoding.ASCII.GetString(header, 257, 8) == "ustar\0" + "00", "TAR_MAGIC");
                Require(Octal(header, 100, 8) == 420, "TAR_MODE");
                Require(Octal(header, 108, 8) == 0 && Octal(header, 116, 8) == 0, "TAR_OWNER");
                Require(Octal(header, 136, 12) == 499162500, "TAR_MTIME");
                Require(Octal(header, 124, 12) == Sizes[row], "TAR_MEMBER_SIZE");
                Require(Text(header, 157, 100) == "" && Text(header, 265, 64) == "", "TAR_LINK_OWNER");
                Require(Text(header, 345, 155) == "", "TAR_PREFIX");
                byte[] content = Exact(gzip, Sizes[row], ref tarCount, watch);
                if (row == 0) payload = content;
                Zeros(Exact(gzip, (-Sizes[row] % 512 + 512) % 512, ref tarCount, watch), "TAR_PADDING");
            }
            Zeros(Exact(gzip, 1024, ref tarCount, watch), "TAR_TRAILER");
            Require(gzip.ReadByte() == -1 && tarCount == TarSize, "TAR_END");
        }
        Require(payload != null && payload.Length == PayloadSize, "PAYLOAD_SIZE");
        Require(Hex(SHA256.HashData(payload)) == PayloadHash, "PAYLOAD_SHA256");
        return payload;
    }

    private sealed class Decoded
    {
        public long Bytes { get; set; }
        public string Sha256 { get; set; }
        public string Header64Hex { get; set; }
        public int InputConsumed { get; set; }
        public int Calls { get; set; }
    }
    private static Decoded Decode(byte[] input, long cap, Stopwatch watch, Stream destination = null)
    {
        BrotliDecoder decoder = new BrotliDecoder();
        try
        {
            using (IncrementalHash hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256))
            {
                int consumed = 0, calls = 0, headerLength = 0;
                long written = 0;
                byte[] output = new byte[Chunk];
                byte[] header = new byte[64];
                while (true)
                {
                    Deadline(watch);
                    Require(written <= cap, "DECODED_CAP");
                    int room = (int)Math.Min(output.Length, cap - written + 1);
                    OperationStatus status = decoder.Decompress(input.AsSpan(consumed), output.AsSpan(0, room), out int used, out int got);
                    calls++;
                    Require(used >= 0 && used <= input.Length - consumed && got >= 0 && got <= room, "DECODER_COUNTS");
                    consumed += used;
                    written += got;
                    Require(written <= cap, "DECODED_CAP");
                    hash.AppendData(output, 0, got);
                    if (destination != null && got != 0) destination.Write(output, 0, got);
                    int save = Math.Min(64 - headerLength, got);
                    if (save > 0) Array.Copy(output, 0, header, headerLength, save);
                    headerLength += save;
                    if (status == OperationStatus.Done)
                    {
                        Require(consumed == input.Length, "TRAILING_PAYLOAD");
                        return new Decoded {Bytes=written, Sha256=Hex(hash.GetHashAndReset()), Header64Hex=Hex(header.AsSpan(0, headerLength).ToArray()), InputConsumed=consumed, Calls=calls};
                    }
                    Require(status != OperationStatus.InvalidData, "BROTLI_INVALID");
                    Require(used != 0 || got != 0, "BROTLI_NO_PROGRESS");
                    Require(status == OperationStatus.DestinationTooSmall || status == OperationStatus.NeedMoreData, "BROTLI_STATUS");
                    Require(status != OperationStatus.NeedMoreData || consumed < input.Length, "BROTLI_TRUNCATED");
                }
            }
        }
        finally { decoder.Dispose(); }
    }
    private static byte[] Encode(byte[] source)
    {
        byte[] output = new byte[source.Length + 1024];
        Require(BrotliEncoder.TryCompress(source, output, out int written, 5, 22), "SELFCHECK_ENCODE");
        return output.AsSpan(0, written).ToArray();
    }
    public static string Selfcheck()
    {
        byte[] text = Encoding.ASCII.GetBytes("independent data-only brotli API check");
        byte[] encoded = Encode(text);
        Decoded decoded = Decode(encoded, 512, Stopwatch.StartNew());
        Require(decoded.Bytes == text.Length && decoded.Sha256 == Hex(SHA256.HashData(text)), "SELFCHECK_HEALTHY");
        using (MemoryStream sink = new MemoryStream())
        {
            Decoded streamed = Decode(encoded, 512, Stopwatch.StartNew(), sink);
            Require(Hex(sink.ToArray()) == Hex(text) && streamed.Sha256 == decoded.Sha256, "SELFCHECK_STREAMED_DATA");
        }

        Dictionary<string,string> outcomes = new Dictionary<string,string>();
        outcomes.Add("healthy", "Done_all_input_exact_digest");
        outcomes.Add("streamed_data", "MemorySinkExact_no_file");
        byte[][] inputs = {encoded, encoded.AsSpan(0, encoded.Length-1).ToArray(), Concat(encoded, new byte[]{1}), Concat(encoded, encoded)};
        long[] caps = {text.Length-1, 512, 512, 512};
        string[] names = {"cap", "truncated", "trailing", "second_stream"};
        string[] expected = {"DECODED_CAP", "BROTLI_TRUNCATED", "TRAILING_PAYLOAD", "TRAILING_PAYLOAD"};
        for (int i=0;i<inputs.Length;i++)
        {
            string actual="ACCEPTED";
            try { Decode(inputs[i], caps[i], Stopwatch.StartNew()); }
            catch (InvalidDataException e) { actual=e.Message; }
            Require(actual==expected[i], "SELFCHECK_"+names[i]);
            outcomes.Add(names[i],actual);
        }
        byte[] invalid = new byte[]{255,255,255,255};
        string bad="ACCEPTED";
        try { Decode(invalid, 512, Stopwatch.StartNew()); }
        catch (InvalidDataException e) { bad=e.Message; }
        Require(bad=="BROTLI_INVALID", "SELFCHECK_INVALID");
        outcomes.Add("invalid",bad);
        return JsonSerializer.Serialize(new {status="HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX", mode="SELF_CHECK", checks=outcomes, product_executed=false});
    }
    private static byte[] Concat(byte[] a, byte[] b)
    {
        byte[] data=new byte[a.Length+b.Length];Array.Copy(a, data,a.Length);Array.Copy(b,0,data,a.Length,b.Length);return data;
    }
    public static string Measure() => Process(false);

    public static string Materialize() => Process(true);

    private static string Process(bool materialize)
    {
        Stopwatch watch=Stopwatch.StartNew();
        Require((File.GetAttributes(Archive) & FileAttributes.ReparsePoint)==0,"ARCHIVE_REPARSE");
        using (FileStream stream=new FileStream(Archive,FileMode.Open,FileAccess.Read,FileShare.Read,Chunk,FileOptions.SequentialScan))
        {
            Require(stream.Length==ArchiveSize,"ARCHIVE_SIZE");
            Require(HashStream(stream,ArchiveSize,watch)==ArchiveHash,"ARCHIVE_SHA256");
            stream.Position=0;
            byte[] payload=ReadPayload(stream,watch);
            FileStream destination = materialize ? CreateData() : null;
            try
            {
            Decoded result=Decode(payload,OutputCap,watch,destination);
            byte[] header=Convert.FromHexString(result.Header64Hex);
            Require(header.Length==64 && header[0]==127 && header[1]==69 && header[2]==76 && header[3]==70 && header[4]==2 && header[5]==1 && header[6]==1,"ELF_HEADER");
            int kind=header[16]|header[17]<<8, machine=header[18]|header[19]<<8;
            int elfVersion=header[20]|header[21]<<8|header[22]<<16|header[23]<<24;
            Require((kind==2||kind==3)&&machine==183&&elfVersion==1,"ELF_ARCH");
            stream.Position=0;
            Require(HashStream(stream,ArchiveSize,watch)==ArchiveHash && stream.Length==ArchiveSize,"ARCHIVE_CHANGED");
            Require((File.GetAttributes(Archive)&FileAttributes.ReparsePoint)==0,"ARCHIVE_REPARSE");
            if (materialize)
            {
                Require(result.Bytes == DecodedSize && result.Sha256 == DecodedHash && result.Header64Hex == DecodedHeader, "DECODED_PIN");
                Require(destination.Length == DecodedSize, "OUTPUT_LENGTH");
                destination.Flush(true);
            }

            string report = JsonSerializer.Serialize(new {
                status="HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX", mode=materialize ? "MATERIALIZE" : "MEASURE", archive_sha256=ArchiveHash, archive_bytes=ArchiveSize,
                payload_member=Names[0],payload_sha256=PayloadHash,payload_bytes=PayloadSize,output_cap_bytes=OutputCap,
                decoded_bytes=result.Bytes,decoded_sha256=result.Sha256,first64_elf_hex=result.Header64Hex,
                decoder_done=true,input_consumed=result.InputConsumed,decoder_calls=result.Calls,
                elf_class="ELF64",elf_byte_order="little",elf_machine=machine,elf_type=kind,
                runtime=System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription,
                decoder_assembly=typeof(BrotliDecoder).Assembly.GetName().Version.ToString(),
                executable_saved=false,data_file_saved=materialize,data_path=materialize ? Output : null,product_executed=false,installed=false,installed_tree_measured=false,
                elapsed_seconds=watch.Elapsed.TotalSeconds
            });
            return report;
            }
            finally
            {
                if (destination != null)
                {
                    destination.Dispose();
                }
            }
        }
    }
}
