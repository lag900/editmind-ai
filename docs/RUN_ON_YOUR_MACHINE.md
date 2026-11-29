# شغّل EditMind AI على جهازك — Run EditMind AI on your machine

كل حاجة بتشتغل محلي على جهازك. الفيديوهات بتاعتك مش بتطلع لأي سيرفر.
Everything runs locally on your machine. Your clips never leave it.

## المتطلبات — Requirements

- Ubuntu (تم التجربة على 22.04+)
- كرت NVIDIA اختياري — مع RTX 4050 الترجمة والـ matting أسرع بكتير، ومن غيره شغال على CPU بس أبطأ
- NVIDIA GPU is optional (RTX 4050 makes ASR + matting much faster); CPU works, just slower

## التسطيب — Setup (مرة واحدة / once)

```bash
sudo apt update && sudo apt install -y ffmpeg git curl
```

لو Python عندك 3.13 أو 3.14 (شغّل `python3 --version` تعرف)، ثبّت 3.12:
If your Python is 3.13/3.14 (check with `python3 --version`), install 3.12:

```bash
sudo apt install -y python3.12 python3.12-venv
```

(لو عندك conda أو uv السكريبت هيستخدمهم لوحده — مش محتاج تعمل حاجة.)
(If you have conda or uv, the script will use them on its own.)

```bash
git clone https://github.com/lag900/editmind-ai.git
cd editmind-ai
bash scripts/setup_local.sh
```

السكريبت بيعمل: بيئة Python، كل المكتبات، تحميل أوزان BGMv2 (رخصة MIT)،
ومكتبة المؤثرات الصوتية والانتقالات (CC0/MIT)، وفحص الكرت في الآخر.
The script creates the Python environment, installs dependencies, downloads
the BGMv2 matting weights (MIT) and the CC0/MIT sound + transition library,
then prints a GPU check.

## التشغيل — Run

```bash
.venv/bin/python scripts/run_local.py /path/to/clip.mp4
```

- أول تشغيل بينزّل موديلات الترجمة من Hugging Face (~2 GB، مرة واحدة بس).
- First run downloads the ASR models from Hugging Face (~2 GB, once only).
- في الآخر بيطبع فولدر النتايج: الفيديو النهائي `clip_final.mp4`،
  والـ manifest وفريمات المراجعة.
- At the end it prints the results folder: the final video `clip_final.mp4`,
  the manifest, and review frames.

نسخة أسرع للتجربة من غير drone-v4. الترجمة غير المراجعة مش بتظهر تلقائي.
Fast draft skips drone-v4. Unreviewed captions are not burned in by default.

```bash
.venv/bin/python scripts/run_local.py /path/to/clip.mp4 --draft
```

## Safe repair preview

Before relying on automatic editing, create a source-preserving review:

```bash
.venv/bin/python scripts/run_local.py /path/to/clip.mp4 output/review --safe-preview
```

This requires FFmpeg, not an ASR model download. It preserves source framing,
speech and duration, applies mild static picture correction and slow audio
leveling, and writes a JSON sidecar with the measured loudness. Listen to the
output before accepting it. This is a repair baseline, not a finished edit.

## Current limits

- Quiet speech was omitted by the earlier VAD transcription path. VAD is now
  off by default. An independent conservative audio-activity veto protects
  cut proposals; room noise may cause it to retain the entire source.
- Captions are withheld until the text is reviewed. Setting
  `CD_UNVERIFIED_CAPTION_DRAFT=1` allows developer draft captions, not an
  accuracy claim.
- Automatic speaker switching is experimental. The default retains the full
  frame instead of choosing the largest person in a matte.
- The creative path's audio cleanup uses signal filters, including FFT noise
  reduction, not an AI voice-restoration model. Audible quality is unverified.
- GPU ASR and matting are intended paths, not benchmarked on the user's RTX
  4050. Video encoding uses CPU x264.
- The full creative setup is not validated end to end on a clean machine.
  Fonts and license files must be present for typography; see the validation
  tests. Do not treat setup completion alone as proof of render quality.

More detail: [Safe review](SAFE_REVIEW.md).
