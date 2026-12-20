import json, os, re, shutil, subprocess, sys, time

FFMPEG = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg") or "ffmpeg"
job = sys.argv[1]
d = f"jobs/{job}"
meta = json.load(open(f"{d}/meta.json", encoding="utf-8"))
voice = meta.get("voice", "fr-FR-DeniseNeural")
text = re.sub(r"\s+", " ", meta["script"]).strip()
mp3 = f"{d}/voice.mp3"


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print("ERREUR commande:", " ".join(cmd)[:300])
        print((p.stdout or "")[-1500:])
        print((p.stderr or "")[-3000:])
        raise SystemExit(1)
    return p


# 1. Voix off : Edge TTS (3 essais), sinon Google TTS gratuit en secours
def tts():
    open(f"{d}/script.txt", "w", encoding="utf-8").write(text)
    for i in range(3):
        p = subprocess.run([sys.executable, "-m", "edge_tts", "--voice", voice, "--file", f"{d}/script.txt",
                            "--write-media", mp3], capture_output=True, text=True)
        if p.returncode == 0 and os.path.exists(mp3) and os.path.getsize(mp3) > 1000:
            print("Voix: Edge TTS")
            return
        print("Edge TTS essai", i + 1, "echec:", (p.stderr or "")[-300:])
        time.sleep(3)
    from gtts import gTTS
    gTTS(text, lang="fr").save(mp3)
    print("Voix: Google TTS (secours)")


tts()


# 2. Duree de la voix (lue via ffmpeg)
def duration(path):
    p = subprocess.run([FFMPEG, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", p.stderr)
    if not m:
        raise SystemExit("Duree illisible: " + p.stderr[-500:])
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


voice_dur = duration(mp3)
dur = min(voice_dur + 0.6, 59.0)
print("Duree voix", voice_dur, "video", dur)


# 3. Sous-titres generes (blocs de ~4 mots, temps proportionnel aux lettres)
def ts(t):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


words = text.split()
chunks = [" ".join(words[i:i + 4]) for i in range(0, len(words), 4)]
total = sum(len(c) for c in chunks) or 1
t = 0.0
srt = []
for i, c in enumerate(chunks, 1):
    span = voice_dur * len(c) / total
    srt.append(f"{i}\n{ts(t)} --> {ts(t + span)}\n{c}\n")
    t += span
open(f"{d}/subs.srt", "w", encoding="utf-8").write("\n".join(srt))

# 4. Montage FFmpeg : images + zoom lent + sous-titres + voix
imgs = sorted(f for f in os.listdir(d) if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
if not imgs:
    sys.exit("Aucune image dans " + d)
n = len(imgs)
frames = max(int(dur / n * 30) + 1, 30)

cmd = [FFMPEG, "-y"]
for f in imgs:
    cmd += ["-i", f"{d}/{f}"]
cmd += ["-i", mp3]
parts = []
for i in range(n):
    parts.append(
        f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"zoompan=z='min(zoom+0.0008,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s=1080x1920:fps=30,setsar=1,format=yuv420p[v{i}]")
concat_in = "".join(f"[v{i}]" for i in range(n))
style = ("FontName=DejaVu Sans,Bold=1,FontSize=16,PrimaryColour=&H00FFFFFF,"
         "OutlineColour=&H00000000,BorderStyle=1,Outline=3,Alignment=2,MarginV=260")
os.makedirs("out", exist_ok=True)


def build(with_subs):
    fc = list(parts)
    if with_subs:
        fc.append(f"{concat_in}concat=n={n}:v=1:a=0[vc]")
        fc.append(f"[vc]subtitles={d}/subs.srt:force_style='{style}'[vout]")
    else:
        fc.append(f"{concat_in}concat=n={n}:v=1:a=0[vout]")
    c = cmd + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", f"{n}:a",
               "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "30",
               "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.2f}", "-movflags", "+faststart",
               f"out/{job}.mp4"]
    run(c)


try:
    build(True)
except SystemExit:
    print("Retry sans sous-titres incrustes")
    build(False)
print("OK", f"out/{job}.mp4", os.path.getsize(f"out/{job}.mp4"))
