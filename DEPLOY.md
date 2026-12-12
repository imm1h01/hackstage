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

## Vercel Services

`vercel.json` definește un singur proiect. Ruta publică `/(.*)` ajunge la `app`, inclusiv rutele Next.js `/api/*`. Serviciile `label-simulator` și `vybe-intelligence` sunt interne. Intelligence rulează FastAPI în containerul repo-ului pentru a include `libgomp` și dependențele native de analiză. [Vercel Services](https://vercel.com/docs/services) · [Container runtime](https://vercel.com/docs/functions/runtimes/container)

Vercel injectează `VYBE_LABEL_SIMULATOR_INTERNAL_URL` și `VYBE_INTELLIGENCE_INTERNAL_URL` în `app`. Lasă Vercel să le gestioneze. Adaptorul Next.js adaugă `/api/v1/intelligence` la adresa internă Intelligence și păstrează tokenul comun pentru apelurile simulatorului. Setează `LABEL_SIMULATOR_TOKEN` în proiect și configurează Firebase și cheile AI conform secțiunilor anterioare. Pentru Compose și pornirea directă, rămân valabile `INTELLIGENCE_API_URL` și `LABEL_SIMULATOR_API_URL`. [Service bindings](https://vercel.com/docs/services/bindings)

Cu Docker pornit, rulează `vercel dev --local` din rădăcina proiectului pentru a construi containerul și a testa rutele cu bindings. [Local development](https://vercel.com/docs/services#local-development)

Pentru salvările Label Simulator, conectează o bază PostgreSQL la proiectul Vercel și setează `VYBE_SIMULATOR_DATABASE_URL` ca secret pentru serviciul Python. Simulatorul acceptă și `DATABASE_URL` dacă integrarea o setează deja. Folosește un URL cu conexiuni partajate și SSL, de exemplu un endpoint pooled de la Neon. Utilizatorul bazei trebuie să poată crea la prima utilizare tabela `vybe_label_saves`. Folosește o bază separată pentru Preview. După setarea variabilei, redeploy și verifică dacă o salvare rămâne disponibilă între două invocări. Salvările Compose și cele locale rămân în fișiere când variabila lipsește. Pentru a păstra progresul din fișiere la migrarea în cloud, importă-l în PostgreSQL înainte de lansare. [Vercel Postgres integrations](https://vercel.com/docs/storage/vercel-postgres) · [Vercel Functions filesystem](https://vercel.com/docs/functions/runtimes#file-system-support)
