#!/usr/bin/env python3
"""
Build F1 Original Voices pack (.pkg) for rockrobo.vacuum.v1.
Features Stevo Eisele ("Cervene svetla zhasli a mame odstartovane!") + iconic F1 team radios.
"""
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile

CLIPS_DIR = os.path.expanduser("~/xiaomi-vacuum/f1_clips")
OUT_PKG = os.path.expanduser("~/xiaomi-vacuum/f1_pack.pkg")
CCRYPT = os.path.expanduser("~/xiaomi-vacuum/bin/ccrypt")
RNNOISE_MODEL = os.path.expanduser("~/xiaomi-vacuum/bin/sh.rnnn")

# Mapping: clip_id -> (source_wav, start_sec, end_sec)  (None = full clip)
SOURCES = {
    "eisele_start": ("eisele_audi.wav", 13.5, 17.3),
    "verstappen_yes": ("verstappen_lovely.wav", 1.8, 4.4),
    "verstappen_lovely": ("verstappen_lovely.wav", 6.2, 11.4),
    "leclerc_inchident": ("leclerc_inchident.wav", 17.0, 19.6),
    "leclerc_stupid": ("leclerc_stupid.wav", 0.0, 4.8),
    "toto_michael": ("toto_michael.wav", 0.0, 5.8),
    "alonso_gp2": ("alonso_gp2.wav", 0.0, 6.2),
    "alonso_giveup": ("alonso_giveup.wav", 0.0, 6.8),
    "alonso_karma": ("alonso_karma.wav", 0.0, 5.3),
    "kimi_gloves": ("kimi_gloves.wav", 0.0, 12.8),
    "kimi_leave": ("kimi_leave.wav", 0.0, 7.8),
    "box_box": ("box_box2.wav", 0.0, 4.3),
    "in_in_in": ("f1_in_in_in.wav", 0.4, 7.2),
    "sainz_smooth": ("sainz_smooth.wav", 1.5, 6.2),
    "hammertime": ("hammertime.wav", 2.5, 5.0),
    "we_are_checking": ("we_are_checking.wav", 0.0, 4.0),
    "f1_beep": ("f1_beep.wav", 0.0, 4.5),
}

# Map every rockrobo.vacuum.v1 wav filename to one of the F1 clips above
VACUUM_MAP = {
    "start": "eisele_start",
    "start_clean": "eisele_start",
    "resume": "verstappen_yes",
    "resume_clean": "verstappen_yes",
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
    "findme": "f1_beep",
    "spot": "hammertime",
    "spot_start": "hammertime",
    "zone": "hammertime",
    "zone_start": "hammertime",
    "low_power": "in_in_in",
    "low_power_back": "in_in_in",
    "low_power_shutdown": "alonso_giveup",
    "shutdown": "alonso_giveup",
    "startup": "eisele_start",
    "bin_out": "kimi_gloves",
    "bin_in": "verstappen_yes",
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
    "error5": "leclerc_inchident",   # Main brush sensor -> "Nothing, just an inchident on the race."
    "error6": "alonso_gp2",
    "error7": "in_in_in",
    "error8": "leclerc_stupid",      # Stuck -> "I am stupid."
    "error9": "kimi_gloves",         # Missing dustbin -> "Gloves and steering wheel!"
    "error10": "alonso_gp2",
    "error11": "we_are_checking",
    "error12": "alonso_giveup",
    "error13": "alonso_karma",
    "error14": "alonso_giveup",
    "error15": "we_are_checking",
    "error16": "toto_michael",
    "error17": "alonso_gp2",
    "error18": "alonso_gp2",
    "error19": "alonso_karma",
    "error20": "we_are_checking",
    "error21": "leclerc_stupid",
    "error22": "alonso_karma",
}


def build():
    with tempfile.TemporaryDirectory() as tmp:
        proc_dir = os.path.join(tmp, "proc")
        os.makedirs(proc_dir)

        processed = {}
        for clip_id, (src_name, ss, to) in SOURCES.items():
            src_path = os.path.join(CLIPS_DIR, src_name)
            out_wav = os.path.join(proc_dir, f"{clip_id}.wav")
            cmd = ["ffmpeg", "-y", "-loglevel", "error"]
            if ss is not None:
                cmd += ["-ss", str(ss)]
            if to is not None:
                cmd += ["-to", str(to)]
            if clip_id == "f1_beep":
                # Keep pure F1 radio beep intact without speech-only denoiser
                af = "loudnorm=I=-12:TP=-1.0:LRA=6,alimiter=limit=0.96"
            else:
                # Neural RNNoise background removal + speech clarity EQ for vacuum speaker
                af = (
                    f"highpass=f=180,lowpass=f=6500,"
                    f"arnndn=m={RNNOISE_MODEL}:mix=0.92,"
                    f"afftdn=nf=-22,"
                    f"equalizer=f=2800:t=q:w=1.2:g=4.5,"
                    f"equalizer=f=1200:t=q:w=1.5:g=2,"
                    f"acompressor=threshold=-20dB:ratio=3:attack=5:release=60,"
                    f"loudnorm=I=-12:TP=-1.0:LRA=6,"
                    f"alimiter=limit=0.96"
                )
            cmd += [
                "-i", src_path,
                "-af", af,
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                out_wav,
            ]
            subprocess.run(cmd, check=True)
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
    build()
