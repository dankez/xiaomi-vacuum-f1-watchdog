#!/usr/bin/env python3
"""
Build Hybrid F1 Voice Pack (.pkg) for rockrobo.vacuum.v1:
- Start: Original denoised Stevo Eisele ("Cervene svetla zhasli a mame odstartovane!")
- All other F1 viral quotes: Crystal-clear neural AI voices (edge-tts) for maximum
  intelligibility on the vacuum speaker, with clean F1 radio beep prefix.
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

# Neural voices for variety & clarity
V_SK = "sk-SK-LukasNeural"
V_UK1 = "en-GB-RyanNeural"
V_UK2 = "en-GB-RyanNeural"
V_US = "en-US-GuyNeural"
V_AU = "en-US-ChristopherNeural"

# AI-synthesized crystal-clear F1 quotes: clip_id -> (voice, rate, text, add_beep)
AI_PHRASES = {
    "sc_restart": (V_SK, "+8%", "Safety car mieri do boxov! A máme reštart!", True),
    "leclerc_inchident": (V_UK1, "+2%", "Nothing, just an inchident on the race.", True),
    "leclerc_stupid": (V_UK1, "+0%", "I am stupid. I am stupid.", True),
    "toto_michael": (V_US, "+8%", "No Michael, no, no Michael! That was so not right!", True),
    "alonso_gp2": (V_US, "+5%", "GP2 engine! GP2! Argh!", True),
    "alonso_nopower": (V_US, "+3%", "No power! No power! Engine feels much slower than before.", True),
    "alonso_karma": (V_US, "+2%", "Karma! Pure karma.", True),
    "kimi_leave": (V_UK2, "+2%", "Leave me alone, I know what I am doing!", True),
    "kimi_gloves": (V_UK2, "+8%", "Gloves and steering wheel! Hey! Hey! Give it to me!", True),
    "kimi_bwoah": (V_UK2, "+0%", "Bwoah. Here I am.", True),
    "box_box": (V_UK1, "+5%", "Box, box! Box, box!", True),
    "hamilton_tyres": (V_UK1, "+4%", "Bono, my tyres are gone! Box, box!", True),
    "verstappen_lovely": (V_AU, "+4%", "Haha, yes! Simply, simply lovely!", True),
    "sainz_smooth": (V_AU, "+0%", "Smooth operator! Smooth operator!", True),
    "hammertime": (V_UK1, "+6%", "Lewis, it's hammertime!", True),
    "we_are_checking": (V_UK2, "+0%", "Copy, we are checking. We are checking.", True),
    "bin_in_ok": (V_SK, "+6%", "Pit stop hotový, môžeme vyraziť!", True),
}

# Map every rockrobo.vacuum.v1 wav filename to either "eisele_start" or an AI_PHRASES key
VACUUM_MAP = {
    "start": "eisele_start",
    "start_clean": "eisele_start",
    "startup": "eisele_start",
    "resume": "sc_restart",
    "resume_clean": "sc_restart",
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
    "error2": "toto_michael",
    "error3": "toto_michael",
    "error4": "toto_michael",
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
    "error16": "toto_michael",
    "error17": "alonso_gp2",
    "error18": "alonso_gp2",
    "error19": "alonso_karma",
    "error20": "we_are_checking",
    "error21": "leclerc_stupid",
    "error22": "alonso_karma",
}


async def gen_tts(sem, text, voice, rate, mp3_path):
    async with sem:
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate)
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

        # 1. Process original Stevo Eisele start clip (denoised + clarity EQ)
        eisele_out = os.path.join(proc_dir, "eisele_start.wav")
        eisele_src = os.path.join(CLIPS_DIR, "eisele_audi.wav")
        eisele_af = (
            f"highpass=f=180,lowpass=f=6500,"
            f"arnndn=m={RNNOISE_MODEL}:mix=0.92,"
            f"afftdn=nf=-22,"
            f"equalizer=f=2800:t=q:w=1.2:g=4.5,"
            f"equalizer=f=1200:t=q:w=1.5:g=2,"
            f"acompressor=threshold=-20dB:ratio=3:attack=5:release=60,"
            f"loudnorm=I=-12:TP=-1.0:LRA=6,"
            f"alimiter=limit=0.96"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", "13.5", "-to", "17.3", "-i", eisele_src,
                "-af", eisele_af, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                eisele_out,
            ],
            check=True,
        )

        # 2. Generate crisp F1 radio beep
        beep_wav = os.path.join(tmp, "beep.wav")
        make_f1_beep(beep_wav)

        # 3. Synthesize all AI F1 quotes with concurrency limit
        sem = asyncio.Semaphore(3)
        tasks = []
        mp3_map = {}
        for clip_id, (voice, rate, text, _) in AI_PHRASES.items():
            mp3 = os.path.join(tmp, f"{clip_id}.mp3")
            mp3_map[clip_id] = mp3
            tasks.append(gen_tts(sem, text, voice, rate, mp3))
        print(f"Generujem {len(tasks)} čistých AI F1 hlášok...", flush=True)
        await asyncio.gather(*tasks)

        processed = {"eisele_start": eisele_out}
        for clip_id, (_, _, _, add_beep) in AI_PHRASES.items():
            out_wav = os.path.join(proc_dir, f"{clip_id}.wav")
            speech_wav = os.path.join(tmp, f"{clip_id}_speech.wav")
            # Crisp loud speech formatting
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
