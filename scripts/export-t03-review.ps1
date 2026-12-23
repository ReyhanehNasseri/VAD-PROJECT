#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$data = Join-Path (Split-Path -Parent $PSScriptRoot) 'data'
$inventory = Get-Content -LiteralPath (Join-Path $data 'inventory.local.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$json = (ConvertTo-Json -InputObject $inventory -Depth 8 -Compress).Replace('<', '\u003c')
if (-not ('DatasetAudio' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'DatasetAudio.cs') }
$envelopes = [ordered]@{}
foreach ($source in $inventory.sources) {
    if ($source.kind -eq 'speech') {
        $samples = [DatasetAudio]::Read((Join-Path $data $source.path))
        $envelopes[$source.id] = @{ samples = $samples.Length; peaks = [DatasetAudio]::Waveform($samples) }
    }
}
$waves = (ConvertTo-Json -InputObject $envelopes -Depth 4 -Compress).Replace('<', '\u003c')
$page = @'
<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Speech and Noise Review — T03</title>
<style>
body{max-width:60rem;margin:2rem auto;padding:0 1rem;font:1rem system-ui;line-height:1.7}
article{padding:1rem;border:1px solid #aaa;border-radius:.75rem;margin:.7rem 0}
label{display:block}textarea{display:block;width:100%;max-width:34rem;box-sizing:border-box}
output{display:block;color:#a30;margin:.5rem 0}audio{max-width:100%}
.precision{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin:.5rem 0}
.precision output{display:inline-block;color:inherit;font:700 1rem monospace;min-width:7ch;margin:0}
.precision input[type=range]{width:min(20rem,100%)}
.wave{display:block;width:100%;height:7.5rem;background:#f3f6fb;border-radius:.4rem;cursor:crosshair}
.wave-tools{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem;margin:.5rem 0}
.wave-tools output{margin:0;color:inherit;font-family:monospace}
</style>
<h1>T03 Dataset Review</h1>
<p>Listen to each file. For speech clips, check the start and end of each interval in seconds and correct them if needed. Enter one interval per line as <b>start, end</b>, for example <code>0.35, 4.20</code>. For noise clips, listen to the entire file and confirm it contains no speech. Only approve files after listening. Review at least three speech clips in each split a second time.</p>
<p>The precise timestamp is shown below the player. Pause at a boundary and use the slider or the <span>±0.01 / ±0.10 s</span> buttons to adjust the position. You can also enter a timestamp or play at half or one-tenth speed. The displayed time always refers to the original audio timeline.</p>
<p>For speech clips, click near a boundary on the waveform, zoom in, and refine the position. Green areas show the current labeled intervals. To change a label, select a start or end boundary from the menu and click <b>Set boundary to cursor</b>. The waveform alone does not establish the presence of speech.</p>
<p>Do not approve a file if you find a problem. When finished, download the annotations and place <code>inventory.reviewed.json</code> in this directory. The original audio files are not modified.</p>
<button id="save">Download annotations and approvals</button><output id="status" aria-live="polite"></output>
<main id="clips"></main>
<script type="application/json" id="inventory">__INVENTORY__</script>
<script type="application/json" id="waveforms">__WAVEFORMS__</script>
<script>
const data = JSON.parse(document.getElementById('inventory').textContent);
const envelopes = JSON.parse(document.getElementById('waveforms').textContent);
const clips = document.getElementById('clips'), status = document.getElementById('status');
const checks = [], boxes = [];
function label(parent, text) {
  const label = document.createElement('label'), c = document.createElement('input');
  c.type = 'checkbox'; label.append(c, text); parent.append(label); return c;
}
function precisionControls(parent, audio) {
  const controls = document.createElement('div'); controls.className = 'precision';
  const clock = document.createElement('output'); clock.dir = 'ltr'; clock.textContent = '0.00 s';
  clock.setAttribute('aria-label', 'Current playback position in seconds');
  const slider = document.createElement('input'); slider.type = 'range'; slider.dir = 'ltr';
  slider.min = '0'; slider.max = '0'; slider.step = '0.01'; slider.value = '0'; slider.disabled = true;
  slider.setAttribute('aria-label', 'Seek in steps of one hundredth of a second');
  const target = document.createElement('input'); target.type = 'number'; target.dir = 'ltr';
  target.min = '0'; target.step = '0.01'; target.placeholder = '4.72'; target.disabled = true;
  target.setAttribute('aria-label', 'Target timestamp in seconds');
  const buttons = [];
  function button(text, handler) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = text;
    b.disabled = true; b.addEventListener('click', handler); buttons.push(b); controls.append(b);
    return b;
  }
  function show() {
    clock.textContent = `${audio.currentTime.toFixed(2)} s`;
    if (!slider.disabled) slider.value = String(audio.currentTime);
  }
  function seek(seconds) {
    if (!Number.isFinite(seconds) || !Number.isFinite(audio.duration)) return;
    audio.pause();
    audio.currentTime = Math.min(audio.duration, Math.max(0, seconds));
    show();
  }
  controls.append(clock, slider, target);
  function jump() { if (target.value !== '') seek(target.valueAsNumber); }
  button('Go to time', jump);
  target.addEventListener('keydown', e => { if (e.key === 'Enter') jump(); });
  for (const step of [-0.10, -0.01, 0.01, 0.10]) {
    const b = button(`${step > 0 ? '+' : ''}${step.toFixed(2)} s`,
      () => seek((Math.round(audio.currentTime * 100) + Math.round(step * 100)) / 100));
    b.dir = 'ltr';
  }
  const speed = document.createElement('select'); speed.disabled = true;
  speed.setAttribute('aria-label', 'Playback speed');
  for (const [value, text] of [['1', 'Speed: 1×'], ['0.5', 'Speed: 0.5×'], ['0.1', 'Speed: 0.1×']]) {
    speed.add(new Option(text, value));
  }
  speed.addEventListener('change', () => {
    try { audio.playbackRate = Number(speed.value); }
    catch (_) { status.textContent = 'This browser does not support that playback speed.'; }
    speed.value = String(audio.playbackRate);
  });
  audio.addEventListener('ratechange', () => { speed.value = String(audio.playbackRate); });
  controls.append(speed);
  slider.addEventListener('input', () => seek(slider.valueAsNumber));
  function syncDuration() {
    const ready = Number.isFinite(audio.duration) && audio.duration > 0;
    slider.disabled = target.disabled = speed.disabled = !ready;
    for (const b of buttons) b.disabled = !ready;
    if (ready) slider.max = target.max = String(audio.duration);
    show();
  }
  audio.addEventListener('loadedmetadata', syncDuration);
  audio.addEventListener('durationchange', syncDuration);
  for (const event of ['timeupdate', 'seeking', 'seeked', 'pause', 'ended']) audio.addEventListener(event, show);
  let frame = null;
  function tick() {
    show();
    frame = audio.paused || audio.ended ? null : requestAnimationFrame(tick);
  }
  audio.addEventListener('play', () => { if (frame === null) tick(); });
  parent.append(controls);
  return {seek};
}
function waveformControls(parent, audio, seek, t, reviewed, reviewedTwice, envelope) {
  const canvas = document.createElement('canvas'); canvas.className = 'wave';
  canvas.width = 900; canvas.height = 120;
  canvas.setAttribute('aria-label', 'Speech waveform. You can also move the cursor with the time controls.');
  const ctx = canvas.getContext('2d'), length = envelope.samples / 16000, peaks = envelope.peaks;
  const bar = document.createElement('div'); bar.className = 'wave-tools';
  const visible = document.createElement('output'); visible.dir = 'ltr';
  const edge = document.createElement('select'); edge.setAttribute('aria-label','Boundary to edit');
  const notice = document.createElement('output'); notice.setAttribute('aria-live','polite');
  const ranges = () => t.value.trim().split(/\r?\n/).map(l => {
    const m = l.match(/^\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*$/);
    return m ? [Number(m[1]), Number(m[2])] : null;
  });
  let start = 0, span = length;
  function draw() {
    const w = canvas.width, h = canvas.height, now = audio.currentTime;
    const x = seconds => (seconds - start) / span * w;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#cee9d7';
    for (const range of ranges()) {
      if (range && range[1] > range[0]) ctx.fillRect(x(range[0]), 0, x(range[1])-x(range[0]), h);
    }
    ctx.beginPath(); ctx.strokeStyle = '#304967'; ctx.lineWidth = 1;
    for (let pixel = 0; pixel < w; pixel++) {
      const first = Math.floor((start + pixel / w * span) * 100);
      const end = Math.min(peaks.length / 2, Math.max(first + 1, Math.ceil((start + (pixel+1)/w*span)*100)));
      let min = 0, max = 0;
      for (let k = first; k < end; k++) {
        min = Math.min(min, peaks[2*k]); max = Math.max(max, peaks[2*k+1]);
      }
      ctx.moveTo(pixel+.5, h/2 - max/128*(h/2-3));
      ctx.lineTo(pixel+.5, h/2 - min/128*(h/2-3) + 1);
    }
    ctx.stroke();
    if (now >= start && now <= start+span) {
      ctx.fillStyle = '#a32718'; ctx.fillRect(x(now), 0, 2, h);
    }
    visible.textContent = `${start.toFixed(2)} – ${(start+span).toFixed(2)} s`;
  }
  function center(time, newSpan) {
    span = Math.min(length, Math.max(0.25, newSpan));
    start = Math.min(length-span, Math.max(0, time-span/2));
    draw();
  }
  function button(text, handler) {
    const btn = document.createElement('button'); btn.type = 'button'; btn.textContent = text;
    btn.addEventListener('click', handler); bar.append(btn);
  }
  function updateEdges() {
    const prior = edge.value;
    edge.replaceChildren();
    ranges().forEach((range, i) => {
      if (!range) return;
      edge.add(new Option(`Interval ${i+1} start`, `${i}:0`));
      edge.add(new Option(`Interval ${i+1} end`, `${i}:1`));
    });
    if ([...edge.options].some(o => o.value === prior)) edge.value = prior;
  }
  button('Zoom in', () => center(audio.currentTime, span/2));
  button('Zoom out', () => center(audio.currentTime, span*2));
  button('Fit entire clip', () => center(length/2, length));
  bar.append(visible, edge);
  button('Go to boundary', () => {
    if (!edge.value) return;
    const [i, side] = edge.value.split(':').map(Number);
    seek(ranges()[i][side]);
  });
  button('Set boundary to cursor', () => {
    if (!edge.value || !Number.isFinite(audio.duration)) return;
    const [i, side] = edge.value.split(':').map(Number);
    const list = ranges(), seconds = Math.round(audio.currentTime*100)/100;
    const range = list[i];
    if (!range || seconds <= 0 || seconds >= length ||
      (side === 0 ? seconds >= range[1] || !!(list[i-1] && seconds <= list[i-1][1])
                  : seconds <= range[0] || !!(list[i+1] && seconds >= list[i+1][0]))) {
      notice.textContent = 'The boundary must be inside the clip and must not reorder or overlap intervals.';
      return;
    }
    range[side] = seconds;
    const lines = t.value.trim().split(/\r?\n/);
    lines[i] = range.map(v => v.toFixed(2)).join(', ');
    t.value = lines.join('\n');
    t.dispatchEvent(new Event('input'));
    notice.textContent = `Boundary set to ${seconds.toFixed(2)} s.`;
  });
  canvas.addEventListener('click', event => {
    const rect = canvas.getBoundingClientRect();
    const fraction = Math.max(0, Math.min(1, (event.clientX-rect.left)/rect.width));
    seek(Math.round((start + fraction*span)*100)/100);
  });
  audio.addEventListener('seeking', () => {
    if (audio.currentTime < start || audio.currentTime > start+span) center(audio.currentTime, span);
    else draw();
  });
  for (const event of ['seeked', 'timeupdate', 'pause']) audio.addEventListener(event, draw);
  t.addEventListener('input', () => {
    reviewed.checked = reviewedTwice.checked = false;
    updateEdges(); draw();
  });
  parent.append(canvas, bar, notice);
  updateEdges(); draw();
}
for (const split of ['dev','test']) {
  const h = document.createElement('h2'); h.textContent = split === 'dev' ? 'Development split' : 'Test split'; clips.append(h);
  for (const source of data.sources.filter(s => s.split === split)) {
    const row = document.createElement('article'), title = document.createElement('h3');
    title.dir = 'ltr'; title.textContent = source.id; row.append(title);
    const audio = document.createElement('audio'); audio.controls = true; audio.preload = 'metadata'; audio.src = source.path;
    row.append(audio);
    const {seek} = precisionControls(row, audio);
    if (source.kind === 'speech') {
      const t = document.createElement('textarea'); t.dir = 'ltr';
      t.setAttribute('aria-label', 'Speech ranges in seconds: ' + source.id);
      t.value = source.speech_ranges.map(r => `${r.start_sample/16000}, ${r.end_sample/16000}`).join('\n');
      row.append(t);
      const listened = label(row, 'I listened to the clip and checked the speech boundaries');
      const again = label(row, 'I reviewed this clip a second time');
      checks.push({source, t, listened, again});
      if (envelopes[source.id]) waveformControls(row, audio, seek, t, listened, again, envelopes[source.id]);
    } else {
      boxes.push({source, listened: label(row, 'I listened to the entire clip and confirmed it contains no speech')});
    }
    clips.append(row);
  }
}
document.getElementById('save').onclick = () => {
  try {
    for (const {source,t,listened,again} of checks) {
      const lines = t.value.trim().split(/\r?\n/);
      let last = 0;
      source.speech_ranges = lines.map(line => {
        if (!/^\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?\s*$/.test(line)) throw Error('Invalid interval format: ' + source.id);
        const [start_sample,end_sample] = line.split(',').map(s => Math.round(Number(s)*16000));
        if (start_sample <= last || end_sample <= start_sample) throw Error('Intervals are invalid or overlapping: ' + source.id);
        last = end_sample;
        return {start_sample,end_sample};
      });
      if (source.speech_ranges.length < 2) throw Error('At least two intervals are required: ' + source.id);
      source.reviewed = listened.checked;
      source.reviewed_twice = listened.checked && again.checked;
    }
    for (const {source,listened} of boxes) source.no_speech_reviewed = listened.checked;
    const a = document.createElement('a'); a.download = 'inventory.reviewed.json';
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    const remaining = checks.filter(x => !x.listened.checked).length + boxes.filter(x => !x.listened.checked).length;
    status.textContent = 'Annotations exported. Clips not yet approved: ' + remaining;
  } catch (error) { status.textContent = error.message; }
};
</script></html>
'@
[IO.File]::WriteAllText((Join-Path $data 'review.html'), $page.Replace('__INVENTORY__', $json).Replace('__WAVEFORMS__', $waves), [Text.UTF8Encoding]::new($false))
