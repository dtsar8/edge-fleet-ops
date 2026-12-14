# A/B-Update mit Auto-Rollback

**Problem:** Ein Update auf dem Edge-Gerät darf nie „alles oder nichts"
sein. Schlägt ein neues Release beim Start fehl, muss das Gerät ohne
manuellen Eingriff auf die letzte funktionierende Version zurück —
sonst steht die Anwendung bis zum nächsten Vor-Ort-Einsatz.

**Lösung:** Klassisches A/B-Schema mit zwei Slots und Symlink-Umschaltung:

```
APP_ROOT/
  slots/a/   slots/b/     (zwei Release-Slots)
  current -> slots/<aktiv>
  .previous               (vorheriger Slot, nach erfolgreichem Deploy)
  heartbeat
```

- `deploy.sh <release>` kopiert das neue Release in den **inaktiven** Slot.
- Umschalten per atomarem Symlink-Rename (`mv -T`): Leser sehen immer
  einen vollständigen Zeiger, nie einen halben.
- Danach **Healthcheck auf das Herzstück**: läuft die App aus `current/`
  und ist der Heartbeat frisch (`healthcheck.sh` aus dem vorigen Baustein)?
- Ungesund innerhalb von `HEALTH_TIMEOUT_S` (Default 10 s) → **Rollback**:
  Symlink zurück auf den vorherigen Slot, Dienst neu starten, Exit 3.
  Gesund → `.previous` für den nächsten Rollback speichern.

Zwei Betriebsarten:

| Modus | Ohne `RESTART_SCRIPT` (Demo) | Mit `RESTART_SCRIPT` (Gerät) |
|---|---|---|
| Start nach Umschalten | `deploy.sh` startet die App selbst zum Prüfen und beendet sie danach | Das operator-seitig hinterlegte Skript startet den Dienst (z. B. `systemctl restart edge-dummy`) |
| Heartbeat | Datei-Env der Demo-App | Von der laufenden App fortgeschrieben |

## Dateien

| Datei | Inhalt |
|---|---|
| `deploy.sh` | Slot-Wechsel, Healthcheck, Rollback (Exit-Codes dokumentiert) |
| `tests/ab_deploy.bats` | bats-Tests: Umschalten, Rollback, Abbruch-Schutz, Erstdeploy |

## Geräte-Modus (echter Dienst)

Auf dem Gerät läuft der Dienst aus `current/` heraus. Dafür die
systemd-Unit so zeigen lassen und einen Neustart-Hook hinterlegen:

```ini
# edge-dummy.service (Auszug, anzupassen)
WorkingDirectory=/opt/edge-app/current
ExecStart=/usr/bin/python3 /opt/edge-app/current/dummy_inference.py --interval 5
Environment=HEARTBEAT_FILE=/opt/edge-app/heartbeat
```

```bash
#!/usr/bin/env bash   # /opt/edge-app/restart.sh (vom Operator gepflegt)
set -euo pipefail
systemctl restart edge-dummy
```

```bash
APP_ROOT=/opt/edge-app RESTART_SCRIPT=/opt/edge-app/restart.sh \
  bash deploy.sh /pfad/neues-release
```

`HEALTHCHECK_SCRIPT` zeigt per Default auf
`../healthcheck-device-recovery/healthcheck.sh` (relativ zu `deploy.sh`);
bei anderer Ablage per Env überschreiben. `DRY_RUN=1` zeigt nur den Plan,
ohne zu kopieren oder umzuschalten. Owner/On-Call: siehe `CODEOWNERS`
im Repo-Root.

**Manueller Rollback** (z. B. wenn `deploy.sh` gar nicht lief):

```bash
prev=$(cat /opt/edge-app/.previous)
ln -s "slots/$prev" /opt/edge-app/.current.tmp.$$
mv -Tf /opt/edge-app/.current.tmp.$$ /opt/edge-app/current
/opt/edge-app/restart.sh
```

**Wenn der Rollback selbst fehlschlägt:** Der Symlink zeigt dann zwar auf
den alten Slot, der laufende Prozess kann aber noch das neue Release sein.
Prüfen mit `readlink /opt/edge-app/current` und `systemctl status edge-dummy`,
dann Dienst manuell neu starten und `journalctl -u edge-dummy` sichten.

## Demo (lokal, ohne systemd)

Aus dem Verzeichnis `tasks/ab-update/` heraus ausführen (die `../`-Pfade
zeigen auf die Geschwister-Bausteine im Repo):

```bash
ROOT=/tmp/edge-demo; mkdir -p $ROOT/slots/a $ROOT/slots/b
cp ../systemd-watchdog/dummy_inference.py $ROOT/slots/a/
ln -s slots/a $ROOT/current
APP_ROOT=$ROOT bash deploy.sh ../systemd-watchdog   # gutes Release -> Slot B
readlink $ROOT/current                              # -> slots/b
APP_ROOT=$ROOT bash deploy.sh /pfad/zu/kaputtem-release   # -> Exit 3, Rollback auf B
```

## Test

```bash
bats tests/ab_deploy.bats       # 4 Tests mit Demo-Layout im Temp-Verzeichnis
shellcheck deploy.sh tests/ab_deploy.bats
```

## Grenzen (Limitations)

- Nur zwei Slots und keine Daten-/Config-Migration zwischen Releases.
- Getestet im Demo-Modus (Healthcheck gegen selbst gestartete App);
  der Geräte-Test mit echtem Dienst (`RESTART_SCRIPT` + systemd-Unit auf
  `current/` zeigend) steht aus.
- Rollback schaltet nur den Code um — persistente Daten des neuen Releases
  müssten separat versioniert werden.

---
🇬🇧 *A/B deployment with atomic symlink switch and automatic rollback when
the healthcheck fails. Demo-mode tested; on-device test with a service
restart hook still pending.*
