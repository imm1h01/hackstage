# Deploy VYBE pe un server Linux

Rulează proiectul din directorul consolidat `vybe-frontend`. Configurația pornește Next.js și AI Studio, Intelligence și Label Simulator. Caddy servește domeniul public prin HTTPS. Serviciile Python comunică prin rețeaua Docker și își păstrează porturile interne. [Rețea Docker Compose](https://docs.docker.com/compose/how-tos/networking/) · [HTTPS cu Caddy](https://caddyserver.com/docs/automatic-https)

## 1. Pregătește serverul, domeniul și Firebase

1. Instalează Docker Engine și pluginul Compose pe o mașină Linux x86-64. Verifică prin `docker compose version`. Buildul are nevoie de acces la registrul npm, la registrul Python, la imaginile Docker și la fonturile descărcate de Next.js. [Instalarea Compose](https://docs.docker.com/compose/install/linux/) · [Self-hosting Next.js](https://nextjs.org/docs/app/guides/self-hosting)
2. Îndreaptă DNS-ul domeniului spre server și permite conexiuni pe porturile TCP 80 și 443. Caddy obține și reînnoiește certificatul când domeniul este rezolvabil și porturile sunt accesibile. [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https)
3. Configurează aplicația web din proiectul Firebase al echipei. Activează providerii folosiți, adaugă domeniul public la domeniile autorizate pentru autentificare și folosește un cont de test pentru demo. Configurează Realtime Database și aplică regulile din `database.rules.json` după ce verifici dacă proiectul țintă are reguli suplimentare de păstrat. Comanda este `firebase deploy --only database --project ID_PROIECT`, rulată din rădăcina aplicației. [Configurație Firebase Web](https://firebase.google.com/docs/web/learn-more) · [Reguli Realtime Database](https://firebase.google.com/docs/database/security) · [Firebase CLI](https://firebase.google.com/docs/cli)
4. Transferă sursele consolidate pe server printr-un checkout privat sau o arhivă de surse. Include `vybe-intelligence/data` și `vybe-intelligence/artifacts`. Păstrează configurațiile reale Firebase, cheile AI și salvările locale în afara arhivei. Din PowerShell, poți crea arhiva doar din fișierele de sursă vizibile pentru Git, inclusiv fișierele noi, astfel:

   ```powershell
   $listing = [IO.Path]::GetTempFileName()
   $sources = git -c core.quotepath=false ls-files --cached --others --exclude-standard |
     Sort-Object -Unique |
     Where-Object { $_ -notmatch '(^|/)\.env(?!\.example$)' -and (Test-Path -LiteralPath $_ -PathType Leaf) }
   [IO.File]::WriteAllLines($listing, [string[]]$sources)
   tar.exe -czf ../vybe-release.tar.gz -T $listing
   Remove-Item -LiteralPath $listing
   ```

## 2. Configurează și pornește serviciile

Pe server, intră în rădăcina proiectului și creează fișierul de configurare din exemplu.

```bash
cp deploy/.env.example deploy/.env.production
chmod 600 deploy/.env.production
openssl rand -hex 32
```

Completează `VYBE_DOMAIN` cu hostname-ul fără schemă, cele cinci valori `NEXT_PUBLIC_FIREBASE_*` cu configurația web și `LABEL_SIMULATOR_TOKEN` cu valoarea generată. Cheile Gemini și OpenAI sunt opționale. AI Studio afișează modul șablon când ambele lipsesc. Valorile Firebase publice intră în bundle la build, iar cheile AI și tokenul Simulatorului sunt injectate la pornirea containerelor. [Variabile Next.js](https://nextjs.org/docs/app/guides/self-hosting#environment-variables)

```bash
docker compose --env-file deploy/.env.production config --quiet
docker compose --env-file deploy/.env.production up -d --build
docker compose --env-file deploy/.env.production ps
docker compose --env-file deploy/.env.production logs --tail=80 caddy frontend intelligence simulator
```

## 3. Verifică domeniul și salvările

```bash
curl -fsSI "https://DOMENIUL_TAU/"
curl -sSI "https://DOMENIUL_TAU/dashboard"
```

Pagina publică trebuie să răspundă cu 200. Dashboardul deschis fără sesiune trebuie să redirecționeze spre autentificare pe același domeniu. După autentificare, urmează [checklistul de demo](DEMO_CHECKLIST.md). Pentru un build nou după schimbarea valorilor Firebase publice, repetă comanda `up -d --build`.

Salvările Simulatorului se află în volumul `simulator_data`. Păstrează volumul la redeploy și include-l în backup. Oprirea obișnuită se face cu `docker compose --env-file deploy/.env.production down`, care păstrează volumele numite. [Volume Compose](https://docs.docker.com/reference/compose-file/volumes/)

Auditul a rulat procesele Next.js și Python direct pe Windows. Configurația containerelor și deploy-ul pe domeniul public trebuie validate pe serverul țintă.

## Colectarea topurilor muzicale

Trend Radar, topurile pe piețe, dashboardul și potrivirea artiștilor de nișă cu topurile folosesc topurile Apple Music, Deezer și YouTube colectate de aplicație. Genurile din topuri și cele din catalogul de nișă folosesc aceleași categorii VYBE. Sursele, scorurile și limitele sunt descrise în [ghidul de colectare](vybe-intelligence/DATA_COLLECTION.md).

1. Generează un secret cu `openssl rand -hex 32` și setează-l ca `CRON_SECRET`. Pentru YouTube, setează opțional `YOUTUBE_API_KEY`. Lasă `VYBE_YOUTUBE_DERIVED_METRICS` gol dacă Google nu a aprobat proiectul pentru metrici derivate.
2. Cu Docker Compose, serverul colectează la fiecare 12 ore, conform `VYBE_CHARTS_SCHEDULE_HOURS`, și păstrează datele în volumul `charts_data`. Include volumul în backup.
3. Pe Vercel, setează `CRON_SECRET` în Production și configurează stocarea Firebase. Creează un cont de serviciu cu rolul **Firebase Realtime Database Admin**, setează cheia JSON ca secret `VYBE_CHARTS_FIREBASE_CREDENTIALS` pentru `app` și aplică regulile din `database.rules.json`. Dacă ai aplicat regulile înaintea acestei versiuni, aplică-le din nou: colectorul scrie acum și documentul `catalog/deezer-albums`, cu genurile albumelor Deezer. `vercel.json` programează colectarea la 06:00 și 18:00 UTC. După primul deploy în Production, verifică în setările Cron Jobs ale proiectului că ambele joburi apar și că rulările răspund cu 200.

Comanda următoare rulează o colectare și afișează raportul. Creșterea artiștilor apare după a doua colectare, la cel puțin o oră după prima. Graficele de genuri primesc un punct la fiecare colectare; sursele nu publică topurile din trecut, deci istoricul începe cu prima colectare. Două colectări la mai puțin de 30 de minute una de alta lasă un singur punct. O colectare caută genurile a cel mult 200 de albume Deezer noi, așa că primele două colectări completează genurile topurilor Deezer.

```bash
curl -fsS -H "Authorization: Bearer $CRON_SECRET" "https://DOMENIUL_TAU/api/cron/collect-charts"
```

## Vercel Services

`vercel.json` definește un singur proiect. Ruta publică `/(.*)` ajunge la `app`, inclusiv rutele Next.js `/api/*`. Serviciile `label-simulator` și `vybe-intelligence` sunt interne. Intelligence rulează FastAPI în containerul repo-ului pentru a include `libgomp` și dependențele native de analiză. [Vercel Services](https://vercel.com/docs/services) · [Container runtime](https://vercel.com/docs/functions/runtimes/container)

Vercel injectează `VYBE_LABEL_SIMULATOR_INTERNAL_URL` și `VYBE_INTELLIGENCE_INTERNAL_URL` în `app`. Lasă Vercel să le gestioneze. Adaptorul Next.js adaugă `/api/v1/intelligence` la adresa internă Intelligence și păstrează tokenul comun pentru apelurile simulatorului. Setează `LABEL_SIMULATOR_TOKEN` în proiect și configurează Firebase și cheile AI conform secțiunilor anterioare. Pentru Compose și pornirea directă, rămân valabile `INTELLIGENCE_API_URL` și `LABEL_SIMULATOR_API_URL`. [Service bindings](https://vercel.com/docs/services/bindings)

Cu Docker pornit, rulează `vercel dev --local` din rădăcina proiectului pentru a construi containerul și a testa rutele cu bindings. [Local development](https://vercel.com/docs/services#local-development)

Pe Vercel, Label Simulator folosește aceeași bază Firebase Realtime Database ca profilurile, din `NEXT_PUBLIC_FIREBASE_DATABASE_URL`. Aplică regulile din `database.rules.json` ca serviciul să poată scrie în zona `labelSimulator/`. Creează în același proiect Firebase un cont de serviciu dedicat cu rolul **Firebase Realtime Database Admin**. În Vercel, setează conținutul JSON al cheii ca secret `VYBE_SIMULATOR_FIREBASE_CREDENTIALS` pentru `label-simulator`. Fără el, Simulatorul folosește `VYBE_CHARTS_FIREBASE_CREDENTIALS`, dacă variabila este disponibilă serviciului `label-simulator`; regulile limitează oricum Simulatorul la zona `labelSimulator/`. Serviciul `label-simulator` are nevoie și de `NEXT_PUBLIC_FIREBASE_DATABASE_URL`. Variabilele noi se aplică doar după un redeploy. Dacă lipsește ceva, mesajul din Lab numește variabila și serviciul. Dacă folosești o altă bază în Preview, setează acolo `VYBE_SIMULATOR_FIREBASE_DATABASE_URL`. Păstrează `LABEL_SIMULATOR_TOKEN` identic în `app` și `label-simulator`. După redeploy, semnează un artist și verifică dacă progresul apare când redeschizi jocul. [Firebase Admin SDK](https://firebase.google.com/docs/database/admin/start) · [Roluri Firebase](https://firebase.google.com/docs/projects/iam/roles-predefined-product#realtime-database)

Salvările sunt la `labelSimulator/production/<hash>`, `labelSimulator/preview/<hash>` sau `labelSimulator/development/<hash>`, unde `hash` este SHA-256 al UID-ului Firebase. Regulile permit numai identității Simulatorului din mediul respectiv să acceseze salvările. Jocul păstrează registrul complet al fiecărui jucător într-un șir JSON și îl actualizează printr-o tranzacție. Salvările locale și Compose rămân pe disc în configurația implicită. Dacă ai progres într-o instanță anterioară, exportă-l și importă-l ca șir JSON în cheia jucătorului înainte de schimbarea publică a mediului. [Tranzacții Realtime Database](https://firebase.google.com/docs/database/admin/save-data#section-transactions)
