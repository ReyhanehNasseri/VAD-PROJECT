#requires -Version 5.1
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$project = Split-Path -Parent $PSScriptRoot
$prepare = Join-Path $project 'scripts/prepare-dataset.ps1'
if (-not ('DatasetAudio' -as [type])) {
    Add-Type -Path (Join-Path $project 'scripts/DatasetAudio.cs')
}
function Check($condition, $message) { if (-not $condition) { throw $message } }
function WriteInventory($rows) {
    $json = ConvertTo-Json -Depth 8 -InputObject @{ schema = 1; sources = @($rows) }
    [IO.File]::WriteAllText($inventory, $json, [Text.UTF8Encoding]::new($false))
}
function ExpectFailure([string]$message) {
    try { $null = & $prepare -Inventory $inventory -Output $bad }
    catch {
        Check ($_.Exception.Message -like "*$message*") "Unexpected error: $_"
        Check (-not (Test-Path -LiteralPath $bad)) 'Partial dataset was published'
        return
    }
    throw "Expected error: $message"
}

$tmpBase = Join-Path $env:LOCALAPPDATA 'Temp/opencode'
if (-not (Test-Path -LiteralPath $tmpBase)) { $tmpBase = [IO.Path]::GetTempPath() }
$root = Join-Path $tmpBase ('vad-fixture-' + [guid]::NewGuid().ToString('N'))
$raw = Join-Path $root 'raw'
$null = New-Item -ItemType Directory -Path $raw
$inventory = Join-Path $root 'inventory.json'
$good = Join-Path $root 'good'
$again = Join-Path $root 'again'
$bad = Join-Path $root 'rejected'
try {
    $rows = @()
    $n = 0
    foreach ($split in @('dev', 'test')) {
        foreach ($speaker in 1..4) {
            foreach ($recording in 1..3) {
                $n++
                $id = "$split-s$speaker-r$recording"
                [int16[]]$wav = [int16[]]::new(160000)
                $wav[2000] = [int16](30000 + $n)
                $wav[70000] = [int16](-30000 - $n)
                [DatasetAudio]::Write((Join-Path $raw "$id.wav"), $wav)
                $rows += @{
                    id = $id; recording_id = $id; path = "raw/$id.wav"; split = $split; kind = 'speech';
                    speaker_id = "$split-s$speaker"; provenance = 'software test fixture'; rights = 'test only';
                    redistributable = $false; reviewed = $true; reviewed_twice = ($recording -eq 1);
                    speech_ranges = @(@{ start_sample = 1000; end_sample = 5000 },
                                      @{ start_sample = 60000; end_sample = 80000 })
                }
            }
        }
        foreach ($type in @('fan', 'rain', 'traffic')) {
            $n++
            $id = "$split-$type"
            [int16[]]$wav = [int16[]]::new(160001)
            $wav[2000] = [int16](1000 + $n)
            $wav[70000] = [int16](2000 + $n)
            [DatasetAudio]::Write((Join-Path $raw "$id.wav"), $wav)
            $rows += @{
                id = $id; recording_id = $id; path = "raw/$id.wav"; split = $split; kind = 'noise';
                noise_type = $type; provenance = 'software test fixture'; rights = 'test only';
                redistributable = $false; no_speech_reviewed = $true
            }
        }
    }
    # Independently compare sample output, including the common scale for clipping.
    $mix = [DatasetAudio]::Mix([int16[]]@(30000, 1000), [int16[]]@(20000, -1000), [int[]]@(0, 1), 0)
    Check ($mix.Samples[0] -eq 32767 -and $mix.Samples[1] -eq -273 -and
           [Math]::Abs($mix.ActualSnrDb) -lt 1e-9) 'Incorrect 0 dB mix or common scale'

    WriteInventory $rows
    & $prepare -Inventory $inventory -Output $good
    & $prepare -Inventory $inventory -Output $again
    $path = Join-Path $good 'manifest.json'
    $m = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    Check ($m.items.Count -eq 246) 'Unexpected total item count'
    Check ($m.review_status -eq 'human_review_declared') 'Missing review status'
    Check ((Get-FileHash $path).Hash -eq (Get-FileHash (Join-Path $again 'manifest.json')).Hash) 'Manifest not reproducible'
    foreach ($split in @('dev', 'test')) {
        $set = @($m.items | Where-Object { $_.split -eq $split })
        Check (@($set | Where-Object { $_.condition -eq 'clean' }).Count -eq 12) 'Wrong clean count'
        $mixed = @($set | Where-Object { $_.condition -eq 'noisy_speech' })
        Check ($mixed.Count -eq 108) 'Wrong noisy speech count'
        $quiet = @($set | Where-Object { $_.condition -eq 'noise_only' })
        Check ($quiet.Count -eq 3 -and @($quiet | Where-Object { $_.speech_ranges.Count -ne 0 }).Count -eq 0) 'Wrong noise-only count or labels'
        foreach ($mixEntry in $mixed) {
            Check ([Math]::Abs($mixEntry.snr_actual_db - $mixEntry.snr_target_db) -lt 1e-9) 'Wrong SNR'
            Check ($mixEntry.speech_ranges.Count -eq 2 -and $mixEntry.speech_ranges[0].start_sample -eq 1000 -and
                $mixEntry.speech_ranges[1].end_sample -eq 80000) 'Mix changed reference labels'
        }
    }
    foreach ($entry in $m.items) {
        $wavPath = Join-Path $good $entry.audio
        Check ((Get-FileHash $wavPath).Hash -eq $entry.audio_sha256) 'Manifest does not describe generated WAV'
    }

    $original = $rows[15].speaker_id
    $rows[15].speaker_id = $rows[0].speaker_id
    WriteInventory $rows
    ExpectFailure 'Speaker crosses split'
    $rows[15].speaker_id = $original

    $original = $rows[15].recording_id
    $rows[15].recording_id = $rows[0].recording_id
    WriteInventory $rows
    ExpectFailure 'Original recording reused'
    $rows[15].recording_id = $original

    $original = $rows[0].reviewed_twice
    $rows[0].reviewed_twice = $false
    $rows[0].reviewed = $false
    WriteInventory $rows
    ExpectFailure 'Speaker/label review missing'
    $preview = Join-Path $root 'preview'
    & $prepare -Inventory $inventory -Output $preview -Preview
    $pending = Get-Content -LiteralPath (Join-Path $preview 'manifest.json') -Raw | ConvertFrom-Json
    Check ($pending.review_status -eq 'provisional_not_for_evaluation') 'Preview not marked provisional'
    $rows[0].reviewed = $true
    $rows[0].reviewed_twice = $original

    $rows[0].speech_ranges[1].start_sample = 2000
    WriteInventory $rows
    ExpectFailure 'Invalid or overlapping interval'
    'PASS: PCM/SNR, counts and empty noise labels, reproducibility, split leakage and invalid intervals.'
} finally { Remove-Item -LiteralPath $root -Recurse -Force }
