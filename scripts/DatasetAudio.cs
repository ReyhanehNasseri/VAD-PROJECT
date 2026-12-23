using System;
using System.IO;
using System.Text;
using System.Security.Cryptography;

public static class DatasetAudio
{
    public const int Rate = 16000;

    public static short[] Read(string path)
    {
        using (var input = new BinaryReader(File.OpenRead(path)))
        {
            if (Tag(input) != "RIFF") throw new InvalidDataException("Expected RIFF WAV: " + path);
            long end = input.ReadUInt32() + 8L;
            if (end > input.BaseStream.Length || Tag(input) != "WAVE")
                throw new InvalidDataException("Invalid WAVE header: " + path);
            bool format = false;
            long offset = -1;
            int size = 0;
            while (input.BaseStream.Position + 8 <= end)
            {
                string kind = Tag(input);
                long n = input.ReadUInt32();
                long next = input.BaseStream.Position + n + (n % 2);
                if (next > end) throw new InvalidDataException("Truncated WAV chunk: " + path);
                if (kind == "fmt ")
                {
                    if (n < 16 || format || input.ReadUInt16() != 1 || input.ReadUInt16() != 1
                        || input.ReadInt32() != Rate || input.ReadInt32() != 2 * Rate
                        || input.ReadUInt16() != 2 || input.ReadUInt16() != 16)
                        throw new InvalidDataException("Expected PCM mono 16-bit 16 kHz: " + path);
                    format = true;
                }
                if (kind == "data")
                {
                    if (offset >= 0 || n == 0 || n % 2 != 0 || n > 20 * 60 * Rate * 2)
                        throw new InvalidDataException("Invalid WAV data size (20 minute limit): " + path);
                    offset = input.BaseStream.Position;
                    size = (int)n;
                }
                input.BaseStream.Position = next;
            }
            if (!format || offset < 0) throw new InvalidDataException("Missing WAV chunks: " + path);
            input.BaseStream.Position = offset;
            var samples = new short[size / 2];
            for (int i = 0; i < samples.Length; ++i) samples[i] = input.ReadInt16();
            return samples;
        }
    }

    public static void Write(string path, short[] x)
    {
        using (var output = new BinaryWriter(File.Open(path, FileMode.CreateNew)))
        {
            output.Write(Encoding.ASCII.GetBytes("RIFF"));
            output.Write(36 + 2 * x.Length);
            output.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
            output.Write(16);
            output.Write((short)1); output.Write((short)1);
            output.Write(Rate); output.Write(2 * Rate);
            output.Write((short)2); output.Write((short)16);
            output.Write(Encoding.ASCII.GetBytes("data"));
            output.Write(2 * x.Length);
            foreach (short sample in x) output.Write(sample);
        }
    }

    public static short[] Slice(short[] x, int start, int length)
    {
        var slice = new short[length];
        Array.Copy(x, start, slice, 0, length);
        return slice;
    }

    // A visual envelope only: 10 ms min/max bins, in signed 8-bit units.
    public static int[] Waveform(short[] samples)
    {
        const int bin = Rate / 100;
        var peaks = new int[2 * ((samples.Length + bin - 1) / bin)];
        for (int i = 0, j = 0; i < samples.Length; i += bin, j += 2)
        {
            short min = short.MaxValue, max = short.MinValue;
            for (int k = i; k < Math.Min(i + bin, samples.Length); ++k)
            {
                min = Math.Min(min, samples[k]);
                max = Math.Max(max, samples[k]);
            }
            peaks[j] = (int)Math.Floor(min / 256.0);
            peaks[j + 1] = (int)Math.Ceiling(max / 256.0);
        }
        return peaks;
    }

    public static int Pick(string key, int count)
    {
        if (count <= 0) throw new ArgumentOutOfRangeException("count");
        using (var hash = SHA256.Create())
        {
            byte[] bytes = hash.ComputeHash(Encoding.UTF8.GetBytes(key));
            ulong value = ((ulong)bytes[0] << 24) | ((ulong)bytes[1] << 16)
                        | ((ulong)bytes[2] << 8) | bytes[3];
            return (int)(value % (ulong)count);
        }
    }

    public sealed class MixResult
    {
        public short[] Samples;
        public double ActualSnrDb;
        public double CommonScale;
    }

    public static MixResult Mix(short[] speech, short[] noise, int[] ranges, int snrDb)
    {
        if (noise.Length != speech.Length || ranges.Length == 0 || ranges.Length % 2 != 0)
            throw new ArgumentException("Invalid mix input");
        double s = 0, n = 0;
        for (int r = 0; r < ranges.Length; r += 2)
            for (int i = ranges[r]; i < ranges[r + 1]; ++i)
            {
                s += (double)speech[i] * speech[i];
                n += (double)noise[i] * noise[i];
            }
        if (s == 0 || n == 0) throw new InvalidDataException("Zero energy on labeled speech");
        double gain = Math.Sqrt(s / (n * Math.Pow(10, snrDb / 10.0)));
        double peak = 0;
        for (int i = 0; i < speech.Length; ++i)
            peak = Math.Max(peak, Math.Abs(speech[i] + gain * noise[i]));
        double scale = peak > 32767 ? 32767 / peak : 1;
        var result = new short[speech.Length];
        for (int i = 0; i < result.Length; ++i)
            result[i] = (short)Math.Round(scale * (speech[i] + gain * noise[i]));
        // Measured on the scaled speech/noise components before PCM quantization.
        return new MixResult {
            Samples = result, CommonScale = scale,
            ActualSnrDb = 10 * Math.Log10(s / (n * gain * gain))
        };
    }

    private static string Tag(BinaryReader reader)
    {
        return Encoding.ASCII.GetString(reader.ReadBytes(4));
    }
}
