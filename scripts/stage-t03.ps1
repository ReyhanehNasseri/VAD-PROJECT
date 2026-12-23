#requires -Version 5.1
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$Ffmpeg)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$project = Split-Path -Parent $PSScriptRoot
$data = Join-Path $project 'data'
$candidates = Join-Path $data 'candidates-local'
$sounds = Join-Path $project 'sounds'
$raw = Join-Path $data 'raw'
$inventory = Join-Path $data 'inventory.local.json'
if (Test-Path -LiteralPath $inventory) { throw 'Inventory already exists; no review was overwritten.' }
$ff = (Get-Item -LiteralPath $Ffmpeg).FullName
if (-not ('DatasetAudio' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'DatasetAudio.cs') }
$null = New-Item -ItemType Directory -Path $raw -Force
$cache = Join-Path $candidates 'alignments'
$null = New-Item -ItemType Directory -Path $cache -Force
$align = 'https://huggingface.co/datasets/Holger1997/LibriSpeech-Alignments/resolve/89e76f7abc5f43123505452b253a995713377be0/LibriSpeech'
$culture = [Globalization.CultureInfo]::InvariantCulture

function ConvertAudio($source, $target, $start, $seconds) {
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Missing input: $source" }
    if (-not (Test-Path -LiteralPath $target)) {
        $temp = "$target.partial.wav"
        try {
            & $ff -nostdin -hide_banner -loglevel error -y -ss $start -i $source -map 0:a:0 -t $seconds -ac 1 -ar 16000 -c:a pcm_s16le $temp
            if ($LASTEXITCODE -ne 0) { throw "Conversion failed: $source" }
            $null = [DatasetAudio]::Read($temp)
            Move-Item -LiteralPath $temp -Destination $target
        } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
    }
    return ([DatasetAudio]::Read($target)).Length
}

$rows = @(
    foreach ($entry in Import-Csv -LiteralPath (Join-Path $data 'speech-selection.csv')) {
        $id = $entry.utterance_id
        $speaker, $chapter, $utterance = $id -split '-'
        if ($entry.split -eq 'dev') {
            $bucket = 'dev-clean'
            $source = Join-Path $candidates "dev-flac/$id.flac"
            if (-not (Test-Path -LiteralPath $source)) { $source = Join-Path $sounds "LibriSpeech/$bucket/$speaker/$chapter/$id.flac" }
        } else {
            $bucket = 'test-clean'
            $source = Join-Path $sounds "LibriSpeech/$bucket/$speaker/$chapter/$id.flac"
        }
        $name = "libri-$id.wav"
        $length = ConvertAudio $source (Join-Path $raw $name) 0 20
        if ([Math]::Abs($length / 16000.0 - [double]::Parse($entry.duration_s, $culture)) -gt 0.001) { throw "Wrong duration: $id" }
        $alignment = Join-Path $cache "$speaker-$chapter.alignment.txt"
        if (-not (Test-Path -LiteralPath $alignment)) {
            $tmp = "$alignment.partial"
            try {
                curl.exe --fail --silent --show-error --location --max-time 12 -o $tmp "$align/$bucket/$speaker/$chapter/$speaker-$chapter.alignment.txt"
                if ($LASTEXITCODE -ne 0) { throw "Alignment download failed: $id" }
                Move-Item -LiteralPath $tmp -Destination $alignment
            } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force } }
        }
        $pat = '^' + [regex]::Escape($id) + ' "([^"]*)" "([^"]*)"\s*$'
        $match = [regex]::Match((Get-Content -LiteralPath $alignment | Where-Object { $_.StartsWith("$id ") } | Select-Object -First 1), $pat)
        if (-not $match.Success) { throw "Alignment entry not found: $id" }
        $words = $match.Groups[1].Value.Split(',')
        $times = $match.Groups[2].Value.Split(',')
        if ($words.Count -ne $times.Count) { throw "Malformed alignment: $id" }
        $ranges = [Collections.Generic.List[object]]::new()
        $start = 0
        for ($i = 0; $i -lt $times.Count; $i++) {
            $end = [int][Math]::Round(16000 * [double]::Parse($times[$i], $culture))
            if ($end -lt $start -or $end -gt $length + 16) { throw "Invalid alignment time: $id" }
            if ($words[$i] -and $end -gt $start) {
                if ($ranges.Count -gt 0 -and ($start - $ranges[$ranges.Count - 1].end_sample) -le 4000) {
                    $ranges[$ranges.Count - 1].end_sample = $end
                } else {
                    $ranges.Add([pscustomobject]@{ start_sample = $start; end_sample = $end })
                }
            }
            $start = $end
        }
        if ($ranges.Count -lt 2) { throw "Insufficient provisional speech regions: $id" }
        [ordered]@{ id = "libri-$id"; kind = 'speech'; recording_id = "libri-chapter-$speaker-$chapter";
            speaker_id = "libri-speaker-$speaker"; split = $entry.split; path = "raw/$name";
            provenance = "OpenSLR LibriSpeech $bucket/$speaker/$chapter/$id; chapter is the source group, recording session unknown.";
            rights = 'CC BY 4.0: OpenSLR LibriSpeech SLR12 (https://www.openslr.org/12/)';
            redistributable = $true; reviewed = $false; reviewed_twice = $false; speech_ranges = $ranges.ToArray() }
    }
    $noise = @(
        @('dev','fan','fan-table','Sounds_made_by_a_fan.wav',20,20,'CC BY-SA 3.0; Doggo19292','https://commons.wikimedia.org/wiki/File:Sounds_made_by_a_fan.wav'),
        @('test','fan','fan-ac','Resident_air-conditioned_out_door_unit.ogg',2,20,'CC0; Ranch9613','https://commons.wikimedia.org/wiki/File:Resident_air-conditioned_out_door_unit.ogg'),
        @('dev','rain','rain-interior','musan-rain-0061.wav',0,20,'CC BY 3.0; Mark DiAngelo; MUSAN 0061','https://soundbible.com/2065-Rain-Inside-House.html'),
        @('test','rain','rain-night','noise-sound-bible-0048.wav',2,20,'CC BY 3.0; Alexander Tram; MUSAN 0048','https://soundbible.com/2059-Night-Rain-In-Russian-City.html'),
        @('dev','traffic','traffic-road','Autoroute_traffic1.wav',10,20,'CC BY-SA 3.0; Hicham-chahidi','https://commons.wikimedia.org/wiki/File:Autoroute_traffic1.wav'),
        @('test','traffic','traffic-bridge','Motorway_A40_-_on_bridge_above_the_traffic.webm',2,20,'CC BY 3.0; Kathinka Engels','https://commons.wikimedia.org/wiki/File:Motorway_A40_-_on_bridge_above_the_traffic.webm')
    )
    foreach ($n in $noise) {
        $split,$type,$id,$file,$start,$duration,$rights,$url = $n
        $source = Join-Path $sounds $file
        if (-not (Test-Path -LiteralPath $source)) { $source = Join-Path $candidates $file }
        $name = "$id.wav"
        $length = ConvertAudio $source (Join-Path $raw $name) $start $duration
        [ordered]@{ id = $id; kind = 'noise'; recording_id = $id; split = $split; path = "raw/$name";
            provenance = "$url ; source window offset ${start}s; normalized sample count $length";
            rights = $rights; redistributable = $false; noise_type = $type; no_speech_reviewed = $false }
    }
)
$doc = [ordered]@{ schema = 1; sources = $rows }
[IO.File]::WriteAllText($inventory, (ConvertTo-Json -Depth 8 -InputObject $doc), [Text.UTF8Encoding]::new($false))
"Staged $($rows.Count) real source WAVs and preliminary labels at $inventory"
