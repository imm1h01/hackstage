# Checklist demo VYBE

## Înainte de prezentare

- Pornește serviciile folosind [README](README.md) sau [ghidul de deploy](DEPLOY.md). Confirmă răspunsul Intelligence și autentifică-te cu un cont de test Firebase.
- Verifică accesul la Dashboard, Discover, Trend Radar, Recruitment, AI Studio și Label Simulator pe același domeniu.
- În Windows, din rădăcina proiectului, rulează `node scripts/verify-intelligence.mjs` pentru traseul serviciilor. Verifică vizual traseul autentificat în browser.
- Confirmă o salvare separată pentru demonstrație și dacă AI Studio arată modul furnizorului sau modul șablon. Pregătește un buget virtual și o campanie scurtă de una sau două săptămâni.

## Traseul de prezentare

1. În **Dashboard**, arată catalogul sintetic și artiștii de urmărit. Confirmă că apar 120 de artiști.
2. În **Discover**, filtrează după gen și țară, sortează după Breakout sau Momentum și caută **Juno Flintlight**. Deschide profilul și arată istoricul, Forecast la 14 zile și Recommendations.
3. În **Trend Radar**, alege **Jazz**, alternează 30 și 90 de zile și arată distribuția stadiilor artiștilor din gen.
4. În profilul lui Juno, deschide **Review for recruitment**. Salvează artistul pe shortlist, alege **Contacted**, scrie o notă de test și reîncarcă pagina. Verifică etapa și nota, apoi adaugă încă doi artiști la comparație.
5. Din profil, alege **Plan in AI Studio**. Păstrează artistul selectat și cere o strategie pentru lansarea unui single, cu un buget virtual de 1.200 € și 14 zile. Folosește canale acceptate de Simulator, precum Organic social și Short-form content. Arată alocarea de 100% și modul explicit de generare.
6. Deschide **Review in Label Simulator**, semnează artistul dacă este necesar și încarcă planul în **Plan A**. Confirmă obiectivul, conceptul, bugetul și cele două săptămâni înainte de programare. Avansează ambele săptămâni și verifică istoricul și soldul după reîncărcare.
7. Dacă timpul permite, comută pe **Real artists** în Discover și caută **Michael Jackson** local. Prezintă graficul de interes public Wikimedia și disponibilitatea separată pentru streaming.

Shortlist-ul și notele Recruitment sunt locale profilului browserului. Salvarea Simulatorului este asociată contului și persistă pe server. Prognozele sunt experimentale, iar toate operațiunile financiare din Simulator sunt virtuale.
