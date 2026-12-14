# Mitwirken

Dieses Repo ist ein persönliches Portfolio-Projekt. Beiträge sind willkommen,
der Ablauf ist bewusst schlank:

1. **Issue** aus dem Baustein-Template anlegen (Problem, Definition of Done, Testplan).
2. **Branch** von `main`: `feat/<kurzname>` (z. B. `feat/docker-healthcheck`).
3. **Implementieren** inklusive Tests. Vor dem PR ausführen:
   `python3 -m unittest discover -s tasks/01-systemd-watchdog/tests`, `shellcheck`, `bats` (siehe Task-README).
4. **Pull Request** mit ausgefüllter Vorlage (Problem, Lösung, Test, Grenzen).
5. **Merge** nach grüner CI, danach Tag (`vX.Y.Z`) auf den Merge-Commit.

## Regeln

- Commit-Messages: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`), imperative Form.
- Keine echten IPs, Hosts, Zugangsdaten oder Firmendaten — nur Beispielwerte.
- Keine aufgeblasenen Claims: Zahlen nur mit reproduzierbarem Testlauf.
- Sprache: Deutsch primär, kurze englische Zusammenfassung pro Baustein.

Maintainer und Review-Owner: siehe `.github/CODEOWNERS`.
