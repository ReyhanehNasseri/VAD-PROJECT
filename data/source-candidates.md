# کاندیداهای دادهٔ عمومی — هنوز تأیید یا وارد مجموعهٔ آزمون نشده‌اند

## گفتار

گزینهٔ پیشنهادی جدید: [فهرست ۲۴ قطعهٔ منتخب برای دریافت](speech-selection.csv)، ۱۲ قطعه از [dev-clean](https://www.openslr.org/resources/12/dev-clean.tar.gz) و ۱۲ قطعه از [test-clean](https://www.openslr.org/resources/12/test-clean.tar.gz). این فهرست جایگزین جدول اولیهٔ پایین است: چهار گویندهٔ جدا در هر بخش و سه شناسهٔ فصل متمایز برای هر گوینده دارد؛ شواهدی از متمایز بودن جلسهٔ فیزیکی ضبط در دست نیست. سرآیندهای FLAC و مدت بررسی شدند. مکث‌های CSV از [نسخهٔ ثابت دادهٔ هم‌ترازی](https://huggingface.co/datasets/Holger1997/LibriSpeech-Alignments/tree/89e76f7abc5f43123505452b253a995713377be0/LibriSpeech) آمده‌اند و هنوز با شنیدن تأیید نشده‌اند.

[LibriSpeech / OpenSLR 12](https://www.openslr.org/12/) با مجوز CC BY 4.0، و [آینهٔ عمومی فایل‌های جداگانه](https://huggingface.co/datasets/openslr/librispeech_asr) (بازبینی روی revision `71cacbfb7e2354c4226d01e70d77d5fca3d04ba1`). در [Rows API](https://datasets-server.huggingface.co/rows?dataset=openslr%2Flibrispeech_asr&config=all&split=test.clean&offset=1&length=1)، `offset` را مطابق جدول تغییر بده، `rows[0].row.id` را بررسی کن و لینک کامل `rows[0].row.audio[0].src` را همان زمان دریافت کن. پیوند فایل موقتی است. [زمان‌بندی واژه و واج](https://huggingface.co/datasets/gilkeyio/librispeech-alignments) برای شروع برچسب‌گذاری مفید است، نه مرجع نهایی VAD.

| بخش پیشنهادی | گوینده | offset و پسوند شناسهٔ سه قطعه |
|---|---|---|
| dev | 6930 | `1:75918-0001`، `4:75918-0004`، `5:75918-0005` |
| dev | 1320 | `106:122617-0028`، `110:122617-0032`، `111:122617-0033` |
| dev | 7729 | `301:102255-0040`، `302:102255-0041`، `304:102255-0043` |
| dev | 3575 | `406:170457-0037`، `407:170457-0038`، `408:170457-0039` |
| test | 2961 | `500:960-0003`، `502:960-0005`، `503:960-0006` |
| test | 7176 | `701:92135-0040`، `704:92135-0043`، `708:88083-0001` |
| test | 8455 | `1002:210777-0030`، `1008:210777-0036`، `1010:210777-0038` |
| test | 1221 | `1301:135767-0021`، `1302:135767-0022`، `1303:135767-0023` |

شناسهٔ کامل از ترکیب گوینده با پسوند ساخته می‌شود (مثلاً `6930-75918-0001`). دسترسی اولیه و فرمت FLAC بررسی شده‌اند، اما این قطعه‌ها عمدتاً از فصل یکسان برای هر گوینده می‌آیند. متفاوت بودن شناسهٔ قطعه، استقلال جلسهٔ ضبط یا داشتن دو بازهٔ مجزای گفتار را ثابت نمی‌کند. آن‌ها را فعلاً فقط کاندیدای بررسی در نظر بگیر؛ برای طرح فعلی ضبط‌های مستقل و مرزهای بازبینی‌شده یا منبع جایگزین لازم‌اند.

## نویز

| بخش / نوع | فایل مستقیم | صفحهٔ انتساب و مجوز |
|---|---|---|
| dev / فن | [WAV](https://upload.wikimedia.org/wikipedia/commons/a/a2/Sounds_made_by_a_fan.wav) | [Doggo19292، CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Sounds_made_by_a_fan.wav#Licensing) |
| test / فن | [OGG](https://upload.wikimedia.org/wikipedia/commons/d/df/Resident_air-conditioned_out_door_unit.ogg) | [Ranch9613، CC0](https://commons.wikimedia.org/wiki/File:Resident_air-conditioned_out_door_unit.ogg#Licensing) |
| dev / باران | [MUSAN WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0061.wav) | [Mark DiAngelo، CC BY 3.0](https://soundbible.com/2065-Rain-Inside-House.html) |
| test / باران | [MUSAN WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0062.wav) | [Mike Koenig، CC BY 3.0](https://soundbible.com/1158-Rain.html) |
| test / باران جایگزین (۶۲٫۶ ثانیه) | [MUSAN `0048` WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0048.wav) | [Alexander Tram، CC BY 3.0](https://soundbible.com/2059-Night-Rain-In-Russian-City.html) |
| dev / ترافیک | [WAV](https://upload.wikimedia.org/wikipedia/commons/4/4d/Autoroute_traffic1.wav) | [Hicham-chahidi، CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Autoroute_traffic1.wav#Licensing) |
| test / ترافیک | [WebM](https://upload.wikimedia.org/wikipedia/commons/7/75/Motorway_A40_-_on_bridge_above_the_traffic.webm?download=1) | [Kathinka Engels، CC BY 3.0](https://commons.wikimedia.org/wiki/File:Motorway_A40_-_on_bridge_above_the_traffic.webm#Licensing) |

[نگاشت مجوز فایل‌های MUSAN](https://huggingface.co/datasets/FluidInference/musan/raw/main/noise/sound-bible/LICENSE). باران `0062` حدود ۱۵٫۹۱ ثانیه است و برای گفتار طولانی‌تر کافی نیست؛ فایل جایگزین `0048` از نظر دریافت و مدت بررسی شد، نه محتوای شنیداری. نبود گفتار در همهٔ منابع بالا هنوز باید با شنیدن تأیید شود. نسخه‌های منتشرشده و مشتق‌شده ممکن است تعهدات انتساب یا ShareAlike داشته باشند.

## وضعیت دریافت در این محیط

دو فایل باران MUSAN (`musan-rain-0061.wav` و `musan-rain-0062.wav`) و یک فایل گفتار LibriSpeech (`6930-75918-0001.flac`) در `data/candidates-local/` دریافت شدند. ساختار WAV و سرآیند FLAC بررسی شدند؛ این سه فایل هنوز شنیده یا برچسب‌گذاری نشده‌اند. دریافت چهار فایل Wikimedia که در جدول‌اند با `HTTP 429` روبه‌رو شد و هیچ فایل ناقصی نگه داشته نشد. این پوشه عمداً در فهرست انتشار و ورودی رسمی ابزار نیست.
