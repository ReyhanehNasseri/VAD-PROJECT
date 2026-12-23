#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Inventory,
    [Parameter(Mandatory = $true)][string]$Output,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not ('DatasetAudio' -as [type])) {
    Add-Type -Path (Join-Path $PSScriptRoot 'DatasetAudio.cs')
}

function Require($condition, [string]$message) {
    if (-not $condition) { throw $message }
}
function ValidId($value) { $value -is [string] -and $value -cmatch '^[a-z0-9][a-z0-9_-]*$' }
function IsInteger($value) { $value -is [int] -or $value -is [long] }
function IntegerIn($value, $min, $max) { (IsInteger $value) -and ($value -ge $min) -and ($value -le $max) }
function Sha([string]$path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() }

$infile = (Get-Item -LiteralPath $Inventory).FullName
$base = [IO.Path]::GetDirectoryName($infile)
$config = Get-Content -LiteralPath $infile -Raw -Encoding UTF8 | ConvertFrom-Json
$types = @('fan', 'rain', 'traffic')
$splits = @('dev', 'test')
$levels = @(0, 5, 10)
$seed = 2026
Require ($config.schema -eq 1) 'Expected inventory schema 1'
$ids = @{}
$speakerSplit = @{}
$recordingUse = @{}
$hashSplit = @{}
$speech = @()
$noise = @()

foreach ($row in @($config.sources)) {
    Require ((ValidId $row.id) -and (ValidId $row.recording_id)) 'Invalid source ID or recording ID'
    Require (-not $ids.ContainsKey($row.id)) "Duplicate source ID: $($row.id)"
    $ids[$row.id] = $true
    Require ($row.split -cin $splits) "Unknown split: $($row.split)"
    Require (($row.provenance -is [string]) -and ($row.provenance.Trim()) -and
        ($row.rights -is [string]) -and ($row.rights.Trim()) -and
        ($row.redistributable -is [bool])) "Missing provenance or permission metadata: $($row.id)"
    Require (($row.path -is [string]) -and ($row.path -cmatch '^raw/([a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.-]+\.wav$')) "Expected a WAV under raw/: $($row.id)"
    $path = Join-Path $base $row.path
    Require (Test-Path -LiteralPath $path -PathType Leaf) "Missing WAV: $($row.path)"
    $hash = Sha $path
    Require (-not $recordingUse.ContainsKey($row.recording_id)) "Original recording reused: $($row.recording_id)"
    Require (-not $hashSplit.ContainsKey($hash)) "Identical WAV used more than once: $($row.id)"
    $recordingUse[$row.recording_id] = $row.split
    $hashSplit[$hash] = $row.split
    $audio = [DatasetAudio]::Read($path)
    $item = [pscustomobject]@{ Row = $row; Audio = $audio; Hash = $hash }

    if ($row.kind -ceq 'speech') {
        Require ((ValidId $row.speaker_id) -and ($Preview -or $row.reviewed) -and
            ($row.reviewed -is [bool]) -and ($row.reviewed_twice -is [bool]) -and
            (-not $row.reviewed_twice -or $row.reviewed)) "Speaker/label review missing: $($row.id)"
        Require ((-not $speakerSplit.ContainsKey($row.speaker_id)) -or
            ($speakerSplit[$row.speaker_id] -eq $row.split)) "Speaker crosses split: $($row.speaker_id)"
        $speakerSplit[$row.speaker_id] = $row.split
        Require ($audio.Length -ge 160000 -and $audio.Length -le 320000) "Speech must last 10-20 s: $($row.id)"
        Require (@($row.speech_ranges).Count -ge 2) "Need at least two speech intervals: $($row.id)"
        $last = 0
        foreach ($range in $row.speech_ranges) {
            Require ((IntegerIn $range.start_sample ($last + 1) ($audio.Length - 1)) -and
                (IntegerIn $range.end_sample ($range.start_sample + 1) ($audio.Length - 1))) "Invalid or overlapping interval: $($row.id)"
            $last = $range.end_sample
        }
        $speech += $item
    } elseif ($row.kind -ceq 'noise') {
        Require (($row.noise_type -cin $types) -and ($row.no_speech_reviewed -is [bool]) -and
            ($Preview -or $row.no_speech_reviewed)) "Noise type or listening review missing: $($row.id)"
        Require ($audio.Length -ge 160000) "Noise source shorter than ten seconds: $($row.id)"
        $noise += $item
    } else { throw "Unknown source kind: $($row.kind)" }
}

foreach ($split in $splits) {
    $spoken = @($speech | Where-Object { $_.Row.split -eq $split })
    $groups = @($spoken | Group-Object -Property { $_.Row.speaker_id })
    Require ($groups.Count -ge 4) "At least four distinct speakers required for $split"
    foreach ($group in $groups) { Require ($group.Count -ge 3) "Need three originals for speaker $($group.Name)" }
    Require ($Preview -or @($spoken | Where-Object { $_.Row.reviewed_twice }).Count -ge 3) "Need three twice-reviewed clips for $split"
    $maxLength = ($spoken | ForEach-Object { $_.Audio.Length } | Measure-Object -Maximum).Maximum
    foreach ($type in $types) {
        Require (@($noise | Where-Object { $_.Row.split -eq $split -and
             $_.Row.noise_type -eq $type -and $_.Audio.Length -ge $maxLength }).Count -ge 1) "Need a long enough $type source for $split"
    }
}

$out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
Require (-not (Test-Path -LiteralPath $out)) "Output already exists: $out"
$parent = [IO.Path]::GetDirectoryName($out)
Require (Test-Path -LiteralPath $parent -PathType Container) "Output parent must exist"
$temp = Join-Path $parent ('.dataset-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $temp

function SourceInfo($source) {
    $r = $source.Row
    [ordered]@{ id = $r.id; recording_id = $r.recording_id; raw_path = $r.path; source_sha256 = $source.Hash;
        provenance = $r.provenance; rights = $r.rights; redistributable = $r.redistributable }
}
function Emit($id, $split, $condition, [int16[]]$audio, $ref, $speaker, $clean, $background, $category, $start, $target, $actual, $scale) {
    $relative = "$split/$id.wav"
    $path = Join-Path $temp $relative
    [DatasetAudio]::Write($path, $audio)
    [ordered]@{ id = $id; split = $split; condition = $condition; audio = $relative; audio_sha256 = Sha $path;
        sample_rate_hz = 16000; num_samples = $audio.Length; duration_s = $audio.Length / 16000.0;
        speech_ranges = @($ref | Where-Object { $null -ne $_ }); speaker_id = $speaker;
        speech_source = $clean; noise_source = $background; noise_type = $category; noise_start_sample = $start;
        snr_target_db = $target; snr_actual_db = $actual; common_scale = $scale }
}

try {
    $manifest = @(
        foreach ($split in $splits) {
            $null = New-Item -ItemType Directory -Path (Join-Path $temp $split)
            $spoken = @($speech | Where-Object { $_.Row.split -eq $split } | Sort-Object -Property { $_.Row.id })
            foreach ($item in $spoken) {
                $r = $item.Row
                $clean = SourceInfo $item
                Emit "clean-$($r.id)" $split 'clean' $item.Audio $r.speech_ranges $r.speaker_id $clean $null $null $null $null $null $null
                [int[]]$ranges = @(foreach ($a in $r.speech_ranges) { $a.start_sample; $a.end_sample })
                foreach ($type in $types) {
                    $choices = @($noise | Where-Object { $_.Row.split -eq $split -and $_.Row.noise_type -eq $type -and
                        $_.Audio.Length -ge $item.Audio.Length } | Sort-Object -Property { $_.Row.id })
                    $chosen = $choices[[DatasetAudio]::Pick("$seed|source|$($r.id)|$type", $choices.Count)]
                    $start = [DatasetAudio]::Pick("$seed|start|$($r.id)|$($chosen.Row.id)", $chosen.Audio.Length - $item.Audio.Length + 1)
                    $clip = [DatasetAudio]::Slice($chosen.Audio, $start, $item.Audio.Length)
                    foreach ($level in $levels) {
                        $mix = [DatasetAudio]::Mix($item.Audio, $clip, $ranges, $level)
                        Emit "mixed-$($r.id)-$type-$level" $split 'noisy_speech' $mix.Samples $r.speech_ranges $r.speaker_id $clean (SourceInfo $chosen) $type $start $level $mix.ActualSnrDb $mix.CommonScale
                    }
                }
            }
            foreach ($item in @($noise | Where-Object { $_.Row.split -eq $split } | Sort-Object -Property { $_.Row.id })) {
                $id = $item.Row.id
                $length = [Math]::Min($item.Audio.Length, 320000)
                $start = [DatasetAudio]::Pick("$seed|noise-only|$id", $item.Audio.Length - $length + 1)
                Emit "noise-$id" $split 'noise_only' ([DatasetAudio]::Slice($item.Audio, $start, $length)) @() $null $null (SourceInfo $item) $item.Row.noise_type $start $null $null $null
            }
        }
    )
    $reviewStatus = if ($Preview) { 'provisional_not_for_evaluation' } else { 'human_review_declared' }
    $document = [ordered]@{ schema = 1; seed = $seed; review_status = $reviewStatus; inventory_sha256 = Sha $infile; items = $manifest }
    $json = ConvertTo-Json -InputObject $document -Depth 10
    $manifestPath = Join-Path $temp 'manifest.json'
    [IO.File]::WriteAllText($manifestPath, $json, [Text.UTF8Encoding]::new($false))
    $digest = Sha $manifestPath
    [IO.File]::WriteAllText((Join-Path $temp 'manifest.sha256'), "$digest  manifest.json`n", [Text.Encoding]::ASCII)
    [IO.Directory]::Move($temp, $out)
    "Built $($manifest.Count) WAV files; manifest SHA-256: $digest"
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force }
}
