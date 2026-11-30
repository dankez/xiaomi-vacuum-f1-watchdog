# Xiaomi Mi Robot Vacuum (`rockrobo.vacuum.v1`) — 24/7 Watchdog & F1 / SK Voice Packs

Lokálne ovládanie, 24/7 watchdog proti falošným chybám hlavnej kefy (**Error 5**) a generátor vlastných hlasových balíčkov (originálne **F1 / Števo Eisele** hlášky + vtipný slovenský TTS hlas) pre vysávač **Xiaomi Mi Robot Vacuum 1. generácie (`rockrobo.vacuum.v1`)** bez potreby flashovania firmvéru.

## Funkcie

- **24/7 tichý watchdog (`daemon`)**:
  - Sám vysávač nikdy nespustí.
  - Len čo spustíš vysávanie (tlačidlom na vysávači, v Mi Home alebo cez CLI), nastaví sací výkon na **100 %**.
  - Ak vysávač zastaví kvôli chybnému senzoru hlavnej kefy (`error_code == 5`), po 2 sekundách ho automaticky reštartuje.
  - Rešpektuje ručnú pauzu (bez chyby), návrat do docku a nízku batériu (≤ 15 %).
  - Voliteľne automaticky dohladá novú IP vysávača v LAN, ak ju DHCP zmení (`VACUUM_DEV_ID`).
- **Jednorazový watchdog (`watchdog`) & CLI ovládanie (`./vac`)**:
  - `status`, `start`, `stop`, `home`, `find`, `max`, `watchdog`, `daemon`.
- **Vlastné hlasové balíčky (`.pkg`) cez LAN bez rootu a bez flashu**:
  - `build_f1_voicepack.py` — **F1 originálne hlasy** (Števo Eisele štart s pípnutiami červených svetiel + virálne F1 team radios).
  - `build_voicepack.py` — **Vtipný slovenský hlas** generovaný cez `edge-tts` (`sk-SK-LukasNeural`, zosilnený o `+7 dB`).
  - `install_voicepack.py` — spustí dočasný lokálny HTTP server, nahrá `.pkg` do vysávača cez MiIO `install_sound`, nastaví hlasitosť na 100 % a spustí testovací `find()`.

## F1 Voice Pack — mapovanie hlášok

| Udalosť vysávača | Hlas | Hláška |
|---|---|---|
| Štart (`start`, `startup`) | **Števo Eisele** | *„Červené svetlá zhasli a máme odštartované!“* (+ F1 pípnutia svetiel) |
| Pokračovanie (`resume_clean`) | **Max Verstappen** | *„YES! Haha!“* |
| Chyba 5 – hlavná kefa (`error5`) | **Charles Leclerc** | *„Nothing, just an inchident on the race.“* |
| Zaseknutý (`error8`) | **Charles Leclerc** | *„I am stupid.“* |
| Zdvihnutý zo zeme (`error2`, `error3`) | **Toto Wolff** | *„No Michael, no, no Michael, that was so not right!“* |
| Bočná kefa / filter / motor (`error6`, `error10`, `error18`) | **Fernando Alonso** | *„GP2 engine! GP2! Argh!“* |
| Pauza (`pause`, `stop`) | **Kimi Räikkönen** | *„Leave me alone, I know what to do!“* |
| Vybratá / chýbajúca nádoba (`bin_out`, `error9`) | **Kimi Räikkönen** | *„Gloves and steering wheel! Hey, give it to me!“* |
| Návrat do docku (`home`) | **F1 Team Radio** | *„Box, box!“* |
| Nízka batéria (`low_power_back`) | **Mercedes Radio** | *„Box, box! In, in, in, in, in!“* |
| Nabíjanie (`charging`) | **Max Verstappen** | *„That is simply lovely! Simply, simply lovely!“* |
| Hotovo (`clean_finish`) | **Carlos Sainz** | *„Smooth operatooor!“* |
| Bodové / zóna (`spot`, `zone`) | **Bono (Mercedes)** | *„Lewis, it's hammertime!“* |
| Stratil sa / hľadá pozíciu (`relocating`, `back_dock_failed`) | **Ferrari Radio** | *„We are checking...“* |
| Hľadanie (`findme`) | **F1** | F1 Team Radio pípnutie |

## Požiadavky

- Linux + `python3` (3.10+)
- `ffmpeg` (konverzia a normalizácia audia na 16 kHz mono PCM WAV)
- `ccrypt` (šifrovanie `.tar.gz` hlasového balíčka kľúčom `r0ckrobo#23456` — systémový alebo v `./bin/ccrypt`)
- 32-znakový **MiIO token** vysávača (napr. cez [Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor))

## Inštalácia

```bash
git clone https://github.com/dankez/xiaomi-vacuum-f1-watchdog.git ~/xiaomi-vacuum
cd ~/xiaomi-vacuum

python3 -m venv venv
./venv/bin/pip install -r requirements.txt

cp config.env.example config.env
chmod 600 config.env
# Uprav config.env a doplň VACUUM_IP a VACUUM_TOKEN
```

## Použitie

```bash
./vac status      # stav, batéria, výkon, chyba
./vac start       # spustí vysávanie na 100 %
./vac stop        # pauza
./vac home        # návrat do docku
./vac find        # vysávač sa ozve
./vac watchdog    # jednorazový štart + auto-reštart pri chybe kefy
```

### 24/7 systemd user služba

```bash
mkdir -p ~/.config/systemd/user
cp xiaomi-vacuum-watchdog.service.example ~/.config/systemd/user/xiaomi-vacuum-watchdog.service
systemctl --user daemon-reload
systemctl --user enable --now xiaomi-vacuum-watchdog.service

# Živý log:
journalctl --user -u xiaomi-vacuum-watchdog -f
```

### Generovanie a inštalácia voice packov

**Vtipný slovenský TTS balíček:**
```bash
./venv/bin/python build_voicepack.py
./venv/bin/python install_voicepack.py sk_vtipny.pkg --sid 10002 --volume 100
```

**F1 balíček (originálne hlasy):**
1. Ulož zdrojové `.wav` klipy do `./f1_clips/` (názvy súborov podľa `SOURCES` v `build_f1_voicepack.py`).
2. Zostav a nahrávaj:
```bash
./venv/bin/python build_f1_voicepack.py
./venv/bin/python install_voicepack.py f1_pack.pkg --sid 10003 --volume 100
```

## Poznámka k súkromiu a licencii

- `config.env` (s tvojím MiIO tokenom), stiahnuté audio klipy (`f1_clips/`) a vygenerované `.pkg` súbory sú v `.gitignore` a nie sú súčasťou repozitára.
- Určené pre osobné, nekomerčné použitie na vlastnom hardvéri.
