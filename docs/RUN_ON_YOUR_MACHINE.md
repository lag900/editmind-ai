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

نسخة أسرع للتجربة (ترجمة draft من غير drone-v4):
Fast draft (whisper-small captions, skips the drone-v4 pass):

```bash
.venv/bin/python scripts/run_local.py /path/to/clip.mp4 --draft
```

## اللي بيحصل للفيديو — What the pipeline does

1. قصّ الصمت والوقفات الطويلة (SmartCut)
2. تنضيف الصوت: إزالة نويز، EQ، كومبريسور، وضبط الصوت على -14 LUFS
3. تحسين الإضاءة (مقاسة من الفريمات نفسها)
4. زووم وإعادة تأطير على اللي بيتكلم (matte tracking)
5. ترجمة عربية على الشاشة
6. Silence trimming, measured audio cleanup + loudness master, measured
   lighting correction, speaker reframe/zoom, Arabic captions
