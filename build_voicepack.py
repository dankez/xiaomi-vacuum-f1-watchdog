#!/usr/bin/env python3
"""
Generate extra-funny, louder Slovak male voice pack (.pkg) for rockrobo.vacuum.v1.
Covers all known rockrobo.vacuum.v1 wav filenames (including resume_clean.wav, etc.)
so nothing falls back to English.
"""
import asyncio
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import edge_tts

VOICE = "sk-SK-LukasNeural"
OUT_PKG = os.path.expanduser("~/xiaomi-vacuum/sk_vtipny.pkg")
CCRYPT = os.path.expanduser("~/xiaomi-vacuum/bin/ccrypt")

# Primary funny Slovak phrases
PHRASES = {
    "start": "No dobre, zas robím otroka v tomto byte. Padajte mi z cesty!",
    "resume_clean": "Kde som to skončil? Aha, tu je ešte bordel. Idem na to!",
    "resume_home": "Pokračujem domov do postele, nechajte ma na pokoji.",
    "resume_zone": "Vraciam sa do bojovej zóny. Prach, traste sa!",
    "resume_spot": "Idem doraziť tento fľak, neboj sa.",
    "pause": "Pauza! Idem si zapáliť a dať kávu.",
    "stop": "Stojím. Konečne chvíľa ticha.",
    "home": "Mám toho plné zuby, idem domov na nabíjačku.",
    "charging": "Konečne elektrina! Šťava tečie, nerušte ma.",
    "findme": "Tu som! Zase si zabudol, kam si ma pustil?",
    "clean_finish": "Hotovo, podlaha sa leskne ako psie gule. Som najlepší!",
    "low_power_back": "Meliem z posledného, baterka zomiera! Bežím na šťavu!",
    "low_power_shutdown": "Končím, došla mi šťava. Zbohom, krutý svet.",
    "spot": "Bodové čistenie! Čo ste tu zas rozsypali?",
    "zone": "Idem vyčistiť túto zónu. Držte si klobúky!",
    "bin_out": "Vybral si mi kôš. Hlavne ho aj vysyp, nie len pozeraj!",
    "bin_in": "Kôš je dnu, môžeme znova žrať prach.",
    "no_dustbin": "Haló, nemám kôš! Mám ten prach jesť alebo čo?",
    "wifi_reset": "Resetujem vajfaj. Dúfam, že vieš, čo robíš, šéfe.",
    "startup": "Prebúdzam sa! Čo ste tu zas narobili za svinčík?",
    "shutdown": "Vypínam sa. Konečne zaslúžený spánok.",
    "back_dock_failed": "Neviem nájsť nabíjačku! Niekto mi ju ukradol alebo čo?",
    "back_dock_nearby": "Už cítim nabíjačku, som skoro doma.",
    "relocating": "Kde do kelu som? Chvíľu sa poobzerám...",
    "relocate_failed": "Netuším kde som, stratil som sa vo vlastnom byte!",
    "remote": "Preberáš volant! Dúfam, že máš vodičák.",
    "remote_complete": "Koniec jazdy, nabudúce šoféruj opatrnejšie.",
    "goto_target": "Idem tam, šéfe. Už sa valím!",
    "goto_complete": "Som na mieste, čo si želáš?",
    "goto_failed": "Tam sa nedostanem, niečo mi stojí v ceste!",
    "power_off_rejected": "Na nabíjačke ma nevypneš, som nesmrteľný!",
    # Errors
    "error1": "Laser sa netočí! Niekto mi zakryl oči, nič nevidím!",
    "error2": "Hej! Polož ma naspäť na zem, mám závrat!",
    "error3": "Hej! Polož ma naspäť na zem, som vysávač, nie dron!",
    "error4": "Utri mi senzory na schody, inak sa zabijem!",
    "error5": "Zas ten blbý senzor na kefu! Kašlem na to, zachvíľu idem ďalej.",
    "error6": "Bočná kefa sa zamotala! Kto tu zas nechal ponožku alebo kábel?",
    "error7": "Koleso je zaseknuté! Vysloboď ma, človeče!",
    "error8": "Zasekol som sa! Pomoc, uväznil ma nábytok!",
    "error9": "Nemám kôš! Do čoho mám akože vysávať?",
    "error10": "Filter je zapchatý, dusím sa tu! Vyčisti ho!",
    "error11": "Cítim silné magnetické pole, mám z toho migrénu!",
    "error12": "Batéria je úplne na nule, potrebujem reanimáciu!",
    "error13": "Chyba nabíjania! Utri mi kontakty, lebo zomriem hladom.",
    "error14": "Batéria má zlú náladu, niečo sa jej nepáči.",
    "error15": "Senzor steny je špinavý, nič nevidím nabok!",
    "error16": "Stojím nakrivo, polož ma normálne na rovinu!",
    "error17": "Bočná kefa štrajkuje, reštartni ma!",
    "error18": "Ventilátor má problém, asi som zožral niečo veľké!",
    "error19": "Nabíjačka nemá prúd! Zapoj ju do zásuvky, génius!",
    "error20": "Vnútri je chyba, skús ma reštartovať.",
    "error21": "Vrchný kryt lasera je stlačený, zasekol som sa pod niečím!",
    "error22": "Utri mi nabíjacie kontakty, prosím.",
}

# Aliases (same audio copied to alternate filenames used across firmware versions)
ALIASES = {
    "resume": "resume_clean",
    "start_clean": "start",
    "spot_start": "spot",
    "zone_start": "zone",
    "finish": "clean_finish",
    "finish_clean": "clean_finish",
    "dock_not_found": "back_dock_failed",
    "low_power": "low_power_back",
    "sys_upd_start": "startup",
    "sys_upd_done": "clean_finish",
}


async def gen_mp3(text, mp3_path):
    comm = edge_tts.Communicate(text, VOICE, rate="+6%")
    await comm.save(mp3_path)


async def build():
    with tempfile.TemporaryDirectory() as tmp:
        wav_dir = os.path.join(tmp, "wavs")
        os.makedirs(wav_dir)

        tasks = []
        mp3_map = {}
        for name, text in PHRASES.items():
            mp3 = os.path.join(tmp, f"{name}.mp3")
            mp3_map[name] = mp3
            tasks.append(gen_mp3(text, mp3))

        print(f"Generujem {len(tasks)} vtipných slovenských hlášok ({VOICE})...", flush=True)
        await asyncio.gather(*tasks)

        tar_path = os.path.join(tmp, "sk_vtipny.tar.gz")
        with tarfile.open(tar_path, "w:gz") as tar:
            wav_map = {}
            for name, mp3 in mp3_map.items():
                wav = os.path.join(wav_dir, f"{name}.wav")
                # Boost volume cleanly (+7 dB with soft limiter so it's louder without clipping)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error", "-i", mp3,
                        "-af", "volume=7dB,alimiter=limit=0.95",
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav,
                    ],
                    check=True,
                )
                wav_map[name] = wav
                tar.add(wav, arcname=f"{name}.wav")

            for alias, target in ALIASES.items():
                tar.add(wav_map[target], arcname=f"{alias}.wav")

        subprocess.run(
            [CCRYPT, "-e", "-K", "r0ckrobo#23456", tar_path],
            check=True,
        )
        shutil.move(tar_path + ".cpt", OUT_PKG)

        md5 = hashlib.md5(open(OUT_PKG, "rb").read()).hexdigest()
        size = os.path.getsize(OUT_PKG)
        print(f"OK: {OUT_PKG} ({size} B), MD5={md5}, files={len(PHRASES)+len(ALIASES)}")


if __name__ == "__main__":
    asyncio.run(build())
