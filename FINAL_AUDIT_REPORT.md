# VYBE — audit final

Data auditului este 12 decembrie 2026. **Proiectul este pregătit cu limitări pentru demo local.** Testarea autentificată în browser și validarea deploy-ului pe serverul țintă sunt condițiile rămase pentru lansarea completă.

## Conținutul livrării

`vybe-frontend` este rădăcina aplicației. Include Next.js și AI Studio în `src/`, sursa, contractele, datele demonstrative și modelele Intelligence în `vybe-intelligence/` și serviciul Python Label Simulator în `services/label-simulator/`. Copia Intelligence a inclus sursele și resursele din repo, fără configurații secrete, fișiere Git, medii virtuale copiate ori salvări locale. Repo-ul Intelligence original rămâne separat ca sursă de lucru. Recruitment este modulul de scouting din Lab.

## Verificare pe module

| Modul | Verificat în audit | Corecții și limite |
| --- | --- | --- |
| Dashboard | API-ul local a returnat catalogul de 120 de artiști, activitatea, Breakout, oportunitățile și distribuția pe stadii. | Randarea paginii cu o sesiune Firebase activă rămâne de verificat. |
| Discover și profiluri | Paginarea catalogului, filtrarea combinată după nume și gen, profilul Juno Flintlight, istoricul, recomandările, similaritatea și prognozele la 7, 14 și 30 de zile. Pentru Michael Jackson și Kokoroko au trecut căutarea locală, istoricul Wikimedia și prognoza la 14 zile. | Listele recente de lifecycle din Discover indică artiștii evidențiați de API. Profilul individual arată starea completă. Setul de streaming real nu este configurat. |
| Trend Radar | Endpoint-ul a returnat 90 de puncte pentru Jazz și 14 artiști repartizați pe stadii. | Filtrele folosesc numărul de artiști din fiecare stadiu și cohortă. Selectorul de 90 de zile are acum istoric de 90 de zile. Interacțiunile din browser necesită autentificare. |
| AI Studio | Generare cu șablon folosind date Intelligence, structura campaniei, evaluare, calendar, conținut, regenerare, validarea răspunsurilor, erori simulate ale furnizorului și alocări de 100%. | Catalogul de rezervă este etichetat fictiv inclusiv când Studio preia direct artistul. Nicio cerere de generare externă cu o cheie reală în acest audit. |
| Label Simulator | Transferul unei campanii Studio către Juno, semnarea artistului și programarea planului. Testele au confirmat soldul inițial de 100.000 €, o singură debitare de 20.000 €, soldul intermediar de 80.000 €, respingerea unei cereri de 90.000 €, siguranța avansului repetat și recuperarea istoricului după restart. | Testul exact de buget folosește un artist de test cu semnare gratuită. Semnările din catalog debitează costul afișat. Activitatea și efectele financiare sunt simulate. |
| Recruitment | Căutare după nume, gen și țară, sortarea valorilor disponibile, capul de trei comparații, filtrarea shortlist-ului, etapa, restaurarea notelor și recuperarea intrărilor valide din stocare mixtă. Browserul a păstrat artistul în URL la redirecționarea spre login. | Testele rulează funcțiile folosite de componentă. Parcursul complet cu sesiune și reîncărcare în browser rămâne de verificat. |

## Securitate, persistență și configurație

- Cererile pentru rutele private sunt protejate de sesiunea Firebase. API-urile AI Studio, Simulator și căutare reală au fost verificate fără sesiune. Redirecționările și cererile de modificare pot folosi o origine publică explicită în spatele proxy-ului HTTPS.
- Cheile AI și tokenul comun al Simulatorului sunt utilizate pe server. Fișierele Docker exclud configurațiile locale. Compose publică numai Caddy, iar volumul Simulatorului păstrează salvările între restarturi. Fiecare manager are un fișier de salvare separat, cu tranzacții blocate și înlocuire atomică.
- Auditul npm a semnalat gRPC 1.9.16 în arborele tranzitiv Firestore. Am fixat versiunea tranzitivă la 1.13.6, păstrând SDK-ul Firebase folosit de aplicație. Reauditarea dependențelor de producție a raportat zero vulnerabilități cunoscute. [GHSA-m9gg-hp2v-232j](https://github.com/advisories/GHSA-m9gg-hp2v-232j) · [GHSA-f596-whhp-79r4](https://github.com/advisories/GHSA-f596-whhp-79r4)
- Recruitment, watchlist-ul și drafturile sunt stocate în browser. Regulile Firebase de profil au fost inspectate. Validarea cu Realtime Database Emulator și o sesiune reală Firebase rămâne de rulat.
- Nu s-au efectuat schimbări pe un proiect Firebase ori pe un server extern.

## Rezultatele comenzilor

| Verificare | Rezultat |
| --- | --- |
| `npm run build` și `npm run start` | Reușite. Buildul consolidat a pornit la localhost. |
| `npm run lint` și `npm run typecheck` | Reușite. |
| `npm test` | 41 teste trecute, 0 eșecuri. |
| Intelligence | 365 teste pytest trecute. Ruff lint și format trecute. OpenAPI local a coincis cu toate cele 65 de rute din contract. |
| Label Simulator | 2 teste de audit trecute. |
| Smoke test Intelligence, Studio și Simulator | Reușit cu serviciile pornite din folderul consolidat. Au trecut și navigarea publică, redirecturile rutelor private, controlul originii pe sesiune și răspunsurile 401 ale celor patru gateway-uri protejate. |
| Browser | Pagina publică și redirecționarea din Recruitment către login au fost verificate. Sesiunea Firebase lipsește din configurația locală. |
| Deploy | Sintaxa YAML, căile Dockerfile, porturile publicate și volumul Simulatorului au fost verificate static. |

## Ce rămâne înainte de lansare

1. Completează configurația Firebase a echipei și rulează [checklistul autentificat](DEMO_CHECKLIST.md) cu un cont de test. Testează regulile profilului pe emulator sau într-un proiect Firebase de test.
2. Rulează buildul containerelor și verificările HTTPS din [instrucțiunile de deploy](DEPLOY.md) pe serverul țintă. Docker Engine lipsea de pe calculatorul folosit pentru audit.
3. Configurează un furnizor AI doar dacă demo-ul cere generare externă. Șablonul verificat rămâne disponibil.
4. Căutarea Wikidata live a raportat indisponibilitate și a returnat rezultatul local. Demonstrația pentru artiști reali poate folosi căutarea locală și istoricul Wikimedia inclus. În backend, streamingul real rămâne indisponibil până la importul unui set autorizat.
