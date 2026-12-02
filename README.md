# Nova: Website-KI und Discord-Bot

Die Website ist ein echter Chat mit einem selbst gehosteten Ollama-Modell. GitHub Pages zeigt nur die Oberfläche; der KI-Server und der Admin-PIN laufen auf deinem KVM-Server. Es wird kein KI-API-Schlüssel in die Website eingebaut.

## Website-KI auf einem KVM-Server einrichten

Du brauchst einen Linux-KVM-Server mit Docker Compose, eine Domain oder Subdomain für die API und DNS, das auf die öffentliche IP des KVM-Servers zeigt. Öffne am Server in der Firewall die Ports **80** und **443**. Lege für die Website zum Beispiel `api.deine-domain.de` an. Die API-Adresse muss über HTTPS erreichbar sein.

1. Lade dieses Repository auf den KVM-Server und öffne dort den Projektordner.
2. Erstelle die geheime Konfiguration:

   ```sh
   cp .env.example .env
   nano .env
   ```

   Setze `ADMIN_PIN` auf einen eigenen PIN mit mindestens 6 Zeichen. Teile ihn nicht im Chat und speichere `.env` niemals im GitHub-Repository.

3. Ersetze `api.deine-domain.de` in `Caddyfile` mit deiner Subdomain.
4. Starte die API und den HTTPS-Proxy:

   ```sh
   docker compose up -d --build
   docker compose exec ollama ollama pull llama3.2:3b
   ```

   Das Modell braucht mehrere GB Speicher und kann ohne GPU langsamer antworten. Die Ressourcen deines KVM-Servers sind hier noch unbekannt.

5. Öffne `api-config.js` und setze deine API-Adresse:

   ```js
   window.NOVA_API_URL = "https://api.deine-domain.de";
   ```

6. Lade `index.html` **und** `api-config.js` in das Root-Verzeichnis des GitHub-Repositories und warte auf den GitHub-Pages-Build. Danach kann die Seite das Modell auf dem KVM-Server ansprechen.

Der Ollama-Port ist nicht öffentlich freigegeben. Öffentlich erreichbar ist nur die API hinter Caddy/HTTPS. Die Chat-API hat ein einfaches gemeinsames Limit von 12 Anfragen pro Minute für alle Besucher; ein größerer öffentlicher Betrieb braucht zusätzliche Schutzmaßnahmen gegen Missbrauch.

## Admin-PIN

In der Website **Admin** öffnen und den PIN eingeben, den du nur auf dem Server in `.env` gesetzt hast. Damit kannst du die Anweisung an Nova ändern. Die Anmeldung läuft über den Server und die Sitzung ist zeitlich begrenzt. Ändere den PIN nur direkt auf dem Server.

## Fehler finden

- `docker compose ps` zeigt, ob Ollama, API und Caddy laufen.
- `docker compose logs api` zeigt API-Fehler.
- `docker compose logs ollama` zeigt Ollama-Fehler.
- Prüfe, dass DNS auf die KVM-IP zeigt, die Ports 80/443 erreichbar sind und `api-config.js` dieselbe Domain wie `Caddyfile` verwendet.

## Discord-Bot (optional)

Der Discord-Bot in `bot.py` kann ebenfalls Ollama aufrufen. Installiere Python-Abhängigkeiten, lege `.env` aus `.env.example` an, trage `DISCORD_TOKEN` ein und starte `start.bat` unter Windows. Token niemals in die Website oder ins Repository schreiben.

