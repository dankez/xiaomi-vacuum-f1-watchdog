#!/usr/bin/env python3
"""
Build Hybrid F1 Voice Pack (.pkg) for rockrobo.vacuum.v1:
- Start, Resume, and Lifted/Error2: Original denoised Stevo Eisele (& Toto Wolff) commentary!
- All other viral F1 quotes: Expressive neural AI voices (edge-tts) with per-emotion
  pitch & rate tuning + crisp F1 team radio beep prefix.
"""
import asyncio
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import edge_tts

CLIPS_DIR = os.path.expanduser("~/xiaomi-vacuum/f1_clips")
OUT_PKG = os.path.expanduser("~/xiaomi-vacuum/f1_pack.pkg")
CCRYPT = os.path.expanduser("~/xiaomi-vacuum/bin/ccrypt")
RNNOISE_MODEL = os.path.expanduser("~/xiaomi-vacuum/bin/sh.rnnn")

# Original denoised commentary clips: clip_id -> (source_wav, start_sec, end_sec, post_trim_start)
ORIGINAL_CLIPS = {
    "eisele_start": ("eisele_audi.wav", 12.2, 17.3, 0.45),           # "Cervene svetla zhasli a mame odstartovane!"
    "eisele_resume": ("eisele_abudhabi_full.wav", 41.3, 46.9, 0.5),  # "Max Verstappen to tam pustil! Neuveritelny moment!"
    "toto_eisele": ("eisele_abudhabi_full.wav", 65.4, 70.8, 0.5),    # "No Mikey no... Zatial co Toto Wolff vyplakava!"
}

# Expressive neural voices
V_SK = "sk-SK-LukasNeural"
V_ANDREW = "en-US-AndrewMultilingualNeural"
V_BRIAN = "en-US-BrianMultilingualNeural"
V_RYAN = "en-GB-RyanNeural"

# AI-synthesized F1 quotes with emotion via voice, rate, and pitch:
# clip_id -> (voice, rate, pitch, text, add_beep)
AI_PHRASES = {
    "leclerc_inchident": (V_ANDREW, "+2%", "+1Hz", "Nothing... just an inchident on the race.", True),
    "leclerc_stupid": (V_ANDREW, "-6%", "-4Hz", "I am stupid. I am... stupid!", True),
    "alonso_gp2": (V_BRIAN, "+14%", "+7Hz", "GP2 engine! GP2! Argh!", True),
    "alonso_nopower": (V_BRIAN, "+8%", "+4Hz", "No power! No power! The engine feels much slower than before!", True),
    "alonso_karma": (V_ANDREW, "-4%", "-2Hz", "Karma! Pure karma.", True),
    "kimi_leave": (V_RYAN, "+8%", "-2Hz", "Leave me alone! I know what I am doing!", True),
    "kimi_gloves": (V_RYAN, "+15%", "+6Hz", "Gloves and steering wheel! Hey! Hey! Give it to me!", True),
    "kimi_bwoah": (V_BRIAN, "-10%", "-6Hz", "Bwoah... yeah, I am over here.", True),
    "box_box": (V_RYAN, "+10%", "+4Hz", "Box, box! Box, box!", True),
    "hamilton_tyres": (V_ANDREW, "+10%", "+5Hz", "Bono! My tyres are gone! Box, box!", True),
    "verstappen_lovely": (V_ANDREW, "+10%", "+6Hz", "Haha, YES! Simply, simply lovely!", True),
    "sainz_smooth": (V_BRIAN, "-6%", "-2Hz", "Smooooth operator! Smooth operator!", True),
    "hammertime": (V_RYAN, "+12%", "+5Hz", "Lewis! It's hammertime! Push now!", True),
    "we_are_checking": (V_RYAN, "-8%", "-3Hz", "Copy... we are checking. We are checking.", True),
    "bin_in_ok": (V_SK, "+10%", "+4Hz", "Pit stop hotový! Môžeme vyraziť!", True),
}

# Map every rockrobo.vacuum.v1 wav filename to either ORIGINAL_CLIPS or AI_PHRASES
VACUUM_MAP = {
    "start": "eisele_start",
    "start_clean": "eisele_start",
    "startup": "eisele_start",
    "resume": "eisele_resume",
    "resume_clean": "eisele_resume",
    "resume_zone": "hammertime",
    "resume_spot": "hammertime",
    "resume_home": "box_box",
    "pause": "kimi_leave",
    "stop": "kimi_leave",
    "home": "box_box",
    "charging": "verstappen_lovely",
    "clean_finish": "sainz_smooth",
    "finish": "sainz_smooth",
    "finish_clean": "sainz_smooth",
    "findme": "kimi_bwoah",
    "spot": "hammertime",
    "spot_start": "hammertime",
    "zone": "hammertime",
    "zone_start": "hammertime",
    "low_power": "hamilton_tyres",
    "low_power_back": "hamilton_tyres",
    "low_power_shutdown": "alonso_nopower",
    "shutdown": "alonso_nopower",
    "bin_out": "kimi_gloves",
    "bin_in": "bin_in_ok",
    "no_dustbin": "kimi_gloves",
    "back_dock_failed": "we_are_checking",
    "dock_not_found": "we_are_checking",
    "back_dock_nearby": "box_box",
    "relocating": "we_are_checking",
    "relocate_failed": "we_are_checking",
    "remote": "hammertime",
    "remote_complete": "sainz_smooth",
    "goto_target": "hammertime",
    "goto_complete": "verstappen_lovely",
    "goto_failed": "leclerc_stupid",
    "wifi_reset": "we_are_checking",
    "power_off_rejected": "kimi_leave",
    "sys_upd_start": "we_are_checking",
    "sys_upd_done": "verstappen_lovely",
    # Errors
    "error1": "we_are_checking",
    "error2": "toto_eisele",
    "error3": "toto_eisele",
    "error4": "toto_eisele",
    "error5": "leclerc_inchident",   # Main brush sensor
    "error6": "alonso_gp2",
    "error7": "hamilton_tyres",
    "error8": "leclerc_stupid",
    "error9": "kimi_gloves",
    "error10": "alonso_gp2",
    "error11": "we_are_checking",
    "error12": "alonso_nopower",
    "error13": "alonso_karma",
    "error14": "alonso_nopower",
    "error15": "we_are_checking",
    "error16": "toto_eisele",
    "error17": "alonso_gp2",
    "error18": "alonso_gp2",
    "error19": "alonso_karma",
    "error20": "we_are_checking",
    "error21": "leclerc_stupid",
    "error22": "alonso_karma",
}


async def gen_tts(sem, text, voice, rate, pitch, mp3_path):
    async with sem:
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
                await comm.save(mp3_path)
                return
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(1.5)


def make_f1_beep(beep_wav):
    """Synthesize a crisp 0.22s F1 team radio double-beep."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "sine=frequency=1480:duration=0.09",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=0.04",
            "-f", "lavfi", "-i", "sine=frequency=1975:duration=0.09",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=0.08",
            "-filter_complex", "[0:a][1:a][2:a][3:a]concat=n=4:v=0:a=1,volume=-6dB",
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", beep_wav,
        ],
        check=True,
    )


async def build():
    with tempfile.TemporaryDirectory() as tmp:
        proc_dir = os.path.join(tmp, "proc")
        os.makedirs(proc_dir)

        processed = {}

        # 1. Process original denoised commentary clips (Stevo Eisele + Toto)
        orig_af = (
            f"highpass=f=180,lowpass=f=6500,"
            f"arnndn=m={RNNOISE_MODEL}:mix=0.90,"
            f"afftdn=nf=-22,"
            f"equalizer=f=2800:t=q:w=1.2:g=4.5,"
            f"equalizer=f=1200:t=q:w=1.5:g=2,"
            f"acompressor=threshold=-20dB:ratio=3:attack=5:release=60,"
            f"loudnorm=I=-12:TP=-1.0:LRA=6,"
            f"alimiter=limit=0.96"
        )
        for clip_id, (src_name, ss, to, post_trim) in ORIGINAL_CLIPS.items():
            out_wav = os.path.join(proc_dir, f"{clip_id}.wav")
            src_path = os.path.join(CLIPS_DIR, src_name)
            # Feed extra lead-in into RNNoise so it adapts before speech starts, then trim lead-in cleanly
            af = f"highpass=f=180,lowpass=f=6500,arnndn=m={RNNOISE_MODEL}:mix=0.90,afftdn=nf=-22,atrim=start={post_trim},asetpts=PTS-STARTPTS,equalizer=f=2800:t=q:w=1.2:g=4.5,equalizer=f=1200:t=q:w=1.5:g=2,acompressor=threshold=-20dB:ratio=3:attack=5:release=60,loudnorm=I=-12:TP=-1.0:LRA=6,alimiter=limit=0.96"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-ss", str(ss), "-to", str(to), "-i", src_path,
                    "-af", af, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                    out_wav,
                ],
                check=True,
            )
            processed[clip_id] = out_wav

        # 2. Generate crisp F1 radio beep
        beep_wav = os.path.join(tmp, "beep.wav")
        make_f1_beep(beep_wav)

        # 3. Synthesize expressive AI F1 quotes
        sem = asyncio.Semaphore(3)
        tasks = []
        mp3_map = {}
        for clip_id, (voice, rate, pitch, text, _) in AI_PHRASES.items():
            mp3 = os.path.join(tmp, f"{clip_id}.mp3")
            mp3_map[clip_id] = mp3
            tasks.append(gen_tts(sem, text, voice, rate, pitch, mp3))
        print(f"Generujem {len(tasks)} expresívnych AI F1 hlášok + {len(ORIGINAL_CLIPS)} orig. Eisele...", flush=True)
        await asyncio.gather(*tasks)

        for clip_id, (_, _, _, _, add_beep) in AI_PHRASES.items():
            out_wav = os.path.join(proc_dir, f"{clip_id}.wav")
            speech_wav = os.path.join(tmp, f"{clip_id}_speech.wav")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error", "-i", mp3_map[clip_id],
                    "-af", "highpass=f=120,equalizer=f=2800:t=q:w=1.2:g=3,loudnorm=I=-12:TP=-1.0:LRA=6,volume=2dB,alimiter=limit=0.96",
                    "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", speech_wav,
                ],
                check=True,
            )
            if add_beep:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-i", beep_wav, "-i", speech_wav,
                        "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", out_wav,
                    ],
                    check=True,
                )
            else:
                shutil.copy(speech_wav, out_wav)
            processed[clip_id] = out_wav

        tar_path = os.path.join(tmp, "f1_pack.tar.gz")
        with tarfile.open(tar_path, "w:gz") as tar:
            for vac_name, clip_id in VACUUM_MAP.items():
                tar.add(processed[clip_id], arcname=f"{vac_name}.wav")

        subprocess.run([CCRYPT, "-e", "-K", "r0ckrobo#23456", tar_path], check=True)
        shutil.move(tar_path + ".cpt", OUT_PKG)

        md5 = hashlib.md5(open(OUT_PKG, "rb").read()).hexdigest()
        size = os.path.getsize(OUT_PKG)
        print(f"OK: {OUT_PKG} ({size} B), MD5={md5}, files={len(VACUUM_MAP)}")


if __name__ == "__main__":
    asyncio.run(build())
