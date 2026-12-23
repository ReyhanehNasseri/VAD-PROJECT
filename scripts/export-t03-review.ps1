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
<html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>بازبینی گفتار و نویز – T03</title>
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
<h1>بازبینی دادهٔ T03</h1>
<p>فایل‌ را گوش بده. برای گفتار، ابتدا و انتهای هر بازه را بر حسب ثانیه بررسی و در صورت نیاز اصلاح کن (هر سطر: <b>شروع، پایان</b> با کامای انگلیسی، مثلاً <span dir="ltr">0.35, 4.20</span>). برای نویز، کل فایل را از نظر نبود گفتار بررسی کن. فقط بعد از شنیدن واقعی، تأیید را بزن. برای هر بخش دست‌کم سه گفتار را بار دوم بررسی کن.</p>
<p>زمان دقیق‌تر زیر پخش‌کننده نمایش داده می‌شود. برای بررسی مرز، پخش را مکث کن و با نوار یا دکمه‌های <span dir="ltr">±0.01 / ±0.10 s</span> جابه‌جا شو. می‌توانی زمان را مستقیم وارد کنی یا با سرعت نصف یا یک‌دهم گوش بدهی. زمان نمایش‌داده‌شده همیشه مربوط به فایل اصلی است.</p>
<p>برای گفتار، از شکل موج استفاده کن: روی مرز حدودی کلیک کن، زوم کن و نقطه را تنظیم کن. ناحیهٔ سبز، بازهٔ پیشنهادی گفتار است. برای تغییر برچسب، شروع یا پایان بازهٔ موردنظر را از منو انتخاب کن و «ثبت زمان نشانگر» را بزن. شکل موج به‌تنهایی وجود گفتار را ثابت نمی‌کند.</p>
<p>اگر فایلی مشکل دارد، تأیید نکن. بعد از تکمیل، خروجی را دانلود کن و در همین پوشه با نام <code>inventory.reviewed.json</code> بگذار. فایل‌های اصلی دست‌نخورده می‌مانند.</p>
<button id="save">دانلود برچسب‌ها و تأییدها</button><output id="status" aria-live="polite"></output>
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
  clock.setAttribute('aria-label', 'زمان فعلی پخش به ثانیه');
  const slider = document.createElement('input'); slider.type = 'range'; slider.dir = 'ltr';
  slider.min = '0'; slider.max = '0'; slider.step = '0.01'; slider.value = '0'; slider.disabled = true;
  slider.setAttribute('aria-label', 'جابه‌جایی در فایل با گام یک‌صدم ثانیه');
  const target = document.createElement('input'); target.type = 'number'; target.dir = 'ltr';
  target.min = '0'; target.step = '0.01'; target.placeholder = '4.72'; target.disabled = true;
  target.setAttribute('aria-label', 'زمان مقصد به ثانیه');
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
  button('برو به زمان', jump);
  target.addEventListener('keydown', e => { if (e.key === 'Enter') jump(); });
  for (const step of [-0.10, -0.01, 0.01, 0.10]) {
    const b = button(`${step > 0 ? '+' : ''}${step.toFixed(2)} s`,
      () => seek((Math.round(audio.currentTime * 100) + Math.round(step * 100)) / 100));
    b.dir = 'ltr';
  }
  const speed = document.createElement('select'); speed.disabled = true;
  speed.setAttribute('aria-label', 'سرعت پخش');
  for (const [value, text] of [['1', 'سرعت: ۱×'], ['0.5', 'سرعت: ۰٫۵×'], ['0.1', 'سرعت: ۰٫۱×']]) {
    speed.add(new Option(text, value));
  }
  speed.addEventListener('change', () => {
    try { audio.playbackRate = Number(speed.value); }
    catch (_) { status.textContent = 'مرورگر این سرعت را پشتیبانی نمی‌کند.'; }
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
  canvas.setAttribute('aria-label', 'شکل موج گفتار؛ برای حرکت نشانگر از کنترل‌های زمان هم می‌توان استفاده کرد');
  const ctx = canvas.getContext('2d'), length = envelope.samples / 16000, peaks = envelope.peaks;
  const bar = document.createElement('div'); bar.className = 'wave-tools';
  const visible = document.createElement('output'); visible.dir = 'ltr';
  const edge = document.createElement('select'); edge.setAttribute('aria-label','مرز قابل ویرایش');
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
      edge.add(new Option(`شروع بازهٔ ${i+1}`, `${i}:0`));
      edge.add(new Option(`پایان بازهٔ ${i+1}`, `${i}:1`));
    });
    if ([...edge.options].some(o => o.value === prior)) edge.value = prior;
  }
  button('زوم +', () => center(audio.currentTime, span/2));
  button('زوم −', () => center(audio.currentTime, span*2));
  button('کل فایل', () => center(length/2, length));
  bar.append(visible, edge);
  button('برو به مرز', () => {
    if (!edge.value) return;
    const [i, side] = edge.value.split(':').map(Number);
    seek(ranges()[i][side]);
  });
  button('ثبت زمان نشانگر', () => {
    if (!edge.value || !Number.isFinite(audio.duration)) return;
    const [i, side] = edge.value.split(':').map(Number);
    const list = ranges(), seconds = Math.round(audio.currentTime*100)/100;
    const range = list[i];
    if (!range || seconds <= 0 || seconds >= length ||
      (side === 0 ? seconds >= range[1] || !!(list[i-1] && seconds <= list[i-1][1])
                  : seconds <= range[0] || !!(list[i+1] && seconds >= list[i+1][0]))) {
      notice.textContent = 'این زمان ترتیب بازه‌ها یا مرز داخل فایل را به‌هم می‌زند.';
      return;
    }
    range[side] = seconds;
    const lines = t.value.trim().split(/\r?\n/);
    lines[i] = range.map(v => v.toFixed(2)).join(', ');
    t.value = lines.join('\n');
    t.dispatchEvent(new Event('input'));
    notice.textContent = `زمان ${seconds.toFixed(2)} ثانیه ثبت شد.`;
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
  const h = document.createElement('h2'); h.textContent = split === 'dev' ? 'بخش تنظیم' : 'بخش آزمون'; clips.append(h);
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
      const listened = label(row, 'مرزهای گفتار را شنیدم و بررسی کردم');
      const again = label(row, 'بار دوم هم بررسی کردم');
      checks.push({source, t, listened, again});
      if (envelopes[source.id]) waveformControls(row, audio, seek, t, listened, again, envelopes[source.id]);
    } else {
      boxes.push({source, listened: label(row, 'کل فایل را شنیدم و گفتاری ندارد')});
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
        if (!/^\s*\d+(?:\.\d+)?\s*,\s*\d+(?:\.\d+)?\s*$/.test(line)) throw Error('قالب بازه نادرست: ' + source.id);
        const [start_sample,end_sample] = line.split(',').map(s => Math.round(Number(s)*16000));
        if (start_sample <= last || end_sample <= start_sample) throw Error('بازه‌ها نامعتبر یا هم‌پوشان‌اند: ' + source.id);
        last = end_sample;
        return {start_sample,end_sample};
      });
      if (source.speech_ranges.length < 2) throw Error('کمتر از دو بازه: ' + source.id);
      source.reviewed = listened.checked;
      source.reviewed_twice = listened.checked && again.checked;
    }
    for (const {source,listened} of boxes) source.no_speech_reviewed = listened.checked;
    const a = document.createElement('a'); a.download = 'inventory.reviewed.json';
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    const remaining = checks.filter(x => !x.listened.checked).length + boxes.filter(x => !x.listened.checked).length;
    status.textContent = 'خروجی ذخیره شد؛ تعداد فایل‌های بدون تأیید: ' + remaining;
  } catch (error) { status.textContent = error.message; }
};
</script></html>
'@
[IO.File]::WriteAllText((Join-Path $data 'review.html'), $page.Replace('__INVENTORY__', $json).Replace('__WAVEFORMS__', $waves), [Text.UTF8Encoding]::new($false))
