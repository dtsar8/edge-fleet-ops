# Fleet-Rollout per Ansible (Simulation)

**Problem:** Ein Update muss nicht nur auf einem Gerät funktionieren,
sondern gleichartig auf der ganzen Flotte ankommen — und bei einem
kaputten Release auf **allen** Geräten gleichzeitig zurückrollen,
statt dass der Bediener von Gerät zu Gerät fährt.

**Lösung:** Ein Ansible-Playbook (`deploy.yml`) führt denselben
A/B-Mechanismus wie im ab-update-Baustein auf N Nodes aus:

1. Release in den inaktiven Slot kopieren (`slots/a|b`)
2. `current`-Symlink atomar umschalten
3. Dienst neu starten (Gerät: `restart_cmd`; Simulation: Demo-Start)
4. Heartbeat abwarten + `healthcheck.sh` prüfen
5. Bei Fehlschlag: **Rollback** auf den vorherigen Slot (inkl. erneutem
   Healthcheck), bevor der nächste Schritt passiert

`rollback.yml` schaltet manuell auf den in `.previous` gemerkten Slot
zurück (und tauscht `.previous`, sodass wieder vorwärts möglich ist).

## Simulation statt echter Geräte — und warum

Getestet wird mit `ansible_connection=local` gegen drei Node-Verzeichnisse
(je mit `slots/`, `current`, Heartbeat, PID-Datei). Dieselben Playbooks
laufen per SSH auf echten Geräten — das Inventory dafür liegt als
`inventory.example.ini` bei (Platzhalter-Adressen aus dem TEST-NET-Bereich).
Geräte-spezifisch bleiben nur `restart_cmd` (z. B. `systemctl restart
edge-dummy`) und der Heartbeat-Pfad der App.

Wichtig (im Test gefunden): Der alte Heartbeat wird erst **nach** dem
Stoppen des alten Prozesses gelöscht — sonst schreibt ein noch laufender
Alt-Prozess die Datei in der Restart-Lücke fort und ein kaputtes Release
sieht fälschlich gesund aus.

## Dateien

| Datei | Inhalt |
|---|---|
| `deploy.yml` | Rollout mit Healthcheck und Auto-Rollback (block/rescue) |
| `rollback.yml` | Manueller Rollback auf `.previous` |
| `tasks/start_app.yml` | Demo-Start der App aus `current/` (Kill alte PID → Heartbeat löschen → Start) |
| `inventory.example.ini` | SSH-Inventory für echte Geräte (Beispiel) |
| `requirements.txt` | `ansible-core` (Controller-Seite) |
| `tests/fleet.bats` | bats: Good-Deploy, Bad-Deploy-Rollback, manueller Rollback auf 3 Nodes |

## Ausführen

```bash
pip install -r requirements.txt
# Simulation (3 lokale Nodes wie im Test, Inventory mit node_root je Host):
ansible-playbook -i <inventory.ini> deploy.yml -e release_src=<release-pfad>
ansible-playbook -i <inventory.ini> rollback.yml
```

**Geräte-Modus (vollständiges Beispiel):** Der systemd-Dienst zeigt auf
`current/` und schreibt den Heartbeat unter `node_root`; `restart_cmd` ist
ein Kommando, das nur der Operator setzt (vertrauenswürdige Konfiguration,
keine Eingabe von aussen).

```ini
# edge-dummy.service (Auszug)
WorkingDirectory=/opt/edge-app/current
ExecStart=/usr/bin/python3 /opt/edge-app/current/dummy_inference.py --interval 5
Environment=HEARTBEAT_FILE=/opt/edge-app/heartbeat
```

```bash
ansible-playbook -i inventory.example.ini deploy.yml \
  -e release_src=/pfad/neues-release \
  -e restart_cmd="systemctl restart edge-dummy" \
  -e health_timeout=20 \
  --limit edge-02          # optional: nur einzelne Nodes
```

**Wenn der Rollback selbst fehlschlägt** (Heartbeat kommt nicht zurück /
Healthcheck bleibt rot):

1. Zustand je Node prüfen: `readlink /opt/edge-app/current`,
   `cat /opt/edge-app/.previous`, `systemctl status edge-dummy`,
   `journalctl -u edge-dummy -n 50`.
2. Manuell zurückschalten (atomar wie im Playbook):
   `ln -s slots/<vorheriger> /opt/edge-app/.current.tmp.$$ && mv -Tf /opt/edge-app/.current.tmp.$$ /opt/edge-app/current`,
   dann `systemctl restart edge-dummy`.
3. Bleibt der Dienst rot: Node aus der Flotte nehmen (aus dem Inventory
   entfernen), Vorfall mit Journal-Auszug an den Owner escalieren
   (On-Call/Review-Owner: siehe `CODEOWNERS` im Repo-Root, `@dtsar8`).

## Test

```bash
bats tests/fleet.bats   # setzt ansible-playbook im PATH voraus
```

## Grenzen (Limitations)

- Simulation über lokale Verbindungen statt SSH/Container — der Playbook-
  Ablauf ist identisch, Transport und echte Geräte-Hardware sind es nicht.
- Keine Datenmigration zwischen Slots (wie im ab-update-Baustein).
- Flotten-Rollout ist „alle gleichzeitig": gestaffelte Wellen
  (z. B. erst 1 Node, dann Rest) wären der nächste sinnvolle Schritt.

---
🇬🇧 *Fleet rollout with Ansible: same A/B mechanics on simulated nodes
(local connections; SSH inventory example included), automatic rollback
on failed healthcheck. Device test still pending.*
