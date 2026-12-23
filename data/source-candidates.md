# Public Data Source Candidates

These notes record the source search and preliminary checks. For the clips actually used and the review status, see the [dataset README](README.md).

## Speech

Preferred selection: [24 selected clips](speech-selection.csv), twelve from [dev-clean](https://www.openslr.org/resources/12/dev-clean.tar.gz) and twelve from [test-clean](https://www.openslr.org/resources/12/test-clean.tar.gz). This list supersedes the initial candidate table below. Each split has four distinct speakers, with three different chapter IDs per speaker. Independence of physical recording sessions is not documented. The FLAC headers and durations were checked. The CSV pause estimates come from the [pinned alignment dataset](https://huggingface.co/datasets/Holger1997/LibriSpeech-Alignments/tree/89e76f7abc5f43123505452b253a995713377be0/LibriSpeech); they were not listening-verified as part of candidate selection.

[LibriSpeech / OpenSLR 12](https://www.openslr.org/12/) is distributed under CC BY 4.0. The [public per-clip mirror](https://huggingface.co/datasets/openslr/librispeech_asr) was checked at revision `71cacbfb7e2354c4226d01e70d77d5fca3d04ba1`. In the [Rows API](https://datasets-server.huggingface.co/rows?dataset=openslr%2Flibrispeech_asr&config=all&split=test.clean&offset=1&length=1), set `split` and `offset` from the CSV or use the initial table below for `test.clean`. Verify `rows[0].row.id`, then download the full URL returned in `rows[0].row.audio[0].src`. The URL is temporary. [Word and phone alignments](https://huggingface.co/datasets/gilkeyio/librispeech-alignments) can seed annotations but are not final VAD ground truth.

| Proposed split | Speaker | API offset and utterance ID suffix |
|---|---|---|
| dev | 6930 | `1:75918-0001`, `4:75918-0004`, `5:75918-0005` |
| dev | 1320 | `106:122617-0028`, `110:122617-0032`, `111:122617-0033` |
| dev | 7729 | `301:102255-0040`, `302:102255-0041`, `304:102255-0043` |
| dev | 3575 | `406:170457-0037`, `407:170457-0038`, `408:170457-0039` |
| test | 2961 | `500:960-0003`, `502:960-0005`, `503:960-0006` |
| test | 7176 | `701:92135-0040`, `704:92135-0043`, `708:88083-0001` |
| test | 8455 | `1002:210777-0030`, `1008:210777-0036`, `1010:210777-0038` |
| test | 1221 | `1301:135767-0021`, `1302:135767-0022`, `1303:135767-0023` |

The full ID combines the speaker ID and suffix, for example `6930-75918-0001`. Initial access and FLAC format were verified, but most of these initial clips share the same chapter per speaker. Distinct utterance IDs do not prove separate recording sessions or the presence of two distinct speech intervals. Treat these as candidates only.

## Noise

| Split / class | Direct download | Attribution and license |
|---|---|---|
| dev / fan | [WAV](https://upload.wikimedia.org/wikipedia/commons/a/a2/Sounds_made_by_a_fan.wav) | [Doggo19292, CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Sounds_made_by_a_fan.wav#Licensing) |
| test / fan | [OGG](https://upload.wikimedia.org/wikipedia/commons/d/df/Resident_air-conditioned_out_door_unit.ogg) | [Ranch9613, CC0](https://commons.wikimedia.org/wiki/File:Resident_air-conditioned_out_door_unit.ogg#Licensing) |
| dev / rain | [MUSAN WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0061.wav) | [Mark DiAngelo, CC BY 3.0](https://soundbible.com/2065-Rain-Inside-House.html) |
| test / rain | [MUSAN WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0062.wav) | [Mike Koenig, CC BY 3.0](https://soundbible.com/1158-Rain.html) |
| test / alternative rain (62.6 s) | [MUSAN `0048` WAV](https://huggingface.co/datasets/FluidInference/musan/resolve/main/noise/sound-bible/noise-sound-bible-0048.wav) | [Alexander Tram, CC BY 3.0](https://soundbible.com/2059-Night-Rain-In-Russian-City.html) |
| dev / traffic | [WAV](https://upload.wikimedia.org/wikipedia/commons/4/4d/Autoroute_traffic1.wav) | [Hicham-chahidi, CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Autoroute_traffic1.wav#Licensing) |
| test / traffic | [WebM](https://upload.wikimedia.org/wikipedia/commons/7/75/Motorway_A40_-_on_bridge_above_the_traffic.webm?download=1) | [Kathinka Engels, CC BY 3.0](https://commons.wikimedia.org/wiki/File:Motorway_A40_-_on_bridge_above_the_traffic.webm#Licensing) |

See the [MUSAN per-file license mapping](https://huggingface.co/datasets/FluidInference/musan/raw/main/noise/sound-bible/LICENSE). Rain file `0062` lasts about 15.91 seconds and is too short for longer speech clips. Access and duration were verified for the `0048` alternative. Candidate noise clips must be listening-reviewed for speech; redistribution of originals and derivatives may carry attribution or ShareAlike obligations.

## Initial acquisition in this workspace

Two MUSAN rain files (`musan-rain-0061.wav` and `musan-rain-0062.wav`) and one LibriSpeech clip (`6930-75918-0001.flac`) were downloaded to `data/candidates-local/` during the source search. WAV structure and FLAC headers were checked; those preliminary checks did not include listening or annotation. Requests for the four Wikimedia downloads returned `HTTP 429`, and no partial files were retained. The candidates directory is excluded from Git and is not an evaluation input.
