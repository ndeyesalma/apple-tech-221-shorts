import json, os, subprocess, sys

job = sys.argv[1]
d = f"jobs/{job}"
meta = json.load(open(f"{d}/meta.json", encoding="utf-8"))
voice = meta.get("voice", "fr-FR-DeniseNeural")

# 1. Voix off gratuite (Edge TTS) + sous-titres
open(f"{d}/script.txt", "w", encoding="utf-8").write(meta["script"])
subprocess.run([
    "edge-tts", "--voice", voice, "--file", f"{d}/script.txt",
    "--write-media", f"{d}/voice.mp3", "--write-subtitles", f"{d}/subs.srt",
], check=True)

# 2. Duree de la voix
dur = float(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "format=duration",
    "-of", "default=nw=1:nk=1", f"{d}/voice.mp3"]).decode().strip())
dur = min(dur + 0.6, 59.0)

# 3. Images (jpg/png/webp) triees par nom
imgs = sorted(f for f in os.listdir(d) if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
if not imgs:
    sys.exit("Aucune image dans " + d)
n = len(imgs)
per = dur / n
frames = max(int(per * 30), 30)

cmd = ["ffmpeg", "-y"]
for f in imgs:
    cmd += ["-i", f"{d}/{f}"]
cmd += ["-i", f"{d}/voice.mp3"]
parts = []
for i in range(n):
    parts.append(
        f"[{i}:v]scale=1188:2112:force_original_aspect_ratio=increase,crop=1188:2112,"
        f"zoompan=z='min(zoom+0.0007,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s=1080x1920:fps=30,setsar=1[v{i}]")
concat_in = "".join(f"[v{i}]" for i in range(n))
style = "FontName=DejaVu Sans,Bold=1,FontSize=14,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Alignment=2,MarginV=260"
parts.append(f"{concat_in}concat=n={n}:v=1:a=0[vc]")
parts.append(f"[vc]subtitles={d}/subs.srt:force_style='{style}'[vout]")
cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-map", f"{n}:a",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.2f}", "-movflags", "+faststart",
        f"out/{job}.mp4"]
os.makedirs("out", exist_ok=True)
subprocess.run(cmd, check=True)
print("OK", f"out/{job}.mp4")
